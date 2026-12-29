#!/bin/zsh
# Run the test suite: each test file, then the page count of the blank sheet's PDF against the last commit.
# The files run in lanes at the same time (default 3). Each lane runs its files one after the other, and the
# slowest files go to different lanes (the times of the last run are in tmp/test-out/run/times.txt).
# The files do not depend on each other: each one has its own port and its own files in tmp/test-out.
# A full run takes approximately 9 minutes on an 8 GB MacBook Air (3 lanes; 2 lanes take approximately 11). Do not edit index.html or a test while it runs.
# The full output of a file goes to tmp/test-out/run/<name>.out (gitignored).
# When the whole suite passes, the run records the checksum of index.html in tmp/test-out/suite-pass. The
# pre-commit hook refuses a commit that changes index.html to a file that has no such record.
# Exit code 1 when a file fails.
# usage: tests/run_all.sh [-j lanes] [name ...]
#   names: races choices features weights tags textfix brew switch purge savefile saveas landing blankprint landscape
#          mobile items hands bladesong defenses basehb itemnotes portraitview limited named halfprof phone ux gate core table manage content extras sources pdf
cd "${0:A:h}/.." || exit 1
out=tmp/test-out/run
mkdir -p $out
lanes=3
if [[ ${1:-} == -j ]]; then lanes=$2; shift 2; fi
all=(races choices features weights tags textfix brew switch purge savefile saveas landing blankprint landscape mobile items hands bladesong defenses basehb itemnotes portraitview limited named halfprof phone ux gate core table manage content extras sources pdf)
names=("$@")
(( $#names )) || names=($all)
for t in $names; do
  if (( ! ${all[(Ie)$t]} )); then echo "run_all: no test named $t" >&2; exit 1; fi
done
# A test file that is not in the list would never run: stop when the folder and the list differ.
for f in tests/test_*.py; do
  t=${${f:t:r}#test_}
  if (( ! ${all[(Ie)$t]} )); then echo "run_all: tests/test_$t.py is not in the list of this script" >&2; exit 1; fi
done
sum_before=$(shasum index.html | cut -c1-40)

typeset -A secs   # seconds of each file in the last run; a new file counts as 30
[[ -f $out/times.txt ]] && while read -r n s; do secs[$n]=$s; done < $out/times.txt
typeset -a load; typeset -A lane_of
for i in {1..$lanes}; do load[$i]=0; done
for t in ${(f)"$(for t in $names; do echo "${secs[$t]:-30} $t"; done | sort -rn | cut -d' ' -f2)"}; do
  best=1; for i in {1..$lanes}; do (( load[$i] < load[$best] )) && best=$i; done
  lane_of[$t]=$best; (( load[$best] += ${secs[$t]:-30} ))
done

one() {   # run one file, print its result line, record "name code seconds"
  local t=$1 code t0=$SECONDS
  if [[ $t == pdf ]]; then
    python3 tests/pdf_pages.py > $out/pdf.out 2>&1; code=$?
    echo "pdf: exit $code $(tail -1 $out/pdf.out) ($(( SECONDS - t0 )) s)"
  else
    python3 tests/test_$t.py > $out/$t.out 2>&1; code=$?
    echo "$t: exit $code pass $(grep -c '^PASS' $out/$t.out) fail $(grep -c '^FAIL' $out/$t.out) ($(( SECONDS - t0 )) s)"
  fi
  echo "$t $code $(( SECONDS - t0 ))" >> $out/result.$2
}
rm -f $out/result.*(N)
start=$SECONDS
for i in {1..$lanes}; do
  ( for t in $names; do [[ ${lane_of[$t]} == $i ]] && one $t $i; done ) &
done
wait

bad=0; ran=0
cat $out/result.*(N) > $out/result.all
while read -r n code s; do
  (( ran++ )); (( code )) && { bad=1; echo "FAILED: $n (see $out/$n.out)"; }
  secs[$n]=$s
done < $out/result.all
(( ran == $#names )) || { bad=1; echo "FAILED: $(( $#names - ran )) file(s) gave no result"; }
for n in ${(k)secs}; do echo "$n ${secs[$n]}"; done | sort > $out/times.txt
rm -f $out/result.*(N)
echo "suite: $ran files in $(( SECONDS - start )) s, $lanes lanes, $( (( bad )) && echo FAILED || echo all pass )"
if (( ! bad && $#names == $#all )) && [[ $(shasum index.html | cut -c1-40) == $sum_before ]]; then
  echo $sum_before > tmp/test-out/suite-pass
fi
exit $bad
