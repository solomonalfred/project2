#!/bin/bash
# Double-click on macOS, or run with bash from another system.
set -euo pipefail
cd "$(dirname "$0")"
root=$PWD
src=https://github.com/solomonalfred/linux-git1.git
dst=https://github.com/solomonalfred/project2.git
fail() { echo "$*" >&2; exit 1; }
[[ "$(git config remote.origin.url)" == "$dst" ]] || fail "Проверьте origin. Ожидался $dst"
[[ -z "$(git status --porcelain)" ]] || fail "Есть локальные изменения. Сначала сохраните их в коммите."
[[ "$(git branch --show-current)" == main ]] || fail "Переключитесь на main."
python3 -m unittest discover -s tests -q
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT

echo "Получаю project2 из linux-git1…"
if ! git clone --quiet --no-checkout --depth=1 --branch main "$src" "$temp/source"; then
  git clone --quiet --no-checkout --depth=1 --branch main git@github.com:solomonalfred/linux-git1.git "$temp/source"
fi
git -C "$temp/source" cat-file -e HEAD:project2 || fail "Каталог project2 не найден."
revision=$(git -C "$temp/source" rev-parse HEAD)
# Only copy files from the requested tree. Never run code from that tree.
git -C "$temp/source" ls-tree -r -z HEAD:project2 > "$temp/files"
python3 - "$temp/files" <<'PY'
import re, sys
for entry in open(sys.argv[1], "rb").read().split(b"\0"):
    if not entry:
        continue
    meta, path = entry.split(b"\t", 1)
    if not meta.startswith((b"100644 ", b"100755 ")) or re.search(
            rb"(^|/)(\.env(?!\.example$)|id_rsa|id_ed25519|\.netrc|\.git-credentials|.*\.(pem|key|p12)$)", path, re.I):
        sys.exit("Проверьте файл исходного проекта перед публикацией: " + repr(path))
PY
if git -C "$temp/source" grep -I -q -E 'mstrl_[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9_]{20,}|-----BEGIN .*PRIVATE KEY-----|[0-9]{8,12}:[a-zA-Z0-9_-]{33,}' HEAD -- project2; then
  fail "В старом проекте возможен секрет. Отправка остановлена."
fi

echo "Проверяю целевой репозиторий…"
if ! refs=$(git ls-remote --heads "$dst"); then
  dst=git@github.com:solomonalfred/project2.git
  refs=$(git ls-remote --heads "$dst")
fi
git clone --quiet --no-local "$root" "$temp/output"
cd "$temp/output"
git config user.name "$(git -C "$root" config user.name || echo 'Event Bot')"
git config user.email "$(git -C "$root" config user.email || echo 'event-bot@users.noreply.github.com')"
git remote add destination "$dst"
if [[ -n "$refs" ]]; then
  grep -q 'refs/heads/main$' <<<"$refs" || fail "У целевого репозитория другая основная ветка."
  git fetch --quiet destination refs/heads/main:refs/remotes/destination/main
  if ! git merge-base --is-ancestor destination/main HEAD; then
    if git merge-base HEAD destination/main >/dev/null; then
      git merge --ff-only destination/main
    else
      extra=$(git ls-tree --name-only destination/main | grep -ivE '^(README(\.md)?|LICENSE(\.md)?|\.gitignore)$' || true)
      [[ -z "$extra" ]] || fail "В project2 уже есть отдельный проект. Нужна ручная сверка."
      git merge --no-commit --allow-unrelated-histories -X ours destination/main
      git commit -qm "Preserve initial project2 history"
    fi
  fi
fi
if ! git cat-file -e HEAD:legacy/project2 2>/dev/null; then
  git -C "$temp/source" archive HEAD:project2 > "$temp/project.tar"
  mkdir -p legacy/project2
  tar -xf "$temp/project.tar" -C legacy/project2
  git add --force -- legacy/project2
  git commit -qm "Import linux-git1/project2 from $revision into legacy/project2"
fi
echo "Отправляю main без force…"
if ! git push destination HEAD:refs/heads/main; then
  [[ "$dst" == https:* ]] || fail "GitHub отклонил отправку."
  git push git@github.com:solomonalfred/project2.git HEAD:refs/heads/main
fi
published=$(git rev-parse HEAD)
cd "$root"
git fetch --quiet "$temp/output" main
git merge --ff-only "$published"
echo "Готово. https://github.com/solomonalfred/project2"
echo "Для сайта выберите Settings → Pages → Source → GitHub Actions."
