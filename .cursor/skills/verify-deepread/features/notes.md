# Notes and reading trails

Keep a readable Markdown note, add handwritten observations and revisit a branch in Obsidian Canvas.

## Sub-features

- `notes-archive` preserves names, user edits and hidden identifiers on retries.
- `notes-trail` downloads branch-aware Markdown and JSON Canvas.
- `notes-sync` tests Git safety and legacy migration on disposable repositories.

## How to get to it (user POV)

After asking, open the archive directory listed in Settings. Write under My notes and ask again. In the browser open Reading trail, follow a shared word to another book or download Markdown and Canvas.

## Driving it with check.py and Git

Preconditions:

- Install Git. Use the generated test library and temporary remotes only.
- **Archive.** Run `python3 -B -m unittest discover -v -s verify/store`. Require tests for naming, collision, local worker restart, bytes of annotations, markers and repeated runs.
- **Graph.** Compare `cat "$PROOF/en-result.json" "$PROOF/zh-result.json"` with the downloaded trail files. Each completed journey ends with five turns and two distinct notes. The earlier branch download has one root highlight and three question nodes.
- **Git safety.** Check the store suite for conflict, remote deletion, visibility and no-duplicate-commit tests. The fixtures use a local bare remote and substitute the GitHub visibility boundary.

## Gotchas

Downloaded trails are snapshots. They do not include handwritten additions from the archive. Opening Canvas inside the Obsidian application and live GitHub synchronization are separate acceptance paths. Never use a reader’s vault as test data.
