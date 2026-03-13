# Git Workflow

<!-- description: Git version control workflow and best practices -->
<!-- triggers: git, version control, commit, branch -->
<!-- parameters: [] -->

## Content

### Basic Commands

```bash
# Clone a repository
git clone <repository-url>

# Check status
git status

# Stage changes
git add <file>
git add .  # Stage all changes

# Commit
git commit -m "Descriptive message"

# Push changes
git push origin <branch-name>
```

### Branching Strategy

1. **main/master**: Production-ready code
2. **develop**: Integration branch for features
3. **feature/**: New features (feature/my-feature)
4. **fix/**: Bug fixes (fix/issue-123)
5. **release/**: Release preparation

### Commit Message Format

```
<type>(<scope>): <subject>

<body>

<footer>
```

Types:
- `feat`: New feature
- `fix`: Bug fix
- `docs`: Documentation
- `style`: Formatting
- `refactor`: Code restructuring
- `test`: Adding tests
- `chore`: Maintenance

### Best Practices

1. Commit often with clear, atomic changes
2. Write descriptive commit messages
3. Create branches for features and fixes
4. Review changes before committing
5. Sync with remote regularly

## Examples

- How do I create a new branch?
- What's the commit message format?
- How do I resolve merge conflicts?
