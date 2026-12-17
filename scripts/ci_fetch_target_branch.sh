#!/usr/bin/env sh
set -eu

target="${1:?usage: scripts/ci_fetch_target_branch.sh <target-branch>}"
remote="${2:-origin}"
refspec="+refs/heads/${target}:refs/remotes/${remote}/${target}"

if [ "$(git rev-parse --is-shallow-repository)" = "true" ]; then
  git fetch --no-tags --filter=blob:none --unshallow "$remote" "$refspec"
else
  git fetch --no-tags --filter=blob:none "$remote" "$refspec"
fi

git merge-base "${remote}/${target}" HEAD >/dev/null
echo "ci_fetch_target_branch: ${remote}/${target} fetched; merge base $(git merge-base "${remote}/${target}" HEAD)"
