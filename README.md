# CodeScope

CodeScope is a planned local-first semantic codebase search developer tool. When fully implemented, it will allow developers to query local source-code repositories using natural-language questions and receive evidence-based results containing file paths, symbols, line ranges, and structural relationships.

---

## 1. Project Status & Roadmap

### 1.1 Project Status
* **Sprint 0 Foundation:** Baseline project structure, continuous integration, CLI foundations, and development environments are merged and complete.
* **Sprint 1A (Secure Repository Scanner):** Internal secure repository discovery and scanner capability implemented.
* **Sprint 1B1 (Tree-sitter Parser Foundation):** Tree-sitter parser infrastructure with grammar registry and language adapters.
* **Sprint 1B2 (Symbol Extraction Foundation):** AST-based symbol extraction rules for Python, Java, JavaScript, TypeScript, and TSX files.
* **Sprint 1C (Internal Indexing Pipeline):** Orchestrates internal scanner-reader-parser-symbol extraction pipeline with TOCTOU content verification, path symlink/reparse point validation, and bounded safe reports.

### 1.2 Implemented in Sprint 1C
* **Internal Indexing Orchestration:** Scanner -> Reader -> Parser -> Symbol Extractor execution sequence.
* **Secure Source Reader:** TOCTOU descriptor verification, pre/post fstat/lstat checks, root/parent/file symlink and Windows reparse point fail-closed protection.
* **Double Hash/Size Reconciliation:** Application-layer reconciliation verifying source bytes match scanner fingerprint before parsing.
* **Bounded Safe Error Codes:** Strict domain validator (`r"^[a-z][a-z0-9_]{0,63}$"`) guaranteeing raw exception text, absolute paths, or unbounded tracebacks never leak into reports.
* **Transient Source Byte Security:** Source content bytes are discarded after parsing and symbol extraction; no source code or absolute paths persist in domain reports.

### 1.3 Planned Future Scope (Not Implemented Yet)
* **Public CLI commands (index / search / status):** CLI remains informational.
* **SQLite catalog database & persistence:** Canonical index persistence is out-of-scope.
* **Semantic Search & AI synthesis:** Vector embeddings and LLM routing are out-of-scope.

---

## 2. Problem Statement

Modern software development requires developers to spend a substantial amount of time reading, navigating, and understanding codebases. Standard keyword-matching utilities (like `grep` or `ripgrep`) are fast but lack synonym support, conceptual understanding, and structural relationship awareness.

Enterprise search tools solve this but usually require transmitting code to a cloud environment, introducing intellectual property and privacy risks. CodeScope aims to bridge this gap by providing a fast, secure, local-first search engine running entirely on the user's machine.

---

## 3. Privacy & Security Model

### 3.1 Implemented in Sprint 1A (Current Capabilities)
* **Informational CLI only:** The CLI interface remains informational (interactive scanning is not exposed via CLI commands in Sprint 1A).
* **Internal Secure Repository Scanner:** An internal repository scanner is implemented in Sprint 1A, but it is not yet exposed through a public CLI command.
* **No File Modifications:** The scanner does not write to or modify any of the source repository's files.
* **No Other Pipeline Components:** Sprint 1A contains no active parser, catalog database, embedding generator, or AI search provider.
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

Currently, the CLI supports only informational foundation commands (interactive scanning is not exposed via CLI in Sprint 1A):

```bash
# Print root CLI help text
uv run codescope --help
# Or: python -m codescope --help

# Print application version
uv run codescope version
# Or: python -m codescope version
```

---

## 8. Project Scope & Limitations

### 8.1 Implemented in Sprint 1A
* **Secure root validation:** Resolves absolute/canonical paths and rejects directory-symlink roots.
* **Read-only filesystem scan:** Safe `os.scandir` traversal without any filesystem write/modify operations.
* **Ignore Engine:** Implements root-level `.gitignore` and `.codescopeignore` rules (including negation).
* **Mandatory exclusions:** Predefined, override-resistant exclusions for configuration, secret-containing files, and standard cache/build directories.
* **Symlink rejection:** Ignores and reports file/directory symlinks without following them.
* **File-size and binary filtering:** Skips files larger than 2 MiB or containing null-bytes.
* **SHA-256 fingerprints:** Generates a hex SHA-256 digest of file content, verifying that the file did not change during scanning.
* **Deterministic scan reports:** Returns ScannedFile and SkippedEntry objects sorted by their POSIX relative paths.

### 8.2 Implemented in Sprint 1B1
* **Tree-sitter parser foundation:** Parses source bytes into syntax trees using precompiled grammar wheels.
* **Grammar adapters:** Python, Java, JavaScript, TypeScript, and TSX with case-insensitive extension matching.
* **Immutable parse reports:** Domain-level reports with bounded diagnostics, content fingerprint, and root node type.
* **Source redaction:** Raw source content is never logged, stored in models, or leaked in exceptions.

### 8.3 Implemented in Sprint 1B2
* **Symbol extraction foundation:** Extracts syntactic symbols (classes, interfaces, records, enums, constructors, methods, functions, and components) inside source files.
* **TSX Component Heuristics:** Employs heuristics to detect PascalCase component function, arrow, and class representations returning JSX.
* **Bounded Symbol Records:** Traverses ASTs iteratively up to a limit of 5000 symbols, preventing recursion or memory exhaustion crashes.
* **Immutable Symbol Reports:** Exposes sorted, fully validated symbol records, deduplicating exact duplicate records.

### 8.4 Not Implemented Yet (Planned Future Scope)
* **Nested `.gitignore` support:** Currently, only the root-level ignore files are processed.
* **Scanner-to-parser-to-symbol pipeline wiring:** Connecting scanning to extraction.
* **SQLite cataloging:** Database persistence is not yet integrated.
* **Incremental indexing catalog:** Full indexer pipeline is out of scope.
* **Public search / index commands:** No interactive search CLI or API is exposed.
* **Semantic search & Embeddings:** Vector database integration and AI model calling are not yet implemented.
