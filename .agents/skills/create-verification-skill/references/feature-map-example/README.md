# Notes verification map (example)

This directory is the maintained source for verifying the user-facing behavior of Notes. Read this index before driving the app, then use the matching feature file as the recipe.

## Baseline preconditions

- Launch Notes at `http://127.0.0.1:4173` with a disposable data directory (`NOTES_DATA_DIR=/tmp/notes-verify-$RUN_ID`).
- Seed notes titled `Quarterly plan` and `Grocery list`.
- Run the Doctor check (`./scripts/doctor.sh`) and require the expected URL, disposable data dir, and current git revision.
- Never drive an instance that was not started by this verification run.

## Driving conventions

- Start every recipe from the baseline state unless its preconditions say otherwise.
- Drive web UI flows with AGY's built-in `browser` subagent (`/browser`), preferring ARIA roles and accessible names over brittle CSS selectors.
- Run CLI checks in isolated terminal invocations and record command, exit code, stdout, and stderr.
- Restore seeded data after mutations. Never remove proof artifacts during cleanup.

## Proof and skip reporting

- Capture the user action *and* resulting state, not only a final static screen.
- UI proof includes zero console/network errors plus screenshots saved to the conversation artifact directory (embedded in `walkthrough.md`).
- Mutation proof includes reloading or opening a second user-facing view to confirm persistence.
- Report any unreachable path with the attempted step and exact unmet precondition.

## Feature entry contract

Each feature file starts with an H1 title and a 1-paragraph user-visible summary, followed by exactly four H2 sections:
1. `Sub-features`
2. `How to get to it (user POV)`
3. `Driving it with <harness>` (starting with `Preconditions:`)
4. `Gotchas`

## Features

- [Create a note](./create-note.md) — browser & CLI creation, cancellation, persistence, cleanup.
- [Search notes](./search.md) — toolbar, keyboard shortcut, and CLI search with match, empty, and clear states.
