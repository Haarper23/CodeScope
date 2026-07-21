# 0008 — Internal Indexing Pipeline Boundary

**Status:** Accepted  
**Date:** 2026-07-22  
**Sprint:** 1C  

---

## Context

Sprint 1A implemented the secure repository scanner (`RepositoryScanner`), Sprint 1B1 introduced the Tree-sitter parser infrastructure (`TreeSitterSourceParser`), and Sprint 1B2 established syntactic symbol extraction (`TreeSitterSymbolExtractor`). 

Sprint 1C wires these internal components into a cohesive, secure internal indexing pipeline (`IndexRepositoryUseCase` / `IndexingPipeline`). The design must enforce boundary containment, protect against TOCTOU race conditions, reject symlinks and Windows reparse points fail-closed across all path components, sanitize domain reports from raw source code or absolute paths, and restrict error codes to safe, bounded static identifiers.

## Decision

### Internal Orchestration Sequence

The pipeline executes as a strict, unidirectional internal sequence:

$$\text{Scanner} \longrightarrow \text{Source Content Reader} \longrightarrow \text{Source Parser} \longrightarrow \text{Symbol Extractor} \longrightarrow \text{Index Report}$$

1. **Scanner**: Discovers eligible repository source files and emits a `ScanReport`.
2. **Source Content Reader (`SourceContentReader`)**: Validates every path component (root, parent directory chain, and final file component) using `lstat()` before resolving. Rejects symlinks and Windows reparse points (`FILE_ATTRIBUTE_REPARSE_POINT`) fail-closed. Reads file bytes using descriptor protections (`O_NOFOLLOW` / `O_BINARY`) with pre/post `fstat`/`lstat` identity checks.
3. **Application Reconciliation**: Performs a secondary check verifying `read_result.content_sha256 == descriptor.content_sha256` and `read_result.byte_length == descriptor.size_bytes` before passing bytes to the parser.
4. **Parser & Extractor**: Parses source bytes and extracts syntactic symbols.
5. **Report Compilation (`IndexPipelineReport`)**: Compiles immutable, deterministically sorted file records (`IndexedFileRecord`).

### Domain Boundary & Sanitization Rules

- **Transient Source Bytes**: Source content bytes exist only during reading, parsing, and extraction. They are discarded immediately afterwards and never stored in domain reports or logged.
- **Absolute Path Sanitization**: Reports contain strictly normalized POSIX relative paths. Absolute repository root paths are stripped at the boundary.
- **Bounded Safe Error Codes**: `IndexedFileRecord.error_code` must be `None` or match `r"^[a-z][a-z0-9_]{0,63}$"` (maximum 64 characters). Raw exception messages, stack traces, path strings, or user text are strictly forbidden from entering domain error codes.
- **Per-File Failure Isolation**: Failures in reading, parsing, or extracting symbols from a specific file produce isolated failure records (`read_failed`, `parse_failed`, `symbol_extraction_failed`) without aborting pipeline execution for other files.

## Consequences

### Implemented in Sprint 1C

- Internal orchestrator connecting scanner, reader, parser, and symbol extractor.
- TOCTOU hardened `SourceContentReader` with full-path symlink and Windows reparse point fail-closed checks.
- Application-level secondary fingerprint reconciliation.
- Strict bounded safe `error_code` validator in the domain model.
- Immutable, deterministically sorted `IndexPipelineReport` and `IndexedFileRecord` domain models.

### Not Implemented

- Public index / search / status CLI commands (CLI remains informational foundation).
- SQLite canonical catalog database or persistence layers.
- LanceDB vector index or semantic search.
- LLM answer synthesis or remote API routing.
