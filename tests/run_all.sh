#!/bin/zsh
# Run each test file one after the other, print one result line for each, then compare the page count of the blank
# sheet's PDF with the last commit. The full output of a file goes to tmp/test-out/run/<name>.out (gitignored).
# The files run in sequence because each one starts a browser, and two at a time is too much for a small machine.
# A full run takes several minutes: start it in the background, and do not edit index.html or a test while it runs.
# Exit code 1 when a file fails.
# usage: tests/run_all.sh [name ...]      names: races choices features weights tags textfix brew switch purge savefile saveas landing blankprint landscape mobile items hands bladesong defenses basehb itemnotes portraitview limited named halfprof phone ux pdf
cd "${0:A:h}/.." || exit 1
out=tmp/test-out/run
mkdir -p $out
names=("$@")
(( $#names )) || names=(races choices features weights tags textfix brew switch purge savefile saveas landing blankprint landscape mobile items hands bladesong defenses basehb itemnotes portraitview limited named halfprof phone ux pdf)
bad=0
for t in $names; do
  if [[ $t == pdf ]]; then
    python3 tests/pdf_pages.py > $out/pdf.out 2>&1 || bad=1
    echo "pdf: $(tail -1 $out/pdf.out)"
    continue
  fi
  python3 tests/test_$t.py > $out/$t.out 2>&1
  code=$?
  echo "$t: exit $code pass $(grep -c '^PASS' $out/$t.out) fail $(grep -c '^FAIL ' $out/$t.out)"
  (( code )) && bad=1
done
exit $bad
