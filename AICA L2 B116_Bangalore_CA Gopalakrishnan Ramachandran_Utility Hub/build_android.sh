#!/usr/bin/env bash
# =============================================================================
#  Utility Hub - build the Android APK (runs inside WSL / Ubuntu).
#
#  Easiest: double-click "Build Android APK.bat" in this folder on Windows.
#  Or, from an Ubuntu (WSL) terminal:  bash "/mnt/c/.../<this folder>/build_android.sh"
#
#  First run : installs Flet, Flutter, Java and the Android SDK (about 30-60 min, ~8 GB,
#              asks for your Ubuntu password once).
#  Next runs : about 3-10 minutes. Always builds from the CURRENT files in src/.
# =============================================================================
set -euo pipefail

say()  { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
fail() { printf '\n\033[1;31mERROR: %s\033[0m\n' "$*"; exit 1; }

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD_DIR="$HOME/utility_master_build"        # Linux side: fast, no Windows symlink/path problems (name kept so caches are reused)
FLET_VERSION="1.1.4"
VENV="$HOME/.utility_master_flet_venv"
OUT_DIR="$PROJECT_DIR/Android APK"

# Everything shown on screen is also saved to build_log.txt (handy for troubleshooting).
exec > >(tee "$PROJECT_DIR/build_log.txt") 2>&1

for f in "$PROJECT_DIR/pyproject.toml" "$PROJECT_DIR/src/main.py" "$PROJECT_DIR/src/assets/icon.png"; do
    [ -f "$f" ] || fail "Missing file: $f"
done
VERSION="$(grep -m1 -oP '^version\s*=\s*"\K[^"]+' "$PROJECT_DIR/pyproject.toml" || echo 1.0.0)"
say "Building Utility Hub v$VERSION for Android"

# --- 1. System packages (one time) ----------------------------------------------------------------
MARKER="$HOME/.utility_master_build_deps_v1"
if [ ! -f "$MARKER" ]; then
    say "Installing build tools (one time). Ubuntu may ask for your password."
    sudo apt-get update
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y \
        git curl unzip xz-utils zip python3-venv python3-pip openjdk-17-jdk-headless
    touch "$MARKER"
fi

# --- 2. Flet build tool in its own virtual environment --------------------------------------------
if [ ! -x "$VENV/bin/flet" ] || [ ! -f "$VENV/.flet_$FLET_VERSION" ]; then
    say "Setting up the Flet build tool $FLET_VERSION"
    rm -rf "$VENV"
    python3 -m venv "$VENV"
    "$VENV/bin/pip" install --upgrade pip
    "$VENV/bin/pip" install "flet[all]==$FLET_VERSION"
    touch "$VENV/.flet_$FLET_VERSION"
fi
# shellcheck disable=SC1091
. "$VENV/bin/activate"

# --- 3. Fresh copy of the current source into the Linux build folder ------------------------------
say "Copying the current app files"
mkdir -p "$BUILD_DIR"
rm -rf "$BUILD_DIR/src"
cp -r "$PROJECT_DIR/src" "$BUILD_DIR/src"
cp "$PROJECT_DIR/pyproject.toml" "$BUILD_DIR/"
[ -f "$PROJECT_DIR/README.md" ] && cp "$PROJECT_DIR/README.md" "$BUILD_DIR/"
find "$BUILD_DIR/src" -name '__pycache__' -type d -prune -exec rm -rf {} +
sed -i 's/\r$//' "$BUILD_DIR/pyproject.toml"   # in case Windows added CRLF line endings

# --- 4. Build -------------------------------------------------------------------------------------
# Gradle downloads a lot with Java; on WSL that often times out over IPv6. Force IPv4 + long timeouts.
export JAVA_TOOL_OPTIONS="-Djava.net.preferIPv4Stack=true ${JAVA_TOOL_OPTIONS:-}"
export GRADLE_OPTS="-Dorg.gradle.internal.http.connectionTimeout=180000 -Dorg.gradle.internal.http.socketTimeout=180000 -Dorg.gradle.internal.repository.max.retries=8 ${GRADLE_OPTS:-}"
export FLET_CLI_NO_RICH_OUTPUT=1
export PYTHONUTF8=1

cd "$BUILD_DIR"
run_build() { flet build apk --yes --verbose; }

say "Building the APK (first time: Flutter + Android SDK downloads; later: a few minutes)"
if ! run_build; then
    say "The build stopped - retrying once (downloaded parts are kept, so this is quicker)"
    run_build || fail "The build failed. Scroll up for the first red error line, or send build_log.txt to Claude."
fi

APK="$(ls -t "$BUILD_DIR"/build/apk/*.apk 2>/dev/null | head -1 || true)"
[ -n "$APK" ] || fail "Build finished but no .apk was found in $BUILD_DIR/build/apk"

mkdir -p "$OUT_DIR"
DEST="$OUT_DIR/Utility_Hub_v${VERSION}.apk"
cp "$APK" "$DEST"
say "Done!  APK saved to:"
echo "    $DEST"
echo
echo "Install on your phone: copy the .apk to the phone (USB, Google Drive, WhatsApp to yourself...),"
echo "tap it, and allow 'Install unknown apps' for the app you opened it from."
