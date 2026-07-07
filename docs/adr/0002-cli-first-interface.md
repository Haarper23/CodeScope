# ADR 0002: CLI-First Interface

* **Status:** Approved
* **Date:** 2026-07-07

## Context

Developers need to interact with CodeScope directly within their active coding environments. The interface must be fast, easy to launch, and composable with existing command-line workflows (like piping, scripting, or git hooks). Building a graphical desktop application adds substantial packaging, sizing, and design complexity early on.

## Decision

We will design CodeScope to be CLI-first, using `Typer` to build the CLI and `Rich` to format interactive terminal output.

## Alternatives Considered

* **Desktop Application (Electron / Tauri):** Excellent visual layouts but increases package size by 50-100MB and complicates cross-platform delivery and builds.
* **Web UI (Local Server):** Launching a local HTTP server allows a browser interface, but increases security vulnerability surface (XSS/CSRF accessing local filesystem) and adds network port allocation complexity.
* **IDE Extension Only (VS Code/JetBrains):** Highly integrated, but locks developers into specific IDEs. A CLI can be wrapped by any IDE plugin later.

## Consequences

* **Pros:**
  - Fast execution and small download size.
  - Native integration with other developer commands (e.g., `codescope search ... | jq`).
  - Simple structure leveraging `Typer` command structures.
* **Cons:**
  - Text-only UI can limit the display of complex relationship graphs or side-by-side file comparisons. We will support JSON and Markdown outputs so downstream tools or integrations can render complex visuals when needed.
