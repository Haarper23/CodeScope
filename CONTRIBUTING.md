# Contributing to CodeScope

Thank you for your interest in contributing to CodeScope! Please follow these guidelines to keep the codebase clean, readable, and highly maintainable.

---

## 1. Project Organization

CodeScope uses the standard Python `src/` layout with a Domain-Driven Design (DDD) layered architecture:
* `src/codescope/domain`: Entities, value objects, domain rules.
* `src/codescope/application`: Application services and use case orchestrators.
* `src/codescope/infrastructure`: Databases, filesystems, search drivers, external clients.
* `src/codescope/presentation`: Command-line wrappers, UI output formatters.

---

## 2. Coding Standards & Tools

We use modern Python tools to enforce style, types, and test compliance.

### Linting and Formatting (Ruff)
Ruff enforces standard PEP 8 rules and automatically formats files.
* Check for lint violations:
  ```bash
  uv run ruff check
  ```
* Automatically fix safe lint issues and format files:
  ```bash
  uv run ruff check --fix
  uv run ruff format
  ```

### Static Type Checking (Pyright)
Pyright is configured in strict mode. All public functions must have complete type signatures.
* Run type verification:
  ```bash
  uv run pyright
  ```

### Testing (pytest)
Every feature, logic layer, and CLI entry point must have complete test coverage.
* Run tests with coverage:
  ```bash
  uv run pytest --cov=codescope --cov-report=term-missing
  ```

---

## 3. Pull Request Workflow

* All feature branches must be created off the `main` branch.
* Ensure all code comments, docstrings, and documentation are updated for your changes.
* Verify that ruff, pyright, and pytest pass successfully before opening a PR.
* PR branch naming convention: `feat/sprint-X-feature-name` or `fix/issue-name`.
