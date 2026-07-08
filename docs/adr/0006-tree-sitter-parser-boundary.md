# ADR-0006: Tree-sitter Parser Boundary

**Status:** Accepted
**Date:** 2026-07-08
**Sprint:** 1B1

---

## Context

CodeScope requires a parser foundation to transform source bytes into structured syntax trees for future symbol extraction and semantic analysis. The parser must support Python, Java, JavaScript, TypeScript, and TSX. The design must balance parsing capability with security, containment, and clean architecture boundaries.

## Decision

### Tree-sitter syntax tree does not escape the infrastructure boundary

Tree-sitter `Tree` and `Node` objects are confined to the `infrastructure/parsing/` package. The domain and application layers receive only immutable `ParseReport` value objects containing:

- Root node type (string)
- Bounded diagnostics (syntax errors and missing nodes)
- Content fingerprint and byte length
- No raw tree references, no source bytes

This ensures:

- Domain models remain free of third-party types
- The parser library can be replaced without domain changes
- No accidental AST traversal outside the infrastructure layer

### Precompiled grammar wheels only

Tree-sitter grammars are loaded from precompiled Python wheel packages (e.g., `tree-sitter-python`). The system does not:

- Compile grammars from C source
- Invoke a C compiler at runtime
- Load arbitrary shared libraries from user-provided paths
- Accept user-provided grammar files

### Bytes-based parsing

Source content is passed to Tree-sitter as raw `bytes`. The parser does not:

- Require valid UTF-8 encoding
- Decode source to `str`
- Log or store raw source content

### Bounded diagnostics

Diagnostic collection is bounded to a maximum of 100 diagnostics per parse. Collection uses iterative DFS (explicit stack) to avoid Python recursion limits on deeply nested or malformed inputs. Diagnostics are:

- Deduplicated by (start_byte, end_byte, kind, node_type)
- Sorted deterministically by (start_byte, end_byte, kind, node_type)
- Free of raw source text excerpts

### Parse input size limit

Source input is limited to 2 MiB, consistent with the scanner's existing file size limit. Inputs exceeding this limit produce a controlled `SourceParseError`, not an out-of-memory crash.

## Consequences

### Implemented in Sprint 1B1

- Tree-sitter runtime (`tree-sitter>=0.26.0,<0.27`)
- Official Python, Java, JavaScript, TypeScript, and TSX grammar adapters
- Bytes-based parsing (no UTF-8 requirement)
- Immutable parse reports with domain value objects
- Bounded syntax diagnostics (max 100, iterative traversal)
- Language/extension consistency validation
- Case-insensitive extension matching

### Not implemented

- Symbol extraction (functions, classes, methods, imports)
- Scanner-to-parser pipeline wiring
- Public parser/index CLI command
- Incremental parse reuse (tree editing)
- SQLite catalog storage
- Search, embeddings, or AI integration

### Risks and trade-offs

- **New Parser per call:** Each `parse()` call creates a fresh `tree_sitter.Parser`. This avoids shared mutable state but has a small per-call overhead. Acceptable for the MVP scope.
- **No thread-safety claims:** The parser makes no thread-safety guarantees. Future concurrent use would need independent parser instances per thread.
- **Grammar version coupling:** Grammar behavior depends on the pinned wheel versions. Upgrading grammar packages may change parse output, requiring test verification.
