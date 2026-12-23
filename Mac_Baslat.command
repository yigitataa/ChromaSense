#!/bin/zsh
set -e
cd "${0:A:h}/Uygulama"
export PATH="/opt/homebrew/bin:/usr/local/bin:/Library/Frameworks/Python.framework/Versions/3.12/bin:$PATH"
for version in python3.12 python3.13 python3.11 python3; do
  if command -v "$version" >/dev/null 2>&1 && "$version" -c 'import sys,platform; sys.exit(not (sys.version_info[:2] in [(3,11),(3,12),(3,13)] and platform.machine()=="arm64"))' 2>/dev/null; then
    exec "$version" start.py "$@"
  fi
done
echo 'Apple Silicon Mac için Python 3.12 kurun.'
exit 1
