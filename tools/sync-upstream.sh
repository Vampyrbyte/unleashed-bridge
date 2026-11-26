#!/usr/bin/env bash
# Refresh the read-only `upstream` branch (and `upstream/*` tags) from Zenith.
#
# This NEVER touches `main` or the working tree. Adopting anything from upstream is a separate,
# deliberate step: review `git log main..upstream`, then merge or cherry-pick on a branch and
# record the decision in UPSTREAM.md.
#
# How: clone Zenith fresh, keep and rename only the bridge-relevant paths
# (tools/upstream-paths.txt), drop files we must not redistribute (tools/upstream-exclude.txt),
# then fetch the result here. git filter-repo is deterministic, so shared history keeps the same
# commit IDs between runs, and merges stay ordinary merges. Changing either paths file rewrites
# every upstream commit ID; the script warns when that happens.
set -euo pipefail

repo=$(git rev-parse --show-toplevel)
url=${ZENITH_URL:-https://github.com/Zenith-3D-Team/Zenith.git}
branch=${ZENITH_BRANCH:-main}
filter_repo=${FILTER_REPO:-$repo/.venv/bin/git-filter-repo}

if [[ ! -x $filter_repo ]]; then
  echo "git-filter-repo not found at $filter_repo (pip install -r requirements-dev.txt into .venv, or set FILTER_REPO)" >&2
  exit 1
fi
if [[ $(git -C "$repo" symbolic-ref --quiet --short HEAD || true) == upstream ]]; then
  echo "The upstream branch is checked out; switch to another branch first." >&2
  exit 1
fi

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

git clone --quiet --branch "$branch" "$url" "$work/zenith"
source_rev=$(git -C "$work/zenith" rev-parse HEAD)
(
  cd "$work/zenith"
  "$filter_repo" --quiet --paths-from-file "$repo/tools/upstream-paths.txt" >/dev/null
  "$filter_repo" --quiet --force --invert-paths --paths-from-file "$repo/tools/upstream-exclude.txt" >/dev/null
)

old=$(git -C "$repo" rev-parse --verify --quiet refs/heads/upstream || true)
git -C "$repo" fetch --quiet --no-tags "$work/zenith" "+refs/heads/$branch:refs/heads/upstream"
git -C "$repo" fetch --quiet --no-tags --force "$work/zenith" "+refs/tags/*:refs/tags/upstream/*"
new=$(git -C "$repo" rev-parse refs/heads/upstream)

echo "Zenith $branch @ ${source_rev:0:12} -> upstream @ ${new:0:12}"
if [[ -z $old ]]; then
  echo "Created the upstream branch."
elif [[ $old == "$new" ]]; then
  echo "Already up to date."
elif git -C "$repo" merge-base --is-ancestor "$old" "$new"; then
  echo "New upstream commits (nothing adopted yet):"
  git -C "$repo" log --oneline "$old..$new"
else
  echo "WARNING: upstream history was rewritten (${old:0:12} is not an ancestor of ${new:0:12})."
  echo "Either a paths file changed or Zenith force-pushed. Merging will need care; see UPSTREAM.md."
fi
