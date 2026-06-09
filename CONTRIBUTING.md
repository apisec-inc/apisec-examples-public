# Contributing to APIsec Python Script Examples
**Last Update**: 2025-10-01

Thank you for contributing! This is a collection of standalone Python scripts for APIsec NG API interaction. We value clear, maintainable code that works without complex dependencies.

## Quick Start

1. **Read the docs**: Start with [docs/QUICK_START.md](./docs/QUICK_START.md) for setup
2. **Check issues**: Browse [GitHub issues](https://github.com/apisec-inc/apisec-examples/issues) for tasks
3. **Discuss first**: For significant changes, open an issue before coding

## Development Setup

```bash
# Install uv (manages Python and packages automatically)
# See: https://docs.astral.sh/uv/getting-started/installation/

# Clone repo
git clone <your-fork>
cd python-scripts  # or whatever you named the fork

# Setup environment variables
cp config/.exampleenv config/.env
# Edit config/.env with your APISEC_API_TOKEN and APISEC_TENANT
set -a; source config/.env; set +a

# Run tests (uv automatically manages Python environment)
uv run pytest tests/unit/ tests/integration/ -q 

# Run linters
uv run ruff check .
uv run mypy .
```

## Project Standards

This project follows documented standards in `.cursor/rules/`:

### Essential Reading (Start Here)
1. **[.cursor/rules.md](.cursor/rules.md)** - Index of all standards
2. **[patterns_standards.mdc](.cursor/rules/patterns_standards.mdc)** - Project architecture and patterns
3. **[logging-standards.mdc](.cursor/rules/logging-standards.mdc)** - Logging requirements (stdlib only)
4. **[python-standards.mdc](.cursor/rules/python-standards.mdc)** - Python & uv requirements

### Key Principles
- **Standalone scripts**: No external dependencies in `lib/` (stdlib only)
- **JSON output**: All scripts output consistent JSON envelopes
- **Security first**: Sanitize tokens, validate paths, guard inputs
- **Structured logging**: Use stdlib `logging` module with `extra` parameter
- **Testing**: TDD approach with unit, integration, and E2E tests

## Development Workflow

### 1. Create a Branch
```bash
git checkout -b feat/your-feature-name
# or
git checkout -b fix/issue-description
```

Branch naming:
- `feat/YYYY-MM-DD-description` - New features
- `fix/YYYY-MM-DD-description` - Bug fixes
- `docs/YYYY-MM-DD-description` - Documentation
- `test/YYYY-MM-DD-description` - Tests only

### 2. Make Changes

Follow the script structure pattern from [patterns-part2-recurring.mdc](.cursor/rules/patterns-part2-recurring.mdc):

```python
#!/usr/bin/env python3
"""Brief description.

Usage: uv run python ./scripts/script_name.py [args]
Environment: APISEC_API_URL, APISEC_API_TOKEN, APISEC_OUTPUT_DIR
"""
from __future__ import annotations
import sys
from pathlib import Path

# Add lib to path
LIB_DIR = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(LIB_DIR)) if str(LIB_DIR) not in sys.path else None
from common import load_config, ok_json

SCRIPT = "script_name"

def main() -> None:
    cfg = load_config()
    result = do_work(cfg)
    ok_json(SCRIPT, result)

if __name__ == "__main__":
    main()
```

### 3. Write Tests

Test every change:
- **Unit tests**: Test individual functions (`tests/test_*.py`)
- **Integration tests**: Test component interactions
- **E2E tests**: Test full workflows (see `tests/test_e2e_quick_start.py`)

```python
def test_sanitize_token():
    """Test token sanitization."""
    assert sanitize_token("1234567890") == "1234...7890"
    assert sanitize_token("short") == "***"
```

### 4. Run Quality Checks

```bash
# Run all tests
uv run pytest

# Check formatting and linting
uv run ruff check .
uv run ruff format --check .

# Type checking
uv run mypy .

# Run pre-commit hooks
pre-commit run --all-files
```

All checks must pass before submitting.

### 5. Commit Your Changes

Use [Conventional Commits](https://www.conventionalcommits.org/):

```bash
git commit -m "feat(scripts): add OAuth2 authentication support

Add OAuth2 client credentials flow to auth_providers module.
Supports token acquisition and automatic refresh.

- Add OAuth2Provider class with token acquisition
- Add tests for OAuth2 flow
- Update documentation with OAuth2 examples
"
```

**Commit types**:
- `feat`: New feature
- `fix`: Bug fix
- `docs`: Documentation only
- `test`: Tests only
- `refactor`: Code refactoring
- `chore`: Tooling, dependencies, etc.

**Keep commits atomic**: One logical change per commit.

### 6. Push and Create PR

```bash
git push origin feat/your-feature-name
```

Then create a pull request on GitHub.

## Coding Standards

### Python Code
- **Type hints required**: All functions must have type hints
- **Docstrings required**: Explain "why", not just "what"
- **Use `uv`**: Never use `pip` directly (use `uv add package`)
- **Modern Python**: Use Python 3.11+ features (e.g., `list[str]` not `List[str]`)

### Logging (CRITICAL)
**Use Python's stdlib `logging` module ONLY** - No external logging libraries.

```python
import logging
logger = logging.getLogger(__name__)

# ✅ CORRECT - Structured logging with extra parameter
logger.info("operation_completed", extra={
    "correlation_id": request_id,
    "app_id": app_id,
    "duration_ms": 123.45
})

# ❌ WRONG - String formatting
logger.info(f"Completed operation for app {app_id}")
```

See [docs/Logging_Example.md](./docs/Logging_Example.md) for complete guide.

### Error Handling
Use `err_json()` from `common.py` for script errors:

```python
try:
    result = risky_operation()
except NetworkError as e:
    err_json(
        SCRIPT,
        code="network_error",
        message="Network request failed",
        why=str(e),
        suggestion="Check network connectivity and API URL",
        exit_code=3
    )
```

Error exit codes:
- `0`: Success
- `2`: Invalid input/configuration
- `3`: HTTP/network failure
- `4`: Invalid response format

### Security
- **Sanitize tokens**: Never log full API tokens or secrets
- **Validate paths**: Use `ensure_output_dir()` for file writes
- **Validate inputs**: Use `_validate_curl_args()` for curl commands

## Pull Request Process

### PR Checklist
Before submitting, ensure:
- [ ] All tests pass (`uv run pytest`)
- [ ] Linting passes (`uv run ruff check .`)
- [ ] Type checking passes (`uv run mypy .`)
- [ ] Pre-commit hooks pass
- [ ] Documentation updated (if needed)
- [ ] CHANGELOG.md updated (if user-facing change)
- [ ] Commit messages follow conventional commits format

### PR Template
Your PR should include:
- **What**: Clear description of changes
- **Why**: Problem being solved or feature being added
- **How**: Implementation approach
- **Testing**: What tests were added/updated
- **Screenshots**: If UI changes (not applicable for this project)

### Review Process
1. **Automated checks**: CI must pass (tests, linting, type checking)
2. **Code review**: At least one maintainer approval required
3. **Feedback**: Address review comments promptly
4. **Merge**: Maintainer will merge once approved

**Response time**: Maintainers aim for initial feedback within 3 business days.

## Design Documents

For significant changes, create a design document first:

### When to Write a Design Doc
- New major feature (e.g., new authentication provider)
- Architectural changes (e.g., new output format)
- Breaking changes to existing scripts

### Template
Use [.cursor/rules/design_doc.mdc](.cursor/rules/design_doc.mdc) as template:
1. Problem statement
2. Proposed solution
3. Alternatives considered
4. Implementation phases
5. Testing strategy

Name format: `design/YYYY-MM-DD-feature-name.md`

## Common Scenarios

### Adding a New Script
1. Copy existing script template
2. Update docstring with usage and environment variables
3. Implement `main()` function
4. Add tests in `tests/test_<script_name>.py`
5. Update `README.md` with new script
6. Run all quality checks

### Adding to `lib/` Module
1. **Use stdlib only** - No external dependencies in `lib/`
2. Add module-level logger: `logger = logging.getLogger(__name__)`
3. Add comprehensive tests
4. Update docstrings

### Updating Documentation
- `docs/QUICK_START.md` - User-facing getting started guide
- `docs/Logging_Example.md` - Logging usage examples
- `README.md` - Project overview and quick reference
- `.cursor/rules/*.mdc` - Development standards (discuss with maintainers first)

## Questions or Issues?

- **Bug reports**: [Open an issue](https://github.com/apisec-inc/apisec-examples/issues/new?template=bug_report.md)
- **Feature requests**: [Open an issue](https://github.com/apisec-inc/apisec-examples/issues/new?template=feature_request.md)
- **Questions**: [Discussions](https://github.com/apisec-inc/apisec-examples/discussions)

## License

By contributing, you agree that your contributions will be licensed under the project's [MIT License](./LICENSE.md).

---

**Thank you for contributing!** Every improvement, no matter how small, helps make this project better for everyone.
