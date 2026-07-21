# Security Model — CodeScope

CodeScope is designed from the ground up to support a local-first, privacy-respecting threat model. It treats repository contents as untrusted inputs and ensures developer secrets and source code are protected.

---

## 1. Project Status & Security Controls

### 1.1 Implemented in Sprint 1A
* **Secure Root Validation:** Rejects directory-symlink roots. Resolves target paths to canonical absolute paths (`Path.resolve(strict=True)`) and maps filesystem errors to controlled error types.
* **Read-Only Scanner:** The repository scanner is completely read-only. It performs no write operations, executes no shell commands, and does not require or perform network access.
* **Directory Escape & Traversal Prevention:** Enforces boundary checks by verifying that resolved canonical file paths reside strictly inside the repository root directory.
* **Symlink Exclusion:** Directory and file symlinks encountered during traversal are not followed or read, and are marked as skipped in the report.
* **Mandatory Exclusions:** Hardcoded case-insensitive exclusions are applied with highest priority, filtering folders (e.g., `.git`, `node_modules`, `.venv`, cache/build paths) and sensitive files (e.g., `.env`, private keys, certificates).
* **Ignore Engine:** Integrates root-level `.gitignore` and `.codescopeignore` pattern matching. Rules from `.codescopeignore` cannot override `.gitignore` exclusions, and negation rules cannot unignore mandatory exclusions. Nested ignore configurations are not supported.
* **File-Size & Binary Filtering:** Files exceeding 2 MiB are skipped as `oversized`. Files containing null-bytes (`\x00`) in their first 1024 bytes are skipped as `binary`.
* **TOCTOU & Fingerprint Integrity:** Hashing and validation are executed securely on a single opened file descriptor (`os.open` with `O_NOFOLLOW` / `O_BINARY` flags where supported). If `O_NOFOLLOW` is not supported by the platform (e.g., Windows), the scanner utilizes alternate defense mechanisms: reparse point attribute checks, strict identity verification, and post-hashing `lstat()` path validation. To guarantee that a path has not been replaced during traversal, metadata checks compare `st_size`, mode, and nanosecond modification times (`st_mtime_ns`).
* **Fail-Closed Stable Identity Policy:** The scanner requires stable file identity credentials (`st_dev` and `st_ino` must be positive integers). If a filesystem fails to provide stable and unique identity stats, the file is skipped under the `changed_during_scan` classification. While this fail-closed policy may result in false-negatives on certain weak or legacy filesystems, it ensures strict security constraints are met.
* **Deterministic Scan Reports:** Returns scanned files and skipped entries sorted by POSIX relative paths.

### 1.2 Implemented in Sprint 1B1
* **Parse Input Size Limit:** Source inputs exceeding 2 MiB are rejected with a controlled `SourceParseError`. This is consistent with the scanner's existing file size limit.
* **Source Content Redaction:** Raw source bytes are never logged, stored in domain models, included in exception messages, or exposed via `repr()`. The `ParseSource` model uses a redacted `__repr__` that shows only byte count.
* **Precompiled Grammars Only:** Tree-sitter grammars are loaded exclusively from precompiled Python wheel packages. No C compiler is invoked, no arbitrary shared libraries are loaded, and no user-provided grammar files are accepted.
* **Bounded Diagnostics:** Diagnostic collection is limited to 100 diagnostics per parse to prevent resource exhaustion on adversarial inputs. Collection uses iterative traversal (explicit stack) to avoid Python recursion limits.
* **Infrastructure Containment:** Tree-sitter `Tree` and `Node` objects are confined to the `infrastructure/parsing/` package. Domain and application layers receive only immutable value objects.
* **No Code Execution:** The parser reads source bytes as data. It does not execute, compile, evaluate, or interpret any parsed code.
* **No Network or Shell Access:** The parser makes no network requests, spawns no subprocesses, and creates no temporary files.

### 1.3 Implemented in Sprint 1B2
* **Bounded Symbol Count:** Symbol extraction limits outputs to 5000 symbols per file (`MAX_SYMBOLS = 5000`). If a file contains more symbols, extraction stops immediately to prevent CPU/memory resource exhaustion, setting the `truncated` flag to `True`.
* **Iterative Tree Traversal:** Symbol discovery traverses the Tree-sitter syntax tree using an explicit list stack instead of a recursive Python call stack, preventing maximum recursion depth crashes on deeply nested or malformed inputs.
* **No Source Snippet Leakage:** Symbol records store only symbol names and qualified names (validated to be under 256 and 1024 characters respectively), never storing raw source code snippets or entire source bytes.
* **Visibility Isolation:** Exposure of visibility levels is bounded to a closed enum (`public`, `private`, `protected`, `unknown`). Mismatched or non-extractable visibilities default safely to `unknown`.
* **Containment Isolation:** Symbol extraction keeps all Tree-sitter syntax nodes strictly within the infrastructure boundary. Domain models receive only pre-validated, immutable value objects.

### 1.4 Implemented in Sprint 1C
* **Full Path Symlink & Windows Reparse Point Rejection:** Source reader validates every path component—from repository root down through every parent directory component to the final target file—using `lstat()` before resolving. Rejects symlinks and Windows reparse points (`FILE_ATTRIBUTE_REPARSE_POINT`) fail-closed.
* **Double Reconciliation Integrity:** Verifies file size and SHA-256 hash at descriptor open time, after read completion, and again at the application orchestrator level before invoking the parser. Any mismatch triggers `CHANGED_DURING_INDEX` fail-closed isolation without attempting to parse.
* **Safe Bounded Error Codes:** Domain layer enforces a strict validator (`r"^[a-z][a-z0-9_]{0,63}$"`, max 64 characters). Prevents raw exception messages, stack traces, path strings, or user data from leaking into error codes.
* **Absolute Path Sanitization:** No absolute filesystem paths are stored in domain reports or records. Reports store only POSIX relative paths.
* **Transient Source Byte Isolation:** Source bytes are held transiently during reading, parsing, and symbol extraction, then discarded. Domain reports store only SHA-256 digests and symbol metadata.
* **Per-File Failure Isolation:** A failure in reading, parsing, or extracting symbols from a single file is caught and recorded as an isolated failure record (`parse_failed`, `read_failed`, `symbol_extraction_failed`). Unrelated files continue indexing without pipeline abort.

### 1.5 Windows Reparse Point and Identity Limits
On Windows platforms, filesystem device/inode values (`st_dev` and `st_ino`) may not always be populated or unique depending on the underlying drive type (e.g., FAT32 or certain virtual mounts). To compensate, CodeScope queries Windows file attributes on all stats (`st_file_attributes`) and checks for the reparse point flag (`FILE_ATTRIBUTE_REPARSE_POINT`). Any file marked with this attribute is skipped to prevent directory junctions or symlink bypasses.

---

## 2. Threat Landscape & Mitigations

### 2.1 Untrusted Repository Input
The repository scanner treats arbitrary source-code files as untrusted inputs.
* **No Code Execution:** CodeScope reads files strictly as read-only text. It never executes or compiles scanned code.
* **No Command Injection:** The scanner never executes system shell commands.
* **Comment Safety:** Comments, markdown files, and string literals are ignored by the scanner and treated strictly as data.

### 2.2 Directory Escape and Path Traversal
* **Boundary Validation:** The scanner enforces a strict boundary validation checking that every file path resolved is lexicographically and physically inside the target repository root.
* **Canonicalization:** All paths are canonicalized before boundary verification to prevent traversal tricks.

### 2.3 Intellectual Property & Secret Exclusions
* **Secret & Credential Exclusion:** CodeScope actively blocks indexing of files likely to contain secrets.
* **Configurable Ignores:** The scanner respects `.codescopeignore` and `.gitignore` at the repository root.

---

## 3. Storage and Writes

All future file writes by CodeScope will be strictly confined to a single directory at the root of the scanned repository:
```text
<repository-root>/.codescope/
```
No global configuration is written to the home directory or system locations in Sprint 1A.
