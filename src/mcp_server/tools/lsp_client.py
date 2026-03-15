"""LSP Client for communicating with language servers like clangd."""

import asyncio
import json
import logging
import os
import subprocess
from pathlib import Path
from typing import Any, Callable
from dataclasses import dataclass, field
from enum import IntEnum

logger = logging.getLogger(__name__)


class MessageType(IntEnum):
    """LSP Message types."""
    ERROR = 1
    WARNING = 2
    INFO = 3
    LOG = 4


class SymbolKind(IntEnum):
    """LSP Symbol kinds."""
    FILE = 1
    MODULE = 2
    NAMESPACE = 3
    PACKAGE = 4
    CLASS = 5
    METHOD = 6
    PROPERTY = 7
    FIELD = 8
    CONSTRUCTOR = 9
    ENUM = 10
    INTERFACE = 11
    FUNCTION = 12
    VARIABLE = 13
    CONSTANT = 14
    STRING = 15
    NUMBER = 16
    BOOLEAN = 17
    ARRAY = 18
    OBJECT = 19
    KEY = 20
    NULL = 21
    ENUM_MEMBER = 22
    STRUCT = 23


@dataclass
class LSPServerConfig:
    """Configuration for an LSP server."""
    name: str
    command: str
    args: list[str] = field(default_factory=list)
    file_extensions: list[str] = field(default_factory=list)
    root_marker: str = ".git"  # Project root marker


@dataclass
class Position:
    """LSP Position."""
    line: int  # 0-based
    character: int  # 0-based

    def to_dict(self) -> dict:
        return {"line": self.line, "character": self.character}


@dataclass
class Range:
    """LSP Range."""
    start: Position
    end: Position

    def to_dict(self) -> dict:
        return {
            "start": self.start.to_dict(),
            "end": self.end.to_dict(),
        }


@dataclass
class Location:
    """LSP Location."""
    uri: str
    range: Range

    def to_dict(self) -> dict:
        return {
            "uri": self.uri,
            "range": self.range.to_dict(),
        }


@dataclass
class Diagnostic:
    """LSP Diagnostic."""
    range: Range
    message: str
    severity: int = 1
    source: str = ""
    code: str | int | None = None

    def to_dict(self) -> dict:
        return {
            "range": self.range.to_dict(),
            "severity": self.severity,
            "code": self.code,
            "source": self.source,
            "message": self.message,
        }


@dataclass
class SymbolInformation:
    """LSP Symbol Information."""
    name: str
    kind: int
    location: Location
    container_name: str | None = None

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "kind": self.kind,
            "location": self.location.to_dict(),
            "containerName": self.container_name,
        }


class LSPClient:
    """
    LSP Client for communicating with language servers.

    Supports:
    - clangd for C/C++/Objective-C
    - Multiple server instances for different file types
    - Async communication via JSON-RPC
    """

    def __init__(self) -> None:
        """Initialize the LSP client."""
        self._servers: dict[str, LSPServerConfig] = {}
        self._processes: dict[str, asyncio.subprocess.Process] = {}
        self._roots: dict[str, str] = {}
        self._open_documents: dict[str, str] = {}  # uri -> content
        self._diagnostics: dict[str, list[Diagnostic]] = {}  # uri -> diagnostics
        self._request_id = 0
        self._pending_requests: dict[int, asyncio.Future] = {}
        self._running = False

    def register_server(self, config: LSPServerConfig) -> None:
        """Register an LSP server configuration.

        Args:
            config: Server configuration
        """
        self._servers[config.name] = config
        logger.info(f"Registered LSP server '{config.name}' for {config.file_extensions}")

    def _get_server_for_file(self, filepath: str) -> str | None:
        """Get the appropriate server for a file.

        Args:
            filepath: Path to the file

        Returns:
            Server name or None if no server matches
        """
        ext = Path(filepath).suffix.lower()
        for name, config in self._servers.items():
            if ext in config.file_extensions:
                return name
        return None

    def _next_id(self) -> int:
        """Generate next request ID."""
        self._request_id += 1
        return self._request_id

    def _path_to_uri(self, path: str | Path) -> str:
        """Convert file path to URI."""
        path = Path(path).resolve()
        return f"file://{path}"

    def _uri_to_path(self, uri: str) -> str:
        """Convert URI to file path."""
        if uri.startswith("file://"):
            return uri[7:]
        return uri

    async def _read_messages(self, server_name: str, process: asyncio.subprocess.Process) -> None:
        """Read messages from LSP server.

        Args:
            server_name: Name of the server
            process: Server process
        """
        buffer = b""

        while self._running and process.returncode is None:
            try:
                # Read headers
                while b"\r\n\r\n" not in buffer:
                    chunk = await process.stdout.read(1024)
                    if not chunk:
                        return
                    buffer += chunk

                # Parse Content-Length
                header_end = buffer.find(b"\r\n\r\n")
                headers = buffer[:header_end].decode("utf-8")

                content_length = 0
                for line in headers.split("\r\n"):
                    if line.startswith("Content-Length:"):
                        content_length = int(line.split(":")[1].strip())
                        break

                # Read body
                buffer = buffer[header_end + 4:]
                while len(buffer) < content_length:
                    chunk = await process.stdout.read(1024)
                    if not chunk:
                        return
                    buffer += chunk

                body = buffer[:content_length].decode("utf-8")
                buffer = buffer[content_length:]

                # Parse and handle message
                try:
                    message = json.loads(body)
                    await self._handle_message(server_name, message)
                except json.JSONDecodeError as e:
                    logger.error(f"Failed to parse LSP message: {e}")

            except Exception as e:
                logger.error(f"Error reading from LSP server {server_name}: {e}")
                break

    async def _handle_message(self, server_name: str, message: dict) -> None:
        """Handle an incoming LSP message.

        Args:
            server_name: Server name
            message: Parsed JSON-RPC message
        """
        # Response to our request
        if "id" in message and "result" in message or "error" in message:
            msg_id = message["id"]
            if msg_id in self._pending_requests:
                self._pending_requests[msg_id].set_result(message)
                del self._pending_requests[msg_id]

        # Notification or request from server
        elif "method" in message:
            method = message["method"]
            params = message.get("params", {})

            if method == "textDocument/publishDiagnostics":
                uri = params.get("uri", "")
                diagnostics = params.get("diagnostics", [])
                self._diagnostics[uri] = [
                    Diagnostic(
                        range=Range(
                            start=Position(**d["range"]["start"]),
                            end=Position(**d["range"]["end"]),
                        ),
                        message=d["message"],
                        severity=d.get("severity", 1),
                        source=d.get("source", ""),
                        code=d.get("code"),
                    )
                    for d in diagnostics
                ]
                logger.debug(f"Diagnostics for {uri}: {len(diagnostics)} issues")

            elif method == "window/logMessage":
                level = params.get("type", 4)
                message_text = params.get("message", "")
                log_func = {
                    1: logger.error,
                    2: logger.warning,
                    3: logger.info,
                    4: logger.debug,
                }.get(level, logger.debug)
                log_func(f"[{server_name}] {message_text}")

    async def _send_request(
        self,
        server_name: str,
        method: str,
        params: dict | None = None,
    ) -> Any:
        """Send a request to LSP server.

        Args:
            server_name: Server name
            method: LSP method name
            params: Method parameters

        Returns:
            Response result
        """
        if server_name not in self._processes:
            raise RuntimeError(f"Server '{server_name}' is not running")

        request_id = self._next_id()
        request = {
            "jsonrpc": "2.0",
            "id": request_id,
            "method": method,
            "params": params or {},
        }

        body = json.dumps(request)
        message = f"Content-Length: {len(body)}\r\n\r\n{body}"

        process = self._processes[server_name]
        process.stdin.write(message.encode("utf-8"))
        await process.stdin.drain()

        # Wait for response
        future: asyncio.Future = asyncio.get_event_loop().create_future()
        self._pending_requests[request_id] = future

        try:
            response = await asyncio.wait_for(future, timeout=30.0)

            if "error" in response:
                error = response["error"]
                raise LSPError(
                    error.get("message", "Unknown error"),
                    code=error.get("code", -1),
                )

            return response.get("result")

        except asyncio.TimeoutError:
            del self._pending_requests[request_id]
            raise LSPError(f"Request '{method}' timed out")

    async def _send_notification(
        self,
        server_name: str,
        method: str,
        params: dict | None = None,
    ) -> None:
        """Send a notification to LSP server (no response expected).

        Args:
            server_name: Server name
            method: LSP method name
            params: Method parameters
        """
        if server_name not in self._processes:
            raise RuntimeError(f"Server '{server_name}' is not running")

        notification = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params or {},
        }

        body = json.dumps(notification)
        message = f"Content-Length: {len(body)}\r\n\r\n{body}"

        process = self._processes[server_name]
        process.stdin.write(message.encode("utf-8"))
        await process.stdin.drain()

    async def start_server(self, server_name: str, root_path: str) -> bool:
        """Start an LSP server.

        Args:
            server_name: Name of the server to start
            root_path: Project root path

        Returns:
            True if started successfully
        """
        if server_name not in self._servers:
            raise ValueError(f"Unknown server: {server_name}")

        if server_name in self._processes:
            logger.debug(f"Server '{server_name}' is already running")
            return True

        config = self._servers[server_name]
        root_uri = self._path_to_uri(root_path)

        try:
            # Start the server process
            process = await asyncio.create_subprocess_exec(
                config.command,
                *config.args,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            self._processes[server_name] = process
            self._roots[server_name] = root_uri
            self._running = True

            # Start reading responses
            asyncio.create_task(self._read_messages(server_name, process))

            # Send initialize request
            result = await self._send_request(
                server_name,
                "initialize",
                {
                    "processId": os.getpid(),
                    "clientInfo": {"name": "mcp-server", "version": "0.1.0"},
                    "rootUri": root_uri,
                    "capabilities": {
                        "textDocument": {
                            "synchronization": {
                                "dynamicRegistration": True,
                                "willSave": False,
                                "didSave": True,
                                "willSaveWaitUntil": False,
                            },
                            "diagnostic": {
                                "dynamicRegistration": True,
                            },
                            "definition": {"linkSupport": True},
                            "declaration": {"linkSupport": True},
                            "typeDefinition": {"linkSupport": True},
                            "implementation": {"linkSupport": True},
                            "hover": {
                                "contentFormat": ["markdown", "plaintext"],
                            },
                            "references": {},
                            "rename": {"prepareSupport": True},
                            "completion": {
                                "completionItem": {
                                    "snippetSupport": True,
                                    "deprecatedSupport": True,
                                    "documentationFormat": ["markdown", "plaintext"],
                                },
                            },
                            "signatureHelp": {
                                "signatureInformation": {
                                    "documentationFormat": ["markdown", "plaintext"],
                                    "parameterInformation": {"labelOffsetSupport": True},
                                },
                            },
                        },
                        "workspace": {
                            "workspaceFolders": True,
                            "didChangeConfiguration": {
                                "dynamicRegistration": True,
                            },
                        },
                    },
                },
            )

            # Send initialized notification
            await self._send_notification(server_name, "initialized", {})

            logger.info(f"Started LSP server '{server_name}' at {root_path}")
            return True

        except Exception as e:
            logger.error(f"Failed to start LSP server '{server_name}': {e}")
            return False

    async def stop_server(self, server_name: str) -> None:
        """Stop an LSP server.

        Args:
            server_name: Server name
        """
        if server_name not in self._processes:
            return

        try:
            await self._send_notification(server_name, "shutdown")

            # Close all open documents for this server
            uris_to_close = [
                uri for uri in self._open_documents
                if self._get_server_for_file(uri) == server_name
            ]
            for uri in uris_to_close:
                await self.close_document(uri)

            await self._send_notification(server_name, "exit")

            process = self._processes[server_name]
            try:
                await asyncio.wait_for(process.wait(), timeout=5.0)
            except asyncio.TimeoutError:
                process.kill()

        except Exception as e:
            logger.error(f"Error stopping LSP server '{server_name}': {e}")
        finally:
            self._processes.pop(server_name, None)
            self._roots.pop(server_name, None)

    async def stop_all(self) -> None:
        """Stop all LSP servers."""
        self._running = False
        tasks = [self.stop_server(name) for name in list(self._processes.keys())]
        await asyncio.gather(*tasks, return_exceptions=True)

    async def open_document(self, filepath: str, content: str | None = None) -> None:
        """Open a document in the language server.

        Args:
            filepath: Path to the file
            content: File content (reads from disk if not provided)
        """
        uri = self._path_to_uri(filepath)

        if uri in self._open_documents:
            logger.debug(f"Document already open: {filepath}")
            return

        server_name = self._get_server_for_file(filepath)
        if not server_name:
            logger.debug(f"No server for file type: {filepath}")
            return

        # Ensure server is running
        if server_name not in self._processes:
            root_path = self._find_project_root(filepath)
            await self.start_server(server_name, root_path)

        if content is None:
            try:
                content = Path(filepath).read_text(encoding="utf-8")
            except Exception as e:
                raise LSPError(f"Failed to read file: {e}")

        self._open_documents[uri] = content

        await self._send_notification(
            server_name,
            "textDocument/didOpen",
            {
                "textDocument": {
                    "uri": uri,
                    "languageId": self._get_language_id(filepath),
                    "version": 1,
                    "text": content,
                },
            },
        )

    async def close_document(self, filepath: str | None = None, uri: str | None = None) -> None:
        """Close a document.

        Args:
            filepath: Path to the file, or
            uri: Document URI
        """
        if filepath:
            uri = self._path_to_uri(filepath)
        elif not uri:
            return

        if uri not in self._open_documents:
            return

        server_name = self._get_server_for_file(self._uri_to_path(uri))
        if server_name and server_name in self._processes:
            await self._send_notification(
                server_name,
                "textDocument/didClose",
                {"textDocument": {"uri": uri}},
            )

        del self._open_documents[uri]
        self._diagnostics.pop(uri, None)

    async def update_document(self, filepath: str, new_content: str) -> None:
        """Update document content.

        Args:
            filepath: Path to the file
            new_content: New file content
        """
        uri = self._path_to_uri(filepath)

        if uri not in self._open_documents:
            await self.open_document(filepath, new_content)
            return

        self._open_documents[uri] = new_content

        server_name = self._get_server_for_file(filepath)
        if not server_name or server_name not in self._processes:
            return

        await self._send_notification(
            server_name,
            "textDocument/didChange",
            {
                "textDocument": {"uri": uri, "version": 2},
                "contentChanges": [{"text": new_content}],
            },
        )

    def _get_language_id(self, filepath: str) -> str:
        """Get language ID for a file.

        Args:
            filepath: Path to the file

        Returns:
            Language ID
        """
        ext_map = {
            ".c": "c",
            ".h": "c",
            ".cpp": "cpp",
            ".cc": "cpp",
            ".cxx": "cpp",
            ".hpp": "cpp",
            ".hxx": "cpp",
            ".m": "objective-c",
            ".mm": "objective-cpp",
            ".py": "python",
            ".rs": "rust",
            ".go": "go",
            ".java": "java",
            ".ts": "typescript",
            ".tsx": "typescriptreact",
            ".js": "javascript",
            ".jsx": "javascriptreact",
        }
        return ext_map.get(Path(filepath).suffix.lower(), "plaintext")

    def _find_project_root(self, filepath: str) -> str:
        """Find project root directory.

        Args:
            filepath: Path to file

        Returns:
            Project root path
        """
        path = Path(filepath).parent

        while path != path.parent:
            if (path / ".git").exists():
                return str(path)
            if (path / "compile_commands.json").exists():
                return str(path)
            if (path / "CMakeLists.txt").exists():
                return str(path)
            if (path / ".clangd").exists():
                return str(path)
            path = path.parent

        return str(Path(filepath).parent)

    # LSP Feature Methods

    async def get_definition(self, filepath: str, line: int, column: int) -> list[Location] | None:
        """Get definition at position.

        Args:
            filepath: Path to the file
            line: Line number (0-based)
            column: Column number (0-based)

        Returns:
            List of definition locations or None
        """
        uri = self._path_to_uri(filepath)
        server_name = self._get_server_for_file(filepath)

        if not server_name or server_name not in self._processes:
            return None

        if uri not in self._open_documents:
            await self.open_document(filepath)

        result = await self._send_request(
            server_name,
            "textDocument/definition",
            {
                "textDocument": {"uri": uri},
                "position": {"line": line, "character": column},
            },
        )

        if result is None:
            return None

        # Handle array or single location
        if isinstance(result, dict):
            return [Location(
                uri=result["uri"],
                range=Range(
                    start=Position(**result["range"]["start"]),
                    end=Position(**result["range"]["end"]),
                ),
            )]
        elif isinstance(result, list):
            return [Location(
                uri=item["uri"],
                range=Range(
                    start=Position(**item["range"]["start"]),
                    end=Position(**item["range"]["end"]),
                ),
            ) for item in result]

        return None

    async def get_references(self, filepath: str, line: int, column: int) -> list[Location] | None:
        """Get references at position.

        Args:
            filepath: Path to the file
            line: Line number (0-based)
            column: Column number (0-based)

        Returns:
            List of reference locations or None
        """
        uri = self._path_to_uri(filepath)
        server_name = self._get_server_for_file(filepath)

        if not server_name or server_name not in self._processes:
            return None

        if uri not in self._open_documents:
            await self.open_document(filepath)

        result = await self._send_request(
            server_name,
            "textDocument/references",
            {
                "textDocument": {"uri": uri},
                "position": {"line": line, "character": column},
                "context": {"includeDeclaration": True},
            },
        )

        if result is None:
            return None

        return [Location(
            uri=item["uri"],
            range=Range(
                start=Position(**item["range"]["start"]),
                end=Position(**item["range"]["end"]),
            ),
        ) for item in result]

    async def get_hover(self, filepath: str, line: int, column: int) -> str | None:
        """Get hover information at position.

        Args:
            filepath: Path to the file
            line: Line number (0-based)
            column: Column number (0-based)

        Returns:
            Hover content as string or None
        """
        uri = self._path_to_uri(filepath)
        server_name = self._get_server_for_file(filepath)

        if not server_name or server_name not in self._processes:
            return None

        if uri not in self._open_documents:
            await self.open_document(filepath)

        result = await self._send_request(
            server_name,
            "textDocument/hover",
            {
                "textDocument": {"uri": uri},
                "position": {"line": line, "character": column},
            },
        )

        if result is None or "contents" not in result:
            return None

        contents = result["contents"]
        if isinstance(contents, dict):
            return contents.get("value", "")
        elif isinstance(contents, list):
            return "\n".join(
                c.get("value", str(c)) if isinstance(c, dict) else str(c)
                for c in contents
            )
        return str(contents)

    async def get_completion(
        self,
        filepath: str,
        line: int,
        column: int,
    ) -> list[dict[str, Any]] | None:
        """Get completions at position.

        Args:
            filepath: Path to the file
            line: Line number (0-based)
            column: Column number (0-based)

        Returns:
            List of completion items or None
        """
        uri = self._path_to_uri(filepath)
        server_name = self._get_server_for_file(filepath)

        if not server_name or server_name not in self._processes:
            return None

        if uri not in self._open_documents:
            await self.open_document(filepath)

        result = await self._send_request(
            server_name,
            "textDocument/completion",
            {
                "textDocument": {"uri": uri},
                "position": {"line": line, "character": column},
            },
        )

        if result is None:
            return None

        items = result.get("items", result) if isinstance(result, dict) else result
        if not items:
            return None

        return [
            {
                "label": item.get("label", ""),
                "kind": item.get("kind", 0),
                "detail": item.get("detail", ""),
                "documentation": item.get("documentation", ""),
                "sortText": item.get("sortText", ""),
                "filterText": item.get("filterText", ""),
            }
            for item in items
        ]

    async def get_signature_help(
        self,
        filepath: str,
        line: int,
        column: int,
    ) -> dict[str, Any] | None:
        """Get signature help at position.

        Args:
            filepath: Path to the file
            line: Line number (0-based)
            column: Column number (0-based)

        Returns:
            Signature help info or None
        """
        uri = self._path_to_uri(filepath)
        server_name = self._get_server_for_file(filepath)

        if not server_name or server_name not in self._processes:
            return None

        if uri not in self._open_documents:
            await self.open_document(filepath)

        result = await self._send_request(
            server_name,
            "textDocument/signatureHelp",
            {
                "textDocument": {"uri": uri},
                "position": {"line": line, "character": column},
            },
        )

        if result is None:
            return None

        signatures = result.get("signatures", [])
        active_signature = result.get("activeSignature", 0)
        active_parameter = result.get("activeParameter", 0)

        if not signatures:
            return None

        sig = signatures[active_signature] if active_signature < len(signatures) else signatures[0]

        return {
            "label": sig.get("label", ""),
            "documentation": sig.get("documentation", ""),
            "parameters": [
                {
                    "label": p.get("label", ""),
                    "documentation": p.get("documentation", ""),
                }
                for p in sig.get("parameters", [])
            ],
            "activeParameter": active_parameter,
        }

    async def get_document_symbols(self, filepath: str) -> list[SymbolInformation] | None:
        """Get symbols in a document.

        Args:
            filepath: Path to the file

        Returns:
            List of symbols or None
        """
        uri = self._path_to_uri(filepath)
        server_name = self._get_server_for_file(filepath)

        if not server_name or server_name not in self._processes:
            return None

        if uri not in self._open_documents:
            await self.open_document(filepath)

        result = await self._send_request(
            server_name,
            "textDocument/documentSymbol",
            {"textDocument": {"uri": uri}},
        )

        if result is None:
            return None

        def parse_symbol(sym: dict, parent_name: str | None = None) -> list[SymbolInformation]:
            symbols = []
            name = sym.get("name", "")
            kind = sym.get("kind", 0)
            location = Location(
                uri=uri,
                range=Range(
                    start=Position(**sym["location"]["range"]["start"]),
                    end=Position(**sym["location"]["range"]["end"]),
                ),
            )
            symbols.append(SymbolInformation(
                name=name,
                kind=kind,
                location=location,
                container_name=parent_name,
            ))

            for child in sym.get("children", []):
                symbols.extend(parse_symbol(child, name))

            return symbols

        symbols = []
        for item in result:
            symbols.extend(parse_symbol(item))

        return symbols

    async def get_diagnostics(self, filepath: str) -> list[Diagnostic]:
        """Get diagnostics for a file.

        Args:
            filepath: Path to the file

        Returns:
            List of diagnostics
        """
        uri = self._path_to_uri(filepath)
        return self._diagnostics.get(uri, [])

    async def rename_symbol(
        self,
        filepath: str,
        line: int,
        column: int,
        new_name: str,
    ) -> dict[str, list[dict]] | None:
        """Rename a symbol.

        Args:
            filepath: Path to the file
            line: Line number (0-based)
            column: Column number (0-based)
            new_name: New name for the symbol

        Returns:
            Workspace edits or None
        """
        uri = self._path_to_uri(filepath)
        server_name = self._get_server_for_file(filepath)

        if not server_name or server_name not in self._processes:
            return None

        if uri not in self._open_documents:
            await self.open_document(filepath)

        result = await self._send_request(
            server_name,
            "textDocument/rename",
            {
                "textDocument": {"uri": uri},
                "position": {"line": line, "character": column},
                "newName": new_name,
            },
        )

        return result

    async def format_document(self, filepath: str) -> str | None:
        """Format a document.

        Args:
            filepath: Path to the file

        Returns:
            Formatted content or None
        """
        uri = self._path_to_uri(filepath)
        server_name = self._get_server_for_file(filepath)

        if not server_name or server_name not in self._processes:
            return None

        if uri not in self._open_documents:
            await self.open_document(filepath)

        result = await self._send_request(
            server_name,
            "textDocument/formatting",
            {
                "textDocument": {"uri": uri},
                "options": {"tabSize": 4, "insertSpaces": True},
            },
        )

        if result is None:
            return None

        # Apply edits to original content
        content = self._open_documents.get(uri, Path(filepath).read_text())
        lines = content.splitlines(keepends=True)

        # Sort edits by range to apply correctly
        edits = sorted(result, key=lambda e: (e["range"]["start"]["line"], e["range"]["start"]["character"]))

        # Apply edits in reverse order to preserve line numbers
        for edit in reversed(edits):
            start_line = edit["range"]["start"]["line"]
            start_char = edit["range"]["start"]["character"]
            end_line = edit["range"]["end"]["line"]
            end_char = edit["range"]["end"]["character"]
            new_text = edit["newText"]

            if start_line == end_line:
                lines[start_line] = lines[start_line][:start_char] + new_text + lines[start_line][end_char:]
            else:
                lines[start_line] = lines[start_line][:start_char] + new_text
                for i in range(start_line + 1, end_line):
                    lines.pop(start_line + 1)
                lines[end_line] = new_text + lines[end_line][end_char:]

        return "".join(lines)


class LSPError(Exception):
    """LSP operation error."""

    def __init__(self, message: str, code: int = -1):
        super().__init__(message)
        self.code = code


# Global LSP client instance
_lsp_client: LSPClient | None = None


def get_lsp_client(clangd_path: str | None = None, pyright_path: str | None = None) -> LSPClient:
    """Get or create the global LSP client.

    Registers:
    - clangd for C/C++/Objective-C
    - pylsp for Python (if available)
    - pyright for Python (if available, preferred)

    Args:
        clangd_path: Custom path to clangd executable
        pyright_path: Custom path to pyright-langserver executable
    """
    global _lsp_client
    if _lsp_client is None:
        _lsp_client = LSPClient()

        # Determine clangd path
        clangd_command = clangd_path if clangd_path else "clangd"

        # Register clangd for C/C++/Objective-C
        clangd_config = LSPServerConfig(
            name="clangd",
            command=clangd_command,
            args=[
                "--background-index",
                "--clang-tidy",
                "--completion-style=detailed",
                "--function-arg-placeholders",
                "--header-insertion=iwyf",
            ],
            file_extensions=[".c", ".h", ".cpp", ".hpp", ".cc", ".cxx", ".hxx", ".m", ".mm"],
        )
        _lsp_client.register_server(clangd_config)

        # Determine pyright path
        pyright_command = pyright_path if pyright_path else "pyright-langserver"

        # Register pyright for Python (preferred)
        pyright_config = LSPServerConfig(
            name="pyright",
            command=pyright_command,
            args=["--stdio"],
            file_extensions=[".py", ".pyi"],
        )
        _lsp_client.register_server(pyright_config)

        # Register pylsp for Python (fallback)
        pylsp_config = LSPServerConfig(
            name="pylsp",
            command="pylsp",
            args=[],
            file_extensions=[".py", ".pyi"],
        )
        _lsp_client.register_server(pylsp_config)

    return _lsp_client
