---
name: choose-language
description: >-
  Pick the language and runtime target for new code (TypeScript, Go, Rust, or
  Python) and hand off to its design skill. Breaks the default habit of writing
  general apps in Python. Use when starting a new repo, service, CLI, or
  component. Does not apply to existing code.
license: MIT
---

# Choose Language

**Existing code wins.** If the repo or component already has a language, use it. Never port working code unless the user asks.

For new code, **do not default to Python**. Pick the language whose compiler and runtime fit the workload and infrastructure:

| Language | Use for | Where it runs | Avoid when |
| :--- | :--- | :--- | :--- |
| **TypeScript** | Web UIs, full-stack web apps, BFFs, browser extensions, light API/webhook glue | Browser, Edge/Workers, Node/Bun on Cloud Run or serverless | CPU-heavy work, systems CLIs, plain `.js` app code |
| **Go** | Network APIs, backend services, workers, cron jobs, DevOps/cloud CLIs | Single static binary, scratch/distroless containers, Cloud Run, Kubernetes | Browser UIs, hard real-time or zero-GC latency targets |
| **Rust** | CLIs, parsers, high-throughput/low-latency services, systems tools, strict state machines | Native static binary, WASM, embedded, containers | Rapid CRUD/web prototyping where compile speed is the bottleneck |
| **Python** | ML training/inference, notebooks, data/ETL pipelines | GPU workers, batch jobs, managed notebooks | Web apps, general REST APIs, CLIs, or automation scripts |

## Boundary rules

- **Go vs. Rust:** default to Go when iteration speed matters most; pick Rust when correctness invariants, memory safety, or tail latency justify slower compiles.
- **Isolate Python:** if an app needs Python for ML or data libraries, put Python behind a narrow HTTP/IPC worker and build the API or CLI in Go, TypeScript, or Rust.
- **Never pick plain JavaScript** for application code; use TypeScript.

Then load the matching skill: `typescript-design`, `go-design`, `rust-design`, or `python-design`.
