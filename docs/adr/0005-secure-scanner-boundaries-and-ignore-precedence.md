# ADR 0005: Secure Scanner Boundaries and Ignore Precedence

## Status
Accepted

## Context
CodeScope must securely scan source-code repositories while preventing directory traversal, path escape, sensitive data leaks, and resource exhaustion. We need to define how exclusions, ignore configurations, paths, and symbolic links are handled by the repository scanner in Sprint 1A.

## Decisions

### 1. Mandatory Exclusions Always Win
To prevent indexing of credential files (e.g., `.env`, private keys) and massive cache or metadata folders (e.g., `.git`, `node_modules`, `.venv`), a predefined list of mandatory exclusions is applied first. Negation rules in `.gitignore` or `.codescopeignore` cannot override these exclusions under any circumstance.

### 2. Root-Level Ignore Support Only
In Sprint 1A, only `.gitignore` and `.codescopeignore` files located at the repository root are loaded and evaluated. Nested ignore files in subdirectories are out of scope and ignored.

### 3. Symlink Rejection
To mitigate path traversal attacks and potential infinite recursion loops, symbolic links (for both files and directories) are rejected immediately rather than followed. They are reported in the scan report with the reason `symlink`.

### 4. Paths Represented as Root-Relative POSIX Paths
To prevent leaking sensitive user-specific absolute path structures (e.g., `/home/username/...` or `C:\Users\username\...`), all paths inside the domain models and outputs must be normalized to forward-slash (POSIX) paths relative to the repository root.

### 5. Read-Only Scanner Implementation
The scanner does not perform any writes, create directories (like `.codescope/`), call external networks, or execute shell commands. This minimizes security surface area and ensures deterministic test isolation.

### 6. File Descriptor Based Validation
To mitigate Time-of-Check to Time-of-Use (TOCTOU) race conditions during scanner execution, files are verified and processed using open file descriptors. Pre-open metadata is compared to descriptor handle metadata to guarantee path-swap attempts are rejected. If `O_NOFOLLOW` is not supported (e.g., Windows), the scanner utilizes a combination of Windows reparse attribute checks, strict metadata identity comparisons, and final post-hashing `lstat()` path validation to guarantee target integrity.

### 7. Changed-During-Scan Rejection
Any file whose metadata (size, nanosecond modification time `st_mtime_ns`, device, or inode identity) changes between pre-open verification, descriptor creation, hashing, or post-hashing path checks is skipped with `changed_during_scan`. No inconsistent file contents are accepted as successful scan results.

### 8. Fail-Closed Stable File Identity
To prevent target swapping on systems with weak file identifier semantics, the scanner mandates that both `st_dev` and `st_ino` be positive integers. Files lacking a stable, queryable identity are immediately skipped as `changed_during_scan`. While this fail-closed behavior can lead to false-negatives on legacy or virtual filesystems, it prioritizes safety.

## Consequences
- Highly secure traversal boundaries that block malicious escape attempts.
- Simple, predictable, and deterministic ignore evaluation order.
- Inability to scan sub-directories configured with custom local `.gitignore` files in Sprint 1A (documented limitation).
