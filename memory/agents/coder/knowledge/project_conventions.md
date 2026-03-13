# Project Conventions

## Code Style

- Use type hints for all function parameters and return values
- Follow PEP 8 style guidelines
- Write docstrings for public functions and classes
- Keep functions focused on a single task

## Project Structure

```
src/
  auto_agent/
    core/       # Core abstractions
    agents/     # Agent implementations
    mcp/        # MCP client
    deployments/ # CLI, Web, Channel
```

## Testing

- Use pytest for unit tests
- Async tests use pytest-asyncio
- Test files mirror source structure
