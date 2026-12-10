#!/bin/sh
# Starlight Grid setup wizard: Initialize (macOS). The bootstrapper runs this for you; you can also double-click it.
# Every Starlight Grid repository has an Initialize.command (Charter 2.16).
# Usage: Initialize.command [--check] [--no-browser] [--maintainer]
#   --check       checks the wizard's own files and your tools, and changes nothing
#   --maintainer  adds the steps only the brand owner needs to build everything from scratch
#                 (domain, email, npm scope, machine settings, hosting), from steps.maintainer.json

HERE="$(cd "$(dirname "$0")" && pwd)"
CHECK_ONLY=0
for a in "$@"; do [ "$a" = "--check" ] && CHECK_ONLY=1; done

say()  { printf '\n==> %s\n' "$1"; }
ok()   { printf '    ok: %s\n' "$1"; }
fail() { printf '\n    STOPPED: %s\n\n' "$1"; [ "$CHECK_ONLY" = 0 ] && printf 'Press Return to close this window. ' && { read -r _ < /dev/tty; } 2>/dev/null; exit 1; }

printf 'Starlight Grid setup wizard\n'

say "Checking this is macOS"
[ "$(uname -s)" = "Darwin" ] || fail "Starlight Grid setup supports macOS only (Charter 2.13.3)."
ok "macOS $(sw_vers -productVersion 2>/dev/null)"

say "Checking for Python 3"
command -v python3 >/dev/null 2>&1 || fail "python3 was not found. Install the Apple Command Line Tools (run: xcode-select --install), then try again."
ok "$(python3 --version 2>&1)"
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' || fail "The wizard needs Python 3.9 or newer, but found $(python3 --version 2>&1). Update the Apple Command Line Tools (or install a newer Python 3), then try again."

say "Checking the wizard files"
python3 -I "$HERE/wizard/server.py" --check || fail "The wizard's own files did not pass their check."

[ "$CHECK_ONLY" = 1 ] && { say "Check complete. Nothing was changed."; exit 0; }

say "Starting the wizard (on this computer only)"
python3 -I "$HERE/wizard/server.py" "$@"
code=$?
[ "$code" = 0 ] || fail "The wizard stopped with an error (code $code). See logs/ in the setup-wizard folder."
printf '\nThe wizard has stopped. You can close this window.\n'
