#!/usr/bin/env bash
# Nota installer - idempotent. Safe to re-run on a fresh box: bash /workspace/nota/install.sh
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
VENV="$HERE/venv"
PY="${PYTHON:-python3}"

# 1. python venv with pinned versions
[ -x "$VENV/bin/python" ] || "$PY" -m venv "$VENV"
if ! "$VENV/bin/python" -c "import PIL, numpy, pytest" 2>/dev/null; then
  "$VENV/bin/pip" install -q --upgrade pip
  "$VENV/bin/pip" install -q pillow==13.0.0 numpy==2.5.5 pytest==8.4.2
fi

# 2. word lists (built from data/sources if missing)
if [ ! -s "$HERE/data/words_valid.txt" ] || [ ! -s "$HERE/data/words_secret.txt" ]; then
  "$VENV/bin/python" "$HERE/tools/build_words.py"
fi

# 3. fonts the renderer needs
for f in PlayfairDisplay.ttf SourceSerifPro-Semibold.ttf SourceSerifPro-Regular.ttf SourceSerifPro-Bold.ttf Newsreader-Italic.ttf Nunito.ttf; do
  [ -s "$HERE/fonts/$f" ] || { echo "missing font fonts/$f" >&2; exit 1; }
done

# 4. pre-draw board paper so no guess pays for it
"$HERE/bin/nota" warm >/dev/null

# 5. state + renders dirs, CLI on PATH
mkdir -p "$HERE/state" "$HERE/renders" "$HOME/.local/bin"
chmod +x "$HERE/bin/nota"
ln -sf "$HERE/bin/nota" "$HOME/.local/bin/nota"

# 6. smoke test
"$HERE/bin/nota" version >/dev/null && "$HERE/bin/nota" rules >/dev/null
echo "nota ok $(cat "$HERE/VERSION")"
