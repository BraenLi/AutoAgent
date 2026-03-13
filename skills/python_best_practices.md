# Python Best Practices

<!-- description: Python coding best practices and style guide -->
<!-- triggers: python, best practices, style guide, pep8 -->
<!-- parameters: [] -->

## Content

### Code Style

Follow PEP 8 guidelines for Python code:

1. **Indentation**: Use 4 spaces per indentation level
2. **Line length**: Limit lines to 79 characters (code) or 72 characters (docstrings)
3. **Imports**:
   - Standard library imports first
   - Third-party imports second
   - Local application imports last
4. **Naming conventions**:
   - `snake_case` for functions, variables, and modules
   - `PascalCase` for classes
   - `UPPER_CASE` for constants

### Code Quality

1. **Functions**: Keep functions small and focused on a single task
2. **Docstrings**: Write clear docstrings for public functions and classes
3. **Type hints**: Use type hints for function parameters and return values
4. **Error handling**: Use specific exceptions and handle errors gracefully

### Example Code

```python
def calculate_total(items: list[float], tax_rate: float) -> float:
    """Calculate total including tax.

    Args:
        items: List of item prices
        tax_rate: Tax rate as decimal (e.g., 0.08 for 8%)

    Returns:
        Total price including tax
    """
    subtotal = sum(items)
    tax = subtotal * tax_rate
    return subtotal + tax
```

## Examples

- How do I structure a Python function?
- What are the Python style guidelines?
- Show me PEP 8 conventions
