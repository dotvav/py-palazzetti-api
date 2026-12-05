#!/bin/sh
# Pushes a new version to PyPI

set -e

cd "$(dirname "$0")/.."

rm -rf dist
python3 -m build
python3 -m twine upload dist/* --skip-existing
