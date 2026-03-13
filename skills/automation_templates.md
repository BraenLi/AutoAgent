# Task Automation Templates

<!-- description: Common task automation patterns and templates -->
<!-- triggers: automation, workflow, template, task -->
<!-- parameters: [{"name": "task_type", "type": "str", "required": true}] -->

## Content

### Data Processing Workflow

```python
# 1. Load data
# 2. Validate input
# 3. Transform data
# 4. Save results
# 5. Log completion
```

### API Integration Pattern

```python
# 1. Configure connection
# 2. Make request with retry logic
# 3. Parse response
# 4. Handle errors
# 5. Return structured data
```

### File Operations

```python
# 1. Check file exists
# 2. Validate permissions
# 3. Read/write with error handling
# 4. Clean up resources
# 5. Log operation
```

### Scheduled Tasks

Key considerations:
- Idempotency (safe to run multiple times)
- Error recovery
- Logging and monitoring
- Timeout handling
- Resource cleanup

## Examples

- How do I automate data processing?
- What's the pattern for API integration?
- Show me automation templates
