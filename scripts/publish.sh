#!/usr/bin/env bash
# Publish the rendered single page to this portfolio's Pages branch.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"
test -s index.html
test -s assets/vendor/nocturne-ink.wasm
repo=damienheiser/damienheiser.github.io
release_dir=$(mktemp -d)
git fetch --quiet origin refs/heads/gh-pages
git worktree add --quiet --detach "$release_dir" FETCH_HEAD
trap 'git worktree remove --force "$release_dir"' EXIT

# gh-pages contains only this site's static output. Mirror the generated assets.
rsync -a --delete assets/ "$release_dir/assets/"
cp index.html "$release_dir/index.html"
touch "$release_dir/.nojekyll"
git -C "$release_dir" add --all
if ! git -C "$release_dir" diff --cached --quiet; then
  git -C "$release_dir" commit -qm 'Publish updated After Hours portfolio'
  git -C "$release_dir" push origin HEAD:refs/heads/gh-pages
fi

# A push made by GITHUB_TOKEN does not itself trigger a Pages build.
commit=$(git -C "$release_dir" rev-parse HEAD)
latest=$(gh api "repos/$repo/pages/builds/latest" --jq '[.commit,.status]|join(" ")')
if [[ "$latest" != "$commit built" && "$latest" != "$commit building" && "$latest" != "$commit queued" ]]; then
  gh api -X POST "repos/$repo/pages/builds" --jq '.status'
fi
