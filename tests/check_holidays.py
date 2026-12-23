"""Holiday greetings show from two days before until the day itself. Runs the page's own code in Node."""
import json, os, pathlib, shutil, subprocess

src = (pathlib.Path(__file__).resolve().parents[1] / "app/static/festive.js").read_text(encoding="utf-8")
C = [  # date, words in the greeting ("" = no holiday), look
    ("2026-12-22", "", ""), ("2026-12-23", "Merry Christmas", "christmas"), ("2026-12-25", "Merry Christmas", "christmas"), ("2026-12-26", "Kwanzaa", "kwanzaa"),
    ("2026-12-27", "", ""), ("2026-12-29", "", ""), ("2026-12-30", "New Year", "newyear"), ("2027-01-01", "New Year", "newyear"), ("2027-01-02", "New Year", "newyear"), ("2027-01-05", "New Year", "newyear"), ("2027-01-06", "", ""),
    ("2027-01-18", "Luther King", ""), ("2027-02-02", "Groundhog", "groundhog"), ("2027-02-06", "Lunar New Year", "lunar"), ("2027-02-09", "Mardi Gras", "mardigras"),
    ("2027-02-12", "Valentine", "valentine"), ("2027-02-15", "Presidents", "presidents"), ("2027-03-08", "Women", "women"), ("2027-03-17", "Patrick", "patrick"),
    ("2027-03-21", "Nowruz", "nowruz"), ("2027-03-26", "Easter", "easter"), ("2027-03-28", "Easter", "easter"), ("2027-03-29", "", ""), ("2028-04-16", "Easter", "easter"),
    ("2027-04-22", "Earth Day and Happy Passover", "earth"), ("2027-05-05", "Cinco de Mayo", "cinco"), ("2027-05-09", "Mother", "mothers"), ("2027-05-31", "Memorial", ""),
    ("2027-06-14", "Flag Day", "flag"), ("2027-06-19", "Juneteenth", "juneteenth"), ("2027-06-20", "Father", "fathers"), ("2027-07-04", "Independence", "july4"),
    ("2027-08-10", "", ""), ("2027-09-06", "Labor Day", "labor"), ("2027-09-11", "September 11", ""), ("2027-10-02", "Rosh Hashanah", "rosh"),
    ("2027-10-11", "Columbus", "columbus"), ("2026-09-21", "Yom Kippur", ""), ("2027-10-29", "Diwali", "diwali"), ("2027-10-30", "Halloween", "halloween"),
    ("2027-10-31", "Halloween", "halloween"), ("2027-11-01", "", ""), ("2026-11-08", "Diwali", "diwali"), ("2027-11-11", "Veterans", ""), ("2027-11-25", "Thanksgiving", "thanksgiving"),
    ("2026-12-05", "Hanukkah", "hanukkah"), ("2027-12-25", "Merry Christmas and Happy Hanukkah", "christmas"), ("2027-12-07", "Pearl Harbor", ""),
]
MOVING = {"Ramadan": "2027-02-08", "Eid Mubarak": "2027-03-09", "Eid al-Adha": "2027-05-16"}   # a day either way, by moon sighting
if not shutil.which("node"):
    print("SKIPPED: Node is not installed")
else:
    js = src + """
const at = (s, h) => { const [y, m, d] = s.split("-").map(Number); return holidayNow(new Date(y, m - 1, d, h)); };
const days = {}; for (let d = new Date(2027, 0, 1, 12); d.getFullYear() < 2028; d.setDate(d.getDate() + 1)) for (const [w] of holidaysOn(d)) days[w] = Math.round(Date.UTC(2027, d.getMonth(), d.getDate()) / 864e5);
const moon = DIWALI.map((s) => { const [y, m, d] = s.split("-").map(Number); return Number(_inCalendar(new Date(y, m - 1, d, 12), "chinese", "numeric").split("/")[1]); });
const looks = new Set(); for (let i = 0; i < 366 * 3; i++) for (const [, l] of holidaysOn(new Date(2026, 0, 1 + i, 12))) looks.add(l);
function _shared() {   // no two festivals may have the same look, or the same colours and drawings
  const by = {}, bad = []; for (let i = 0; i < 366 * 3; i++) for (const [w, l] of holidaysOn(new Date(2026, 0, 1 + i, 12))) if (l) (by[l] = by[l] || new Set()).add(w);
  for (const l in by) if (by[l].size > 1) bad.push(l + ": " + [...by[l]]);
  for (const f of ["deep", "row"]) { const s = Object.values(_LOOKS).map((x) => String(x[f])); if (new Set(s).size !== s.length) bad.push("same " + f); }
  if (Object.keys(by).length !== Object.keys(_LOOKS).length) bad.push("unused look"); return bad;
}
console.log(JSON.stringify({ got: %s.map((s) => [at(s, 0), at(s, 23)]), days, moon, badLooks: [...looks].filter((l) => l && (!_LOOKS[l] || ![..._LOOKS[l].row, ..._LOOKS[l].drift, _LOOKS[l].run, _LOOKS[l].big].every((n) => !n || n === "dot" || n === "jack" || _ART[n]))), shared: _shared() }));""" % json.dumps([c[0] for c in C])
    import datetime
    for zone in ("America/New_York", "Asia/Kolkata"):
        r = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", check=True, env={**os.environ, "TZ": zone}).stdout)
        bad = [(day, words, got) for (day, words, look), pair in zip(C, r["got"]) for got in pair
               if ((got or {}).get("wish", "") == "") != (words == "") or (words and (words not in got["wish"] or got["look"] != look or not got["wish"].endswith(", Beyond Border") or "!" in got["wish"]))]
        print(f"{'FAIL' if bad else 'PASS'} {len(C)} dates, {zone} {bad or ''}")
    epoch = datetime.date(1970, 1, 1)
    off = {k: next((v for w, v in r["days"].items() if w.startswith(k)), -99) - (datetime.date.fromisoformat(s) - epoch).days for k, s in MOVING.items()}
    print(f"{'PASS' if all(abs(v) <= 1 for v in off.values()) else 'FAIL'} moon-sighting holidays {off}")
    print(f"{'PASS' if all(m >= 28 or m <= 1 for m in r['moon']) else 'FAIL'} every listed Diwali is at a new moon {r['moon']}")
    print(f"{'FAIL' if r['badLooks'] else 'PASS'} every look has its drawings {r['badLooks']}; {len(r['days'])} holidays in 2027")
    print(f"{'FAIL' if r['shared'] else 'PASS'} every festival has a look of its own {r['shared']}")
