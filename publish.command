#!/bin/bash
# The migration is complete. Future releases use the existing history.
set -euo pipefail
cd "$(dirname "$0")"
[[ "$(git config remote.origin.url)" == "https://github.com/solomonalfred/project2.git" ]] || {
    echo 'Проверьте адрес origin' >&2
    exit 1
}
[[ -z "$(git status --porcelain)" && "$(git branch --show-current)" == main ]] || {
    echo 'Для публикации нужна чистая ветка main' >&2
    exit 1
}
python=python3
if [[ -x .venv/bin/python ]]; then python=.venv/bin/python; fi
"$python" legacy/project2/test_parser.py
"$python" -m unittest discover -s tests -q
node tests/site.cjs
git push origin HEAD:main
echo 'Сборки https://github.com/solomonalfred/project2/actions'
