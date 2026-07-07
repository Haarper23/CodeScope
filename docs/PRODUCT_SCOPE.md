# Product Scope — CodeScope

CodeScope is a local-first semantic codebase search developer tool. It enables developers to search local source-code repositories using natural-language questions and receive evidence-based results containing file paths, symbols, line ranges, and structural relationships.

---

## 1. The Problem CodeScope Solves

Developers spend a massive portion of their time reading and understanding code, rather than writing it. When onboarding to a new project, debugging a complex bug, or planning refactoring, developers frequently ask high-level questions:
* *Where is user authentication implemented?*
* *Which files participate in the billing checkout flow?*
* *What code might be affected if we change this database schema?*

Existing tools typically fall into two extremes:
1. **Keyword Search (e.g., grep, ripgrep):** Fast and local, but limited to exact string matches. They cannot resolve synonyms, conceptual definitions (e.g., finding "security checks" when the code uses "validate_token"), or structural relationships.
2. **Heavyweight Enterprise Search Platforms:** Require indexing in the cloud, raising significant privacy and IP exposure concerns for proprietary codebases, or require complex server infrastructure to host.

CodeScope fills this gap by offering a **privacy-respecting, local-first, lightweight semantic and structural codebase search engine** that runs directly on the developer's machine.

---

## 2. Target Users

* **Software Engineers onboarding to new codebases:** Need to quickly map functional requirements to code locations.
* **Senior Developers planning refactorings:** Need to trace downstream dependencies and structural flows.
* **Security Auditors and Engineers:** Need to locate potential vulnerabilities, payment verification routines, or authentication middleware across a repository.
* **On-call Developers:** Need to quickly trace failure logs back to the services, routes, and repositories handling specific endpoints.

---

## 3. Product Principles

1. **Local-First & Private:** Code never leaves the developer's machine by default. Local processing protects intellectual property.
2. **Evidence-Based:** Search results must point directly to concrete code evidence (files, line numbers, structures) rather than synthesizing speculative answers.
3. **Developer-Centric UX:** Integration via a fast, rich Command Line Interface (CLI) that can be easily piped into other tools.
4. **Minimal Overhead:** Indexing and queries must run efficiently on modern development laptops without needing heavy background servers.

---

## 4. MVP Features

* **Local Repository Scanning:** Secure and configurable scanning of a local directory, respecting gitignore and custom exclusions.
* **Syntax-Aware Parsing:** Extracting key structures (functions, classes, interfaces, imports) for supported languages.
* **Canonical Cataloging:** A local SQLite database mapping code files, paths, syntax symbols, and relationships.
* **Local Semantic Indexing:** Generating and storing local text embeddings of structural code chunks in a derived LanceDB index.
* **Hybrid Retrieval CLI:** Combining keyword search (BM25) with semantic vector search and structural graph lookup to retrieve highly relevant code segments.
* **Evidence-Rich Presentation:** Returning detailed search results showing matching symbols, code blocks, line ranges, and dependency relationships in readable formats (Terminal, JSON, Markdown).

---

## 5. Planned MVP Languages

The MVP will focus on semantic and structural parsing for the following languages:
* **Python**
* **Java**
* **TypeScript**
* **JavaScript**

---

## 6. Definitions: Search Paradigms

| Paradigm | Search Mechanism | Example | Strengths / Weaknesses |
| :--- | :--- | :--- | :--- |
| **Keyword Search** | Exact character matching (regex/substrings). | `grep "authenticate"` | Fast, precise, but misses synonyms (e.g., `validate_token`) and structure. |
| **Semantic Search** | Conceptual similarity using text embeddings. | Finding "security controls" | Captures intent and synonyms, but misses exact matches and relationships. |
| **Relationship-based Search** | Querying structural dependencies (callers, callees, inheritance). | "Find all classes implementing `IPaymentProvider`" | Captures systemic impact, but does not understand natural language. |

CodeScope unites all three in a **Hybrid Retrieval Pipeline** to achieve the highest possible accuracy and context.

---

## 7. Evidence-First Result Requirements

Unlike generic LLM search engines that generate synthesized text, CodeScope prioritizes **evidence-first results**. Every search output must explicitly provide:
* Exact file paths relative to the repository root.
* Line ranges containing the matching logic.
* The specific syntax symbol (e.g., `class AuthProvider`, `def verify_signature`).
* The structural reason for inclusion (e.g., `called by checkout_endpoint`).

Any optional AI-synthesized explanation must be clearly separated and presented as secondary to the raw source code evidence.

---

## 8. Privacy & Local-First Requirements

* **Zero-Telemetry by Default:** No source code or query metadata is ever sent to external servers.
* **No Automatic Cloud Transmissions:** Cloud features (such as using proprietary hosted embedding models or external LLMs) are strictly opt-in.
* **Key-safe isolation:** The presence of an API key (e.g., `OPENAI_API_KEY`) on the system must never automatically trigger external network connections. Cloud usage requires explicit configuration within `.codescope/config.toml`.

---

## 9. MVP Explicit Non-Goals

CodeScope is **NOT** initially:
* **An AI Code Editor:** It does not modify code or write code inside the editor.
* **A Code Generator:** It does not write new features, tests, or mock data.
* **A PR Review Bot:** It does not run on CI to approve or comment on pull requests.
* **A Cloud Repository Service:** It is not a hosting or version control provider.
* **A Multi-Repository Enterprise Platform:** It is built for local single-repository developers.
* **A Compiler-Accurate Static Analyzer:** It uses lightweight tree-sitter parsing for structural context, rather than full compiler compilation/resolution.

---

## 10. MVP Acceptance Criteria

1. **Successful Indexing:** Executing `codescope index` creates a local `.codescope/` catalog in the repository containing the SQLite database and LanceDB index.
2. **Search Precision:** Querying `codescope search "how is user registration verified?"` returns the exact controller method and validation function.
3. **Execution Boundary:** The indexer never reads files outside the target repository root, even when processing symlinks.
4. **Format Versatility:** Results can be output in a terminal UI (Rich), raw JSON for script integration, or Markdown for copy-pasting.
