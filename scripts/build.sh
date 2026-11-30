#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
case "$(uname -s)" in
    MINGW*|MSYS*) default_python=python ;;
    *) default_python=python3 ;;
esac
exec "${PYTHON:-$default_python}" "$root/scripts/package.py" "$@"
