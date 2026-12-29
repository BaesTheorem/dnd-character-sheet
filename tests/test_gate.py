"""The commit gate of .githooks/pre-commit: a commit that changes index.html needs the checksum of that file
in tmp/test-out/suite-pass, which tests/run_all.sh writes after a pass of the whole suite.

Each case is a commit in a new repository in the temporary folder of the system. No browser, no network.

    python3 tests/test_gate.py
"""
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GIT = ["git", "-c", "core.hooksPath=.githooks", "-c", "user.name=test", "-c", "user.email=test@example.invalid",
       "-c", "commit.gpgsign=false"]
PAGE = '<!doctype html><script id="source-data" type="application/json">{"a":%d}</script>\n'
fails = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f" :: {detail}"))
    if not ok:
        fails.append(name)


def commit(work, skip=False):
    env = {k: v for k, v in os.environ.items() if k != "SKIP_SUITE"}
    if skip:
        env["SKIP_SUITE"] = "1"
    subprocess.run([*GIT, "add", "index.html", "other.txt"], cwd=work, capture_output=True, check=True)
    r = subprocess.run([*GIT, "commit", "-q", "-m", "a test commit"], cwd=work, capture_output=True, text=True, env=env, check=False)
    return r.returncode, r.stderr


def count(work):
    return int(subprocess.run(["git", "rev-list", "--all", "--count"], cwd=work, capture_output=True, text=True, check=False).stdout.strip() or 0)


def record(work):
    out = work / "tmp" / "test-out"
    out.mkdir(parents=True, exist_ok=True)
    (out / "suite-pass").write_text(hashlib.sha1((work / "index.html").read_bytes()).hexdigest() + "\n")


def main():
    work = Path(tempfile.mkdtemp(prefix="sheet-gate-"))
    try:
        (work / "tests").mkdir()
        (work / ".githooks").mkdir()
        shutil.copy(ROOT / "tests" / "plain_block.sh", work / "tests" / "plain_block.sh")
        shutil.copy(ROOT / ".githooks" / "pre-commit", work / ".githooks" / "pre-commit")
        (work / "tests" / "run_all.sh").write_text("#!/bin/sh\n")
        (work / "index.html").write_text(PAGE % 1)
        (work / "other.txt").write_text("1\n")
        subprocess.run(["git", "init", "-q"], cwd=work, capture_output=True, check=True)

        code, err = commit(work)
        check("gate: the first commit of index.html with no record is refused, and the message names tests/run_all.sh",
              code != 0 and count(work) == 0 and "tests/run_all.sh" in err, (code, err))
        code, err = commit(work, skip=True)
        check("gate: SKIP_SUITE=1 permits that commit", code == 0 and count(work) == 1, (code, err))

        (work / "other.txt").write_text("2\n")
        code, err = commit(work)
        check("gate: a commit that does not change index.html needs no record", code == 0 and count(work) == 2, (code, err))

        (work / "index.html").write_text(PAGE % 2)
        code, err = commit(work)
        check("gate: a changed index.html with no record is refused", code != 0 and count(work) == 2, (code, err))
        record(work)
        code, err = commit(work)
        check("gate: the same file with its checksum in tmp/test-out/suite-pass is committed", code == 0 and count(work) == 3, (code, err))

        (work / "index.html").write_text(PAGE % 3)
        code, err = commit(work)
        check("gate: the record of an older file does not permit a newer file", code != 0 and count(work) == 3, (code, err))

        (work / "tests" / "run_all.sh").unlink()
        code, err = commit(work)
        check("gate: a repository with no tests/run_all.sh has no gate", code == 0 and count(work) == 4, (code, err))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print(f"\n{len(fails)} failed" if fails else "\nall pass")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
