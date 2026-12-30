---
name: go-design
description: >-
  Go mistakes agents make and the vet/race/lint gate that catches them. Use when
  writing or reviewing Go.
license: MIT
---

# Go Design

Follow the repo's existing layout and `.golangci.yml`. Only add what is missing.

## Mistakes to avoid

- Java-style layers (`controllers/`, `services/`, `models/`) or `utils`/`common` packages. Start flat; package by domain.
- Interfaces defined next to their only implementation. Define small interfaces where they are consumed.
- Logging an error and also returning it. Handle it once; wrap with `%w` only when callers inspect it.
- Goroutines without an owner. Every `go` needs cancellation via `ctx` and a `WaitGroup` or `errgroup`.
- `context.Context` stored in structs or not passed as the first parameter.
- `panic` in library or request code.

## Gate

Add these to `scripts/check.sh` (the Stop hook runs it before the agent finishes):

```bash
test -z "$(gofmt -l .)"
go vet ./...
go test -race ./...
golangci-lint run ./...   # if installed
```

New projects can start with this `.golangci.yml`:

```yaml
version: "2"
linters:
  enable: [errorlint, contextcheck, nilerr, noctx, bodyclose, revive]
```
