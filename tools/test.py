"""Run every test, split over a few processes. Usage: python tools/test.py [processes]"""
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def names(suite):
    for x in suite:
        yield from names(x) if isinstance(x, unittest.TestSuite) else [x.id()]


if __name__ == "__main__":
    parts = int((sys.argv[1:] or [3])[0])
    sys.path.insert(0, str(ROOT))
    every = list(names(unittest.defaultTestLoader.discover(str(ROOT / "tests"), top_level_dir=str(ROOT))))
    if any("_FailedTest" in x for x in every):
        sys.exit(f"could not load the tests: {every}")
    classes = sorted({x.rsplit(".", 1)[0] for x in every})  # one class stays together, so its setup runs once
    runs = [subprocess.Popen([sys.executable, "-W", "ignore", "-m", "unittest", *classes[k::parts]], cwd=ROOT, stdin=subprocess.DEVNULL,
                             stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True) for k in range(parts)]
    said = [r.communicate()[1] for r in runs]
    ran = sum(int(line.split()[1]) for text in said for line in text.splitlines() if line.startswith("Ran "))
    for run, text in zip(runs, said):
        if run.returncode:
            print(text)
    good = ran == len(every) and not any(r.returncode for r in runs)
    print(f"{ran} of {len(every)} tests ran, {'all passed' if good else 'NOT all passed'}")
    sys.exit(not good)
