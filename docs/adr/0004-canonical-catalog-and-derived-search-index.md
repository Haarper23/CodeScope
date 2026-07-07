# ADR 0004: Canonical Catalog and Derived Search Index

* **Status:** Approved
* **Date:** 2026-07-07

## Context

CodeScope needs to store structured relational metadata (e.g., file metadata, syntax symbols, caller/callee relationships) and high-dimensional semantic vector embeddings. While vector databases excel at similarity search, they are poor at handling relational transactions, complex joins, and structured symbol lookups.

## Decision

We will use SQLite as the **Canonical Catalog** (the structural source of truth) and LanceDB as a **Derived Search Index** (the semantic vector storage). 

All files, AST symbols, and syntax relationships are recorded first in SQLite. LanceDB vector indices are generated from logical text chunks associated with these SQLite records. Crucially, the LanceDB vector store is purely derived, meaning it can be deleted and entirely rebuilt at any time from the canonical SQLite database and the source files.

## Alternatives Considered

* **LanceDB Only:** LanceDB supports metadata filtering, but querying complex nested relationships (like recursive imports or transitive callers) is slow and unsupported.
* **SQLite with `sqlite-vss`:** SQLite has a vector search extension, but distributing native compiled extensions like `sqlite-vss` consistently across Windows, macOS, and Linux is highly error-prone compared to pip-installable LanceDB.
* **PostgreSQL with pgvector:** Requires running a background database service, violating the requirement of a lightweight local tool.

## Consequences

* **Pros:**
  - Robust relational catalog in standard, highly portable SQLite format.
  - SQLite data is easy to inspect, debug, and query with standard tools.
  - LanceDB can be safely deleted or upgraded without losing core metadata.
* **Cons:**
  - Synchronizing write operations between SQLite and LanceDB requires care to prevent inconsistency. We will write robust transaction wrapper functions to ensure catalog consistency.
