#!/bin/bash
# --------------------------------------------------------------------------
#  PDF Toolkit - app launcher (Contents/MacOS/PDFToolkit)
#  Finds Python on this Mac and opens the app. Nothing is downloaded.
# --------------------------------------------------------------------------
CONTENTS="$(cd "$(dirname "$0")/.." && pwd -P)"
APP="$(dirname "$CONTENTS")"
LOG="$HOME/Library/Logs/PDF Toolkit.log"
mkdir -p "$HOME/Library/Logs"
{ echo; echo "=== $(date '+%Y-%m-%d %H:%M:%S')  $APP"; } >> "$LOG"

ask() {   # message, buttons (AppleScript list), default button
  /usr/bin/osascript -e "button returned of (display dialog \"$1\" buttons {$2} default button \"$3\" with title \"PDF Toolkit\" with icon note)" 2>/dev/null
}

# 1. Opened straight from Downloads? macOS runs such apps from a temporary,
#    read-only copy - ask the user to move it to Applications first.
case "$APP" in
  */AppTranslocation/*)
    ask "Please move PDF Toolkit to your Applications folder first.\n\nIn Finder, drag PDF Toolkit from Downloads into Applications, then open it from there." '"OK"' "OK"
    exit 0 ;;
esac

# 2. Clear the download flag from the app's own parts (once), so macOS does
#    not stop to ask about each component inside the app.
if /usr/bin/xattr -p com.apple.quarantine "$CONTENTS/Resources/app/main.py" >/dev/null 2>&1; then
  /usr/bin/xattr -dr com.apple.quarantine "$APP" 2>>"$LOG"
fi

# 3. Find Python 3.10+ with a working Tk 8.6 (python.org first, then Homebrew).
pick_python() {
  local candidates=()
  for v in 3.13 3.12 3.11 3.10 3.14; do
    candidates+=("/Library/Frameworks/Python.framework/Versions/$v/bin/python$v")
  done
  candidates+=("/opt/homebrew/bin/python3" "/usr/local/bin/python3")
  for py in "${candidates[@]}"; do
    [ -x "$py" ] || continue
    if "$py" -s -c 'import sys, tkinter; sys.exit(0 if sys.version_info >= (3, 10) and float(tkinter.Tcl().eval("info tclversion")) >= 8.6 else 1)' >>"$LOG" 2>&1; then
      echo "$py"
      return 0
    fi
  done
  return 1
}

PY="$(pick_python)"
if [ -z "$PY" ]; then
  choice="$(ask "PDF Toolkit needs Python, a free component from python.org (a one-time install of about 2 minutes).\n\nClick Download Python, install it, then open PDF Toolkit again." '"Cancel", "Download Python"' "Download Python")"
  [ "$choice" = "Download Python" ] && /usr/bin/open "https://www.python.org/downloads/macos/"
  exit 0
fi
echo "python: $PY" >> "$LOG"

# 4. Run Python *as this app* - own name and icon in the Dock and menu bar -
#    through a private copy of Python's small GUI starter kept inside the app.
#    If that is not possible, fall back to Python itself.
ENGINE="$CONTENTS/MacOS/PDFToolkitEngine"
STARTER="$("$PY" -s -c 'import os, sys; p = os.path.join(sys.base_prefix, "Resources/Python.app/Contents/MacOS/Python"); print(p if os.path.isfile(p) else "")' 2>>"$LOG")"
RUN="$PY"
if [ -n "$STARTER" ]; then
  if ! /usr/bin/cmp -s "$STARTER" "$ENGINE"; then
    /bin/cp -f "$STARTER" "$ENGINE" 2>>"$LOG" && /bin/chmod 755 "$ENGINE"
  fi
  if [ -x "$ENGINE" ] && "$ENGINE" -s -c 'import tkinter' >>"$LOG" 2>&1; then
    RUN="$ENGINE"
  fi
fi
echo "engine: $RUN" >> "$LOG"

cd "$HOME" || exit 1
exec "$RUN" -s -B "$CONTENTS/Resources/app/main.py" "$@" >>"$LOG" 2>&1
