from __future__ import annotations

import csv
import html
import json
import os
import time
from datetime import datetime
from pathlib import Path

from textual import on
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, DataTable, Footer, Header, Input, Label, Static, TextArea

from .scanner import Scanner, human_size


class ViewerScreen(ModalScreen):
    BINDINGS = [
        Binding("escape", "dismiss", "Back"),
        Binding("q", "dismiss", "Back"),
    ]

    def __init__(self, filename: str, content: str):
        super().__init__()
        self.filename = filename
        self.content = content

    def compose(self) -> ComposeResult:
        with Vertical(id="viewer"):
            yield Label(self.filename, id="viewer-title")
            yield TextArea(self.content, read_only=True, soft_wrap=False, id="viewer-content")
            yield Label("Up / Down: scroll | PageUp / PageDown: page | Esc or Q: close")

    def on_mount(self):
        self.query_one("#viewer-content", TextArea).focus()

class ExportScreen(ModalScreen):
    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Label("Export")
            yield Label("Filename (extension is optional)")
            yield Input(value=f"diskusage-{datetime.now():%Y%m%d-%H%M%S}", id="export-name")
            yield Label("Format: csv, json or html")
            yield Input(value="html", id="export-format")
            with Horizontal():
                yield Button("Export", variant="primary", id="do-export")
                yield Button("Cancel", id="cancel-export")

    @on(Button.Pressed, "#cancel-export")
    def cancel(self):
        self.dismiss(None)

    @on(Button.Pressed, "#do-export")
    def export(self):
        name = self.query_one("#export-name", Input).value.strip()
        fmt = self.query_one("#export-format", Input).value.strip().lower().lstrip(".")
        if not name or fmt not in {"csv", "json", "html"}:
            self.notify("Enter a filename and csv, json or html.", severity="error")
            return
        self.dismiss((name, fmt))


class DiskUsageApp(App):
    TITLE = "diskusage"
    SUB_TITLE = "Live Linux Disk Usage Analyzer"

    CSS = """
    Screen { background: #101820; }
    #summary { height: 3; padding: 1; background: #1d2b36; color: #e8f1f5; }
    #main { height: 1fr; }
    #left { width: 2fr; border: round #426273; }
    #right { width: 1fr; border: round #426273; }
    #status { height: 2; padding: 0 1; background: #1d2b36; }
    DataTable { height: 1fr; }
    #viewer, #dialog { width: 90%; height: 90%; border: round #55a6a6; background: #101820; padding: 1 2; }
    #viewer-content { height: 1fr; overflow: auto; border: round #426273; padding: 1; }
    #viewer-title { text-style: bold; color: #8bd5ca; }
    Input { margin: 1 0; }
    #search-box { display: none; height: 3; }
    Button { margin: 1; }
    """

    BINDINGS = [
        Binding("q", "quit", "Quit"),
        Binding("f2", "export", "Export"),
        Binding("f3", "search", "Search"),
        Binding("escape", "cancel_search", "Cancel search", show=False),
                Binding("f5", "largest", "Largest files"),
        Binding("f7", "pause_scan", "Pause/resume"),
        Binding("f8", "stop_scan", "Stop scan"),
        Binding("backspace", "go_up", "Go up"),
    ]

    def __init__(self, root: str):
        super().__init__()
        self.root_path = os.path.realpath(os.path.abspath(os.path.expanduser(root)))
        self.scanner = Scanner(self.root_path)
        self.current_dir = self.root_path
        self.mode = "files"
        self.filter_text = ""
        self._last_click_path = None
        self._last_click_time = 0.0
        self._refreshing = False

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static("Starting live scan...", id="summary")
        with Horizontal(id="main"):
            with Vertical(id="left"):
                yield DataTable(id="listing", cursor_type="row", zebra_stripes=True)
            with Vertical(id="right"):
                yield DataTable(id="details", cursor_type="row", zebra_stripes=True)
        yield Input(placeholder="Type a name and press Enter...", id="search-box")
        yield Static(
            "F2 Export | F3 Search | Esc: clear search | F5 Largest files | "
            "F7 Pause | F8 Stop | Enter Open | .. / Backspace: Up | Q Quit",
            id="status",
        )
        yield Footer()

    def on_mount(self):
        listing = self.query_one("#listing", DataTable)
        listing.add_columns("Type", "Name / Path", "Size", "% of parent")
        details = self.query_one("#details", DataTable)
        details.add_columns("Count", "Extension", "Total")
        self.scanner.start()
        self.set_interval(1.0, self.refresh_data)

    def refresh_data(self):
        if self._refreshing:
            return
        self._refreshing = True
        try:
            self._refresh_data_inner()
        finally:
            self._refreshing = False

    def _refresh_data_inner(self):
        data = self.scanner.snapshot()
        entries = data["entries"]
        dir_sizes = data["directory_sizes"]
        ext_sizes = data["extension_sizes"]
        ext_counts = data["extension_counts"]
        files, dirs, errors, total = data["files_seen"], data["dirs_seen"], data["errors"], data["bytes_seen"]
        finished, stopped = data["finished"], data["stopped"]

        if finished:
            scan_state = "Scan complete"
        elif stopped:
            scan_state = "Scan stopped"
        elif self.scanner.paused:
            scan_state = "Paused"
        else:
            scan_state = "Live scan"

        try:
            stat = os.statvfs(self.root_path)
            disk_total = stat.f_blocks * stat.f_frsize
            disk_free = stat.f_bavail * stat.f_frsize
            disk_used = disk_total - disk_free
            disk_info = f" | Filesystem: {human_size(disk_used)} used / {human_size(disk_total)}"
        except OSError:
            disk_info = ""

        self.query_one("#summary", Static).update(
            f"{scan_state} | {self.root_path} | Scanned: {human_size(total)} | "
            f"{files:,} bestanden | {dirs:,} directories | Errors: {errors}{disk_info}"
        )

        table = self.query_one("#listing", DataTable)
        selected_path = self.selected_path()
        old_row = table.cursor_row if table.row_count else 0
        old_scroll_x = table.scroll_x
        old_scroll_y = table.scroll_y

        if self.mode == "files":
            visible = [e for e in entries if os.path.dirname(e.path) == self.current_dir]
            visible.sort(key=lambda e: (not e.is_dir,
                                        -(dir_sizes.get(e.path, 0) if e.is_dir else e.size),
                                        e.name.casefold()))
            rows = []
            parent_size = max(dir_sizes.get(self.current_dir, 0), 1)
            if self.current_dir != self.root_path:
                parent_dir = os.path.dirname(self.current_dir.rstrip(os.sep)) or os.sep
                rows.append((parent_dir, "DIR", "..", "", ""))
            for entry in visible:
                size = dir_sizes.get(entry.path, 0) if entry.is_dir else entry.size
                rows.append((entry.path, "DIR" if entry.is_dir else "FILE",
                             entry.name, human_size(size), f"{size / parent_size * 100:.1f}%"))
        elif self.mode == "largest":
            visible = sorted((e for e in entries if not e.is_dir),
                             key=lambda e: e.size, reverse=True)[:500]
            rows = [(e.path, "FILE", e.path, human_size(e.size), "") for e in visible]
        elif self.mode == "search":
            visible = [e for e in entries if self.filter_text.casefold() in e.name.casefold()]
            visible.sort(key=lambda e: (not e.is_dir, e.name.casefold()))
            rows = []
            for e in visible[:1000]:
                size = dir_sizes.get(e.path, 0) if e.is_dir else e.size
                rows.append((e.path, "DIR" if e.is_dir else "FILE", e.path, human_size(size), ""))
        else:
            rows = []

        table.clear()
        for key, kind, name, size, pct in rows:
            table.add_row(kind, name, size, pct, key=key)

        # Restore the selected item by its stable row key; otherwise retain a valid row index.
        if rows:
            target_row = next((i for i, row in enumerate(rows) if row[0] == selected_path), None)
            if target_row is None:
                target_row = min(max(old_row or 0, 0), len(rows) - 1)
            table.move_cursor(row=target_row, column=0, animate=False)

        # Restore the viewport after the DataTable has recalculated column widths.
        self.call_after_refresh(self._restore_listing_scroll, old_scroll_x, old_scroll_y)

        # Keep extension rows in place during live scans. Rebuilding the table
        # resets Textual's viewport and makes the scrollbar jump to the top.
        # Rows are added once; subsequent scans only update their cells.
        ext_table = self.query_one("#details", DataTable)
        if not hasattr(self, "_extension_row_index"):
            self._extension_row_index = {}

        for ext, size in ext_sizes.items():
            count = str(ext_counts.get(ext, 0))
            total_size = human_size(size)
            if ext not in self._extension_row_index:
                row_index = ext_table.row_count
                ext_table.add_row(count, ext, total_size, key=ext)
                self._extension_row_index[ext] = row_index
            else:
                row_index = self._extension_row_index[ext]
                ext_table.update_cell_at((row_index, 0), count)
                ext_table.update_cell_at((row_index, 2), total_size)

        status = "Extensions" if self.mode == "extensions" else (
            "Largest files: press F5 to return to directory view" if self.mode == "largest" else (
                f"Search results for: {self.filter_text} | Esc: return to full directory listing" if self.mode == "search" else
                "Enter / double-click: open | F2: export"
            )
        )
        self.query_one("#status", Static).update(status)

    def _restore_listing_scroll(self, scroll_x: float, scroll_y: float):
        table = self.query_one("#listing", DataTable)
        table.scroll_to(x=scroll_x, y=scroll_y, animate=False, force=True)

    def _restore_details_scroll(self, scroll_x: float, scroll_y: float):
        table = self.query_one("#details", DataTable)
        table.scroll_to(x=scroll_x, y=scroll_y, animate=False, force=True)

    def selected_path(self):
        table = self.query_one("#listing", DataTable)
        if table.row_count == 0 or table.cursor_row is None:
            return None
        try:
            row_key = table.coordinate_to_cell_key(table.cursor_coordinate).row_key
            return str(row_key.value)
        except Exception:
            try:
                return str(table.get_row_key_at(table.cursor_row).value)
            except Exception:
                return None

    def on_data_table_row_selected(self, event: DataTable.RowSelected):
        """DataTable emits RowSelected when the user presses Enter on a row."""
        if event.data_table.id != "listing":
            return
        try:
            path = str(event.row_key.value)
        except Exception:
            return
        self.open_path(path)

    def on_data_table_cell_selected(self, event: DataTable.CellSelected):
        """Open on a genuine double-click; a single click only changes selection."""
        if event.data_table.id != "listing":
            return
        try:
            path = str(event.cell_key.row_key.value)
        except Exception:
            return
        now = time.monotonic()
        if path == self._last_click_path and now - self._last_click_time < 0.65:
            self._last_click_path = None
            self._last_click_time = 0.0
            self.open_path(path)
        else:
            self._last_click_path = path
            self._last_click_time = now

    def action_open_selected(self):
        path = self.selected_path()
        if path:
            self.open_path(path)

    def open_path(self, path: str):
        path = os.path.abspath(path)
        if os.path.isdir(path):
            self.current_dir = os.path.realpath(path)
            self.mode = "files"
            self.refresh_data()
        elif os.path.isfile(path):
            self.open_file(path)
        else:
            self.notify(f"Path no longer exists or is inaccessible: {path}", severity="warning")

    def open_file(self, path: str):
        try:
            max_bytes = 2 * 1024 * 1024
            with open(path, "rb") as handle:
                raw = handle.read(max_bytes + 1)
            truncated = len(raw) > max_bytes
            raw = raw[:max_bytes]
            if b"\x00" in raw:
                content = "Binary file, hex preview:\\n" + raw[:8192].hex(" ")
            else:
                content = raw.decode("utf-8", errors="replace")
            if truncated:
                content += "\n\n[File is larger than 2 MB. Showing the first 2 MB only.]"
            self.push_screen(ViewerScreen(path, content))
        except OSError as exc:
            self.notify(f"Could not open file: {exc}", severity="error")

    def action_go_up(self):
        if self.mode != "files":
            self.mode = "files"
            self.refresh_data()
            return
        parent = os.path.dirname(self.current_dir.rstrip(os.sep)) or os.sep
        if parent != self.current_dir:
            self.current_dir = parent
            self.refresh_data()

    def action_largest(self):
        self.mode = "files" if self.mode == "largest" else "largest"
        self.refresh_data()

    def action_pause_scan(self):
        if self.scanner.paused:
            self.scanner.resume()
        else:
            self.scanner.pause()
        self.refresh_data()

    def action_stop_scan(self):
        self.scanner.stop()
        self.refresh_data()

    def action_search(self):
        search_box = self.query_one("#search-box", Input)
        search_box.display = True
        search_box.value = self.filter_text if self.mode == "search" else ""
        search_box.focus()

    def action_cancel_search(self):
        search_box = self.query_one("#search-box", Input)
        was_searching = self.mode == "search" or search_box.display
        search_box.value = ""
        search_box.display = False
        self.query_one("#listing", DataTable).focus()
        if was_searching:
            self.filter_text = ""
            self.mode = "files"
            self.refresh_data()

    def on_input_submitted(self, event: Input.Submitted):
        if event.input.id != "search-box":
            return
        value = event.value.strip()
        search_box = self.query_one("#search-box", Input)
        search_box.display = False
        self.query_one("#listing", DataTable).focus()
        if value:
            self.filter_text = value
            self.mode = "search"
        else:
            self.filter_text = ""
            self.mode = "files"
        self.refresh_data()

    def action_export(self):
        self.push_screen(ExportScreen(), self._export_result)

    def _export_result(self, result):
        if not result:
            return
        name, fmt = result
        data = self.scanner.snapshot()
        entries = data["entries"]
        dir_sizes = data["directory_sizes"]
        records = []
        for e in entries:
            records.append({
                "path": e.path,
                "name": e.name,
                "type": "directory" if e.is_dir else "file",
                "size_bytes": dir_sizes.get(e.path, 0) if e.is_dir else e.size,
                "modified": datetime.fromtimestamp(e.mtime).isoformat() if e.mtime else "",
                "error": e.error,
            })

        report = {
            "application": "diskusage",
            "version": "0.8.0",
            "root": self.root_path,
            "generated": datetime.now().isoformat(),
            "scan_complete": data["finished"],
            "scan_stopped": data["stopped"],
            "files": data["files_seen"],
            "directories": data["dirs_seen"],
            "errors": data["errors"],
            "scanned_file_bytes": data["bytes_seen"],
            "extensions": [
                {"extension": ext, "count": data["extension_counts"].get(ext, 0), "size_bytes": size}
                for ext, size in sorted(data["extension_sizes"].items(), key=lambda x: x[1], reverse=True)
            ],
            "entries": records,
        }

        path = Path(name).expanduser()
        if path.suffix.lower() != "." + fmt:
            path = path.with_suffix("." + fmt)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            if fmt == "json":
                path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
            elif fmt == "csv":
                fields = ["path", "name", "type", "size_bytes", "modified", "error"]
                with path.open("w", newline="", encoding="utf-8-sig") as handle:
                    writer = csv.DictWriter(handle, fieldnames=fields)
                    writer.writeheader()
                    writer.writerows(records)
            else:
                extension_rows = "".join(
                    f"<tr><td>{html.escape(x['extension'])}</td><td>{x['count']}</td><td>{human_size(x['size_bytes'])}</td></tr>"
                    for x in report["extensions"]
                )
                entry_rows = "".join(
                    f"<tr><td>{r['type']}</td><td>{html.escape(r['path'])}</td><td>{human_size(r['size_bytes'])}</td></tr>"
                    for r in records
                )
                doc = f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>diskusage report</title>
<style>body{{font:15px system-ui;margin:2rem;background:#101820;color:#e8f1f5}}table{{border-collapse:collapse;width:100%;margin-bottom:2rem}}td,th{{padding:.5rem;border-bottom:1px solid #40515e;text-align:left}}th{{color:#8bd5ca}}</style>
<h1>diskusage report</h1><p>Root: {html.escape(self.root_path)}</p>
<p>Scan complete: {data['finished']} | Files: {data['files_seen']} | Directories: {data['dirs_seen']} | Errors: {data['errors']}</p>
<h2>Extensions</h2><table><tr><th>Extension</th><th>Count</th><th>Size</th></tr>{extension_rows}</table>
<h2>Files and directories</h2><table><tr><th>Type</th><th>Path</th><th>Size</th></tr>{entry_rows}</table></html>"""
                path.write_text(doc, encoding="utf-8")
            self.notify(f"Export saved: {path}", timeout=8)
        except OSError as exc:
            self.notify(f"Export failed: {exc}", severity="error")


def main():
    import argparse
    parser = argparse.ArgumentParser(description="diskusage - live terminal disk usage analyzer")
    parser.add_argument("path", nargs="?", default=".", help="Directory om te analyseren")
    args = parser.parse_args()
    path = os.path.abspath(os.path.expanduser(args.path))
    if not os.path.isdir(path):
        raise SystemExit(f"Not a directory: {path}")
    DiskUsageApp(path).run()


if __name__ == "__main__":
    main()
