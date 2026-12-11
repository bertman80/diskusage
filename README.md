# Diskusage

A terminal-based disk usage analyzer for Linux. Explore directories, inspect files, find the largest files, search for files, and view disk usage by extension. The scan updates live, and results can be exported to CSV, JSON, or HTML.

<img width="1301" height="284" alt="image" src="https://github.com/user-attachments/assets/201e0c02-b664-4227-8f89-0fcb26430215" />

## Requirements

- Linux
- Python 3.9 or newer
- python3.13-venv
- `unzip` (for installing from the release ZIP)

## Install

1. Download and extract the latest `diskusage` release ZIP.
2. Open a terminal in the extracted `diskusage` directory.
3. Run the installer:

   ```bash
   # remove older version
   rm -rf ~/.local/share/diskusage
   rm -f ~/.local/bin/diskusage

   # start installation
   cd /tmp
   rm diskusage -r -f
   wget https://github.com/bertman80/diskusage/raw/refs/heads/main/diskusage-0.8.3.zip
   unzip diskusage-0.8.3.zip
   cd diskusage
   chmod +x install.sh
   ./install.sh
   ```

The installer creates a virtual environment under `~/.local/share/diskusage` and installs the `diskusage` command in `~/.local/bin`.

If the command is not found after installation, add `~/.local/bin` to your `PATH`:

```bash
export PATH="$HOME/.local/bin:$PATH"
```

To make this permanent, add that line to your shell profile, for example `~/.bashrc`, and reload it:

```bash
source ~/.bashrc
```

## Run

Scan the root filesystem:

```bash
diskusage /
```

Or scan a specific directory:

```bash
diskusage /home
```

## Uninstall

Remove the installed application and command:

```bash
rm -rf ~/.local/share/diskusage
rm -f ~/.local/bin/diskusage
```

If you added `~/.local/bin` to your `PATH` only for this application, you can also remove that line from your shell profile.

## Notes

- Run the scan with sufficient permissions to include directories that your user cannot normally read.
- The application can only display or export files and directories that the scanning user is allowed to access.
