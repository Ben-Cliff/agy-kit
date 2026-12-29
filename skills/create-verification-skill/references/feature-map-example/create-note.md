# Create a note

Create note lets a user save a titled note from the browser or CLI, cancel an unfinished draft, and confirm the saved note from a second user-facing view.

## Sub-features

- `create-open` opens a blank editor from each browser entry point.
- `create-save` persists a title and body.
- `create-cancel` discards an unfinished browser draft.
- `create-cli` creates the same note shape from the terminal.

## How to get to it (user POV)

- Click the `New note` button in the browser toolbar.
- Press `n` in the browser while focus is outside an editable field.
- Run `notes create --title <title> --body <body>` in a terminal.

## Driving it with AGY Browser Subagent + CLI

Preconditions:

- Notes is healthy at `http://127.0.0.1:4173` and `./scripts/doctor.sh` passes.
- No note is titled `Release checklist`.

- **Open editor:** Click button `New note`. Confirm form `Note editor` appears with focus in textbox `Title`.
- **Enter content:** Fill `Title` = `Release checklist`, `Body` = `Tag and publish`. Confirm `Save note` becomes enabled.
- **Save note:** Click `Save note`. Confirm status `Note saved` appears and heading reads `Release checklist`.
- **Confirm persistence:** Navigate to `All notes`, reload the page, and open `Release checklist`. Confirm both saved values render with zero console errors.
- **Cancel draft:** Click `New note`, fill `Title` = `Discard me`, click `Cancel`. Confirm `Discard me` does not appear in `All notes`.
- **CLI entry:** Run `notes create --title "CLI note" --body "Created from terminal" --format json`. Confirm exit code `0` and JSON output with new ID and title.
- **Proof:** Reopen `All notes` in the browser subagent, capture screenshot showing both `Release checklist` and `CLI note`, and embed in `walkthrough.md`.

## Gotchas

- Pressing `n` while a textbox has focus types `n` instead of opening a new editor.
- Titles are trimmed on save; assert the rendered title rather than raw draft input.
- A toast notification alone is insufficient proof—reload and reopen from `All notes`.
- Remove `Release checklist` and `CLI note` during fixture cleanup while keeping proof artifacts intact.
