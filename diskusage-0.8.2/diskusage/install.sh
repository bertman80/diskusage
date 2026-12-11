#!/usr/bin/env bash
set -euo pipefail

APP_DIR="${HOME}/.local/share/diskusage"
BIN_DIR="${HOME}/.local/bin"
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

command -v python3 >/dev/null 2>&1 || {
  echo "Python 3 is niet gevonden."
  exit 1
}

python3 - <<'PY'
import sys
if sys.version_info < (3, 9):
    raise SystemExit("diskusage vereist Python 3.9 of nieuwer.")
PY

mkdir -p "$APP_DIR" "$BIN_DIR"
rm -rf "$APP_DIR/diskusage"
cp -R "$SCRIPT_DIR/diskusage" "$SCRIPT_DIR/pyproject.toml" "$SCRIPT_DIR/README.md" "$APP_DIR/"
python3 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/python" -m pip install --upgrade pip
"$APP_DIR/.venv/bin/pip" install --force-reinstall --no-cache-dir "$APP_DIR"

cat > "$BIN_DIR/diskusage" <<EOF
#!/usr/bin/env bash
exec "$APP_DIR/.venv/bin/diskusage" "\$@"
EOF
chmod +x "$BIN_DIR/diskusage"

echo
echo "diskusage has been installed."
echo "Start with: diskusage /"
case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *) echo "Add ~/.local/bin to PATH: export PATH=\"\$HOME/.local/bin:\$PATH\"" ;;
esac
