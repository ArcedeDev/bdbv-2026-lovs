#!/usr/bin/env python3
"""Run every test file, each in its own process, several at a time.

    python3 tools/run_tests.py              all files, 3 at a time
    python3 tools/run_tests.py --jobs 4     for a machine with four free cores
    python3 tools/run_tests.py test_x ...   only these files

CI and the release check both call this, so a file is never run by one and missed by the other. unittest runs the
files written for it, because it names every failing subtest, and pytest runs the others. A file in which neither
finds a test fails, and so does a unittest file with a loose test function: a test nobody runs looks like cover.
"""
from __future__ import annotations

import argparse
import os
import pathlib
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = pathlib.Path(__file__).resolve().parent.parent
# Longest first, so the last process is not left alone with a long file. A wrong order costs time, never a test.
SLOW_FIRST = (
    "test_vaccine_scenario_release", "test_kenya_escape_fp", "test_kenya_escape_v3", "test_kenya_escape",
    "test_public_health_export", "test_weekly_regeneration", "test_release_gates", "test_snapshot_contract",
    "test_kenya_second_case", "test_public_repo_hygiene", "test_nigeria_conditioned", "test_pins_block8",
)


def test_files(names: list[str]) -> list[pathlib.Path]:
    found = {path.stem: path for path in (ROOT / "tests").glob("test_*.py")}
    missing = [name for name in names if name not in found]
    if missing:
        raise SystemExit(f"no such test file: {', '.join(missing)}")
    order = {name: rank for rank, name in enumerate(SLOW_FIRST)}
    return sorted((found[name] for name in names or found), key=lambda path: (order.get(path.stem, len(order)), path.stem))


def run_file(path: pathlib.Path) -> tuple[pathlib.Path, float, int, int, str]:
    """The file, its seconds, tests run, tests skipped, and its output when it failed."""
    started = time.monotonic()
    commands = {
        "unittest": [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", path.name],
        "pytest": [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(path)],
    }
    for runner, command in commands.items():
        done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        output, failed = done.stdout + done.stderr, bool(done.returncode)
        ran = sum(map(int, re.findall(r"^Ran (\d+) test" if runner == "unittest" else r"(\d+) (?:passed|failed|skipped|error)", output, re.MULTILINE)))
        if ran:
            break
    if not ran:
        failed, output = True, f"{output}\n{path.name}: no test found in this file\n"
    elif runner == "unittest" and re.search(r"^(?:async )?def test_", path.read_text(encoding="utf-8"), re.MULTILINE):
        failed, output = True, f"{output}\n{path.name}: a test function outside a class; unittest does not run it\n"
    skipped = re.search(r"skipped=(\d+)|(\d+) skipped", output)
    return path, time.monotonic() - started, ran, int(skipped[1] or skipped[2]) if skipped else 0, output if failed else ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    # Use the foreground job's reservation on guarded workstations. CI keeps its three lanes.
    parser.add_argument("--jobs", type=int, default=int(os.environ.get("MAC_STORAGE_WORKERS", "3")))
    parser.add_argument("names", nargs="*")
    args = parser.parse_args(argv)
    started, files, failed, ran, skipped, times = time.monotonic(), test_files(args.names), [], 0, 0, []
    with ThreadPoolExecutor(max(1, args.jobs)) as pool:
        for job in as_completed([pool.submit(run_file, path) for path in files]):
            path, seconds, tests, left_out, output = job.result()
            ran, skipped = ran + tests, skipped + left_out
            times.append((seconds, path.stem))
            if output:
                failed.append(path.stem)
                print(f"\n==== {path.name}\n{output}", flush=True)
    slowest = ", ".join(f"{name} {seconds:.0f} s" for seconds, name in sorted(times, reverse=True)[:5])
    print(f"{ran} tests, {skipped} of them skipped, in {len(files)} files, {time.monotonic() - started:.0f} s. Longest: {slowest}")
    if failed:
        print(f"FAILED: {' '.join(sorted(failed))}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
