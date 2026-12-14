#!/bin/sh
# From a checkout on a computer of the house: copies the committed files to the tablet, which has
# no git. The previous copy is kept as ~/savepoints.old. Then run install.sh on the tablet.
#   sh apps/todo/deploy/push.sh [user@host]
set -eu
TARGET=${1:-home@home}
cd "$(git rev-parse --show-toplevel)"
REV=$(git rev-parse HEAD)
git archive --format=tar HEAD | ssh "$TARGET" '
  set -eu
  rm -rf ~/savepoints.new && mkdir ~/savepoints.new && tar -x -C ~/savepoints.new
  rm -rf ~/savepoints.old
  [ ! -d ~/savepoints ] || mv ~/savepoints ~/savepoints.old
  mv ~/savepoints.new ~/savepoints'
printf '%s\n' "$REV" | ssh "$TARGET" 'cat > ~/savepoints/REVISION'
echo "$TARGET:~/savepoints is at $REV"
