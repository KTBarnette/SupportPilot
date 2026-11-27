#!/bin/sh
# Rebuild the accepted lineage in a disposable detached worktree.
set -eu
root=$(git rev-parse --show-toplevel)
cd "$root"
base=$(git rev-parse origin/main)
target=$(git rev-parse "${1:-HEAD}")
m2=$(git rev-parse d9b88be)
temp=$(mktemp -d)
worktree="$temp/replay"
cleanup() {
  if test -d "$worktree"; then git worktree remove --force "$worktree"; fi
  rmdir "$temp"
}
trap cleanup EXIT
git merge-base --is-ancestor "$base" "$m2"
git merge-base --is-ancestor "$m2" "$target"
git worktree add --detach "$worktree" "$base"
git diff --binary "$base" "$m2" | git -C "$worktree" apply --index
git -C "$worktree" commit -m "rehearsal: squash preserved M2 patch"
for patch in $(git rev-list --reverse --ancestry-path "$m2..$target"); do
  git -C "$worktree" cherry-pick "$patch"
done
git -C "$worktree" diff --exit-code "$target" HEAD
printf '%s\n' "Rehearsal tree exactly matches the candidate."
