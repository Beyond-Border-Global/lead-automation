// US holidays and festivals: the dashboard greeting and a matching look, from two days
// before until the end of the day itself, by the viewer's own date.
// To see one early, open the app with ?preview=2027-10-31 (any date).
// Colours are in styles.css ("Festive looks"). They step outside the brand palette on purpose,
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
  on(nth(11, 4, 4), "Happy Thanksgiving", "harvest");
  on(date(7, 4), "Happy Independence Day", "stars");
  on(fromEaster === 0, "Happy Easter", "spring");
  on(date(10, 31), "Happy Halloween", "halloween");
  on(date(2, 14), "Happy Valentine's Day", "hearts");
  on(nth(5, 0, 2), "Happy Mother's Day", "hearts");
  on(nth(6, 0, 3), "Happy Father's Day", "stars");
  on(nth(1, 1, 3), "Wishing you a meaningful Martin Luther King Jr. Day", "");
  on(nth(2, 1, 3), "Happy Presidents' Day", "stars");
  on(m === 5 && wd === 1 && day > 24, "Wishing you a peaceful Memorial Day", "");
  on(date(6, 19), "Happy Juneteenth", "stars");
  on(nth(9, 1, 1), "Happy Labor Day", "stars");
  on(nth(10, 1, 2), "Happy Columbus Day and Indigenous Peoples' Day", "harvest");
  on(date(11, 11), "Wishing you a meaningful Veterans Day", "");
  on(date(9, 11), "Remembering September 11", "");
  on(date(3, 17), "Happy St. Patrick's Day", "clover");
  on(date(5, 5), "Happy Cinco de Mayo", "spring");
  on(date(2, 2), "Happy Groundhog Day", "winter");
  on(date(3, 8), "Happy International Women's Day", "hearts");
  on(date(4, 22), "Happy Earth Day", "clover");
  on(date(6, 14), "Happy Flag Day", "stars");
  on(date(12, 7), "Remembering Pearl Harbor", "");
  on(date(12, 26), "Happy Kwanzaa", "lights");
  on(fromEaster === -47, "Happy Mardi Gras", "newyear");
  try {   // these move with other calendars, which the browser knows
    const heb = _inCalendar(d, "hebrew", "long"), isl = _inCalendar(d, "islamic-umalqura", "numeric");
    on(heb === "Kislev/25", "Happy Hanukkah", "lights");
    on(heb === "Nisan/15", "Happy Passover", "spring");
    on(heb === "Tishri/1", "Happy Rosh Hashanah", "lights");
    on(heb === "Tishri/10", "Wishing you a meaningful Yom Kippur", "");
    on(isl === "9/1", "Ramadan Mubarak", "moon");
    on(isl === "10/1", "Eid Mubarak", "moon");
    on(isl === "12/10", "Eid al-Adha Mubarak", "moon");
    on(_inCalendar(d, "chinese", "numeric") === "1/1", "Happy Lunar New Year", "lights");
    on(_inCalendar(d, "persian", "numeric") === "1/1", "Happy Nowruz", "spring");
  } catch { /* an old browser: only these are missed */ }
  on(DIWALI.includes(`${y}-${String(m).padStart(2, "0")}-${String(day).padStart(2, "0")}`), "Happy Diwali", "lights");
  return out;
}
// The nearest holiday from today to two days ahead: { wish, look }, or null. Two happy ones on one day are wished together.
function holidayNow(now = new Date()) {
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
  star: "M12 2.5l2.9 6.2 6.600.8-4.9 4.600 1.300 6.700L12 17.5l-5.9 3.300 1.300-6.700L2.5 9.5l6.600-.8z",
  burst: "M12 2v5M12 17v5M2 12h5M17 12h5M5 5l3.5 3.5M15.5 15.5L19 19M19 5l-3.5 3.5M8.5 15.5L5 19",
  heart: "M12 20.5C5 15.5 2.5 12 2.5 8.5A4.700 4.700 0 0 1 12 6.5a4.700 4.700 0 0 1 9.5 2c0 3.5-2.5 7-9.5 12z",
  clover: "M12 12C8 12 6 10 7 7.5S11 6 12 9c1-3 4-4 5-1.5S16 12 12 12zM12 12c-3.5-1-6.5 0-6.5 2.5S9 18 12 12zM12 12c3.5-1 6.5 0 6.5 2.5S15 18 12 12zM12 12c0 4 .5 7 2.5 9.5",
  flower: "M12 9.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5zM12 9.5C9 6.5 10 3 12 3s3 3.5 0 6.5M14.5 12c3-3 6.5-2 6.5 0s-3.5 3-6.5 0M12 14.5c3 3 2 6.5 0 6.5s-3-3.5 0-6.5M9.5 12c-3 3-6.5 2-6.5 0s3.5-3 6.5 0",
  egg: "M12 2.5c4 0 7 6 7 11a7 7 0 0 1-14 0c0-5 3-11 7-11zM5.2 12l2.300-2 2.300 2 2.2-2 2.2 2 2.300-2 2.300 2M5.5 16.5h13",
  bat: "M2 9c3-.5 5 0 6.5 2l1.5-1V7l2 1.5L14 7v3l1.5 1c1.5-2 3.5-2.5 6.5-2-1.5 1.5-1.5 3.5-1.5 5-2-1-3.5 0-4 1.5-1.5-.5-3 .5-4.5 2.5-1.5-2-3-3-4.5-2.5C7 14 5.5 13 3.5 14c0-1.5 0-3.5-1.5-5z",
  pumpkin: "M12 7c-1.5-1.5-4-1-6 .5-3.5 3-3 9.5 1 12 1.5 1 3.5 1 5 0 1.5 1 3.5 1 5 0 4-2.5 4.5-9 1-12-2-1.5-4.5-2-6-.5zM12 7c0-2 .5-3.5 2.5-4.5M12 7c-2.5 3-2.5 9.5 0 12.5M12 7c2.5 3 2.5 9.5 0 12.5",
  leaf: "M20 3.5C11 3.5 4.5 7 4.5 13.5c0 2 .8 3.700 2 4.800C14 19 20 13 20 3.5zM3 21.5C6 16 10 12 15 9M9 13.5v-3.5M8.5 15.5H13",
  wheat: "M12 22V8M12 8c-2-2-2-4 0-6 2 2 2 4 0 6zM12 12.5c-3 0-4.5-1.5-4.5-4 3 0 4.5 1.5 4.5 4zM12 12.5c3 0 4.5-1.5 4.5-4-3 0-4.5 1.5-4.5 4zM12 17c-3 0-4.5-1.5-4.5-4 3 0 4.5 1.5 4.5 4zM12 17c3 0 4.5-1.5 4.5-4-3 0-4.5 1.5-4.5 4z",
  flame: "M12 3c3 3.5 3.5 5.5 0 8.5-3.5-3-3-5 0-8.5zM3 13.5h18c-.8 4.5-4.5 7-9 7s-8.2-2.5-9-7zM12 11.5v2",
  lantern: "M12 2v3M8.5 5h7M8.5 19h7M12 19v3M8.5 5C4 8 4 16 8.5 19M15.5 5c4.5 3 4.5 11 0 14M12 5v14",
  moon: "M19.5 15A8.5 8.5 0 1 1 10.5 3.5 7 7 0 0 0 19.5 15zM18 3.5l.8 1.9 2 .2-1.5 1.300.5 2L18 7.9l-1.800 1 .5-2-1.5-1.300 2-.2z",
};
// Each look: the drawings in the strip on top, what drifts behind the page and how, and a scene in the corner.
const _LOOKS = {
  christmas: { row: ["star", "snow", "tree"], drift: ["dot", "dot", "snow"], how: "fall", scene: "tree" },
  halloween: { row: ["pumpkin", "bat", "moon"], drift: ["bat"], how: "fly", scene: "pumpkin" },
  winter: { row: ["snow", "tree"], drift: ["dot", "snow"], how: "fall" },
  newyear: { row: ["burst", "star"], drift: ["burst", "star"], how: "twinkle" },
  hearts: { row: ["heart", "flower"], drift: ["heart"], how: "rise" },
  clover: { row: ["clover", "leaf"], drift: ["clover"], how: "fall" },
  spring: { row: ["flower", "egg"], drift: ["flower"], how: "fall" },
  stars: { row: ["star", "burst"], drift: ["star", "burst"], how: "twinkle" },
  harvest: { row: ["leaf", "wheat", "pumpkin"], drift: ["leaf"], how: "fall" },
  lights: { row: ["flame", "lantern", "star"], drift: ["lantern"], how: "rise" },
  moon: { row: ["moon", "star", "lantern"], drift: ["star"], how: "twinkle" },
};
const _draw24 = (n) => n === "dot" ? '<b class="dot"></b>' : `<svg viewBox="0 0 24 24"><path d="${_ART[n]}"/></svg>`;
const _JACK = `<svg class="jack" viewBox="0 0 120 110"><path d="M60 24C58 12 64 5 74 3l3 7c-6 1-9 6-8 14z" fill="#3E6B2E"/><g fill="#E8730C" stroke="#8F3F00" stroke-width="2"><ellipse cx="28" cy="64" rx="24" ry="36"/><ellipse cx="92" cy="64" rx="24" ry="36"/><ellipse cx="44" cy="64" rx="24" ry="40"/><ellipse cx="76" cy="64" rx="24" ry="40"/><ellipse cx="60" cy="64" rx="22" ry="41"/></g><g class="glow" fill="#FFD94A"><path d="M30 46l24 10-20 6zM90 46L66 56l20 6zM60 60l6 10H54z"/><path d="M22 74l10 5 6-5 7 8 8-5 7 7 7-7 8 5 7-8 6 5 10-5c-5 17-20 26-38 26S27 91 22 74z"/></g></svg>`;
const _GHOST = `<svg class="ghost" viewBox="0 0 60 74"><path d="M30 3C14 3 6 15 6 32v38l9-7 7 8 8-8 8 8 7-8 9 7V32C54 15 46 3 30 3z" fill="#F1ECF7"/><g fill="#160D1F"><ellipse cx="22" cy="30" rx="5" ry="7"/><ellipse cx="39" cy="30" rx="5" ry="7"/><ellipse cx="30.5" cy="46" rx="5" ry="8"/></g></svg>`;
const _WEB = `<svg class="web" viewBox="0 0 200 200"><path d="M200 0L0 20M200 0L40 90M200 0L110 160M200 0L180 200M140 6q0 20 12 21q0 18 14 21q4 14 28 15M95 10q2 34 26 34q2 32 32 36q6 24 41 24M50 15q4 48 40 47q4 46 50 51q10 34 52 34"/></svg>`;
const _TREE = `<svg class="xtree" viewBox="0 0 200 250"><rect x="88" y="212" width="24" height="30" fill="#6B4423"/><g fill="#1E7A46" stroke="#0F5A30" stroke-width="2"><path d="M100 116l72 98H28z"/><path d="M100 70l58 84H42z"/><path d="M100 26l44 70H56z"/></g><g fill="none" stroke="#FFFFFF" stroke-width="4" stroke-linecap="round" opacity=".85"><path d="M68 82q30 18 62 0M56 138q42 22 90 0M44 196q54 24 114 0"/></g><path d="M100 4l6 13 14 1-10 10 3 14-13-7-13 7 3-14-10-10 14-1z" fill="#FFD24A"/><g class="bulbs">${[[84, 66], [112, 72], [74, 116], [104, 112], [128, 120], [62, 168], [92, 164], [122, 170], [146, 180], [78, 200], [112, 204]].map(([x, y], i) => `<circle cx="${x}" cy="${y}" r="5.5" fill="${["#E53935", "#FFFFFF", "#FFD24A"][i % 3]}" style="animation-delay:${i * -0.37}s"/>`).join("")}</g><g transform="translate(16 214)"><rect width="34" height="26" fill="#D32F2F"/><path d="M17 0v26M0 9h34" stroke="#FFF" stroke-width="4"/></g><g transform="translate(148 220)"><rect width="30" height="20" fill="#FFFFFF"/><path d="M15 0v20M0 7h30" stroke="#2E7D32" stroke-width="4"/></g></svg>`;
// What moves behind the page. Spread evenly, never random, so it looks the same on every page.
function _scene(look) {
  const L = _LOOKS[look], n = L.how === "fly" ? 7 : look === "christmas" ? 44 : L.how === "twinkle" ? 22 : 18;
  let h = ""; for (let i = 0; i < n; i++) {
    const x = (i * 75.49 + 7) % 100, y = (i * 56.98 + 11) % 100, size = L.how === "fly" ? 30 + (i % 3) * 16 : 12 + (i % 4) * 6, secs = L.how === "twinkle" ? 3 + (i % 5) : L.how === "fly" ? 20 + (i % 4) * 7 : 13 + (i % 6) * 3;
    h += `<i class="${L.how}" style="left:${x.toFixed(1)}%;top:${y.toFixed(1)}%;--y:${y.toFixed(1)}vh;--size:${size}px;animation-duration:${secs}s;animation-delay:-${((i * 7.3) % secs).toFixed(1)}s">${_draw24(L.drift[i % L.drift.length])}</i>`;
  }
  if (L.scene === "tree") h += `<div class="peek">${_TREE}</div><div class="corner">${_TREE}</div>`;   // a small one in view on every page
  if (L.scene === "pumpkin") h += `${_WEB}<div class="eyes" style="left:30%;top:64%"></div><div class="eyes" style="left:62%;top:88%;animation-delay:-3s"></div><div class="eyes" style="left:88%;top:38%;animation-delay:-5s"></div><div class="corner">${_GHOST}${_JACK}</div>`;
  return h;
}

function festiveDate() {
  const p = new URLSearchParams(location.search).get("preview");
  return /^\d{4}-\d\d-\d\d$/.test(p || "") ? new Date(p + "T12:00") : new Date();
}
// Puts the look on the page (or takes it off) and returns the greeting, or "".
function applyFestive() {
  const h = holidayNow(festiveDate()), root = document.documentElement, box = document.getElementById("festive");
  let off = ""; try { off = localStorage.getItem("ls-festive-off") || ""; } catch {}
  const look = h && h.look && off !== h.wish ? h.look : "";
  if ((root.dataset.festive || "") !== look) {
    const back = document.getElementById("festBack");
    if (look) root.dataset.festive = look; else delete root.dataset.festive;
    box.hidden = back.hidden = !look; box.innerHTML = back.innerHTML = "";
    if (look) {
      const art = _LOOKS[look].row;
      box.innerHTML = `<div class="fest-row" aria-hidden="true">${Array.from({ length: 24 }, (_, i) => `<i>${_draw24(art[i % art.length])}</i>`).join("")}</div>${look === "halloween" ? `<div class="roller" aria-hidden="true">${_JACK}</div>` : ""}<button type="button" title="Hide the decoration for this holiday" aria-label="Hide the decoration for this holiday">✕</button>`;
      back.innerHTML = _scene(look);
      box.querySelector("button").onclick = () => { try { localStorage.setItem("ls-festive-off", h.wish); } catch {} applyFestive(); };
    }
    window.dispatchEvent(new Event("festive"));   // app.js redraws the charts in the new colours
  }
  return h ? h.wish : "";
}
