// US holidays and festivals: the dashboard greeting and a matching look, from two days
// before until the end of the day itself, by the viewer's own date. New Year stays until 5 January.
// To see one early, open the app with ?preview=2027-10-31 (any date).
// Every festival has its own look: see _LOOKS. The colours step outside the brand palette on purpose,
// only while a holiday look is showing. Everything is drawn in the browser: no images, no calls.

// Diwali has no calendar in the browser, so its dates are listed. Add years here.
const DIWALI = ["2026-11-08", "2027-10-29", "2028-10-17", "2029-11-05", "2030-10-26", "2031-11-14", "2032-11-02", "2033-10-22", "2034-11-10", "2035-10-30"];

function _easter(y) {   // Western Easter Sunday
  const a = y % 19, b = Math.floor(y / 100), c = y % 100, h = (19 * a + b - Math.floor(b / 4) - Math.floor((b - Math.floor((b + 8) / 25) + 1) / 3) + 15) % 30;
  const l = (32 + 2 * (b % 4) + 2 * Math.floor(c / 4) - h - (c % 4)) % 7, m = Math.floor((a + 11 * h + 22 * l) / 451), n = h + l - 7 * m + 114;
  return new Date(y, Math.floor(n / 31) - 1, (n % 31) + 1);
}
function _inCalendar(d, calendar, month) {   // "month/day" of this date in another calendar
  const p = new Intl.DateTimeFormat("en-u-ca-" + calendar, { month, day: "numeric" }).formatToParts(d);
  return p.find((x) => x.type === "month").value + "/" + p.find((x) => x.type === "day").value;
}
// [greeting, look] for every holiday on this date, the most widely kept first. "" = no decoration: a day of remembrance.
function holidaysOn(d) {
  const y = d.getFullYear(), m = d.getMonth() + 1, day = d.getDate(), wd = d.getDay(), week = Math.ceil(day / 7), out = [];
  const on = (hit, wish, look) => { if (hit) out.push([wish, look]); };
  const date = (mm, dd) => m === mm && day === dd, nth = (mm, w, n) => m === mm && wd === w && week === n;   // w: 0 = Sunday
  const e = _easter(y), fromEaster = Math.round((Date.UTC(y, m - 1, day) - Date.UTC(y, e.getMonth(), e.getDate())) / 864e5);
  on(date(1, 1), "Happy New Year", "newyear");
  on(date(12, 25), "Merry Christmas", "christmas");
  on(nth(11, 4, 4), "Happy Thanksgiving", "thanksgiving");
  on(date(7, 4), "Happy Independence Day", "july4");
  on(fromEaster === 0, "Happy Easter", "easter");
  on(date(10, 31), "Happy Halloween", "halloween");
  on(date(2, 14), "Happy Valentine's Day", "valentine");
  on(nth(5, 0, 2), "Happy Mother's Day", "mothers");
  on(nth(6, 0, 3), "Happy Father's Day", "fathers");
  on(nth(1, 1, 3), "Wishing you a meaningful Martin Luther King Jr. Day", "");
  on(nth(2, 1, 3), "Happy Presidents' Day", "presidents");
  on(m === 5 && wd === 1 && day > 24, "Wishing you a peaceful Memorial Day", "");
  on(date(6, 19), "Happy Juneteenth", "juneteenth");
  on(nth(9, 1, 1), "Happy Labor Day", "labor");
  on(nth(10, 1, 2), "Happy Columbus Day and Indigenous Peoples' Day", "columbus");
  on(date(11, 11), "Wishing you a meaningful Veterans Day", "");
  on(date(9, 11), "Remembering September 11", "");
  on(date(3, 17), "Happy St. Patrick's Day", "patrick");
  on(date(5, 5), "Happy Cinco de Mayo", "cinco");
  on(date(2, 2), "Happy Groundhog Day", "groundhog");
  on(date(3, 8), "Happy International Women's Day", "women");
  on(date(4, 22), "Happy Earth Day", "earth");
  on(date(6, 14), "Happy Flag Day", "flag");
  on(date(12, 7), "Remembering Pearl Harbor", "");
  on(date(12, 26), "Happy Kwanzaa", "kwanzaa");
  on(fromEaster === -47, "Happy Mardi Gras", "mardigras");
  try {   // these move with other calendars, which the browser knows
    const heb = _inCalendar(d, "hebrew", "long"), isl = _inCalendar(d, "islamic-umalqura", "numeric");
    on(heb === "Kislev/25", "Happy Hanukkah", "hanukkah");
    on(heb === "Nisan/15", "Happy Passover", "passover");
    on(heb === "Tishri/1", "Happy Rosh Hashanah", "rosh");
    on(heb === "Tishri/10", "Wishing you a meaningful Yom Kippur", "");
    on(isl === "9/1", "Ramadan Mubarak", "ramadan");
    on(isl === "10/1", "Eid Mubarak", "eid");
    on(isl === "12/10", "Eid al-Adha Mubarak", "eidadha");
    on(_inCalendar(d, "chinese", "numeric") === "1/1", "Happy Lunar New Year", "lunar");
    on(_inCalendar(d, "persian", "numeric") === "1/1", "Happy Nowruz", "nowruz");
  } catch { /* an old browser: only these are missed */ }
  on(DIWALI.includes(`${y}-${String(m).padStart(2, "0")}-${String(day).padStart(2, "0")}`), "Happy Diwali", "diwali");
  return out;
}
// The nearest holiday from today to two days ahead: { wish, look }, or null. Two happy ones on one day are wished together.
function holidayNow(now = new Date()) {
  if (now.getMonth() === 0 && now.getDate() <= 5) return { wish: "Happy New Year, Beyond Border", look: "newyear" };
  for (let k = 0; k <= 2; k++) {
    const h = holidaysOn(new Date(now.getFullYear(), now.getMonth(), now.getDate() + k, 12));
    if (!h.length) continue;
    const happy = /^(Happy|Merry)/, two = h[1] && happy.test(h[0][0]) && happy.test(h[1][0]);
    return { wish: (two ? `${h[0][0]} and ${h[1][0]}` : h[0][0]) + ", Beyond Border", look: h[0][1] };
  }
  return null;
}

// ── The look: line drawings on a 24 x 24 grid ───────────────────────────────
const _ART = {
  snow: "M12 2v20M3.3 7l17.4 10M20.7 7L3.3 17M9.5 3.5L12 6l2.5-2.5M9.5 20.5L12 18l2.5 2.5M4 10.5l3.2-1.2L6.6 6M20 13.5l-3.2 1.2.6 3.3M20 10.5l-3.2-1.2.6-3.3M4 13.5l3.2 1.2-.6 3.3",
  tree: "M12 2.5l4.5 6h-2.5l4 5h-3l4 5H5l4-5H6l4-5H7.5zM12 18.5V22",
  star: "M12 2.5l2.9 6.2 6.6.8-4.9 4.6 1.3 6.700L12 17.5l-5.9 3.3 1.3-6.700L2.5 9.5l6.6-.8z",
  burst: "M12 2v5M12 17v5M2 12h5M17 12h5M5 5l3.5 3.5M15.5 15.5L19 19M19 5l-3.5 3.5M8.5 15.5L5 19",
  heart: "M12 20.5C5 15.5 2.5 12 2.5 8.5A4.7 4.7 0 0 1 12 6.5a4.7 4.7 0 0 1 9.5 2c0 3.5-2.5 7-9.5 12z",
  clover: "M12 12C8 12 6 10 7 7.5S11 6 12 9c1-3 4-4 5-1.5S16 12 12 12zM12 12c-3.5-1-6.5 0-6.5 2.5S9 18 12 12zM12 12c3.5-1 6.5 0 6.5 2.5S15 18 12 12zM12 12c0 4 .5 7 2.5 9.5",
  flower: "M12 9.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5zM12 9.5C9 6.5 10 3 12 3s3 3.5 0 6.5M14.5 12c3-3 6.5-2 6.5 0s-3.5 3-6.5 0M12 14.5c3 3 2 6.5 0 6.5s-3-3.5 0-6.5M9.5 12c-3 3-6.5 2-6.5 0s3.5-3 6.5 0",
  egg: "M12 2.5c4 0 7 6 7 11a7 7 0 0 1-14 0c0-5 3-11 7-11zM5.2 12l2.3-2 2.3 2 2.2-2 2.2 2 2.3-2 2.3 2M5.5 16.5h13",
  bat: "M2 9c3-.5 5 0 6.5 2l1.5-1V7l2 1.5L14 7v3l1.5 1c1.5-2 3.5-2.5 6.5-2-1.5 1.5-1.5 3.5-1.5 5-2-1-3.5 0-4 1.5-1.5-.5-3 .5-4.5 2.5-1.5-2-3-3-4.5-2.5C7 14 5.5 13 3.5 14c0-1.5 0-3.5-1.5-5z",
  pumpkin: "M12 7c-1.5-1.5-4-1-6 .5-3.5 3-3 9.5 1 12 1.5 1 3.5 1 5 0 1.5 1 3.5 1 5 0 4-2.5 4.5-9 1-12-2-1.5-4.5-2-6-.5zM12 7c0-2 .5-3.5 2.5-4.5M12 7c-2.5 3-2.5 9.5 0 12.5M12 7c2.5 3 2.5 9.5 0 12.5",
  leaf: "M20 3.5C11 3.5 4.5 7 4.5 13.5c0 2 .8 3.7 2 4.800C14 19 20 13 20 3.5zM3 21.5C6 16 10 12 15 9M9 13.5v-3.5M8.5 15.5H13",
  wheat: "M12 22V8M12 8c-2-2-2-4 0-6 2 2 2 4 0 6zM12 12.5c-3 0-4.5-1.5-4.5-4 3 0 4.5 1.5 4.5 4zM12 12.5c3 0 4.5-1.5 4.5-4-3 0-4.5 1.5-4.5 4zM12 17c-3 0-4.5-1.5-4.5-4 3 0 4.5 1.5 4.5 4zM12 17c3 0 4.5-1.5 4.5-4-3 0-4.5 1.5-4.5 4z",
  flame: "M12 3c3 3.5 3.5 5.5 0 8.5-3.5-3-3-5 0-8.5zM3 13.5h18c-.8 4.5-4.5 7-9 7s-8.2-2.5-9-7zM12 11.5v2",
  lantern: "M12 2v3M8.5 5h7M8.5 19h7M12 19v3M8.5 5C4 8 4 16 8.5 19M15.5 5c4.5 3 4.5 11 0 14M12 5v14",
  moon: "M19.5 15A8.5 8.5 0 1 1 10.5 3.5 7 7 0 0 0 19.5 15zM18 3.5l.8 1.9 2 .2-1.5 1.3.5 2L18 7.9l-1.8 1 .5-2-1.5-1.3 2-.2z",
  glass: "M8 2.500h8l-1 8a3 3 0 0 1-6 0zM12 13.500V21M8.5 21.500h7M8.5 7h7",
  cracker: "M9 8h6v12H9zM9 11h6M9 17h6M12 8c0-3 3-2 3.5-5M17.5 2l1.5-1M18 4l2 .5",
  mask: "M2.5 8c4-2 7-1 9.5 1 2.5-2 5.5-3 9.5-1 .5 6-2 9-5 9-2 0-3.5-1.5-4.5-3-1 1.5-2.5 3-4.5 3-3 0-5.5-3-5-9zM6 11.500c1.5-1 3-.5 4 1-1.5 1-3 .5-4-1zM18 11.500c-1.5-1-3-.5-4 1 1.5 1 3 .5 4-1z",
  fleur: "M12 2c3 3.5 3 7 0 12-3-5-3-8.5 0-12zM11 14C9 9 3 8 3 12c0 2.5 3 3 4 1M13 14c2-5 8-6 8-2 0 2.5-3 3-4 1M7.5 15h9M12 15v7M9 21.500c0-3 .5-4.5 1.5-6.500M15 21.500c0-3-.5-4.5-1.5-6.5",
  hog: "M5 21v-8c0-5 3-8 7-8s7 3 7 8v8M7.5 6.500C5 6 5 3 7.5 3.500L9 5.500M16.5 6.500C19 6 19 3 16.5 3.500L15 5.500M9.5 10v.5M14.5 10v.5M10.5 13h3L12 14.500zM11 15v2h2v-2M2 21.500h20",
  hat: "M6.5 17V4h11v13M2.5 17.500h19v3h-19zM6.5 12.500h11",
  venus: "M12 2.500a5.5 5.5 0 1 0 0 11 5.5 5.5 0 0 0 0-11zM12 13.500V22M8.5 18h7",
  pot: "M4 11h16M5 11c-2 6 0 10 7 10s9-4 7-10M8 11a2 2 0 0 1 4 0M12 11a2 2 0 0 1 4 0M10 7.500a2 2 0 0 1 4 0M7 21l-1 1.500M17 21l1 1.5",
  fish: "M3 12c3-5 9-6 13-1l5-4c-1 3-1 7 0 10l-5-4c-4 5-10 4-13-1zM7 11v.5M10.5 8.500c1 2 1 5 0 7M11 7c.5-2 2.5-2.5 4-2.5",
  cup: "M7 3h10c0 6-1 9-5 9S7 9 7 3zM12 12v7M8 21c0-1.5 2-2 4-2s4 .5 4 2zM7.5 6.500h9",
  matzah: "M4 4h16v16H4zM8 4v16M12 4v16M16 4v16M4 8h16M4 12h16M4 16h16",
  bunny: "M9 10C6 7 5.5 2.5 7.5 2.500S11 6 11 9.500M15 10c3-3 3.5-7.5 1.5-7.500S13 6 13 9.500M12 9.500c-4 0-6.5 2.5-6.5 6s2.5 6 6.5 6 6.5-2.5 6.5-6-2.5-6-6.5-6zM9.5 14v.5M14.5 14v.5M12 16.500v1.500M10 19c1 .7 1.5 0 2-1 .5 1 1 1.7 2 1",
  globe: "M12 2.500a9.5 9.5 0 1 0 0 19 9.5 9.5 0 0 0 0-19zM5 6c3 0 5 1 5 3s-3 2-3 4 2 2 2 5l-1 2.500M21 9c-3-1-5 0-6 2s1 4 3 4l1 3M13 3c-1 2 1 3 3 3",
  maraca: "M14.5 3.500a5 5 0 1 0 5 6 5 5 0 0 0-5-6zM11 11.500L4 21M12.5 12.500L6 21.500M10.5 6.500l7 5M12.5 4.500l7 4",
  papel: "M3 3h18v14l-3 3-3-3-3 3-3-3-3 3-3-3zM8 7l1.5 1.500L8 10 6.5 8.500zM16 7l1.5 1.500L16 10l-1.5-1.500zM12 10l2 2.5-2 2.5-2-2.500z",
  tulip: "M7 4c1.5 0 2.5 1 3 2l2-3 2 3c.5-1 1.5-2 3-2 0 5-1 8.5-5 8.500S7 9 7 4zM12 12.500V22M12 20c-4 0-6-2-6.5-5.5 4 0 6 2 6.5 5.500zM12 20c4 0 6-2 6.5-5.5-4 0-6 2-6.5 5.500z",
  tie: "M9.5 2.500h5L13.5 7h-3zM10.5 7L8 17l4 4.5 4-4.5-2.5-10M9.7 11l4.8 3M8.8 15l4 3.5",
  mug: "M4 7h12v11a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3zM16 10h2.500a2.5 2.5 0 0 1 0 6H16M8 4.500c-1-1 1-1.5 0-3M12 4.500c-1-1 1-1.5 0-3",
  flag: "M4 2v20M4 3.500c5-2 9 2 16 0v10c-7 2-11-2-16 0M4 8.500h7V3.700M11 6c3 .8 5 .8 9 .3M4 10.500c5-1.5 9 1.5 16 0",
  chain: "M9 14l-2.5 2.500a3.5 3.5 0 0 1-5-5L5 8a3.5 3.5 0 0 1 5 0M15 10l2.5-2.500a3.5 3.5 0 0 1 5 5L19 16a3.5 3.5 0 0 1-5 0M11 4l-1-2.500M14.5 4.500l1-2.500M9.5 19.500l-1 2.500M13 20l1 2.5",
  rocket: "M12 2c4 3 4 9 3 13H9C8 11 8 5 12 2zM9 11l-3.5 4 .5 3L9 15M15 11l3.5 4-.5 3-3-3M12 7a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3zM10.5 17l-1 3M13.5 17l1 3M12 17v5",
  gear: "M12 8.500a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7zM10.5 2.500h3l.5 3 2 1 2.7-1.5 2 2.200L19 9.700l.7 2 2.8.8v3l-3 .5-1 1.8 1.2 2.7-2.5 1.5-2-2-2 .5-1.2 2.500h-1.500L9.5 20l-2-.7-2.5 1.5-2-2.3 1.5-2.5-.7-2-2.8-.8v-3l3-.7.8-1.800L3.5 5.200l2.3-2L8.2 5l1.8-.5z",
  hammer: "M4 5c3-2.5 8-2.5 11 0h3V3.500h2.500v7H18V9h-3.500L13 8.500V21.500h-3V8.500C8 8 6 7 4 5z",
  apple: "M12 7c-1.5-1.5-8.5-2-8.5 5.500C3.5 17 6.5 21.5 9 21.500c1.5 0 2-.8 3-.8s1.5.8 3 .8c2.5 0 5.5-4.5 5.5-9C20.5 5 13.5 5.5 12 7zM12 7c0-2 .5-3.5 2-5M13 4.500c2 .5 4-.5 4.5-2.5-2-.5-4 .5-4.5 2.5",
  honey: "M6 8h12l1.5 4v6a3.5 3.5 0 0 1-3.5 3.500H8A3.5 3.5 0 0 1 4.5 18v-6zM7 5h10v3H7zM4.5 12.500c2 0 2 3 3.5 3s1-2 2.5-2 1 4 2.5 4 1-4 2.5-4 1.5 2 4 1",
  ship: "M3 16h18l-3 5H6zM12 16V2M12 3c5 1 7 5 6.5 9.500H12M12 5c-4 1-6 4-6 7.500h6M12 2l4 .8",
  feather: "M20 3C11 3 5 9 5.5 18.500M20 3c0 9-5 14-14.5 13M3 21.500L14.5 9M9 14.500V9.500M8 16h5.500M12 11.500V7",
  rangoli: "M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM12 9c-2-2-2-5 0-7 2 2 2 5 0 7zM12 15c-2 2-2 5 0 7 2-2 2-5 0-7zM9 12c-2-2-5-2-7 0 2 2 5 2 7 0zM15 12c2-2 5-2 7 0-2 2-5 2-7 0zM9.9 9.900C9.5 7 7.5 5 5 5c0 2.5 2 4.5 4.9 4.900zM14.1 9.900C14.5 7 16.5 5 19 5c0 2.5-2 4.5-4.9 4.900zM9.9 14.100C7 14.5 5 16.5 5 19c2.5 0 4.5-2 4.9-4.900zM14.1 14.100c2.9.4 4.9 2.4 4.9 4.9-2.5 0-4.5-2-4.9-4.9",
  turkey: "M12 21c-4 0-6-2.5-6-5.500S9 11 12 11s6 1.5 6 4.5-2 5.5-6 5.500zM6 15.500C1 14 1 8 4 8c-1-4 3-6 5-3 1-4 5-4 6 0 2-3 6-1 5 3 3 0 3 6-2 7.500M12 11V8a1.8 1.8 0 0 1 3.5 0M13.5 8v.3M15.5 9l1.5.5-1.5.8M10 21v1.500M14 21v1.5",
  menorah: "M12 5v15M8 21.500h8M3 8c0 6 4 8 9 8s9-2 9-8M6 8c0 4 3 5 6 5s6-1 6-5M9 8c0 2 1.5 2.5 3 2.500S15 10 15 8M3 6V4M6 6V4M9 6V4M12 4V1.500M15 6V4M18 6V4M21 6V4",
  dreidel: "M12 2v4M6 6h12v9l-6 6.500L6 15zM9 9h5a1 1 0 0 1 1 1v4M10 14v-2.5",
  magen: "M12 2.500l8 14H4zM12 21.500l-8-14h16z",
  mosque: "M5 21v-8c0-4 4-5 7-9 3 4 7 5 7 9v8zM12 4V2M2.5 21.500h19M10 21v-4a2 2 0 0 1 4 0v4M3 21V9l1-1.500L5 9M19 9l1-1.500L21 9v12",
  sheep: "M7 9c0-2.5 3-3.5 4.5-2 1.5-1.5 4-1 4.5.5 2.5 0 4 2 3 4 1 2-.5 4-3 4-1 1.5-3.5 1.5-4.5.5-1.5 1-4 .5-4.5-1M7 9C5 7 2.5 8.5 2.5 11S5 15 7.5 14.5 8.5 10.5 7 9zM5 11v.3M9 16.500V21M12.5 17V21M16 16V21",
  kinara: "M12 20V9M4 11.500V20M6.7 11V20M9.3 10V20M14.7 10V20M17.3 11V20M20 11.500V20M2.5 20.500h19M12 7V4.500M4 9.500V7.500M6.7 9V7M9.3 8V6M14.7 8V6M17.3 9V7M20 9.500V7.5",
  sprout: "M12 21c0-5 0-8 0-11M12 12C7 12 4.5 9 4.5 5c5 0 7.5 3 7.5 7zM12 10c0-4 2.5-6.5 7.5-6.5 0 4-2.5 6.5-7.5 6.500zM5 21.500h14",
  coin: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM9.5 9.500h5v5h-5z",
};
// One look per festival. deep: the menu and the tint of everything else. on: the three colours in the dark theme
// (the first also marks buttons and links), day: the same for the light theme. row: the strip on top. drift + how:
// what moves behind the page. run: what crosses the strip. big: the drawing in the corner.
const _LOOKS = {
  newyear: { deep: "#14184A", on: ["#FFD66B", "#FF7FD1", "#7FE3FF"], day: ["#7A5600", "#B0277F", "#1A6FA8"], row: ["burst", "cracker", "glass"], drift: ["star"], how: "twinkle", run: "rocket", scene: "fireworks" },
  groundhog: { deep: "#3B3A4A", on: ["#D9C2A3", "#A9D3EA", "#FFFFFF"], day: ["#6E4F2A", "#3B7FA3", "#6A6880"], row: ["hog", "snow"], drift: ["dot", "snow"], how: "fall", run: "hog", big: "hog" },
  lunar: { deep: "#6B0F14", on: ["#FFD24A", "#FF8A7A", "#FFF1C2"], day: ["#A8141B", "#A67200", "#D2452F"], row: ["lantern", "coin", "burst"], drift: ["lantern"], how: "rise", run: "lantern", big: "lantern" },
  mardigras: { deep: "#3C1361", on: ["#F6D04D", "#C08BFF", "#5FDC8F"], day: ["#6A1FA8", "#1D7A45", "#A67A00"], row: ["mask", "fleur", "star"], drift: ["dot", "fleur"], how: "fall", run: "mask", big: "mask" },
  valentine: { deep: "#6A0F33", on: ["#FF9DBD", "#FF5C8A", "#FFD3E0"], day: ["#B3205A", "#E0507F", "#7D1C47"], row: ["heart"], drift: ["heart"], how: "rise", run: "heart", big: "heart" },
  presidents: { deep: "#22304A", on: ["#E9DDBF", "#9DB4DB", "#D98C8C"], day: ["#2B4470", "#8C6D2F", "#9A3B3B"], row: ["hat", "star"], drift: ["star"], how: "twinkle", run: "hat", big: "hat" },
  women: { deep: "#4A1A5E", on: ["#E3B3FF", "#FFE27A", "#B6E3A8"], day: ["#7B2C9E", "#8F6B00", "#3F7A3A"], row: ["venus", "flower"], drift: ["flower"], how: "fall", run: "venus", big: "venus" },
  patrick: { deep: "#0B5128", on: ["#7BE39A", "#FFD24A", "#C9F5D6"], day: ["#1C7038", "#9A7000", "#3E9A5C"], row: ["clover", "pot", "coin"], drift: ["clover"], how: "fall", run: "coin", big: "pot" },
  nowruz: { deep: "#0B4F5C", on: ["#7FE7E0", "#FF9FC2", "#FFE08A"], day: ["#0F6E78", "#B8437A", "#8A6A00"], row: ["fish", "sprout", "egg"], drift: ["fish"], how: "fly", run: "fish", big: "fish" },
  passover: { deep: "#1E3A78", on: ["#BFD4FF", "#E0A8C4", "#F2E3B8"], day: ["#2B54A8", "#8A2F5C", "#8C6D2F"], row: ["cup", "matzah", "magen"], drift: ["matzah"], how: "twinkle", big: "cup" },
  easter: { deep: "#51408F", on: ["#D8C9FF", "#FFE58F", "#A8F0C6"], day: ["#6548AB", "#A67A00", "#2F8A5C"], row: ["egg", "bunny", "flower"], drift: ["egg", "flower"], how: "fall", run: "bunny", big: "bunny" },
  earth: { deep: "#0A4A63", on: ["#7FD6F5", "#8BE38F", "#EAF7D2"], day: ["#0E6A8C", "#2F7D32", "#5C7F1B"], row: ["globe", "leaf", "sprout"], drift: ["leaf"], how: "fall", run: "globe", big: "globe" },
  cinco: { deep: "#7A1557", on: ["#FF9ED8", "#5FE3CF", "#FFC24D"], day: ["#A81C78", "#0E7F72", "#A85F00"], row: ["papel", "maraca", "flower"], drift: ["papel", "dot"], how: "fall", run: "maraca", big: "maraca" },
  mothers: { deep: "#7A3550", on: ["#FFC1CF", "#F7E3B5", "#BFE3B8"], day: ["#A23E62", "#9A7430", "#4C8248"], row: ["tulip", "heart", "flower"], drift: ["tulip"], how: "rise", run: "flower", big: "tulip" },
  fathers: { deep: "#2F3B45", on: ["#F2B66B", "#9CC4DE", "#E3E8EC"], day: ["#8A5312", "#2F6E94", "#55636E"], row: ["tie", "mug", "star"], drift: ["mug", "star"], how: "twinkle", run: "mug", big: "tie" },
  flag: { deep: "#8A1C28", on: ["#FFFFFF", "#FFA3A8", "#9CC2FF"], day: ["#A81C2B", "#2B5BB0", "#7387A8"], row: ["flag", "star"], drift: ["star"], how: "fall", run: "flag", big: "flag" },
  juneteenth: { deep: "#1D1D1F", on: ["#FF8C82", "#6FD98A", "#FFD24A"], day: ["#B3261E", "#1E7A3A", "#8A6A00"], row: ["burst", "star", "chain"], drift: ["burst"], how: "rise", run: "star", big: "chain" },
  july4: { deep: "#123172", on: ["#9CC2FF", "#FF8580", "#FFFFFF"], day: ["#1F4FA8", "#B3261E", "#7387A8"], row: ["star", "rocket", "flag"], drift: ["star"], how: "twinkle", run: "rocket", scene: "fireworks" },
  labor: { deep: "#26415A", on: ["#FFC14D", "#8FC1E8", "#D5DEE6"], day: ["#8A5A00", "#23608F", "#5B6B78"], row: ["gear", "hammer"], drift: ["gear"], how: "spin", run: "gear", big: "hammer" },
  rosh: { deep: "#5E2A12", on: ["#FFC94D", "#FF9A7A", "#B9E08A"], day: ["#8F5200", "#B0331E", "#4F7F1F"], row: ["apple", "honey"], drift: ["apple"], how: "fall", run: "apple", big: "honey" },
  columbus: { deep: "#13505B", on: ["#F0B48A", "#8FD9E0", "#F3E3C3"], day: ["#96481C", "#13707E", "#8C6D2F"], row: ["ship", "feather"], drift: ["feather"], how: "fall", run: "ship", big: "ship" },
  diwali: { deep: "#54185E", on: ["#FFCB52", "#FF8AC2", "#FF9F5C"], day: ["#8F5000", "#A8287C", "#B0492A"], row: ["flame", "rangoli"], drift: ["rangoli", "flame"], how: "twinkle", run: "flame", big: "flame" },
  halloween: { deep: "#2A1640", on: ["#FF9A3D", "#B58BEE", "#FFE08A"], day: ["#A34400", "#6B3FA0", "#8A5A00"], row: ["pumpkin", "bat", "moon"], drift: ["bat"], how: "fly", run: "jack", scene: "pumpkin" },
  thanksgiving: { deep: "#5A3212", on: ["#FFB968", "#E8855A", "#E8D06B"], day: ["#8F4A0B", "#A83E1C", "#7A6200"], row: ["turkey", "leaf", "wheat"], drift: ["leaf"], how: "fall", run: "turkey", big: "turkey" },
  hanukkah: { deep: "#0F3D8C", on: ["#A9CFFF", "#FFFFFF", "#FFE08A"], day: ["#1B56B8", "#6C8FC4", "#8A6A00"], row: ["menorah", "dreidel", "magen"], drift: ["dreidel", "magen"], how: "fall", run: "dreidel", big: "menorah" },
  ramadan: { deep: "#0B2F45", on: ["#F3D27A", "#8FC9E8", "#FFFFFF"], day: ["#7A5C00", "#14648C", "#5B7F94"], row: ["moon", "mosque", "star"], drift: ["star"], how: "twinkle", big: "mosque" },
  eid: { deep: "#0E5248", on: ["#86E8CF", "#FFE08A", "#FFFFFF"], day: ["#0F6B5C", "#8A6A00", "#4C8F88"], row: ["moon", "lantern"], drift: ["lantern", "star"], how: "rise", run: "lantern", big: "moon" },
  eidadha: { deep: "#4F4424", on: ["#F2DDA0", "#A9D6C4", "#FFFFFF"], day: ["#6E5712", "#2B7A66", "#7F7550"], row: ["sheep", "moon"], drift: ["moon"], how: "twinkle", big: "sheep" },
  christmas: { deep: "#14452F", nav: "#FFC2BB", button: "#1E7A46", on: ["#FF8A80", "#6FD39A", "#FFFFFF"], day: ["#B3261E", "#1E7A46", "#7FA8B8"], row: ["star", "tree", "snow"], drift: ["dot", "dot", "snow"], how: "fall", scene: "tree" },
  kwanzaa: { deep: "#14361F", on: ["#8FE08A", "#FF7A70", "#FFD24A"], day: ["#2B7A2B", "#B3261E", "#8A6A00"], row: ["kinara", "flame", "wheat"], drift: ["flame"], how: "rise", big: "kinara" },
};
// The colours of a look as page styles: the dark theme, the menu (dark in both themes), the light theme.
function _mix(a, b, k) { const h = (c, i) => parseInt(c.slice(i, i + 2), 16); return "#" + [1, 3, 5].map((i) => Math.round(h(a, i) * (1 - k) + h(b, i) * k).toString(16).padStart(2, "0")).join(""); }
function _styles(L) {
  const D = L.deep, W = "#FFFFFF", K = "#050506", [a, a2, a3] = L.on, [l, l2, l3] = L.day, nav = L.nav || _mix(a, W, 0.35), ink = _mix(D, K, 0.6);
  return `[data-theme="dark"][data-festive]{--bg:${_mix(D, K, 0.82)};--panel:${_mix(D, K, 0.62)};--panel-2:${_mix(D, K, 0.45)};--border:${_mix(D, W, 0.08)};--track:${_mix(D, W, 0.08)};--chip:${_mix(D, K, 0.25)};--accent:${a};--accent-2:${a2};--rule:${a};--primary-bg:${L.button || a};--primary-fg:${L.button ? W : ink};--muted:#C3CBC8;--faint:#AEB9B5;--f1:${a};--f2:${a2};--f3:${a3}}
[data-festive] .sidebar{--bg:${D};--panel:${_mix(D, W, 0.05)};--panel-2:${_mix(D, W, 0.1)};--border:${_mix(D, W, 0.2)};--chip:${_mix(D, W, 0.13)};--accent:${nav};--rule:${nav};--primary-fg:${ink};--muted:#D9E0DD;--faint:#CDD6D2}
[data-theme="light"][data-festive]{--bg:${_mix(D, W, 0.93)};--panel-2:${_mix(D, W, 0.965)};--border:${_mix(D, W, 0.8)};--track:${_mix(D, W, 0.8)};--chip:${_mix(D, W, 0.92)};--head:${D};--accent:${l};--accent-2:${l2};--rule:${l};--primary-bg:${L.button || l};--f1:${l};--f2:${l2};--f3:${l3}}`;
}
const _draw24 = (n) => n === "dot" ? '<b class="dot"></b>' : `<svg viewBox="0 0 24 24"><path d="${_ART[n]}"/></svg>`;
const _JACK = `<svg class="jack" viewBox="0 0 120 110"><path d="M60 24C58 12 64 5 74 3l3 7c-6 1-9 6-8 14z" fill="#3E6B2E"/><g fill="#E8730C" stroke="#8F3F00" stroke-width="2"><ellipse cx="28" cy="64" rx="24" ry="36"/><ellipse cx="92" cy="64" rx="24" ry="36"/><ellipse cx="44" cy="64" rx="24" ry="40"/><ellipse cx="76" cy="64" rx="24" ry="40"/><ellipse cx="60" cy="64" rx="22" ry="41"/></g><g class="glow" fill="#FFD94A"><path d="M30 46l24 10-20 6zM90 46L66 56l20 6zM60 60l6 10H54z"/><path d="M22 74l10 5 6-5 7 8 8-5 7 7 7-7 8 5 7-8 6 5 10-5c-5 17-20 26-38 26S27 91 22 74z"/></g></svg>`;
const _GHOST = `<svg class="ghost" viewBox="0 0 60 74"><path d="M30 3C14 3 6 15 6 32v38l9-7 7 8 8-8 8 8 7-8 9 7V32C54 15 46 3 30 3z" fill="#F1ECF7"/><g fill="#160D1F"><ellipse cx="22" cy="30" rx="5" ry="7"/><ellipse cx="39" cy="30" rx="5" ry="7"/><ellipse cx="30.5" cy="46" rx="5" ry="8"/></g></svg>`;
const _WEB = `<svg class="web" viewBox="0 0 200 200"><path d="M200 0L0 20M200 0L40 90M200 0L110 160M200 0L180 200M140 6q0 20 12 21q0 18 14 21q4 14 28 15M95 10q2 34 26 34q2 32 32 36q6 24 41 24M50 15q4 48 40 47q4 46 50 51q10 34 52 34"/></svg>`;
const _TREE = `<svg class="xtree" viewBox="0 0 200 250"><rect x="88" y="212" width="24" height="30" fill="#6B4423"/><g fill="#1E7A46" stroke="#0F5A30" stroke-width="2"><path d="M100 116l72 98H28z"/><path d="M100 70l58 84H42z"/><path d="M100 26l44 70H56z"/></g><g fill="none" stroke="#FFFFFF" stroke-width="4" stroke-linecap="round" opacity=".85"><path d="M68 82q30 18 62 0M56 138q42 22 90 0M44 196q54 24 114 0"/></g><path d="M100 4l6 13 14 1-10 10 3 14-13-7-13 7 3-14-10-10 14-1z" fill="#FFD24A"/><g class="bulbs">${[[84, 66], [112, 72], [74, 116], [104, 112], [128, 120], [62, 168], [92, 164], [122, 170], [146, 180], [78, 200], [112, 204]].map(([x, y], i) => `<circle cx="${x}" cy="${y}" r="5.5" fill="${["#E53935", "#FFFFFF", "#FFD24A"][i % 3]}" style="animation-delay:${i * -0.37}s"/>`).join("")}</g><g transform="translate(16 214)"><rect width="34" height="26" fill="#D32F2F"/><path d="M17 0v26M0 9h34" stroke="#FFF" stroke-width="4"/></g><g transform="translate(148 220)"><rect width="30" height="20" fill="#FFFFFF"/><path d="M15 0v20M0 7h30" stroke="#2E7D32" stroke-width="4"/></g></svg>`;
// Fireworks: each shell climbs, then opens into three rings of sparks. Below them a string of firecrackers pops.
const _SHELL = `<svg viewBox="-100 -100 200 200">${[[92, 24], [62, 16], [34, 10]].map(([r, n], j) => `<g class="ring r${j}">${Array.from({ length: n }, (_, i) => { const w = (i / n + j * 0.02) * 2 * Math.PI, c = Math.cos(w), s = Math.sin(w); return `<path d="M${(c * r * 0.55).toFixed(1)} ${(s * r * 0.55).toFixed(1)}L${(c * r).toFixed(1)} ${(s * r).toFixed(1)}"/>`; }).join("")}</g>`).join("")}</svg>`;
function _fireworks() {
  const at = [[34, 40, 280], [80, 24, 320], [62, 17, 220], [93, 54, 300], [30, 72, 300], [64, 50, 260], [44, 90, 280], [66, 86, 340], [84, 82, 240]];   // clear of the menu and the page title
  const shells = at.map(([x, y, s], i) => `<div class="shell c${i % 3}" style="left:${x}%;top:${y}%;--s:${s}px;--t:${(4.6 + (i % 4) * 0.7).toFixed(1)}s;--w:-${(i * 1.7).toFixed(1)}s"><b></b>${_SHELL}</div>`).join("");
  const string = Array.from({ length: 9 }, (_, i) => `<i class="pop" style="animation-delay:${(i * 0.32).toFixed(2)}s"><b style="animation-delay:${(i * 0.32).toFixed(2)}s"></b></i>`).join("");
  return shells + `<div class="crackers">${string}</div>`;
}
// What moves behind the page. Spread evenly, never random, so it looks the same on every page.
function _scene(look) {
  const L = _LOOKS[look], n = L.how === "fly" ? 7 : look === "christmas" ? 44 : L.how === "twinkle" ? 22 : L.how === "spin" ? 14 : 18;
  let h = ""; for (let i = 0; i < n; i++) {
    const x = (i * 75.49 + 7) % 100, y = (i * 56.98 + 11) % 100, size = L.how === "fly" ? 30 + (i % 3) * 16 : 12 + (i % 4) * 6, secs = L.how === "twinkle" ? 3 + (i % 5) : L.how === "spin" ? 16 + (i % 5) * 4 : L.how === "fly" ? 20 + (i % 4) * 7 : 13 + (i % 6) * 3;
    h += `<i class="${L.how}" style="left:${x.toFixed(1)}%;top:${y.toFixed(1)}%;--y:${y.toFixed(1)}vh;--size:${size}px;animation-duration:${secs}s;animation-delay:-${((i * 7.3) % secs).toFixed(1)}s">${_draw24(L.drift[i % L.drift.length])}</i>`;
  }
  if (L.big) h += `<div class="corner"><div class="big">${_draw24(L.big)}</div></div>`;
  if (L.scene === "fireworks") h += _fireworks();
  if (L.scene === "tree") h += `<div class="peek">${_TREE}</div><div class="corner">${_TREE}</div>`;   // a small one in view on every page
  if (L.scene === "pumpkin") h += `${_WEB}<div class="eyes" style="left:30%;top:64%"></div><div class="eyes" style="left:62%;top:88%;animation-delay:-3s"></div><div class="eyes" style="left:88%;top:38%;animation-delay:-5s"></div><div class="corner">${_GHOST}${_JACK}</div>`;
  return h;
}

function festiveDate() {
  const p = new URLSearchParams(location.search).get("preview");
  return /^\d{4}-\d\d-\d\d$/.test(p || "") ? new Date(p + "T12:00") : new Date();
}
let _festiveOff = false;   // ✕ hides the look until the page is loaded again
// Puts the look on the page (or takes it off) and returns the greeting, or "".
function applyFestive() {
  const h = holidayNow(festiveDate()), root = document.documentElement, box = document.getElementById("festive");
  const look = h && !_festiveOff ? h.look : "";
  if ((root.dataset.festive || "") !== look) {
    const back = document.getElementById("festBack");
    if (look) root.dataset.festive = look; else delete root.dataset.festive;
    let css = document.getElementById("festStyle");
    if (!css) { css = document.createElement("style"); css.id = "festStyle"; document.head.append(css); }
    css.textContent = look ? _styles(_LOOKS[look]) : "";
    box.hidden = back.hidden = !look; box.innerHTML = back.innerHTML = "";
    if (look) {
      const art = _LOOKS[look].row;
      box.innerHTML = `<div class="fest-row" aria-hidden="true">${Array.from({ length: 24 }, (_, i) => `<i>${_draw24(art[i % art.length])}</i>`).join("")}</div>${_LOOKS[look].run ? `<div class="roller" aria-hidden="true">${_LOOKS[look].run === "jack" ? _JACK : `<span>${_draw24(_LOOKS[look].run)}</span>`}</div>` : ""}<button type="button" title="Hide until you reload the page" aria-label="Hide the decoration until you reload the page">✕</button>`;
      back.innerHTML = _scene(look);
      box.querySelector("button").onclick = () => { _festiveOff = true; applyFestive(); };
    }
    window.dispatchEvent(new Event("festive"));   // app.js redraws the charts in the new colours
  }
  return h ? h.wish : "";
}
