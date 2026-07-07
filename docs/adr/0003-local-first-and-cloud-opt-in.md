# ADR 0003: Local-First and Cloud Opt-in

* **Status:** Approved
* **Date:** 2026-07-07

## Context

Source code is highly sensitive intellectual property. Many organizations strictly forbid sending proprietary source code to third-party cloud APIs. Similarly, developers value speed and offline capability.

## Decision

CodeScope will operate as a strict local-first tool. By default, indexing, semantic embedding generation, and searching will occur locally on the host machine. Cloud connections (e.g., using OpenAI/Gemini APIs) are disabled by default and require explicit opt-in configuration in `.codescope/config.toml`.

## Alternatives Considered

* **Cloud-Native Search Platform:** Host the indexing and search in a SaaS platform. Highly scalable, but unacceptable for users with strict security, offline, or compliance requirements.
* **Hybrid by Default:** Automatically detect API keys (like `OPENAI_API_KEY`) and use cloud models for embeddings. While convenient, this violates the expectation of privacy and can lead to accidental data transmission.

## Consequences

* **Pros:**
  - High privacy guarantees; source code never leaves the local machine.
  - Zero cost of search/indexing for local models.
  - Complete offline functionality.
* **Cons:**
  - Generating embeddings locally requires hardware resources (CPU/GPU) on the developer's machine and could be slower or exhaust battery. We will optimize local embeddings using small, quantized model runtimes.
