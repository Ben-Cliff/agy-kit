# Search notes

Search lets a user find notes by title or body text, open a matching note, and clearly distinguish empty results from an unavailable search.

## Sub-features

- `search-open` opens search from toolbar or keyboard shortcut.
- `search-match` returns title and body matches without mutating notes.
- `search-open-result` opens a selected result in the editor.
- `search-empty` shows an explicit empty state for unmatched queries.
- `search-clear` restores the recent-notes view.
- `search-cli` returns matching notes from the terminal.

## How to get to it (user POV)

- Click `Search` in the browser toolbar.
- Press `/` in the browser while focus is outside an editable field.
- Run `notes search <query>` in a terminal.

## Driving it with AGY Browser Subagent + CLI

Preconditions:

- Notes is healthy at `http://127.0.0.1:4173` and `./scripts/doctor.sh` passes.
- Seeded disposable data contains `Quarterly plan` (body: `Draft budget`) and `Grocery list`.

- **Open search:** Click `Search` (and verify `/` shortcut outside inputs). Confirm dialog `Search notes` opens with focus in searchbox.
- **Title match:** Enter `quarterly`. Confirm `Search results` contains `Quarterly plan` and excludes `Grocery list`.
- **Body match:** Replace query with `budget`. Confirm `Quarterly plan` remains listed with a body-match excerpt.
- **Open result:** Click `Quarterly plan`. Confirm dialog closes and editor heading reads `Quarterly plan`.
- **Empty state:** Reopen search and enter `volcano`. Confirm explicit status `No matching notes`.
- **Clear query:** Click `Clear search`. Confirm searchbox clears and `Recent notes` returns.
- **CLI checks:** Run `notes search "quarterly" --format json` (1 match) and `notes search "volcano" --format json` (`[]`), both exit code `0`.
- **Proof:** Capture screenshot of populated `Search results` for `Quarterly plan` with zero console errors and embed in `walkthrough.md`.

## Gotchas

- Pressing `/` inside a focused input types `/` instead of opening search.
- Verify empty state explicitly rather than assuming an empty list means search succeeded.
