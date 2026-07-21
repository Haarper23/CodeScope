# Architecture Design — CodeScope

This document outlines the planned architecture of the CodeScope local-first search system.

> **Project Status (Sprint 1C):**
> - **Sprint 0 Foundation:** Merged and complete. Basic CLI structure, project structure, developer environment configuration, and continuous integration pipeline are fully established.
> - **Sprint 1A (Secure Repository Scanner):** Fully implemented internal component. Traverses the repository directory structure safely, respects ignores, and provides secure fingerprinting checks.
> - **Sprint 1B1 (Tree-sitter Parser Foundation):** Tree-sitter parser infrastructure with grammar registry, language adapters, bounded diagnostics, and immutable parse reports.
> - **Sprint 1B2 (Symbol Extraction Foundation):** AST-based symbol extraction rules for Python, Java, JavaScript, TypeScript, and TSX.
> - **Sprint 1C (Internal Indexing Pipeline):** Scanner-Reader-Parser-Symbol internal orchestrator. Includes TOCTOU file descriptor checks, root/parent/file symlink and reparse point fail-closed checks, double reconciliation, and bounded safe error codes.
> - **All other components** described below (SQLite database indexing, vector catalog, and semantic search) are planned architectural blocks for future sprints.

---

## 1. Planned Architecture Overview

CodeScope follows a clean, modular design separating domain models, application services, infrastructure adapters, and the presentation layer (CLI).

```mermaid
graph TD
    subgraph Presentation
        CLI[cli.py / Presentation Layer]
        Formatters[Result Formatters: Term/JSON/MD]
    end

    subgraph Application
        AppService[Application Services]
        IndexUseCase[Index Use Case]
        SearchUseCase[Search Use Case]
    end

    subgraph Infrastructure
        Scanner[Secure Repo Scanner]
        Parser[Tree-sitter Parser]
        Adapters[Language Adapters]
        SQLite[SQLite Canonical Catalog]
        LanceDB[LanceDB Vector Index]
        Embeddings[Embedding Provider Interface]
    end

    CLI --> AppService
    AppService --> IndexUseCase
    AppService --> SearchUseCase
    IndexUseCase --> Scanner
    IndexUseCase --> Parser
    IndexUseCase --> SQLite
    IndexUseCase --> LanceDB
    SearchUseCase --> SQLite
    SearchUseCase --> LanceDB
    SearchUseCase --> Embeddings
    SearchUseCase --> Formatters
```

---

## 2. Planned Components

### CLI Presentation Layer
- Entry point for all commands. Handles input validation, routing to application use cases, and rendering output.

### Application Services
- Orchestrates workflows such as indexing a repository, checking status, or searching. Translates request data to domain models and coordinates infrastructure execution.

### Repository Scanner
- Recursively scans the filesystem starting at the repository root. Respects `.gitignore` and `.codescopeignore` rules, filters out binary/oversized files, and prevents path traversal escapes.

### Language Adapters & Tree-sitter Parser
- Language-specific adapters (Python, Java, TypeScript, JavaScript) that parse source code into Abstract Syntax Trees (AST) using Tree-sitter. Extracts files, functions, classes, imports, and variables.

### Structure-Aware Chunker
- Chunks source code based on logical syntax structures (e.g., individual functions, classes, or code blocks) rather than arbitrary text offsets or token counts. Preserves surrounding context.

### Canonical SQLite Catalog
- The database containing the source of truth for repository structure.
- **Tables (Planned):**
  - `files`: Path, hash, size, last indexed timestamp.
  - `symbols`: Name, type (class, function, method), parent, start/end lines, range.
  - `relationships`: Source symbol, target symbol, type (calls, overrides, imports).
- Allows fast queries of syntax elements and dependency lookups.

### Derived LanceDB Search Index
- A vector database containing high-dimensional embeddings generated from logical code chunks.
- Serves semantic similarity queries.
- **Design Rule:** The LanceDB search index is fully derived from the SQLite catalog. It can be entirely deleted and rebuilt at any time from the raw file paths and catalog state.

### Embedding Provider Interface
- Abstraction for generating vector embeddings.
- Will support local embeddings (e.g., standard ONNX runtime with a fast model like MiniLM) and optional cloud configurations.

### Hybrid Retrieval Pipeline
- Combines multiple retrieval strategies:
  1. **Keyword Search:** High-precision matches for specific symbol names.
  2. **Semantic Search:** Broad matches for concepts and intents.
  3. **Graph Retrieval:** Expanding matched nodes using relationships (e.g., checking callers/callees).
- Scores and reranks results to produce a unified result set.

### Relationship Graph
- In-memory graph constructor that parses symbol relationships to calculate impact and trace dependency flows.

### Optional Answer Provider
- An optional LLM synthesis layer that generates a natural-language answer summarizing the retrieved evidence blocks.

### Formatters
- Formats retrieved evidence for display in terminal (Rich tables/markdown), JSON (for scripts), or raw Markdown (for copy-pasting).

---

## 3. Planned Data Flow

During **Indexing**:
```text
Local Repository
  → Secure Scanner (checks boundaries, ignores files)
  → Parser (runs Tree-sitter on matching source files)
  → Language Adapters (extracts classes, functions, calls, imports)
  → Structure-Aware Chunker (creates semantic code units)
  → SQLite Catalog (writes files, symbols, and relationships)
  → Embedding Provider (vectorizes code chunks locally or via cloud opt-in)
  → LanceDB Search Index (stores vector records mapped to SQLite symbol IDs)
```

During **Search**:
```text
User Natural-Language Query
  → Local Embeddings Generator (vectorizes the query)
  → LanceDB Vector Query (retrieves semantically similar chunks)
  → SQLite Catalog Lookup (fetches exact symbol metadata and matching keywords)
  → Relationship Graph Expansion (finds adjacent callers, callees, or implementations)
  → Hybrid Reranker (unifies and scores the results)
  → Result Formatters (presents evidence-first outputs to the user)
  → [Optional] Answer Provider (synthesizes brief natural language response)
```

---

## 4. Implemented Sprint 1A Components

### 4.1 Sprint 0 Baseline
- **Minimal Python package skeleton**: Empty directories initialized for clean layer architecture.
- **Typer CLI**: Command structure implementing `--help` and `version` commands.
- **Continuous Integration**: GitHub Actions configuration.

### 4.2 Sprint 1A Security Hardened Traversal
- **Domain Layer (`src/codescope/domain/scanning.py`)**: Defines immutable domain models (`ScannedFile`, `SkippedEntry`, `ScanReport`) enforcing path constraints (POSIX form, normalized, no double dots or backslashes), non-negative file size, and 64-character lowercase hexadecimal hash.
- **Application Layer (`src/codescope/application/scanning.py`)**: Defines `RepositoryScannerPort` and `ScanRepositoryUseCase` delegating execution to infrastructure scanner.
- **Infrastructure Layer (`src/codescope/infrastructure/scanning`)**:
  - `IgnoreEngine`: Loads and matches ignore rules from `.gitignore` and `.codescopeignore` securely.
  - `RepositoryScanner`: Resolves paths canonically, rejects directory symlink roots, prevents traversal directory escape, and skips file/directory symlinks.
- **TOCTOU Hardening**: Implements a descriptor-based helper using `lstat()`, `os.open()` with `O_NOFOLLOW` / `O_BINARY` where available, `os.fstat()` identity check (inode, dev, mode, size, nanosecond st_mtime_ns), and post-hashing path comparison to protect against file swap attacks.

### 4.3 Sprint 1B1 Tree-sitter Parser Foundation
- **Domain Layer (`src/codescope/domain/parsing.py`)**: Immutable domain models for parse results:
  - `ParseDiagnosticKind`: Enum (`syntax_error`, `missing_node`).
  - `SourcePoint`: Zero-based row/column (column is byte offset).
  - `SourceSpan`: Byte range and point range.
  - `ParseDiagnostic`: Diagnostic kind, node type, and span. No raw source text.
  - `ParseReport`: Relative path, language, content SHA-256, byte length, root node type, and bounded diagnostics tuple. Derived properties: `has_errors`, `diagnostic_count`, `syntax_error_count`, `missing_node_count`.
  - `SourceParseError`, `UnsupportedParseLanguageError`: Controlled exceptions that do not leak source content.
- **Application Layer (`src/codescope/application/parsing.py`)**:
  - `ParseSource`: Immutable request model (bytes only, 2 MiB limit, redacted repr).
  - `SourceParserPort`: Protocol for parsing (no Tree-sitter imports).
  - `ParseSourceUseCase`: Delegates to port.
- **Infrastructure Layer (`src/codescope/infrastructure/parsing/`)**:
  - `TreeSitterLanguageRegistry`: Maps (SourceLanguage, extension) to Tree-sitter `Language` objects from precompiled grammar wheels. Supports Python, Java, JavaScript, TypeScript, and TSX. TypeScript and TSX are separate grammars. Case-insensitive extension matching. Validates language/extension consistency.
  - `TreeSitterSourceParser`: Implements `SourceParserPort`. New `Parser` per call. Iterative DFS diagnostic collection (explicit stack, max 100 diagnostics). Deduplicates and sorts diagnostics deterministically. Tree-sitter types never escape this module.
- **Grammar Packages**: `tree-sitter-python`, `tree-sitter-java`, `tree-sitter-javascript`, `tree-sitter-typescript` (precompiled wheels, no C compilation).
- **Architecture Decision**: See [ADR-0006](adr/0006-tree-sitter-parser-boundary.md) for the Tree-sitter containment boundary rationale.

### 4.4 Sprint 1B2 Symbol Extraction Foundation
- **Domain Layer (`src/codescope/domain/symbols.py`)**: Immutable domain models for symbol information:
  - `SymbolKind`: Enum representing supported classes (`module`, `class`, `interface`, `record`, `enum`, `function`, `async_function`, `method`, `constructor`, `arrow_function`, `type_alias`, `component`).
  - `SymbolVisibility`: Enum representing access controls (`unknown`, `public`, `private`, `protected`).
  - `SymbolRecord`: Repositories identifiers, qualified name paths, validation of name sizes, and boundary verification of syntactical spans.
  - `SymbolExtractionReport`: Unifies parse reports with deterministic list of records, deduplicating exact duplicate records, and tracking a max 5000 records threshold.
  - `SymbolExtractionError`, `UnsupportedSymbolLanguageError`: Internal typed exceptions.
- **Application Layer (`src/codescope/application/symbols.py`)**:
  - `SourceSymbolExtractorPort`: Port interface.
  - `ExtractSymbolsUseCase`: Orchestrates AST extraction.
- **Infrastructure Layer (`src/codescope/infrastructure/symbols/`)**:
  - `TreeSitterSymbolExtractor`: Plugs into parser port, performs AST parsing and delegates walking to rules.
  - `Language Rules`: Subtree walking utilizing explicit stacks for Python, Java, JS, TS, and TSX files. Applies heuristics to map React Components.
- **Architecture Decision**: See [ADR-0007](adr/0007-symbol-extraction-boundary.md) for symbol containment boundary rationale.

### 4.5 Sprint 1C Internal Indexing Pipeline
- **Domain Layer (`src/codescope/domain/indexing.py`)**: Immutable models for file outcomes and pipeline runs:
  - `FileIndexStatus`: Enum (`indexed`, `skipped`, `parse_failed`, `symbol_extraction_failed`, `changed_during_index`, `unsupported_language`, `read_failed`).
  - `IndexedFileRecord`: Single-file outcome model. Enforces strict `error_code` validation matching `r"^[a-z][a-z0-9_]{0,63}$"`. Guarantees no raw bytes or absolute paths enter domain objects.
  - `IndexPipelineReport`: Immutable repository summary containing sorted, deduplicated `IndexedFileRecord` entries, derived symbol and failure counts, and safe `root_name`.
- **Application Layer (`src/codescope/application/indexing.py`)**:
  - `ReadSourceResult`: Redacted content model holding transient bytes and SHA-256 fingerprint.
  - `SourceContentReaderPort`: Protocol for secure byte reads.
  - `IndexRepositoryUseCase`: Orchestrates execution sequence (Scanner -> Reader -> Parser -> Extractor). Performs second-pass hash and size reconciliation before parsing.
- **Infrastructure Layer (`src/codescope/infrastructure/indexing/`)**:
  - `SourceContentReader`: Secure TOCTOU reader. Validates root, parent directory chain, and final file components with `lstat()` for symlinks and Windows reparse points (`FILE_ATTRIBUTE_REPARSE_POINT`) before resolving. Employs open descriptor handles (`O_NOFOLLOW` / `O_BINARY`) with pre/post `fstat`/`lstat` identity checks.
  - `IndexingPipeline`: High-level infrastructure entry point configuring ports.
- **Architecture Decision**: See [ADR-0008](adr/0008-internal-indexing-pipeline.md) for internal indexing pipeline boundary rationale.
