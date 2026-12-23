#!/usr/bin/env bash
# Commit on the detached worktree. A concurrent change must fail, never overwrite.
set -euo pipefail
cd "$1"
git config user.name 'Dafeiyu Socialization Project'
git config user.email '41898282+github-actions[bot]@users.noreply.github.com'
git add -- "$2"
if ! git diff --cached --quiet; then
  git commit -m "catalog: $3"
fi
git push origin HEAD:refs/heads/catalog-data
