#!/bin/sh
# Keep agent/patch/ and the patched source tree in step.
#   patches.sh check UPSTREAM_REF   is HEAD's tree = upstream + agent/patch/*.patch?
#   patches.sh regen UPSTREAM_REF   rewrite agent/patch/*.patch from HEAD's tree
# UPSTREAM_REF is the upstream commit that HEAD contains, e.g. upstream/filesharing.
# Both compare commits, so commit first.
set -e
MODE=${1:?check or regen}; REF=${2:?upstream ref}
cd "$(git rev-parse --show-toplevel)"
DMA="src/dma.c src/debug/log.c src/debug/log.h"

case "$MODE" in
regen)
  # everything we change in upstream's directories, except the DMA log patch's files
  git diff --no-renames "$REF" HEAD -- src cmake CMakeLists.txt configure \
    ':!src/dma.c' ':!src/debug/log.c' ':!src/debug/log.h' > agent/patch/01-agent-control.patch
  git diff --no-renames "$REF" HEAD -- $DMA > agent/patch/02-dma-log.patch
  git --no-pager diff --stat -- agent/patch
  ;;
check)
  TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
  export GIT_INDEX_FILE="$TMP/index"
  git read-tree "$REF"
  for p in agent/patch/*.patch; do git apply --cached "$p"; done
  TREE=$(git write-tree)
  # our own files are not upstream's business
  if git --no-pager diff --exit-code --stat "$TREE" HEAD -- . ':!agent' ':!AGENTS.md' ':!README.md' \
      ':!LICENSE' ':!.gitignore' ':!disks/OS42_2GB.agentic.7z'
  then echo "OK: tree = $REF + agent/patch"
  else echo "FAIL: the tree and agent/patch disagree (see above)"; exit 1; fi
  ;;
*) echo "usage: patches.sh check|regen UPSTREAM_REF" >&2; exit 2 ;;
esac
