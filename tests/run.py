"""Run every check_*.py on its own (each stubs the services it needs) and fail on
the first FAIL line or crash.   python tests/run.py"""
import pathlib
import subprocess
import sys

bad = []
for f in sorted(pathlib.Path(__file__).parent.glob("check_*.py")):
    r = subprocess.run([sys.executable, str(f)], capture_output=True, text=True)
    print(f"== {f.name}\n{r.stdout}{r.stderr}")
    if r.returncode or "FAIL " in r.stdout:
        bad.append(f.name)
sys.exit(f"Failed: {', '.join(bad)}" if bad else 0)
