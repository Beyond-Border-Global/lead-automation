"""The dashboard wishes US holidays from two days before until the day itself. Runs the page's own function in Node."""
import json, pathlib, re, shutil, subprocess

src = (pathlib.Path(__file__).resolve().parents[1] / "app/static/app.js").read_text(encoding="utf-8")
fn = re.search(r"^function holidayWish.*?^}", src, re.S | re.M).group(0)
CASES = [  # (year, month, day, hour), wish
    ((2026, 12, 22, 23), ""), ((2026, 12, 23, 0), "Merry Christmas"), ((2026, 12, 25, 23), "Merry Christmas"), ((2026, 12, 26, 0), ""),
    ((2026, 12, 29, 12), ""), ((2026, 12, 30, 12), "Happy New Year"), ((2027, 1, 1, 12), "Happy New Year"), ((2027, 1, 2, 12), ""),
    ((2027, 1, 15, 12), ""), ((2027, 1, 16, 12), "Martin Luther King Jr. Day"), ((2027, 1, 18, 12), "Martin Luther King Jr. Day"),
    ((2027, 2, 15, 12), "Presidents' Day"), ((2027, 2, 16, 12), ""), ((2027, 5, 31, 12), "Memorial Day"), ((2027, 5, 28, 12), ""),
    ((2027, 6, 17, 12), "Juneteenth"), ((2027, 7, 4, 12), "Independence Day"), ((2027, 9, 6, 12), "Labor Day"), ((2027, 9, 7, 12), ""),
    ((2027, 10, 11, 12), "Columbus Day"), ((2027, 11, 9, 12), "Veterans Day"), ((2027, 11, 12, 12), ""),
    ((2027, 11, 23, 12), "Thanksgiving"), ((2027, 11, 25, 12), "Thanksgiving"), ((2028, 11, 23, 12), "Thanksgiving"), ((2027, 8, 10, 12), ""),
]
if not shutil.which("node"):
    print("SKIPPED: Node is not installed")
else:
    js = fn + "\nconsole.log(JSON.stringify(%s.map(([y, m, d, h]) => holidayWish(new Date(y, m - 1, d, h)))))" % json.dumps([c for c, _ in CASES])
    for zone in ("America/New_York", "Asia/Kolkata"):
        import os
        out = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", check=True, env={**os.environ, "TZ": zone}).stdout)
        bad = [(c, w, g) for (c, w), g in zip(CASES, out) if (g != "") != bool(w) or (w and (w not in g or not g.endswith(", Beyond Border")))]
        print(f"{'FAIL' if bad else 'PASS'} {len(CASES)} dates, {zone} {bad or ''}")
