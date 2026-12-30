---
name: python-design
description: >-
  Python mistakes agents make and the ruff/pyright gate that catches them. Use
  when writing or reviewing Python.
license: MIT
---

# Python Design

Follow the repo's existing tooling (`uv`, `poetry`, `mypy`, etc.). Only add what is missing.

## Mistakes to avoid

- Untyped function signatures or `Any` to dodge the checker.
- Raw `dict` payloads passed through the app. Use dataclasses or Pydantic, validated at the boundary.
- Bare `except:` or `except Exception: pass`. Catch specific errors and `raise ... from err`.
- Mutable default arguments.
- I/O mixed into pure logic, which makes pipelines hard to test.
- `pip install` without recording the dependency in `pyproject.toml`.

## Gate

Add these to `scripts/check.sh` (the Stop hook runs it before the agent finishes):

```bash
uv run ruff check .
uv run ruff format --check .
uv run pyright   # or mypy
uv run pytest -q
```

New projects can start with:

```toml
[tool.ruff.lint]
select = ["E", "F", "I", "UP", "B", "SIM"]

[tool.pyright]
typeCheckingMode = "strict"
```
