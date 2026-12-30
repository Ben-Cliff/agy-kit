---
name: choose-language
description: >-
  Pick the language for new code (TypeScript, Go, Rust, or Python) and hand off
  to its design skill. Use when starting a new repo, service, CLI, or component,
  or when the user asks which language to use. Does not apply to existing code.
license: MIT
---

# Choose Language

**Existing code wins.** If the repo or component already has a language, use it. Never port working code just to change languages unless the user asks.

For new code, pick the language whose compiler catches the most mistakes for the least friction:

| Workload | Pick |
| :--- | :--- |
| Web UI, full-stack web, browser/Node/edge code | TypeScript (never plain JavaScript) |
| APIs, services, workers, cloud/DevOps tools | Go |
| CLIs, parsers, performance- or memory-critical code, strict state machines | Rust |
| ML, data pipelines, notebooks | Python, behind a narrow API if other code calls it |

Go vs. Rust: default to Go when iteration speed matters most, Rust when correctness or performance justifies slower compiles.

Then load the matching skill: `typescript-design`, `go-design`, `rust-design`, or `python-design`.
