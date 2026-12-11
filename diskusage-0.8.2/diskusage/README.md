# diskusage 0.8.0

A live terminal disk usage analyzer for Linux.

## Features
- Live background scan; browse while scanning.
- Open directories and view files with Enter or mouse double-click.
- Text viewer for the first 2 MB; binary files get a hex preview.
- Extension totals and file counts in the side panel (Count, Extension, Total); horizontal and vertical scroll positions are retained during live refresh.
- Largest files (F5).
- Inline search by file or directory name (F3). Press Enter to search, Esc to clear search and return to the full directory listing.
- Export to CSV, JSON and HTML (F2).
- Pause/resume scan (F7) and stop scan (F8).
- Preserve cursor and horizontal/vertical scroll position during live refresh.
- Does not follow symlink directories by default.
- Does not modify or delete files.

## Installation
Requires Python 3.9 or newer.

```bash
unzip diskusage-0.8.0.zip
cd diskusage
chmod +x install.sh
./install.sh
```

Start:

```bash
diskusage /
```

## Keyboard shortcuts
| Key | Action |
|---|---|
| Enter | Open directory / view file |
| Double-click | Open directory / view file |
| `..` entry / Backspace | Go to parent directory |
| F2 | Export |
| F3 | Search |
| F5 | Largest files / return to directory view |
| F7 | Pause / resume scan |
| F8 | Stop scan |
| Esc | Cancel search |
| Q | Quit |

## Export
Press F2 and choose a filename and format (`csv`, `json` or `html`). An export made while scanning contains the results found so far. The JSON report includes `scan_complete` and `scan_stopped`.

## Notes
- File sizes use logical size (`st_size`), not allocated disk blocks.
- Permission errors are skipped and counted.
- Mount points below the selected directory are included.
- This is an early release; test it on your Linux distribution before deploying widely.
