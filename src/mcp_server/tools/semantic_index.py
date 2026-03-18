"""Semantic Index module for connecting abstract concepts to concrete code.

This module provides tools for:
- Building a semantic index of the codebase
- Searching code by abstract concepts (e.g., "user authentication", "database access")
- Finding code by architectural role (controller, service, repository)
- Tracing data flow through the codebase
"""

import os
import re
import ast
import json
from pathlib import Path
from typing import Any
from collections import defaultdict
from dataclasses import dataclass, field, asdict
from datetime import datetime

from .base import ToolModule, ToolDefinition, ToolError, json_schema, create_tool


@dataclass
class CodeEntity:
    """Represents a code entity (function, class, file) in the index."""
    type: str  # file, class, function, method
    name: str
    file: str
    line: int = 0
    end_line: int = 0
    keywords: list[str] = field(default_factory=list)
    docstring: str = ""
    role: str | None = None
    module: str = ""  # e.g., "auth", "user", "payment"


@dataclass
class IndexMetadata:
    """Metadata about the semantic index."""
    version: str = "1.0"
    created_at: str = ""
    updated_at: str = ""
    indexed_files: int = 0
    total_entities: int = 0
    total_keywords: int = 0
    llm_enhanced: bool = False
    llm_calls: int = 0
    llm_zh_keywords_files: int = 0  # Number of files with LLM-generated Chinese keywords


class SemanticIndexModule(ToolModule):
    """Semantic Index module for connecting abstract concepts to code.

    This module builds and maintains an index that maps:
    - Keywords → Code entities (inverted index)
    - Concepts → Keywords (semantic mapping)
    - Architectural roles → Files
    - Modules → Related code

    Hybrid Mode (规则 + LLM):
    - 规则推断置信度高 → 直接使用规则结果
    - 规则推断置信度低 → 调用 LLM 二次分析
    - LLM 生成模块功能摘要和代码关系

    Tool Categories:
    - Search: search_by_concept, search_by_keyword
    - Architecture: find_architectural_role, get_module_info
    - Analysis: find_related_code, trace_data_flow
    - Index management: build_index, list_indexed_concepts
    """

    def __init__(self):
        super().__init__()
        self._index: dict[str, list[dict]] = {}  # keyword → entities
        self._concepts: dict[str, list[str]] = {}  # concept → keywords
        self._architecture: dict[str, set[str]] = {}  # role → files
        self._modules: dict[str, list[dict]] = {}  # module → entities
        self._metadata = IndexMetadata()
        self._index_path: Path | None = None
        # LLM enhancement config
        self._llm_client = None
        self._llm_model = None
        self._llm_enabled = False
        self._llm_confidence_threshold = 6.0  # 低于此阈值调用 LLM
        self._llm_call_count = 0

    @property
    def category(self) -> str:
        return "semantic_index"

    def register_tools(self) -> list[ToolDefinition]:
        """Register all semantic index tools."""
        return [
            # ========== Search Tools ==========
            create_tool(
                name="search_by_concept",
                description="Search code by abstract concept. Supports Chinese and English concepts like '用户认证', 'database access', 'HTTP request handling'. Returns relevant files, classes, and functions.",
                input_schema=json_schema(
                    concept={
                        "type": "string",
                        "description": "Abstract concept in Chinese or English (e.g., '用户认证', 'authentication')",
                        "required": True
                    },
                    top_k={
                        "type": "integer",
                        "description": "Maximum results to return (default: 10)"
                    },
                ),
                handler=self.search_by_concept,
            ),
            create_tool(
                name="search_by_keyword",
                description="Search code entities by keyword. Searches file names, function names, class names, and extracted keywords.",
                input_schema=json_schema(
                    keyword={
                        "type": "string",
                        "description": "Search keyword",
                        "required": True
                    },
                    entity_type={
                        "type": "string",
                        "description": "Filter by entity type",
                        "enum": ["function", "class", "file", "all"]
                    },
                    top_k={
                        "type": "integer",
                        "description": "Maximum results to return (default: 10)"
                    },
                ),
                handler=self.search_by_keyword,
            ),

            # ========== Architecture Tools ==========
            create_tool(
                name="find_architectural_role",
                description="Find code with specific architectural role. For baseband/PHY: rf_frontend, ofdm_phy, channel_codec, modulation, mimo, synchronization, channel_est, harq, mac_interface, hw_accel, memory, config, utility, test, core.",
                input_schema=json_schema(
                    role={
                        "type": "string",
                        "description": "Architectural role to find (baseband/PHY categories)",
                        "enum": ["rf_frontend", "ofdm_phy", "channel_codec", "modulation", "mimo", "synchronization", "channel_est", "harq", "mac_interface", "hw_accel", "memory", "config", "utility", "test", "core"],
                        "required": True
                    },
                    module={
                        "type": "string",
                        "description": "Filter by module name (optional)"
                    },
                ),
                handler=self.find_architectural_role,
            ),
            create_tool(
                name="get_module_info",
                description="Get semantic information about a module/directory: functional description, main components, external dependencies.",
                input_schema=json_schema(
                    module_path={
                        "type": "string",
                        "description": "Module path (directory or __init__.py file)",
                        "required": True
                    },
                ),
                handler=self.get_module_info,
            ),

            # ========== Analysis Tools ==========
            create_tool(
                name="find_related_code",
                description="Find code semantically related to given file (beyond just references). Finds code in same feature area, same layer, or with similar patterns.",
                input_schema=json_schema(
                    filepath={
                        "type": "string",
                        "description": "Source file path",
                        "required": True
                    },
                    relation_type={
                        "type": "string",
                        "description": "Type of relation to find",
                        "enum": ["same_feature", "same_layer", "data_flow", "similar_pattern"]
                    },
                    top_k={
                        "type": "integer",
                        "description": "Maximum results (default: 5)"
                    },
                ),
                handler=self.find_related_code,
            ),
            create_tool(
                name="trace_data_flow",
                description="Trace data flow: from entry point to storage (downstream) or from storage to output (upstream). Helps understand how data moves through the system.",
                input_schema=json_schema(
                    start_point={
                        "type": "string",
                        "description": "Starting point (file:function_name or 'entry' for API entry points)",
                        "required": True
                    },
                    direction={
                        "type": "string",
                        "description": "Flow direction",
                        "enum": ["downstream", "upstream", "both"]
                    },
                    max_depth={
                        "type": "integer",
                        "description": "Maximum depth to trace (default: 5)"
                    },
                ),
                handler=self.trace_data_flow,
            ),

            # ========== Index Management Tools ==========
            create_tool(
                name="build_index",
                description="Build or rebuild the semantic index. Scans source files, extracts keywords, infers architectural roles, and builds the index. Supports hybrid mode with LLM enhancement for low-confidence inferences.",
                input_schema=json_schema(
                    scope={
                        "type": "string",
                        "description": "Scope to index (relative path or '.' for entire project)"
                    },
                    incremental={
                        "type": "boolean",
                        "description": "Incremental update (only index new/changed files)"
                    },
                    save_index={
                        "type": "boolean",
                        "description": "Save index to disk for persistence"
                    },
                    llm_enhance={
                        "type": "boolean",
                        "description": "Enable LLM enhancement for low-confidence inferences (requires ANTHROPIC_API_KEY)"
                    },
                    llm_model={
                        "type": "string",
                        "description": "LLM model to use (default: claude-sonnet-4-6)"
                    },
                ),
                handler=self.build_index,
            ),
            create_tool(
                name="list_indexed_concepts",
                description="List indexed concepts and keywords. Useful for discovering what concepts are available for search.",
                input_schema=json_schema(
                    prefix={
                        "type": "string",
                        "description": "Prefix filter (optional)"
                    },
                    limit={
                        "type": "integer",
                        "description": "Maximum results (default: 50)"
                    },
                ),
                handler=self.list_indexed_concepts,
            ),
            create_tool(
                name="get_index_status",
                description="Get status and statistics of the semantic index.",
                input_schema=json_schema(),
                handler=self.get_index_status,
            ),
            create_tool(
                name="get_semantic_summary",
                description="Get LLM-generated semantic summary for a file, including Chinese keywords, summary, and business domain. Requires LLM enhancement to be enabled during index building.",
                input_schema=json_schema(
                    filepath={
                        "type": "string",
                        "description": "File path to get semantic summary for",
                        "required": True,
                    },
                ),
                handler=self.get_semantic_summary,
            ),
        ]

    def _get_project_root(self) -> Path:
        """Get the project root directory."""
        project_root = os.environ.get("MCP_PROJECT_ROOT", os.getcwd())
        return Path(project_root)

    def _validate_path(self, filepath: str) -> Path:
        """Validate and resolve a file path."""
        project_root = self._get_project_root()
        path = Path(filepath)
        if not path.is_absolute():
            path = project_root / path

        try:
            resolved = path.resolve()
            root_resolved = project_root.resolve()
            if not str(resolved).startswith(str(root_resolved)):
                raise ToolError(f"Access denied: '{filepath}' is outside project root")
        except (ValueError, OSError) as e:
            raise ToolError(f"Invalid path: {e}")

        return path

    def _detect_language(self, filepath: Path) -> str:
        """Detect programming language from file extension."""
        ext = filepath.suffix.lower()
        language_map = {
            '.py': 'python',
            '.js': 'javascript',
            '.ts': 'typescript',
            '.jsx': 'javascript',
            '.tsx': 'typescript',
            '.cpp': 'cpp',
            '.cc': 'cpp',
            '.cxx': 'cpp',
            '.c': 'c',
            '.h': 'cpp',
            '.hpp': 'cpp',
            '.java': 'java',
            '.go': 'go',
            '.rs': 'rust',
            '.rb': 'ruby',
            '.php': 'php',
        }
        return language_map.get(ext, 'unknown')

    def _split_camel_case(self, name: str) -> list[str]:
        """Split camel case name into words."""
        # UserController → ['User', 'Controller']
        words = re.findall(r'[A-Z]?[a-z]+|[A-Z]+(?=[A-Z]|$)', name)
        return [w.lower() for w in words if w]

    def _extract_keywords_from_name(self, name: str) -> list[str]:
        """Extract keywords from a name (function, class, file)."""
        keywords = set()

        # Split by common separators
        parts = re.split(r'[_\-.]', name)
        for part in parts:
            # Split camel case
            keywords.update(self._split_camel_case(part))
            keywords.add(part.lower())

        # Remove empty strings and very short words
        return [k for k in keywords if len(k) >= 2]

    # ========== Concept Mappings ==========
    # Maps natural language concepts to code keywords
    CONCEPT_MAPPINGS: dict[str, list[str]] = {
        # Authentication & Authorization
        "认证": ["login", "authenticate", "auth", "signin", "credential", "password", "token", "jwt"],
        "authentication": ["login", "authenticate", "auth", "signin", "credential", "password", "token", "jwt"],
        "授权": ["authorize", "permission", "role", "access", "grant", "privilege"],
        "authorization": ["authorize", "permission", "role", "access", "grant", "privilege"],
        "权限": ["permission", "role", "access", "grant", "privilege", "auth"],

        # CRUD Operations
        "创建": ["create", "add", "insert", "new", "build", "make", "generate"],
        "create": ["create", "add", "insert", "new", "build", "make", "generate"],
        "查询": ["find", "get", "fetch", "query", "retrieve", "search", "list", "read"],
        "query": ["find", "get", "fetch", "query", "retrieve", "search", "list", "read"],
        "更新": ["update", "modify", "change", "edit", "patch", "set"],
        "update": ["update", "modify", "change", "edit", "patch", "set"],
        "删除": ["delete", "remove", "drop", "destroy", "clear"],
        "delete": ["delete", "remove", "drop", "destroy", "clear"],

        # Data & Storage
        "数据库": ["database", "db", "sql", "mysql", "postgres", "mongo", "redis"],
        "database": ["database", "db", "sql", "mysql", "postgres", "mongo", "redis"],
        "持久化": ["save", "store", "persist", "insert", "update", "commit"],
        "persist": ["save", "store", "persist", "insert", "update", "commit"],
        "缓存": ["cache", "redis", "memcache", "lru"],
        "cache": ["cache", "redis", "memcache", "lru"],

        # Communication
        "通知": ["notify", "send", "email", "message", "push", "sms", "alert"],
        "notification": ["notify", "send", "email", "message", "push", "sms", "alert"],
        "http": ["http", "request", "response", "api", "rest", "endpoint", "route"],
        "请求": ["request", "http", "api", "call", "invoke"],
        "响应": ["response", "http", "result", "return"],

        # Validation & Error
        "验证": ["validate", "verify", "check", "test", "ensure"],
        "validation": ["validate", "verify", "check", "test", "ensure"],
        "错误": ["error", "exception", "fail", "raise", "throw"],
        "error": ["error", "exception", "fail", "raise", "throw"],

        # File Operations
        "文件": ["file", "read", "write", "save", "load", "path"],
        "file": ["file", "read", "write", "save", "load", "path"],

        # User Management
        "用户": ["user", "account", "profile", "member"],
        "user": ["user", "account", "profile", "member"],

        # Testing
        "测试": ["test", "spec", "mock", "fixture", "assert"],
        "test": ["test", "spec", "mock", "fixture", "assert"],
    }

    def _infer_architectural_role(self, filepath: Path, content: str) -> str | None:
        """Infer architectural role from file path and content.

        Designed for communication baseband/embedded codebases (e.g., 5G/LTE PHY).

        Role categories for baseband/PHY programming:
        - rf_frontend: RF front-end, AFE, digital up/down conversion
        - ofdm_phy: OFDM/SC-FDMA modulation, FFT/IFFT, CP addition/removal
        - channel_codec: Channel coding/decoding (Turbo, LDPC, Polar, convolutional)
        - modulation: Modulation/demodulation (QPSK, 16QAM, 64QAM, 256QAM)
        - mimo: MIMO processing, precoding, beamforming, spatial multiplexing
        - synchronization: Time/frequency synchronization, slot/frame sync, CFO estimation
        - channel_est: Channel estimation, pilot processing, equalization
        - harq: HARQ processing, soft combining, retransmission
        - mac_interface: MAC layer interface, transport block, scheduler
        - hw_accel: Hardware acceleration, FPGA/ASIC driver, DMA, register access
        - memory: Buffer management, shared memory, ring buffer, DMA buffer
        - utility: Utility/helper functions, common operations
        - config: Configuration, parameters, constants
        - test: Test code, simulation, golden reference
        - core: Core infrastructure, initialization, main loop, RTOS integration

        Uses a scoring-based approach with multiple signals.
        """
        name = filepath.stem.lower()
        parts = [p.lower() for p in filepath.parts]
        suffix = filepath.suffix.lower()

        # Role scores
        scores: dict[str, float] = {}

        # ========== 1. File name patterns (highest weight) ==========

        # Test files
        if any(x in name for x in ['test', 'spec', 'unittest', 'check', 'benchmark', 'gtest']):
            scores['test'] = 10.0
        if name.startswith('test_') or name.endswith('_test') or name.startswith('gtest_'):
            scores['test'] = 10.0

        # Config files
        if any(x in name for x in ['config', 'conf', 'param', 'parameter', 'setting', 'constant', 'macro', 'define']):
            scores['config'] = 8.0

        # Utility/helpers
        if any(x in name for x in ['util', 'helper', 'common', 'shared', 'port', 'platform', 'compat', 'bsp']):
            scores['utility'] = 7.0

        # Memory/buffer management
        if any(x in name for x in ['buffer', 'buf', 'pool', 'ring_buffer', 'fifo', 'queue', 'mem', 'slab', 'dma_buf']):
            scores['memory'] = 8.0

        # RF front-end
        if any(x in name for x in ['rf', 'radio', 'frontend', 'front_end', 'afe', 'dfe', 'dac', 'adc']):
            scores['rf_frontend'] = 9.0
        if any(x in name for x in ['duplex', 'txrx', 'transceiver', 'mixer', 'pll', 'lo', 'gain']):
            scores['rf_frontend'] = 8.0

        # OFDM/PHY layer
        if any(x in name for x in ['ofdm', 'scfdma', 'fft', 'ifft', 'cp_add', 'cp_remove', 'cyclic_prefix']):
            scores['ofdm_phy'] = 9.0
        if any(x in name for x in ['subcarrier', 'resource_block', 'symbol', 'slot', 'frame']):
            scores['ofdm_phy'] = 7.0

        # Channel codec
        if any(x in name for x in ['codec', 'encode', 'decode', 'turbo', 'ldpc', 'polar', 'convolutional', 'fec']):
            scores['channel_codec'] = 9.0
        if any(x in name for x in ['interleave', 'scramble', 'rate_match', 'crc', 'parity']):
            scores['channel_codec'] = 7.0

        # Modulation
        if any(x in name for x in ['modulate', 'demodulate', 'qpsk', '16qam', '64qam', '256qam', 'constellation']):
            scores['modulation'] = 9.0
        if any(x in name for x in ['iq_sample', 'symbol_map', 'demap', 'soft_bit']):
            scores['modulation'] = 7.0

        # MIMO
        if any(x in name for x in ['mimo', 'beamform', 'precod', 'spatial', 'antenna', 'layer', 'rank']):
            scores['mimo'] = 9.0
        if any(x in name for x in ['eigen', 'svd', 'zf', 'mmse', 'sic']):
            scores['mimo'] = 7.0

        # Synchronization
        if any(x in name for x in ['sync', 'synchron', 'timing', 'frequency_offset', 'cfo', 'sto']):
            scores['synchronization'] = 9.0
        if any(x in name for x in ['pss', 'sss', 'preamble', 'reference_signal', 'correlation']):
            scores['synchronization'] = 7.0

        # Channel estimation
        if any(x in name for x in ['channel_est', 'equaliz', 'pilot', 'dmrs', 'csi', 'cqi']):
            scores['channel_est'] = 9.0
        if any(x in name for x in ['interpolate', 'mmse_est', 'ls_est', 'rs_re']):
            scores['channel_est'] = 7.0

        # HARQ
        if any(x in name for x in ['harq', 'retransmit', 'soft_combine', 'ack_nack', 'ndi']):
            scores['harq'] = 9.0

        # MAC interface
        if any(x in name for x in ['mac_', 'transport_block', 'tb', 'dci', 'uci', 'scheduler', 'grant']):
            scores['mac_interface'] = 9.0
        if any(x in name for x in ['pdu', 'sdu', 'rlc', 'pdcp']):
            scores['mac_interface'] = 7.0

        # Hardware acceleration
        if any(x in name for x in ['fpga', 'asic', 'dma', 'register', 'reg_', 'hw_', 'accel', 'vitis']):
            scores['hw_accel'] = 9.0
        if any(x in name for x in ['axi', 'ap_axi', 'm_axi', 'interrupt', 'isr']):
            scores['hw_accel'] = 7.0

        # Core infrastructure
        if any(x in name for x in ['main', 'init', 'core', 'startup', 'bootstrap', 'osal', 'rtos']):
            scores['core'] = 6.0

        # ========== 2. Directory name patterns (medium weight) ==========
        dir_patterns = {
            'test': ['test', 'tests', 'testing', 'unittest', 'check', 'bench', 'benchmark', 'gtest', 'simulation'],
            'config': ['config', 'configs', 'conf', 'settings', 'options', 'param', 'parameters'],
            'utility': ['utils', 'utilities', 'helpers', 'common', 'shared', 'port', 'platform', 'bsp'],
            'memory': ['memory', 'mem', 'buffer', 'pool', 'ring_buffer'],
            'rf_frontend': ['rf', 'radio', 'frontend', 'afe', 'dfe', 'dac', 'adc'],
            'ofdm_phy': ['ofdm', 'phy', 'layer1', 'l1', 'fft', 'waveform'],
            'channel_codec': ['codec', 'coding', 'encoding', 'decoding', 'turbo', 'ldpc', 'polar', 'fec'],
            'modulation': ['modulation', 'demodulation', 'qam', 'psk', 'constellation'],
            'mimo': ['mimo', 'beamforming', 'precoding', 'antenna', 'spatial'],
            'synchronization': ['sync', 'synchronization', 'timing', 'frequency'],
            'channel_est': ['channel_estimation', 'channel', 'equalizer', 'pilot'],
            'harq': ['harq', 'retransmission'],
            'mac_interface': ['mac', 'scheduler', 'transport'],
            'hw_accel': ['fpga', 'asic', 'hw', 'hardware', 'accelerator', 'vitis', 'pl_arm'],
            'core': ['core', 'main', 'init', 'osal', 'rtos', 'kernel'],
        }

        for role, keywords in dir_patterns.items():
            for part in parts:
                if part in keywords:
                    scores[role] = scores.get(role, 0) + 5.0

        # ========== 3. Code content patterns ==========
        if suffix in {'.c', '.h', '.cpp', '.hpp', '.cc', '.cxx'}:
            # Test patterns
            if re.search(r'void\s+test_\w+\s*\(', content) or 'TEST_F' in content or 'TEST(' in content:
                scores['test'] = scores.get('test', 0) + 6.0
            if re.search(r'\bassert\s*\(', content) or 'EXPECT_' in content:
                scores['test'] = scores.get('test', 0) + 4.0
            if re.search(r'golden|reference\s*signal|test_vector', content, re.IGNORECASE):
                scores['test'] = scores.get('test', 0) + 5.0

            # Config patterns
            if re.search(r'#define\s+\w+_(?:CONFIG|PARAM|SETTING|DEFAULT|MAX|MIN|ENABLED|THRESHOLD)\b', content):
                scores['config'] = scores.get('config', 0) + 4.0
            if re.search(r'typedef\s+struct\s+\w*(?:config|param|cfg)_\w*\s*\{', content, re.IGNORECASE):
                scores['config'] = scores.get('config', 0) + 5.0

            # RF front-end patterns
            if re.search(r'\b(tx_gain|rx_gain|agc|attenuation|mixer|pll|vco|synthesizer)\b', content, re.IGNORECASE):
                scores['rf_frontend'] = scores.get('rf_frontend', 0) + 5.0
            if re.search(r'\b(duc|ddc|cic_filter|fir_filter|interpolate|decimate)\b', content, re.IGNORECASE):
                scores['rf_frontend'] = scores.get('rf_frontend', 0) + 4.0
            if re.search(r'\b(iq_sample|i_sample|q_sample|complex_sample)\b', content):
                scores['rf_frontend'] = scores.get('rf_frontend', 0) + 3.0

            # OFDM/PHY patterns
            if re.search(r'\b(fft_size|ifft_size|subcarrier_spacing|num_subcarrier|resource_block)\b', content):
                scores['ofdm_phy'] = scores.get('ofdm_phy', 0) + 5.0
            if re.search(r'\b(cp_length|cyclic_prefix|preamble|symbol_idx|slot_idx)\b', content):
                scores['ofdm_phy'] = scores.get('ofdm_phy', 0) + 4.0
            if re.search(r'\b(fft_run|ifft_run|fftshift|ifftshift)\b', content):
                scores['ofdm_phy'] = scores.get('ofdm_phy', 0) + 4.0

            # Channel codec patterns
            if re.search(r'\b(turbo_encode|turbo_decode|ldpc_encode|ldpc_decode|polar_encode|polar_decode)\b', content):
                scores['channel_codec'] = scores.get('channel_codec', 0) + 6.0
            if re.search(r'\b(rate_match|rate_dematch|interleave|deinterleave|scramble|descramble)\b', content):
                scores['channel_codec'] = scores.get('channel_codec', 0) + 4.0
            if re.search(r'\b(crc_attach|crc_detach|crc_check|parity_bit)\b', content):
                scores['channel_codec'] = scores.get('channel_codec', 0) + 3.0

            # Modulation patterns
            if re.search(r'\b(qpsk_modulate|qpsk_demodulate|16qam|64qam|256qam|constellation_map)\b', content):
                scores['modulation'] = scores.get('modulation', 0) + 6.0
            if re.search(r'\b(symbol_demod|soft_decision|llr_calc|bit_extract)\b', content):
                scores['modulation'] = scores.get('modulation', 0) + 4.0

            # MIMO patterns
            if re.search(r'\b(precoding_matrix|beamforming_weight|spatial_layer|tx_diversity)\b', content):
                scores['mimo'] = scores.get('mimo', 0) + 5.0
            if re.search(r'\b(mimo_detector|zf_equalizer|mmse_equalizer|sic_detector)\b', content):
                scores['mimo'] = scores.get('mimo', 0) + 4.0

            # Synchronization patterns
            if re.search(r'\b(time_sync|freq_sync|cfo_estimation|sto_estimation|timing_advance)\b', content):
                scores['synchronization'] = scores.get('synchronization', 0) + 6.0
            if re.search(r'\b(pss_detect|sss_detect|cell_search|pch_detection)\b', content):
                scores['synchronization'] = scores.get('synchronization', 0) + 5.0
            if re.search(r'\b(auto_correlation|cross_correlation|correlation_peak)\b', content):
                scores['synchronization'] = scores.get('synchronization', 0) + 4.0

            # Channel estimation patterns
            if re.search(r'\b(channel_estimate|pilot_extract|dmrs_process|csi_report|cqi_report)\b', content):
                scores['channel_est'] = scores.get('channel_est', 0) + 6.0
            if re.search(r'\b(equalize|zf_equalize|mmse_equalize|channel_interpolate)\b', content):
                scores['channel_est'] = scores.get('channel_est', 0) + 4.0

            # HARQ patterns
            if re.search(r'\b(harq_buffer|soft_combine|llr_combine|harq_retransmit)\b', content):
                scores['harq'] = scores.get('harq', 0) + 6.0
            if re.search(r'\b(ack_nack|ndi_check|rv_index|harq_process_id)\b', content):
                scores['harq'] = scores.get('harq', 0) + 4.0

            # MAC interface patterns
            if re.search(r'\b(transport_block|tb_process|dci_decode|uci_encode)\b', content):
                scores['mac_interface'] = scores.get('mac_interface', 0) + 6.0
            if re.search(r'\b(scheduler_grant|ul_grant|dl_assignment|mac_pdu)\b', content):
                scores['mac_interface'] = scores.get('mac_interface', 0) + 5.0

            # Hardware acceleration patterns
            if re.search(r'\b(fpga_config|asic_register|dma_transfer|axi_stream)\b', content):
                scores['hw_accel'] = scores.get('hw_accel', 0) + 6.0
            if re.search(r'\b(mm2s|s2mm|axi_mm|interrupt_handler|isr_routine)\b', content):
                scores['hw_accel'] = scores.get('hw_accel', 0) + 5.0
            if re.search(r'\b(xlnx_|xil_|XPAR_|Xil_)\b', content):
                scores['hw_accel'] = scores.get('hw_accel', 0) + 5.0

            # Memory/buffer patterns
            if re.search(r'\b(ring_buffer|circular_buffer|dma_buffer|shared_memory)\b', content):
                scores['memory'] = scores.get('memory', 0) + 5.0
            if re.search(r'\b(buffer_alloc|buffer_free|pool_create|fifo_push|fifo_pop)\b', content):
                scores['memory'] = scores.get('memory', 0) + 4.0

            # Utility patterns
            if re.search(r'\b(memcpy|memset|fixed_point|q_format|arm_neon|intrinsics)', content):
                if any(x in name for x in ['util', 'helper', 'common', 'dsp', 'fixmath']):
                    scores['utility'] = scores.get('utility', 0) + 4.0

            # Core/infrastructure patterns
            if re.search(r'\b(task_create|semaphore_create|mutex_|osal_|rtos_|freertos)', content):
                scores['core'] = scores.get('core', 0) + 4.0
            if re.search(r'\b(system_init|hw_init|peripheral_init|clock_init)', content):
                scores['core'] = scores.get('core', 0) + 4.0

        # ========== 4. Python test/simulation patterns ==========
        if suffix == '.py':
            if 'test' in name or 'simulation' in name or 'golden' in content.lower():
                scores['test'] = scores.get('test', 0) + 8.0
            if re.search(r'import\s+(numpy|scipy|matplotlib)', content):
                scores['test'] = scores.get('test', 0) + 4.0

        # Return highest scoring role (if any)
        if scores:
            best_role = max(scores, key=scores.get)
            best_score = scores[best_role]
            # Threshold for confidence
            if best_score >= 4.0:
                return best_role

        return None

    def _infer_role_with_score(self, filepath: Path, content: str) -> tuple[str | None, float, dict]:
        """Infer architectural role with score and detailed scoring info.

        Returns:
            tuple: (role, best_score, scores_dict)
        """
        name = filepath.stem.lower()
        parts = [p.lower() for p in filepath.parts]
        suffix = filepath.suffix.lower()

        # Role scores
        scores: dict[str, float] = {}

        # ========== 1. File name patterns (highest weight) ==========
        if any(x in name for x in ['test', 'spec', 'unittest', 'check', 'benchmark', 'gtest']):
            scores['test'] = 10.0
        if name.startswith('test_') or name.endswith('_test') or name.startswith('gtest_'):
            scores['test'] = 10.0

        if any(x in name for x in ['config', 'conf', 'param', 'parameter', 'setting', 'constant']):
            scores['config'] = 8.0

        if any(x in name for x in ['util', 'helper', 'common', 'shared', 'port', 'platform']):
            scores['utility'] = 7.0

        if any(x in name for x in ['buffer', 'buf', 'pool', 'ring_buffer', 'fifo', 'mem']):
            scores['memory'] = 8.0

        if any(x in name for x in ['rf', 'radio', 'frontend', 'afe', 'dfe', 'dac', 'adc']):
            scores['rf_frontend'] = 9.0

        if any(x in name for x in ['ofdm', 'scfdma', 'fft', 'ifft', 'cp_add', 'cyclic_prefix']):
            scores['ofdm_phy'] = 9.0

        if any(x in name for x in ['codec', 'encode', 'decode', 'turbo', 'ldpc', 'polar', 'fec']):
            scores['channel_codec'] = 9.0

        if any(x in name for x in ['modulate', 'demodulate', 'qpsk', '16qam', '64qam', '256qam']):
            scores['modulation'] = 9.0

        if any(x in name for x in ['mimo', 'beamform', 'precod', 'spatial', 'antenna']):
            scores['mimo'] = 9.0

        if any(x in name for x in ['sync', 'synchron', 'timing', 'frequency_offset', 'cfo']):
            scores['synchronization'] = 9.0

        if any(x in name for x in ['channel_est', 'equaliz', 'pilot', 'dmrs', 'csi']):
            scores['channel_est'] = 9.0

        if any(x in name for x in ['harq', 'retransmit', 'soft_combine', 'ack_nack']):
            scores['harq'] = 9.0

        if any(x in name for x in ['mac_', 'transport_block', 'tb', 'dci', 'uci', 'scheduler']):
            scores['mac_interface'] = 9.0

        if any(x in name for x in ['fpga', 'asic', 'dma', 'register', 'hw_', 'axi']):
            scores['hw_accel'] = 9.0

        if any(x in name for x in ['main', 'init', 'core', 'startup', 'osal', 'rtos']):
            scores['core'] = 6.0

        # ========== 2. Directory patterns ==========
        dir_patterns = {
            'test': ['test', 'tests', 'testing', 'gtest', 'simulation'],
            'config': ['config', 'configs', 'conf', 'param'],
            'utility': ['utils', 'helpers', 'common', 'shared'],
            'memory': ['memory', 'buffer', 'pool'],
            'rf_frontend': ['rf', 'radio', 'frontend', 'afe', 'dfe'],
            'ofdm_phy': ['ofdm', 'phy', 'layer1', 'l1', 'fft'],
            'channel_codec': ['codec', 'coding', 'encoding', 'ldpc', 'turbo'],
            'modulation': ['modulation', 'qam', 'psk', 'constellation'],
            'mimo': ['mimo', 'beamforming', 'precoding', 'antenna'],
            'synchronization': ['sync', 'synchronization', 'timing'],
            'channel_est': ['channel_est', 'equalizer', 'pilot'],
            'harq': ['harq', 'retransmission'],
            'mac_interface': ['mac', 'scheduler', 'transport'],
            'hw_accel': ['fpga', 'asic', 'hw', 'hardware'],
            'core': ['core', 'osal', 'rtos'],
        }

        for role, keywords in dir_patterns.items():
            for part in parts:
                if part in keywords:
                    scores[role] = scores.get(role, 0) + 5.0

        # Return highest scoring role with score
        if scores:
            best_role = max(scores, key=scores.get)
            best_score = scores[best_role]
            return best_role, best_score, scores

        return None, 0.0, {}

    def _init_llm_client(self, model: str = None) -> bool:
        """Initialize LLM client for enhancement.

        Args:
            model: Model name to use (default: claude-sonnet-4-6)

        Returns:
            bool: True if client initialized successfully
        """
        try:
            # Check if API key is available
            api_key = os.environ.get('ANTHROPIC_API_KEY')
            if not api_key:
                return False

            # Import anthropic
            try:
                from anthropic import Anthropic
                self._llm_client = Anthropic(api_key=api_key)
                self._llm_model = model or 'claude-sonnet-4-6-20251101'
                self._llm_enabled = True
                return True
            except ImportError:
                return False
        except Exception:
            return False

    async def _analyze_with_llm(self, filepath: Path, content: str, rule_score: float) -> dict:
        """Use LLM to analyze code and infer role when rule confidence is low.

        Args:
            filepath: Path to the file
            content: File content (truncated if too long)
            rule_score: Confidence score from rule-based inference

        Returns:
            dict: {'role': str, 'confidence': float, 'reason': str,
                   'zh_keywords': list[str], 'zh_summary': str, 'zh_function': str}
        """
        if not self._llm_client:
            return {'role': None, 'confidence': 0, 'reason': 'LLM not initialized'}

        # Truncate content if too long (max 10000 chars for LLM)
        max_content_len = 10000
        if len(content) > max_content_len:
            content = content[:max_content_len] + '\n... (truncated)'

        # Build prompt for code analysis with Chinese semantic extraction
        prompt = f"""Analyze this code file and determine its architectural role. Extract Chinese semantic information for search.

File: {filepath.name}

Code:
```
{content}
```

Available architectural roles:
- rf_frontend: RF front-end, AFE, digital up/down conversion
- ofdm_phy: OFDM/SC-FDMA modulation, FFT/IFFT, cyclic prefix
- channel_codec: Channel coding (Turbo, LDPC, Polar, convolutional)
- modulation: Modulation/demodulation (QPSK, 16QAM, 64QAM, 256QAM)
- mimo: MIMO processing, precoding, beamforming
- synchronization: Time/frequency synchronization, PSS/SSS detection
- channel_est: Channel estimation, pilot processing, equalization
- harq: HARQ processing, soft combining, ACK/NACK
- mac_interface: MAC layer interface, transport block, scheduler
- hw_accel: Hardware acceleration, FPGA/ASIC driver, DMA
- memory: Buffer management, ring buffer, DMA buffer
- config: Configuration, parameters, constants
- utility: Utility/helper functions
- test: Test code, simulation, golden reference
- core: Core infrastructure, initialization, RTOS

Respond in JSON format:
{{
    "role": "best_matching_role",
    "confidence": 0.0-1.0,
    "reason": "brief explanation in English",
    "zh_summary": "50 字以内的中文功能摘要",
    "zh_keywords": ["中文关键词 1", "中文关键词 2", "中文关键词 3"],
    "zh_function": "一句话描述文件的主要功能（中文）"
}}

中文关键词要求：
- 提取 3-5 个能描述代码功能的中文关键词
- 例如：["用户认证", "Token 验证", "JWT 解析", "权限检查"]
- 包含业务领域词（如 "用户管理"、"订单处理"）和功能词（如 "数据验证"、"缓存查询"）
"""

        try:
            response = self._llm_client.messages.create(
                model=self._llm_model,
                max_tokens=200,
                messages=[
                    {"role": "user", "content": prompt}
                ]
            )

            # Parse response
            response_text = response.content[0].text.strip()
            # Extract JSON from response
            import re
            json_match = re.search(r'\{[^}]+\}', response_text, re.DOTALL)
            if json_match:
                result = json.loads(json_match.group())
                self._llm_call_count += 1
                return {
                    'role': result.get('role'),
                    'confidence': result.get('confidence', 0),
                    'reason': result.get('reason', ''),
                    'llm': True
                }
        except Exception as e:
            # Return fallback result
            return {'role': None, 'confidence': 0, 'reason': f'LLM error: {e}'}

        return {'role': None, 'confidence': 0, 'reason': 'Failed to parse LLM response'}

    async def _analyze_file_semantic(self, filepath: Path, content: str) -> dict:
        """Use LLM to analyze code and extract Chinese semantic information.

        This is called during index building to extract Chinese keywords and summaries.

        Args:
            filepath: Path to the file
            content: File content

        Returns:
            dict: {'zh_keywords': list[str], 'zh_summary': str, 'zh_function': str}
        """
        if not self._llm_client:
            return {'zh_keywords': [], 'zh_summary': '', 'zh_function': ''}

        # Truncate content if too long (max 8000 chars for LLM)
        max_content_len = 8000
        if len(content) > max_content_len:
            content = content[:max_content_len] + '\n... (truncated)'

        # Build prompt for Chinese semantic extraction
        prompt = f"""分析此代码文件，提取中文语义信息用于代码检索。

文件：{filepath.name}

代码:
```
{content}
```

请用 JSON 格式回复：
{{
    "zh_summary": "50 字以内的中文功能摘要",
    "zh_keywords": ["中文关键词 1", "中文关键词 2", "中文关键词 3", "中文关键词 4", "中文关键词 5"],
    "zh_function": "一句话描述文件的主要功能（中文）",
    "business_domain": "业务领域，如 '用户管理'、'订单处理'、'日志记录'"
}}

中文关键词要求：
- 提取 5-8 个能描述代码功能的中文关键词或短语
- 示例：["用户认证", "Token 验证", "JWT 解析", "权限检查", "会话管理"]
- 包含：业务领域词（如 "用户管理"）、功能词（如 "数据验证"）、操作词（如 "缓存查询"）
- 如果代码是通用工具，描述其功能（如 "字符串处理"、"日期格式化"）
"""

        try:
            response = self._llm_client.messages.create(
                model=self._llm_model,
                max_tokens=300,
                messages=[
                    {"role": "user", "content": prompt}
                ]
            )

            # Parse response
            response_text = response.content[0].text.strip()
            import re
            json_match = re.search(r'\{[^}]+\}', response_text, re.DOTALL)
            if json_match:
                result = json.loads(json_match.group())
                self._llm_call_count += 1
                return {
                    'zh_summary': result.get('zh_summary', ''),
                    'zh_keywords': result.get('zh_keywords', []),
                    'zh_function': result.get('zh_function', ''),
                    'business_domain': result.get('business_domain', '')
                }
        except Exception as e:
            pass

        return {'zh_keywords': [], 'zh_summary': '', 'zh_function': '', 'business_domain': ''}

    def _infer_module(self, filepath: Path) -> str:
        """Infer module/feature name from file path."""
        # Look for feature directories
        feature_dirs = ['src', 'lib', 'app', 'packages']

        parts = filepath.parts
        for i, part in enumerate(parts):
            if part in feature_dirs and i + 1 < len(parts):
                # Next level might be the module
                next_part = parts[i + 1]
                if next_part not in feature_dirs:
                    return next_part.lower()

        # Use parent directory name
        for part in reversed(parts[:-1]):
            if part not in ['', 'src', 'lib', 'app']:
                return part.lower()

        return 'unknown'

    def _extract_python_symbols(self, content: str) -> list[dict]:
        """Extract symbols from Python code using AST."""
        symbols = []

        try:
            tree = ast.parse(content)

            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    symbols.append({
                        'type': 'class',
                        'name': node.name,
                        'line': node.lineno,
                        'end_line': node.end_lineno or node.lineno,
                    })
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    symbols.append({
                        'type': 'function',
                        'name': node.name,
                        'line': node.lineno,
                        'end_line': node.end_lineno or node.lineno,
                        'args': [arg.arg for arg in node.args.args],
                    })
        except SyntaxError:
            pass

        return symbols

    def _extract_c_symbols(self, content: str) -> list[dict]:
        """Extract symbols from C/C++ code using regex patterns.

        Extracts:
        - Functions (including static functions)
        - Struct definitions
        - Enum definitions
        - Macro definitions
        - Typedef definitions
        """
        symbols = []
        lines = content.split('\n')

        # Track line numbers
        for i, line in enumerate(lines, 1):
            stripped = line.strip()

            # Skip preprocessor directives and empty lines
            if stripped.startswith('#') or not stripped:
                continue

            # Function definitions: return_type function_name(...) { or return_type function_name(...)
            # Match: static/int/void* ngx_function_name(
            func_pattern = r'^(?:static\s+)?(?:inline\s+)?(?:void|int|char|unsigned|size_t|ngx_int_t|ngx_uint_t|u_char|u_int|[a-zA-Z_]\w*(?:_t)?)(?:\s*\*+)?\s+([a-zA-Z_]\w*)\s*\([^;]*$'
            match = re.match(func_pattern, stripped)
            if match:
                func_name = match.group(1)
                # Skip common keywords that aren't function names
                if func_name not in ('if', 'while', 'for', 'switch', 'return', 'sizeof'):
                    symbols.append({
                        'type': 'function',
                        'name': func_name,
                        'line': i,
                        'end_line': i,
                    })

            # Struct definitions: struct struct_name { or typedef struct {
            struct_pattern = r'^(?:typedef\s+)?struct(?:\s+([a-zA-Z_]\w*))?\s*\{'
            match = re.match(struct_pattern, stripped)
            if match and match.group(1):
                symbols.append({
                    'type': 'struct',
                    'name': match.group(1),
                    'line': i,
                    'end_line': i,
                })

            # Enum definitions: enum enum_name { or typedef enum {
            enum_pattern = r'^(?:typedef\s+)?enum(?:\s+([a-zA-Z_]\w*))?\s*\{'
            match = re.match(enum_pattern, stripped)
            if match and match.group(1):
                symbols.append({
                    'type': 'enum',
                    'name': match.group(1),
                    'line': i,
                    'end_line': i,
                })

            # Macro definitions: #define MACRO_NAME
            if stripped.startswith('#define'):
                macro_match = re.match(r'#define\s+([a-zA-Z_]\w*)', stripped)
                if macro_match:
                    symbols.append({
                        'type': 'macro',
                        'name': macro_match.group(1),
                        'line': i,
                        'end_line': i,
                    })

            # Typedef definitions: typedef ... NewTypeName;
            typedef_pattern = r'^typedef\s+.+\s+([a-zA-Z_]\w*)\s*;$'
            match = re.match(typedef_pattern, stripped)
            if match:
                type_name = match.group(1)
                # Skip struct/enum typedefs (already captured)
                if type_name not in ('struct', 'enum', 'union'):
                    symbols.append({
                        'type': 'typedef',
                        'name': type_name,
                        'line': i,
                        'end_line': i,
                    })

        return symbols

    def _extract_comments(self, content: str, language: str) -> list[str]:
        """Extract comments and docstrings from code."""
        comments = []

        if language == 'python':
            # Extract docstrings
            docstring_pattern = r'"""(.*?)"""'
            matches = re.findall(docstring_pattern, content, re.DOTALL)
            comments.extend(matches)

            # Extract single-line comments
            comment_pattern = r'#\s*(.+)$'
            matches = re.findall(comment_pattern, content, re.MULTILINE)
            comments.extend(matches)
        elif language in ['javascript', 'typescript']:
            # Extract JSDoc
            jsdoc_pattern = r'/\*\*(.*?)\*/'
            matches = re.findall(jsdoc_pattern, content, re.DOTALL)
            comments.extend(matches)

            # Extract single-line comments
            comment_pattern = r'//\s*(.+)$'
            matches = re.findall(comment_pattern, content, re.MULTILINE)
            comments.extend(matches)
        elif language in ['c', 'cpp', 'java']:
            # Extract block comments
            block_pattern = r'/\*(.*?)\*/'
            matches = re.findall(block_pattern, content, re.DOTALL)
            comments.extend(matches)

            # Extract single-line comments
            comment_pattern = r'//\s*(.+)$'
            matches = re.findall(comment_pattern, content, re.MULTILINE)
            comments.extend(matches)

        return comments

    def _extract_keywords(self, filepath: Path, content: str, language: str) -> list[str]:
        """Extract keywords from a code file."""
        keywords = set()

        # 1. File name and directory names
        keywords.update(self._extract_keywords_from_name(filepath.stem))
        for parent in filepath.parents:
            if parent.name and parent.name not in ['', '/', '\\']:
                keywords.add(parent.name.lower())

        # 2. Code symbols
        if language == 'python':
            symbols = self._extract_python_symbols(content)
            for sym in symbols:
                keywords.update(self._extract_keywords_from_name(sym['name']))
        elif language in ('c', 'cpp', 'objective-c'):
            # Extract C/C++ symbols
            symbols = self._extract_c_symbols(content)
            for sym in symbols:
                keywords.update(self._extract_keywords_from_name(sym['name']))

        # 3. Comments and docstrings
        comments = self._extract_comments(content, language)
        for comment in comments:
            # Extract meaningful words
            words = re.findall(r'\b[a-zA-Z_][a-zA-Z0-9_]{2,}\b', comment)
            keywords.update(w.lower() for w in words)

        # 4. String literals (may contain semantic info)
        if language == 'python':
            string_pattern = r'["\']([^"\']{5,50})["\']'
            matches = re.findall(string_pattern, content)
            for s in matches:
                words = re.findall(r'\b[a-zA-Z_][a-zA-Z0-9_]{2,}\b', s)
                keywords.update(w.lower() for w in words)

        return list(keywords)

    def _extract_code_entities(
        self,
        filepath: Path,
        content: str,
        language: str
    ) -> list[dict]:
        """Extract code entities (classes, functions) from a file."""
        entities = []

        if language == 'python':
            symbols = self._extract_python_symbols(content)
            for sym in symbols:
                entity = {
                    'type': sym['type'],
                    'name': sym['name'],
                    'file': str(filepath),
                    'line': sym['line'],
                    'end_line': sym['end_line'],
                    'keywords': self._extract_keywords_from_name(sym['name']),
                    'role': self._infer_architectural_role(filepath, content),
                    'module': self._infer_module(filepath),
                }
                entities.append(entity)
        elif language in ('c', 'cpp', 'objective-c'):
            # Extract C/C++ symbols
            symbols = self._extract_c_symbols(content)
            for sym in symbols:
                entity = {
                    'type': sym['type'],
                    'name': sym['name'],
                    'file': str(filepath),
                    'line': sym['line'],
                    'end_line': sym.get('end_line', sym['line']),
                    'keywords': self._extract_keywords_from_name(sym['name']),
                    'role': self._infer_architectural_role(filepath, content),
                    'module': self._infer_module(filepath),
                }
                entities.append(entity)

            # Always include file-level entity for C/C++
            entity = {
                'type': 'file',
                'name': filepath.stem,
                'file': str(filepath),
                'line': 0,
                'keywords': self._extract_keywords_from_name(filepath.stem),
                'role': self._infer_architectural_role(filepath, content),
                'module': self._infer_module(filepath),
            }
            entities.append(entity)
        else:
            # For other languages, create a file-level entity
            entity = {
                'type': 'file',
                'name': filepath.stem,
                'file': str(filepath),
                'line': 0,
                'keywords': self._extract_keywords_from_name(filepath.stem),
                'role': self._infer_architectural_role(filepath, content),
                'module': self._infer_module(filepath),
            }
            entities.append(entity)

        return entities

    def _get_files_to_index(self, scope: str | None = None) -> list[Path]:
        """Get list of files to index."""
        project_root = self._get_project_root()

        if scope:
            target_path = self._validate_path(scope)
            if target_path.is_file():
                return [target_path]
            paths_to_scan = [target_path]
        else:
            paths_to_scan = [project_root]

        files = []
        exclude_dirs = {
            '__pycache__', 'node_modules', 'venv', '.venv',
            'dist', 'build', '.git', '.tox', 'egg-info',
            '.claude', '.idea', '.vscode'
        }

        allowed_extensions = {
            '.py', '.js', '.ts', '.jsx', '.tsx',
            '.cpp', '.c', '.h', '.hpp', '.cc',
            '.java', '.go', '.rs', '.rb', '.php'
        }

        for base_path in paths_to_scan:
            for root, dirs, filenames in os.walk(base_path):
                # Remove excluded directories
                dirs[:] = [d for d in dirs if d not in exclude_dirs]

                for filename in filenames:
                    filepath = Path(root) / filename
                    if filepath.suffix.lower() in allowed_extensions:
                        files.append(filepath)

        return files

    def _build_concept_mappings(self) -> None:
        """Build concept → keywords mappings."""
        # Use predefined mappings
        self._concepts = self.CONCEPT_MAPPINGS.copy()

        # Add reverse mappings (keyword → concept)
        for concept, keywords in self.CONCEPT_MAPPINGS.items():
            for kw in keywords:
                if kw not in self._concepts:
                    self._concepts[kw] = []
                if concept not in self._concepts[kw]:
                    self._concepts[kw].append(concept)

    async def build_index(
        self,
        scope: str | None = None,
        incremental: bool = True,
        save_index: bool = True,
        llm_enhance: bool = False,
        llm_model: str = None,
    ) -> dict[str, Any]:
        """Build or rebuild the semantic index with optional LLM enhancement."""
        if not incremental:
            self._index = {}
            self._concepts = {}
            self._architecture = {}
            self._modules = {}

        # Initialize LLM client if requested
        llm_calls = 0
        if llm_enhance:
            if self._init_llm_client(llm_model):
                print(f"LLM enhancement enabled (model: {self._llm_model})")
            else:
                print("LLM enhancement requested but not available (no API key or missing dependency)")
                llm_enhance = False

        # Get files to index
        files = self._get_files_to_index(scope)

        indexed_count = 0
        entity_count = 0
        llm_analyzed_count = 0
        llm_zh_keywords_count = 0

        for filepath in files:
            try:
                content = filepath.read_text(encoding='utf-8', errors='ignore')
                language = self._detect_language(filepath)

                # Extract keywords
                keywords = self._extract_keywords(filepath, content, language)

                # Extract entities
                entities = self._extract_code_entities(filepath, content, language)

                # LLM enhancement: infer role and extract Chinese keywords
                role = None
                zh_keywords = []
                zh_summary = ''

                if llm_enhance:
                    # Use hybrid mode: rules + LLM for low confidence
                    rule_role, rule_score, scores = self._infer_role_with_score(filepath, content)

                    if rule_score >= self._llm_confidence_threshold:
                        # High confidence from rules, use rule result
                        role = rule_role
                        # Still call LLM for Chinese keywords (no role analysis needed)
                        semantic_result = await self._analyze_file_semantic(filepath, content)
                        zh_keywords = semantic_result.get('zh_keywords', [])
                        zh_summary = semantic_result.get('zh_summary', '')
                    else:
                        # Low confidence, use LLM to analyze role and extract keywords
                        llm_result = await self._analyze_with_llm(filepath, content, rule_score)
                        if llm_result.get('role') and llm_result.get('confidence', 0) >= 0.5:
                            role = llm_result['role']
                            llm_analyzed_count += 1
                        elif rule_role:
                            role = rule_role
                        # Extract Chinese keywords from LLM result
                        zh_keywords = llm_result.get('zh_keywords', [])
                        zh_summary = llm_result.get('zh_summary', '')

                    # Add Chinese keywords to index
                    if zh_keywords:
                        llm_zh_keywords_count += 1
                        for zh_kw in zh_keywords:
                            if zh_kw not in self._index:
                                self._index[zh_kw] = []
                            self._index[zh_kw].append({
                                'file': str(filepath),
                                'role': role,
                                'module': module,
                                'entities': entities,
                                'zh_summary': zh_summary,
                                'llm_generated': True,
                            })
                else:
                    # Pure rule-based mode
                    role = self._infer_architectural_role(filepath, content)

                # Infer module
                module = self._infer_module(filepath)

                # Add English keywords to index
                for kw in keywords:
                    if kw not in self._index:
                        self._index[kw] = []
                    self._index[kw].append({
                        'file': str(filepath),
                        'role': role,
                        'module': module,
                        'entities': entities,
                    })

                # Add to architecture index
                if role:
                    if role not in self._architecture:
                        self._architecture[role] = set()
                    self._architecture[role].add(str(filepath))

                # Add to module index
                if module not in self._modules:
                    self._modules[module] = []
                self._modules[module].append({
                    'file': str(filepath),
                    'role': role,
                    'entities': entities,
                })

                indexed_count += 1
                entity_count += len(entities)

            except Exception as e:
                # Skip files that can't be processed
                pass

        # Build concept mappings
        self._build_concept_mappings()

        # Update metadata
        now = datetime.now().isoformat()
        if not self._metadata.created_at:
            self._metadata.created_at = now
        self._metadata.updated_at = now
        self._metadata.indexed_files = indexed_count
        self._metadata.total_entities = entity_count
        self._metadata.total_keywords = len(self._index)
        if llm_enhance:
            self._metadata.llm_enhanced = True
            self._metadata.llm_calls = self._llm_call_count
            self._metadata.llm_zh_keywords_files = llm_zh_keywords_count

        # Save index if requested
        if save_index:
            await self._save_index()

        result = {
            "status": "success",
            "indexed_files": indexed_count,
            "total_entities": entity_count,
            "unique_keywords": len(self._index),
            "mapped_concepts": len(self._concepts),
            "architecture_roles": len(self._architecture),
            "modules": len(self._modules),
        }
        if llm_enhance:
            result["llm_analyzed_files"] = llm_analyzed_count
            result["llm_zh_keywords_files"] = llm_zh_keywords_count
            result["llm_call_count"] = self._llm_call_count

        return result

    def _get_index_path(self) -> Path:
        """Get the index file path."""
        if self._index_path:
            return self._index_path

        project_root = self._get_project_root()
        index_dir = project_root / ".auto_agent"
        index_dir.mkdir(exist_ok=True)
        self._index_path = index_dir / "semantic_index.json"
        return self._index_path

    async def _save_index(self) -> None:
        """Save index to disk."""
        index_path = self._get_index_path()

        data = {
            "metadata": asdict(self._metadata),
            "index": self._index,
            "concepts": self._concepts,
            "architecture": {k: list(v) for k, v in self._architecture.items()},
            "modules": self._modules,
        }

        with open(index_path, 'w') as f:
            json.dump(data, f, indent=2)

    async def _load_index(self) -> bool:
        """Load index from disk."""
        index_path = self._get_index_path()

        if not index_path.exists():
            return False

        try:
            with open(index_path) as f:
                data = json.load(f)

            self._metadata = IndexMetadata(**data.get('metadata', {}))
            self._index = data.get('index', {})
            self._concepts = data.get('concepts', {})
            self._architecture = {k: set(v) for k, v in data.get('architecture', {}).items()}
            self._modules = data.get('modules', {})

            return True
        except Exception:
            return False

    def _deduplicate_results(self, results: list) -> list:
        """Remove duplicate results based on file path."""
        seen = set()
        unique = []
        for r in results:
            file_key = r.get('file', '')
            if file_key not in seen:
                seen.add(file_key)
                unique.append(r)
        return unique

    def _relevance_score(self, result: dict, concept: str) -> float:
        """Calculate relevance score for a result."""
        score = 0.0

        matched_keywords = result.get('keywords_matched', [])
        if matched_keywords:
            score += len(matched_keywords) * 10

        # Boost if role matches concept type
        role = result.get('role')
        if role:
            if 'controller' in concept.lower() and role == 'controller':
                score += 20
            elif 'service' in concept.lower() and role == 'service':
                score += 20

        return score

    def _get_matched_keywords(self, result: dict, concept: str) -> list[str]:
        """Get keywords that matched the concept."""
        matched = []
        concept_lower = concept.lower()

        # Check direct match
        if concept_lower in self._index:
            for item in self._index[concept_lower]:
                if item.get('file') == result.get('file'):
                    matched.append(concept_lower)

        # Check related concepts
        if concept_lower in self._concepts:
            for related_kw in self._concepts[concept_lower]:
                if related_kw in self._index:
                    for item in self._index[related_kw]:
                        if item.get('file') == result.get('file'):
                            matched.append(related_kw)

        return list(set(matched))

    # ========== Tool Implementations ==========

    async def search_by_concept(
        self,
        concept: str,
        top_k: int = 10,
    ) -> dict[str, Any]:
        """Search code by abstract concept. Supports Chinese and English."""
        # Load index if not loaded
        if not self._index and not await self._load_index():
            # Auto-build index if not exists
            await self.build_index()

        results = []
        concept_lower = concept.lower()

        # 1. Direct match (Chinese keywords from LLM are indexed directly)
        if concept_lower in self._index:
            results.extend(self._index[concept_lower])

        # 2. Related concept keywords (from predefined mappings)
        if concept_lower in self._concepts:
            for related_kw in self._concepts[concept_lower]:
                if related_kw in self._index:
                    results.extend(self._index[related_kw])

        # 3. Partial match for Chinese concepts (子词匹配)
        # e.g., "用户认证" matches "用户", "认证", "Token 验证"
        for indexed_kw, items in self._index.items():
            # Check if concept is contained in indexed keyword or vice versa
            if concept_lower in indexed_kw or indexed_kw in concept_lower:
                results.extend(items)
            # Check character overlap for Chinese (中文关键词字符重叠)
            elif any(c in indexed_kw for c in concept_lower) and len(concept_lower) >= 2:
                overlap_ratio = len(set(concept_lower) & set(indexed_kw)) / max(len(concept_lower), len(indexed_kw))
                if overlap_ratio >= 0.4:  # 40% overlap threshold
                    results.extend(items)

        # Deduplicate and format results
        unique_results = self._deduplicate_results(results)

        # Add matched keywords to each result
        for result in unique_results:
            result['keywords_matched'] = self._get_matched_keywords(result, concept)
            # Add LLM-generated summary if available
            if result.get('zh_summary'):
                result['llm_summary'] = result.get('zh_summary')

        # Sort by relevance
        sorted_results = sorted(
            unique_results,
            key=lambda x: self._relevance_score(x, concept),
            reverse=True
        )[:top_k]

        return {
            "concept": concept,
            "total_matches": len(results),
            "results": [
                {
                    "file": r["file"],
                    "role": r.get("role"),
                    "module": r.get("module"),
                    "entities": [
                        {
                            "type": e["type"],
                            "name": e["name"],
                            "line": e["line"],
                        }
                        for e in r.get("entities", [])
                    ],
                    "matched_keywords": r.get("keywords_matched", []),
                    "llm_generated": r.get("llm_generated", False),
                    "llm_summary": r.get("llm_summary", ""),
                }
                for r in sorted_results
            ],
        }

    async def search_by_keyword(
        self,
        keyword: str,
        entity_type: str = "all",
        top_k: int = 10,
    ) -> dict[str, Any]:
        """Search code entities by keyword."""
        # Load index if not loaded
        if not self._index and not await self._load_index():
            await self.build_index()

        keyword_lower = keyword.lower()
        results = []

        # Search in index
        for kw, items in self._index.items():
            if keyword_lower in kw or kw in keyword_lower:
                results.extend(items)

        # Filter by entity type
        if entity_type != "all":
            filtered = []
            for r in results:
                entities = r.get('entities', [])
                filtered_entities = [e for e in entities if e['type'] == entity_type]
                if filtered_entities or entity_type == 'file':
                    r_copy = r.copy()
                    r_copy['entities'] = filtered_entities
                    filtered.append(r_copy)
            results = filtered

        # Deduplicate
        unique_results = self._deduplicate_results(results)[:top_k]

        return {
            "keyword": keyword,
            "total_matches": len(results),
            "results": [
                {
                    "file": r["file"],
                    "role": r.get("role"),
                    "entities": r.get("entities", []),
                }
                for r in unique_results
            ],
        }

    async def find_architectural_role(
        self,
        role: str,
        module: str | None = None,
    ) -> dict[str, Any]:
        """Find code with specific architectural role."""
        # Load index if not loaded
        if not self._architecture and not await self._load_index():
            await self.build_index()

        if role not in self._architecture:
            return {
                "role": role,
                "total_found": 0,
                "files": [],
            }

        files = self._architecture[role]

        # Filter by module if specified
        if module:
            files = {f for f in files if self._infer_module(Path(f)) == module.lower()}

        return {
            "role": role,
            "total_found": len(files),
            "files": [
                {
                    "file": f,
                    "module": self._infer_module(Path(f)),
                }
                for f in sorted(files)
            ],
        }

    async def get_module_info(
        self,
        module_path: str,
    ) -> dict[str, Any]:
        """Get semantic information about a module."""
        # Load index if not loaded
        if not self._modules and not await self._load_index():
            await self.build_index()

        path = self._validate_path(module_path)

        # Find module name from path
        module_name = self._infer_module(path)

        if module_name not in self._modules:
            return {
                "module": module_name,
                "found": False,
                "message": f"Module '{module_name}' not found in index",
            }

        entities = self._modules[module_name]

        # Collect statistics
        roles = defaultdict(int)
        entity_types = defaultdict(int)
        all_keywords = set()

        for entity in entities:
            role = entity.get('role', 'unknown')
            roles[role] += 1

            for e in entity.get('entities', []):
                entity_types[e['type']] += 1
                all_keywords.update(e.get('keywords', []))

        return {
            "module": module_name,
            "path": str(path),
            "found": True,
            "file_count": len(entities),
            "roles": dict(roles),
            "entity_types": dict(entity_types),
            "top_keywords": list(all_keywords)[:20],
            "files": [e["file"] for e in entities[:10]],  # First 10 files
        }

    async def find_related_code(
        self,
        filepath: str,
        relation_type: str = "same_feature",
        top_k: int = 5,
    ) -> dict[str, Any]:
        """Find code semantically related to given file."""
        # Load index if not loaded
        if not self._index and not await self._load_index():
            await self.build_index()

        path = self._validate_path(filepath)
        module = self._infer_module(path)
        role = self._infer_architectural_role(path, "")

        results = []

        if relation_type == "same_feature":
            # Find code in same module
            if module in self._modules:
                for entity in self._modules[module]:
                    if entity["file"] != str(path):
                        results.append(entity)

        elif relation_type == "same_layer":
            # Find code with same architectural role
            if role and role in self._architecture:
                for file_path in self._architecture[role]:
                    if file_path != str(path):
                        # Find entity for this file
                        for kw, items in self._index.items():
                            for item in items:
                                if item.get("file") == file_path:
                                    results.append(item)
                                    break

        elif relation_type == "data_flow":
            # Find potential data flow connections (simplified)
            # Look for repository → service → controller pattern
            role_order = ["repository", "service", "controller"]
            if role in role_order:
                current_idx = role_order.index(role)
                related_roles = []
                if current_idx > 0:
                    related_roles.append(role_order[current_idx - 1])  # Upstream
                if current_idx < len(role_order) - 1:
                    related_roles.append(role_order[current_idx + 1])  # Downstream

                for related_role in related_roles:
                    if related_role in self._architecture:
                        for file_path in self._architecture[related_role]:
                            for kw, items in self._index.items():
                                for item in items:
                                    if item.get("file") == file_path:
                                        # Check module match
                                        if item.get("module") == module:
                                            results.append(item)

        # Deduplicate and limit
        unique_results = self._deduplicate_results(results)[:top_k]

        return {
            "source_file": str(path),
            "relation_type": relation_type,
            "total_found": len(results),
            "related_code": [
                {
                    "file": r["file"],
                    "role": r.get("role"),
                    "module": r.get("module"),
                }
                for r in unique_results
            ],
        }

    async def trace_data_flow(
        self,
        start_point: str,
        direction: str = "downstream",
        max_depth: int = 5,
    ) -> dict[str, Any]:
        """Trace data flow through the codebase."""
        # Load index if not loaded
        if not self._modules and not await self._load_index():
            await self.build_index()

        flow = []
        visited = set()

        # Parse start point
        if ":" in start_point:
            # file:function format
            file_part, func_name = start_point.split(":", 1)
            start_file = str(self._validate_path(file_part))
        else:
            # Named entry point
            start_file = None
            func_name = start_point

        # Find starting entities
        current_entities = []
        for kw, items in self._index.items():
            for item in items:
                if start_file and item.get("file") == start_file:
                    for e in item.get("entities", []):
                        if e["name"] == func_name or func_name == "entry":
                            current_entities.append({
                                "file": item["file"],
                                "entity": e,
                                "role": item.get("role"),
                                "module": item.get("module"),
                            })
                elif func_name == "entry" and item.get("role") == "controller":
                    current_entities.append({
                        "file": item["file"],
                        "entity": item.get("entities", [{}])[0],
                        "role": "controller",
                        "module": item.get("module"),
                    })

        # Trace flow
        step = 0
        while current_entities and step < max_depth:
            step += 1
            next_entities = []

            for entity in current_entities:
                key = f"{entity['file']}:{entity['entity'].get('name', '')}"
                if key in visited:
                    continue
                visited.add(key)

                flow.append({
                    "step": step,
                    "file": entity["file"],
                    "function": entity["entity"].get("name", "unknown"),
                    "role": entity.get("role"),
                    "module": entity.get("module"),
                })

                # Find connected entities based on role
                role = entity.get("role")
                module = entity.get("module")

                if direction in ["downstream", "both"]:
                    # Controller → Service → Repository
                    if role == "controller":
                        next_role = "service"
                    elif role == "service":
                        next_role = "repository"
                    else:
                        next_role = None

                    if next_role and next_role in self._architecture:
                        for file_path in self._architecture[next_role]:
                            for kw, items in self._index.items():
                                for item in items:
                                    if item.get("file") == file_path and item.get("module") == module:
                                        for e in item.get("entities", []):
                                            next_entities.append({
                                                "file": item["file"],
                                                "entity": e,
                                                "role": next_role,
                                                "module": module,
                                            })

                if direction in ["upstream", "both"]:
                    # Repository → Service → Controller
                    if role == "repository":
                        next_role = "service"
                    elif role == "service":
                        next_role = "controller"
                    else:
                        next_role = None

                    if next_role and next_role in self._architecture:
                        for file_path in self._architecture[next_role]:
                            for kw, items in self._index.items():
                                for item in items:
                                    if item.get("file") == file_path and item.get("module") == module:
                                        for e in item.get("entities", []):
                                            next_entities.append({
                                                "file": item["file"],
                                                "entity": e,
                                                "role": next_role,
                                                "module": module,
                                            })

            current_entities = next_entities

        return {
            "start_point": start_point,
            "direction": direction,
            "flow": flow,
            "total_steps": len(flow),
        }

    async def list_indexed_concepts(
        self,
        prefix: str | None = None,
        limit: int = 50,
    ) -> dict[str, Any]:
        """List indexed concepts and keywords."""
        # Load index if not loaded
        if not self._index and not await self._load_index():
            return {
                "total_concepts": 0,
                "concepts": [],
                "message": "Index not built yet. Call build_index first.",
            }

        concepts = []

        # Add predefined concepts
        for concept in self._concepts.keys():
            if prefix is None or concept.lower().startswith(prefix.lower()):
                concepts.append({
                    "concept": concept,
                    "type": "predefined",
                })

        # Add indexed keywords
        for keyword in self._index.keys():
            if prefix is None or keyword.lower().startswith(prefix.lower()):
                if not any(c["concept"] == keyword for c in concepts):
                    concepts.append({
                        "concept": keyword,
                        "type": "indexed",
                        "entity_count": len(self._index[keyword]),
                    })

        return {
            "total_concepts": len(self._index) + len(self._concepts),
            "concepts": concepts[:limit],
            "prefix_filter": prefix,
        }

    async def get_index_status(
        self,
    ) -> dict[str, Any]:
        """Get status and statistics of the semantic index."""
        # Load index if not loaded
        if not self._metadata.created_at and not await self._load_index():
            return {
                "status": "not_built",
                "message": "Index not built yet. Call build_index first.",
            }

        return {
            "status": "ready",
            "metadata": asdict(self._metadata),
            "statistics": {
                "keywords": len(self._index),
                "concepts": len(self._concepts),
                "architecture_roles": len(self._architecture),
                "modules": len(self._modules),
            },
            "index_path": str(self._get_index_path()),
        }

    async def get_semantic_summary(
        self,
        filepath: str,
    ) -> dict[str, Any]:
        """Get LLM-generated semantic summary for a file.

        This method analyzes a file using LLM and returns:
        - Chinese keywords for search
        - Chinese summary of functionality
        - Business domain classification
        - Functional description

        Note: Requires ANTHROPIC_API_KEY to be set.
        """
        # Validate path
        path = self._validate_path(filepath)

        # Check if file exists
        if not path.exists():
            return {
                "status": "error",
                "message": f"File not found: {filepath}",
            }

        # Read file content
        try:
            content = path.read_text(encoding='utf-8', errors='ignore')
        except Exception as e:
            return {
                "status": "error",
                "message": f"Failed to read file: {e}",
            }

        # Initialize LLM client if needed
        if not self._llm_client:
            if not self._init_llm_client():
                return {
                    "status": "error",
                    "message": "LLM client not initialized. Please set ANTHROPIC_API_KEY environment variable.",
                }

        # Call LLM for semantic analysis
        semantic_result = await self._analyze_file_semantic(path, content)

        # Also get architectural role
        rule_role, rule_score, _ = self._infer_role_with_score(path, content)
        llm_role_result = await self._analyze_with_llm(path, content, rule_score)

        return {
            "status": "success",
            "file": str(path),
            "zh_summary": semantic_result.get("zh_summary", ""),
            "zh_keywords": semantic_result.get("zh_keywords", []),
            "zh_function": semantic_result.get("zh_function", ""),
            "business_domain": semantic_result.get("business_domain", ""),
            "architectural_role": llm_role_result.get("role") or rule_role,
            "role_confidence": llm_role_result.get("confidence", 0) if llm_role_result.get("role") else rule_score,
        }
