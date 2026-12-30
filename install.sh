#!/bin/sh
# Marrow installer: installs Blood if needed, builds Marrow, prints MCP config.
# Usage: ./install.sh [--data-dir DIR]
set -eu

DATA_DIR="${MARROW_DIR:-$HOME/.marrow}"
if [ "${1:-}" = "--data-dir" ] && [ -n "${2:-}" ]; then
  DATA_DIR="$2"
fi

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$REPO_DIR"

# 1. Blood toolchain
if ! command -v blood >/dev/null 2>&1; then
  if [ -x "$HOME/.blood/bin/blood" ]; then
    PATH="$HOME/.blood/bin:$PATH"
    export PATH
  else
    echo "Installing Blood toolchain..."
    curl -fsSL https://blood-lang.org/install.sh | sh
    PATH="$HOME/.blood/bin:$PATH"
    export PATH
  fi
fi
echo "Blood: $(blood --version)"

# 2. Clang is required by Blood on Linux/macOS
if ! command -v clang >/dev/null 2>&1; then
  echo "WARNING: clang not found on PATH. Blood needs Clang 16+." >&2
  echo "  Ubuntu/Debian: sudo apt install clang" >&2
  echo "  macOS:         xcode-select --install" >&2
fi

# 3. Build
echo "Locking dependencies..."
blood pkg lock
echo "Checking..."
blood check
echo "Testing..."
blood test
echo "Building release binary..."
blood build --release

mkdir -p "$DATA_DIR"
BIN="$REPO_DIR/marrow"

echo ""
echo "Marrow is ready: $BIN"
echo "Data directory:  $DATA_DIR"
echo ""
echo "Try it:"
echo "  MARROW_DIR=\"$DATA_DIR\" \"$BIN\" save \"The agent prefers Blood for fast memory\""
echo "  MARROW_DIR=\"$DATA_DIR\" \"$BIN\" search \"blood memory\""
echo ""
echo "MCP config (paste into your agent's MCP settings):"
cat <<EOF
{
  "mcpServers": {
    "marrow": {
      "command": "$BIN",
      "args": ["mcp"],
      "env": { "MARROW_DIR": "$DATA_DIR" }
    }
  }
}
EOF
