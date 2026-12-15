#!/usr/bin/env bash
# tests/plain_block.sh [file]   Is the data block of a page file in the plain form?
#   exit 0  plain
#   exit 1  a smaller form: form S or form G of plans/save-file-one-copy.md
#   exit 2  the file has no data block
# The published index.html must hold the plain form. An older copy reads that block with its own code when it
# updates, and that code reads a smaller form as no data. The pre-commit hook and tests/test_savefile.py call this.
f="${1:-index.html}"
tag='<script id="source-data" type="application/json">'
if ! grep -q -F -e "$tag" "$f" 2>/dev/null; then
  echo "plain_block: $f has no data block" >&2
  exit 2
fi
if grep -q -F -e "$tag"'{"$t":' -e "$tag"'{"$z":' "$f"; then
  echo "plain_block: the data block of $f is in a smaller form. The published file must hold the plain form." >&2
  exit 1
fi
exit 0
