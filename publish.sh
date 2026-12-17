#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ! "${1:-}" =~ ^[[:alnum:]_-]+/[[:alnum:]_.-]+$ || "${2:-}" != "--public" ]]; then
  echo 'Usage: bash publish.sh OWNER/REPO --public  (creates a NEW public GitHub repository)' >&2
  exit 2
fi
repo=$1
command -v gh >/dev/null || { echo 'Install GitHub CLI from https://cli.github.com/ first.'; exit 1; }
gh auth status >/dev/null 2>&1 || { echo 'Run gh auth login first.'; exit 1; }
if [[ ! -d .git ]]; then
  git init -b main
fi
if git remote get-url origin >/dev/null 2>&1; then
  echo 'An origin already exists. Check git remote -v before pushing.' >&2
  exit 1
fi
python3 build.py
python3 test.py
git add -- .github/workflows/sync.yml .gitignore README.md API.md verify.py LICENSE LICENSE-NateScarlet.txt build.py sources.py test.py consumer/pull.py public/v1/ publish.sh
if ! git diff --cached --quiet; then
  git -c user.name='Holiday Feed' -c user.email='holiday-feed@users.noreply.github.com' commit -m 'Publish initial holiday calendars and daily sync'
fi
gh repo create "$repo" --public --source=. --remote=origin
git -c credential.helper= -c credential.helper="!gh auth git-credential" push -u origin main
echo "https://raw.githubusercontent.com/$repo/main/public/v1/calendar.json"
echo "https://github.com/$repo/actions"
