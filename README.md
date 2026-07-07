# CodeScope

CodeScope is a planned local-first semantic codebase search developer tool. When fully implemented, it will allow developers to query local source-code repositories using natural-language questions and receive evidence-based results containing file paths, symbols, line ranges, and structural relationships.

---

## 1. Project Status & Roadmap

CodeScope is currently in **Sprint 0 (Foundation)**. 
* **Implemented in Sprint 0:** Basic CLI structure, project structure, developer environment configuration, and continuous integration pipeline.
* **Not Implemented Yet:** Repository scanning, parser logic, SQLite cataloging, LanceDB indexing, embedding generation, or semantic query execution.

---

## 2. Problem Statement

Modern software development requires developers to spend a substantial amount of time reading, navigating, and understanding codebases. Standard keyword-matching utilities (like `grep` or `ripgrep`) are fast but lack synonym support, conceptual understanding, and structural relationship awareness. 

Enterprise search tools solve this but usually require transmitting code to a cloud environment, introducing intellectual property and privacy risks. CodeScope aims to bridge this gap by providing a fast, secure, local-first search engine running entirely on the user's machine.

---

## 3. Privacy & Security Model

### 3.1 Implemented in Sprint 0 (Current Capabilities)
* **Informational CLI only:** The current CLI supports only printing the version and help outputs.
* **No Repository Scanning:** Importing the `codescope` package or running its CLI does not scan or search the workspace filesystem.
* **No File Modifications:** The CLI does not write to or modify any of the source repository's files.
* **No Pipeline Components:** Sprint 0 contains no active scanner, parser, catalog indexer, or cloud provider.
* **No External Communication:** There is no execution path that transmits local source code or metadata to any external service.

### 3.2 Planned MVP Security & Privacy Principles (Future Requirements)
The MVP security design requires that future indexing and search components strictly adhere to the following principles:
1. **Local-First Processing by Default:** Future scanning, parsing, indexing, and vector query generation are required to run locally by default. Your source code must never leave your machine.
2. **Explicit Cloud Opt-in:** Accessing remote embedding providers or large language models will require explicit configuration in `.codescope/config.toml`. Merely detecting API keys on the host machine must not activate cloud execution.
3. **Repository Boundary Validation:** The future scanner will be required to enforce strict boundary validation, ensuring all resolved paths are inside the target repository root to prevent directory traversal and symlink escape.
4. **Zero Telemetry:** CodeScope is required not to collect or transmit usage statistics, query inputs, or file metadata.

---

## 4. Planned MVP Architecture

CodeScope's planned architecture processes repositories through a modular hybrid pipeline:

```text
Repository Root
  → Secure Scanner (ignores binary, oversized, and ignored files)
  → Parser (runs Tree-sitter for AST syntax elements)
  → Language Adapters (Python, Java, TypeScript, JavaScript)
  → Structure-Aware Chunker (breaks code down by functions and classes)
  → SQLite Catalog (canonical database containing paths, symbols, calls, imports)
  → LanceDB Search Index (stores vector embeddings of code chunks)
  → Hybrid Retrieval (combines BM25, vector search, and caller graph traversal)
  → Evidence Results Formatter (renders file paths, symbols, and line ranges)
```

---

## 5. Local Development Setup

### Prerequisites
* Python 3.11 or newer
* [uv](https://github.com/astral-sh/uv) (recommended) or standard Python `venv` + `pip`

### Installation
1. Clone the repository and switch to your feature branch.
2. Create a virtual environment and install the package in editable mode with development dependencies:
   ```bash
   uv sync --locked --group dev
   ```
   *Note: Using `--locked` ensures that `uv` will fail with an error if the `uv.lock` file is out of sync with `pyproject.toml`, rather than silently modifying it.*

   If you are not using `uv`, create and activate a virtual environment, then install the editable runtime package and development tools:
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # On Windows PowerShell: .\.venv\Scripts\Activate.ps1
   python -m pip install -e .
   python -m pip install "pytest>=8.0.0" "pytest-cov>=4.1.0" "ruff>=0.3.0" "pyright>=1.1.350"
   ```

---

## 6. Development Commands

Keep code formatting, type assertions, and test suites clean by running the following commands:

* **Check Formatting:**
  ```bash
  uv run ruff format --check
  ```
* **Lint Code:**
  ```bash
  uv run ruff check
  ```
* **Static Type Checking:**
  ```bash
  uv run pyright
  ```
* **Run Tests & Verify Coverage:**
  ```bash
  uv run pytest
  ```

If you installed with the pip fallback, run the same tools directly:

```bash
ruff format --check
ruff check
pyright
pytest
```

---

## 7. CLI Usage

Currently, the CLI supports only informational foundation commands:

```bash
# Print root CLI help text
uv run codescope --help
# Or: python -m codescope --help

# Print application version
uv run codescope version
# Or: python -m codescope version
```

---

## 8. Current Limitations

* Does not index repositories.
* Does not parse source files or AST nodes.
* Does not generate embeddings or execute semantic search queries.
* These features will be introduced in subsequent sprints.
