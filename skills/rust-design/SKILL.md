---
name: rust-design
description: >-
  Rust mistakes agents make and the clippy/test gate that catches them. Use when
  writing or reviewing Rust.
license: MIT
---

# Rust Design

Follow the repo's existing lints and crate layout. Only add what is missing.

## Mistakes to avoid

- `.clone()` to silence the borrow checker. Borrow (`&str`, `&[T]`) or restructure ownership.
- `Arc<Mutex<T>>` by default. Prefer single ownership or channels.
- `.unwrap()` / `.expect()` outside tests and startup. Return `Result` and use `?`.
- Wildcard `_ =>` arms on your own enums. Match exhaustively so new variants fail to compile.
- Bools and strings for domain state. Use enums and newtypes.
- Blocking calls or `std::sync::Mutex` guards held across `.await`.
- `#[allow(...)]` to silence a lint instead of fixing it.

## Gate

Add these to `scripts/check.sh` (the Stop hook runs it before the agent finishes; keep it under 90 seconds):

```bash
cargo fmt --check
cargo clippy --all-targets -- -D warnings
cargo test
```

New crates can start with:

```toml
[lints.rust]
unsafe_code = "forbid"

[lints.clippy]
unwrap_used = "deny"
expect_used = "deny"
todo = "deny"
dbg_macro = "deny"
```
