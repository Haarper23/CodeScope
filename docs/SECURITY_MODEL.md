# Security Model — CodeScope

CodeScope is designed from the ground up to support a local-first, privacy-respecting threat model. It will treat repository contents as untrusted inputs and ensure developer secrets and source code are protected.

---

## 1. Sprint 0 Status

### 1.1 Implemented in Sprint 0
* **Minimal CLI:** The codebase contains a foundation CLI structure providing only informational command outputs.
* **Help and Version Commands:** Running the CLI with `--help` or `version` prints basic static content.
* **No Import Side Effects:** Importing the `codescope` Python library produces no filesystem or network side effects.
* **No Active Core Engine:** No scanner, parser, catalog indexer, or cloud provider is implemented or active.
* **No Runtime Modifications:** CodeScope does not write or modify any files on the host repository.

### 1.2 Planned Mandatory Controls for Future Sprints
All planned processing, indexing, and search components will be required to strictly enforce the security mitigations outlined below.

---

## 2. Future Threat Landscape & Mandatory Mitigations

### 2.1 Untrusted Repository Input
Future indexing components must treat arbitrary, third-party source-code repositories as untrusted input.
* **No Code Execution:** When implemented, CodeScope must scan, parse, and read repository files strictly as read-only text. It must never execute the scanned code or compile the project.
* **No Command Injection:** The future execution path is required to never run system shell commands based on file names, class names, or content metadata.
* **Comment Safety:** Indexed comments, markdown files, and string literals must be treated as data, not instructions. They must not escape the parser or serve as executable tool instructions.

### 2.2 Directory Escape and Path Traversal
* **Boundary Validation:** The future scanner is required to enforce strict boundary validation checking that every file path resolved is lexicographically and physically inside the target repository root.
* **Symlink Restriction:** Symlinks pointing outside the repository root must be ignored. The future scanner must reject symlink escapes and must not traverse symlinks unless they point to a target inside the repository boundary.
* **Canonicalization:** All paths must be canonicalized (e.g., using `Path.resolve()`) before boundary verification to prevent `../` traversal tricks.

### 2.3 Intellectual Property & Secret Exclusions
* **Secret & Credential Exclusion:** When implemented, CodeScope must actively block the indexing of files likely to contain secrets (e.g., `.env`, keyfiles, certificates).
* **Configurable Ignores:** The future scanner must respect `.codescopeignore` and `.gitignore` at the repository root. Any matching paths must be excluded from parsing and database cataloging.
* **Binary and Oversized File Rejection:** To prevent resource exhaustion and data leaks, the future scanner is required to reject non-text binary files (via signature checking) and files exceeding a configured size threshold (default 1MB).

### 2.4 Diagnostic Safety
* **Redacted Logs:** Future logs stored in `.codescope/` must be redacted to ensure they do not contain raw source-code tokens, environment variables, or secrets.
* **Offline Testing:** Unit tests must remain completely deterministic and run without requiring live network access or external APIs.

---

## 3. Storage and Writes

When repository indexing is implemented, all generated repository-local state and file writes must be strictly confined to a single directory at the root of the scanned repository:
```text
<repository-root>/.codescope/
```
No global configuration should be written to the home directory or system locations unless explicitly configured by the user. The `.codescope/` directory will be automatically added to the `.gitignore` check.

