"""Feed synthetic commands to bq-query-guard.sh, with a fake `bq` on PATH, and compare its verdict.

Usage: python3 -I claude/hooks/tests/bq-query-guard.test.py
Exits non-zero when any verdict differs. "pass" means the hook stayed silent (not a bq query).
The fake bq answers the dry-run by a word in the SQL: SMALL (1 MB), UPPER (1 MB, worded
"upper bound of", as BigQuery does for views and partitioned tables), BIG (10 TiB, over the
limit), BADSQL (a query-string error), anything else fails. It also logs its arguments, so
the test can check that the dry-run, not the real query, was run.
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HOOK = pathlib.Path(__file__).resolve().parent.parent / "bq-query-guard.sh"

FAKE_BQ = r"""#!/bin/bash
printf '%s\0' "$*" >> "$BQ_LOG"
case "$*" in *--dry_run*) ;; *) echo "real query ran"; exit 0 ;; esac
case "$*" in
  *SMALL*) echo "Query successfully validated. Assuming the tables are not modified, running this query will process 1048576 bytes of data." ;;
  *UPPER*) echo "Query successfully validated. Assuming the tables are not modified, running this query will process upper bound of 1048576 bytes of data." ;;
  *BIG*) echo "Query successfully validated. Assuming the tables are not modified, running this query will process 10995116277760 bytes of data." ;;
  *BADSQL*) echo "Error in query string: Syntax error"; exit 1 ;;
  *) echo "BigQuery error: something broke"; exit 2 ;;
esac
"""

CASES = [
    ("allow", "bq query --dry_run --nouse_legacy_sql 'SELECT 1'"),
    ("allow", "bq query --dry_run=true 'SELECT 1'"),
    ("allow", "bq query --nouse_legacy_sql 'SELECT SMALL FROM t'"),
    ("allow", "bq --project_id=p query 'SELECT SMALL FROM t'"),
    ("allow", "bq query 'SELECT UPPER FROM t'"),
    ("allow", "bq query 'SELECT SMALL FROM t' > out.csv"),
    ("allow", "bq query 'SELECT SMALL FROM t' 2>&1"),
    ("allow", "bq query 'SELEC BADSQL'"),
    ("allow", "bq query 'SELECT SMALL, \"$(x)\" FROM t'"),
    ("allow", "bq query 'SELECT SMALL\nFROM `p.d.t`\nWHERE a >= 1 AND b < 2 AND c = \"x\"'"),
    ("allow", "bq query --dry_run 'SELECT 1\nFROM t'"),
    ("ask", "bq query 'SELECT BIG\nFROM t'"),
    ("ask", "bq query 'SELECT SMALL\nFROM t' --nodry_run"),
    ("ask", "bq query 'SELECT SMALL\nFROM `$(x)`' | head"),
    ("allow", "bq query --parameter='d:DATE:2026-01-01' 'SELECT SMALL -- c\nFROM t'"),
    ("deny", "bq query '-- c\nSELECT SMALL FROM t'"),
    ("deny", "bq query --use_legacy_sql=false \"-- c\nSELECT SMALL FROM t\""),
    ("ask", "bq query 'SELECT BIG FROM t'"),
    ("ask", "bq query 'SELECT OTHER FROM t'"),
    ("ask", "bq query --nodry_run 'SELECT SMALL FROM t'"),
    ("ask", "bq query --dry_run=false 'SELECT SMALL FROM t'"),
    ("ask", "bq query \"SELECT SMALL FROM t WHERE d = '$(date +%F)'\""),
    ("ask", "bq query 'SELECT SMALL FROM t' | head"),
    ("ask", "bq query 'SELECT SMALL FROM t'; echo done"),
    ("ask", "bq query 'SELECT SMALL' && bq query 'SELECT SMALL'"),
    ("ask", "bq query 'SELECT SMALL FROM t\nWHERE x'\necho"),
    ("ask", "bq query 'SELECT SMALL, \"--dry_run\" FROM t' --nodry_run"),
    ("pass", "git commit -m \"fix: bq query guard\n\nbody mentions bq query here\""),
    ("pass", "bq ls"),
    ("pass", "bq show p:d.t"),
    ("pass", "grep -n 'bq query' notes.md"),
    ("pass", "echo 'bq query x'"),
]
# The dry-run must never turn into the real query.
REAL_RUN = "real query ran"


def main():
    bad = 0
    with tempfile.TemporaryDirectory() as d:
        bin_dir = pathlib.Path(d, "bin")
        bin_dir.mkdir()
        fake = bin_dir / "bq"
        fake.write_text(FAKE_BQ)
        fake.chmod(0o755)
        log = pathlib.Path(d, "bq.log")
        env = dict(os.environ, PATH=f"{bin_dir}:{os.environ['PATH']}", BQ_LOG=str(log))
        for want, cmd in CASES:
            log.write_text("")
            payload = {"tool_input": {"command": cmd}, "cwd": d}
            out = subprocess.run(["bash", str(HOOK)], input=json.dumps(payload),
                                 capture_output=True, text=True, env=env).stdout
            got = json.loads(out)["hookSpecificOutput"]["permissionDecision"] if out.strip() else "pass"
            calls = [c for c in log.read_text().split("\0") if c]
            if got != want:
                bad += 1
                print(f"NG want={want} got={got} {cmd!r}")
            elif any("--dry_run" not in c for c in calls):
                bad += 1
                print(f"NG ran bq without --dry_run: {calls} for {cmd!r}")
        if pathlib.Path(d, "out.csv").exists():
            bad += 1
            print("NG the dry-run wrote the redirect target out.csv")
    print(f"{len(CASES) - bad}/{len(CASES)} ok")
    sys.exit(1 if bad else 0)


main()
