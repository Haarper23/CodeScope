# ADR 0001: Use Python for the MVP

* **Status:** Approved
* **Date:** 2026-07-07

## Context

CodeScope requires robust text parsing, AST generation, embedding generation, vector search integration, local database handling, and a command-line interface. The target timeline requires a technology stack that supports fast prototyping, has stable scientific and database libraries, and runs natively across Windows, Linux, and macOS.

## Decision

We will use Python (version 3.11 or newer) as the programming language for the MVP of CodeScope.

## Alternatives Considered

* **Rust:** Excellent performance and memory safety, but slower development velocity and boilerplate-heavy for early-stage conceptual validation.
* **Go:** Fast compilation and simple concurrency, but limited local ML/vector database libraries and poorer AST/Tree-sitter ecosystem.
* **TypeScript / Node.js:** Strong CLI libraries and web compatibility, but packaging native dependencies (like Tree-sitter binaries and ONNX runners) can be complex and platform-dependent compared to Python wheels.

## Consequences

* **Pros:**
  - Rich ecosystem for AI/vector search (LanceDB, ONNX, numpy).
  - Excellent tooling for AST parsing (Tree-sitter Python bindings).
  - Quick prototyping and clean modular structure (using standard domain-driven design structure).
* **Cons:**
  - Python applications require an interpreter to run. Standard execution is slower than native binaries. We will mitigate performance issues by utilizing optimized libraries written in C/C++/Rust (like SQLite, LanceDB, and Tree-sitter).
