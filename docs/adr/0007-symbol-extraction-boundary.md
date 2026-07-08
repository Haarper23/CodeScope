# ADR-0007: Symbol Extraction Boundary

**Status:** Accepted
**Date:** 2026-07-08
**Sprint:** 1B2

---

## Context

CodeScope requires a symbol extraction layer to discover syntactic identifiers (such as classes, interfaces, enums, records, methods, functions, and components) inside source code blocks. The system must support Python, Java, JavaScript, TypeScript, and TSX. The design must restrict third-party AST representations to the infrastructure layer.

## Decision

### Confinement of AST Tree and Node Objects

Tree-sitter `Tree` and `Node` objects are strictly confined to the `infrastructure/symbols/` package. The domain and application layers receive only immutable `SymbolExtractionReport` and `SymbolRecord` value objects containing:

- Declaration types, spans, and visibility.
- Qualified name paths resolved deterministically using dot-separated chains (e.g. `OuterClass.InnerClass.method`).
- No raw Tree-sitter nodes, no raw source code bytes.

This ensures:

- The symbol domain models are independent of third-party libraries.
- Parser and AST structures can be updated or replaced without affecting the application core.

### Deterministic & Bounded Outputs

- Extracted symbol collections are sorted deterministically by path, start byte, end byte, kind, and qualified name.
- Symbols are deduplicated deterministically based on exact record field values (relative_path, language, kind, name, qualified_name, span, name_span, parent_qualified_name, visibility, and metadata contents). Different spans (e.g., Java overloaded methods) are preserved.
- A maximum limit of 5000 symbols is enforced globally. If the 5001st symbol is extracted, traversal stops early, and the `truncated` flag is set to `True`.

### TSX Component Heuristics

JSX component classification uses deterministic heuristics to identify PascalCase components returning JSX elements or render methods:

- **Functions**: PascalCase name and JSX presence anywhere in their subtree.
- **Arrows**: PascalCase variable declarations assigned to arrow functions that contain JSX in their subtrees.
- **Classes**: PascalCase class declarations that contain JSX elements or a method named `render`.

## Consequences

### Implemented in Sprint 1B2

- Internal symbol extraction engine.
- Symbol domain model definitions (`SymbolKind`, `SymbolVisibility`, `SymbolRecord`, `SymbolExtractionReport`).
- Python, Java, JavaScript, TypeScript, and TSX grammar extraction rules.
- TSX component heuristics.
- Deterministic ordering and deduplication.
- Bounded symbols processing (max 5000 symbols limit).

### Not Implemented

- Public symbol CLI commands.
- Scanner-to-parser-to-symbol extraction pipeline wiring.
- Database catalog wiring (SQLite catalog).
- Global cross-reference graphs, call graphs, or import graphs.
