"""Strony HTML dla przeglądarki Kindle: menu, lista przepisów, przepis.

Bez JavaScriptu, nawigacja samymi linkami. Zamiast przewijania strony
są dzielone na ekrany (‹ ›), bo przewijanie na e-ink się rozmazuje.
Układ pionowy, szerokość logiczna 600 px (viewport), wysokość ok. 780 px.
"""
from __future__ import annotations

from html import escape

BASE = "/api/kindle_pogoda"

KATEGORIE = ["Śniadanie", "Zupa", "Obiad", "Przekąska", "Do chleba", "Sos",
             "Słodkie", "Słone", "Święta", "Inne"]

# Podział na ekrany: szacunek wysokości w px (logicznych), do strojenia na urządzeniu.
BUDGET_PX = 650

CSS = """
@font-face { font-family: Jost; src: url('%(base)s/jost.ttf'); font-weight: 100 900; }
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; background: #fff; color: #000; }
body { font-family: Jost, sans-serif; font-size: 22px; line-height: 1.32; width: 600px; }
a { color: #000; text-decoration: none; }
.top { display: table; width: 100%%; background: #000; color: #fff; height: 64px; }
.top > * { display: table-cell; vertical-align: middle; }
.top a { color: #fff; font-weight: 600; font-size: 20px; padding: 0 18px; width: 1%%; white-space: nowrap; }
.top h1 { margin: 0; font-size: 26px; font-weight: 600; padding: 0 18px; letter-spacing: .5px; }
.top h1.long { font-size: 20px; line-height: 1.12; }
.top .right { text-align: right; }
.main { padding: 14px 24px 0; height: 666px; overflow: hidden; }
.nav { display: table; width: 100%%; border-top: 4px solid #000; height: 76px; table-layout: fixed; }
.nav > * { display: table-cell; vertical-align: middle; text-align: center; font-size: 24px; font-weight: 600; }
.nav .off { color: #bbb; }
.nav .mid { font-weight: 400; font-size: 19px; text-transform: lowercase; }
h2 { font-size: 25px; font-weight: 700; margin: 10px 0 6px; text-transform: uppercase; letter-spacing: 1px; }
h2 .mark { display: inline-block; width: 16px; height: 16px; background: #000; margin-right: 10px; vertical-align: 1px; }
h3 { font-size: .95em; font-weight: 600; margin: 8px 0 2px; border-bottom: 2px solid #000; display: inline-block; }
ul, ol { margin: 0 0 4px; padding: 0; list-style: none; }
li { margin: 3px 0; padding-left: 26px; position: relative; }
ul li:before { content: ''; position: absolute; left: 4px; top: .5em; width: .4em; height: .4em; border-radius: 50%%; background: #000; }
li.sub { margin-left: 26px; }
ol li { padding-left: 46px; margin: 8px 0; }
ol li b.n { position: absolute; left: 0; top: 1px; width: 34px; height: 30px; background: #000; color: #fff;
            text-align: center; font-size: 19px; line-height: 30px; }
p { margin: 4px 0; }
.meta { border: 4px solid #000; padding: 6px 12px; margin: 4px 0 10px; font-size: 20px; }
.meta div { margin: 2px 0; }
.meta b { display: inline-block; width: 112px; font-weight: 600; }
.cat { font-size: 18px; font-weight: 700; text-transform: uppercase; letter-spacing: 2px; margin: 12px 0 4px; }
.cat .mark { display: inline-block; width: 12px; height: 12px; background: #000; margin-right: 8px; }
.cat .circle { border-radius: 50%%; }
a.item { display: block; border: 3px solid #000; padding: 8px 14px; margin: 6px 0; font-size: 23px; font-weight: 500; }
a.item small { display: block; font-size: 17px; font-weight: 400; color: #444; }
a.tile { display: block; border: 5px solid #000; height: 270px; margin: 20px 0; position: relative; }
a.tile span { position: absolute; left: 28px; bottom: 22px; font-size: 44px; font-weight: 700; text-transform: uppercase; letter-spacing: 2px; }
a.tile.off { border-color: #bbb; color: #bbb; }
.shape { position: absolute; right: 30px; top: 30px; }
.circle-big { width: 120px; height: 120px; border-radius: 50%%; background: #000; }
.square-big { width: 110px; height: 110px; border: 14px solid #bbb; }
table.cols { width: 100%%; border-collapse: collapse; }
table.cols td { vertical-align: top; padding: 0; width: 50%%; }
table.cols td.gap { width: 20px; }
.err { border: 4px solid #000; padding: 16px; margin-top: 30px; }
"""


def _page(title: str, top_left: str, body: str, nav: str = "", top_right: str = "") -> str:
    return (
        "<!DOCTYPE html><html lang='pl'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=600, user-scalable=no'>"
        f"<title>{escape(title)}</title><style>{CSS % {'base': BASE}}</style></head><body>"
        f"<div class='top'>{top_left}<h1{' class=long' if len(title) > 26 else ''}>{escape(title)}</h1>"
        f"<div class='right'>{top_right}</div></div>"
        f"<div class='main'>{body}</div>{nav}</body></html>"
    )


def _nav(prev_href: str | None, label: str, next_href: str | None) -> str:
    prev = f"<a href='{prev_href}'>‹ wstecz</a>" if prev_href else "<span class='off'>‹ wstecz</span>"
    nxt = f"<a href='{next_href}'>dalej ›</a>" if next_href else "<span class='off'>dalej ›</span>"
    return f"<div class='nav'>{prev}<span class='mid'>{escape(label)}</span>{nxt}</div>"


def _paginate(units: list[tuple[int, str, bool]], budget: int) -> list[list[str]]:
    """units: (wysokość w px, html, czy_klei_sie_z_następnym)."""
    screens: list[list[str]] = [[]]
    used = 0
    i = 0
    while i < len(units):
        # grupa: nagłówek + pierwszy element nie rozdzielamy
        group = [units[i]]
        while group[-1][2] and i + 1 < len(units):
            i += 1
            group.append(units[i])
        cost = sum(u[0] for u in group)
        if used and used + cost > budget:
            screens.append([])
            used = 0
        screens[-1].extend(u[1] for u in group)
        used += cost
        i += 1
    return screens


# ---------- menu ----------

def menu_page() -> str:
    body = (
        f"<a class='tile' href='{BASE}/przepisy'><div class='shape circle-big'></div><span>Przepisy</span></a>"
        "<a class='tile off'><div class='shape square-big'></div><span>Światło</span></a>"
    )
    return _page("Kuchnia", "", body)


# ---------- lista ----------

def list_page(recipes: list[dict], screen: int) -> str:
    order = {k: i for i, k in enumerate(KATEGORIE)}
    groups: dict[str, list[dict]] = {}
    for r in recipes:
        groups.setdefault(r["kategoria"], []).append(r)
    units: list[tuple[int, str, bool]] = []
    for n, cat in enumerate(sorted(groups, key=lambda c: order.get(c, 99))):
        shape = "mark circle" if n % 2 else "mark"
        units.append((36, f"<div class='cat'><span class='{shape}'></span>{escape(cat)}</div>", True))
        for r in groups[cat]:
            cost = 60 + (30 if len(r["nazwa"]) > 40 else 0)
            units.append((cost, f"<a class='item' href='{BASE}/przepisy/{r['id']}'>{escape(r['nazwa'])}</a>",
                          False))
    if not units:
        return _page("Przepisy", f"<a href='{BASE}/menu'>‹ menu</a>",
                     "<div class='err'>Brak przepisów z zaznaczonym „Na Kindle”.</div>")
    screens = _paginate(units, BUDGET_PX)
    s = max(0, min(screen, len(screens) - 1))
    nav = _nav(f"{BASE}/przepisy?s={s - 1}" if s > 0 else None, f"{s + 1} / {len(screens)}",
               f"{BASE}/przepisy?s={s + 1}" if s + 1 < len(screens) else None)
    return _page("Przepisy", f"<a href='{BASE}/menu'>‹ menu</a>", "".join(screens[s]), nav)


# ---------- przepis ----------
# Ekran = cała sekcja (Składniki / Przygotowanie / ...). Jeśli się nie mieści,
# zmniejszamy czcionkę; dzielimy dopiero przy najmniejszej. Krótkie sekcje
# (np. Wskazówki) dołączamy do poprzedniego ekranu, gdy się zmieszczą.

CONTENT_W = 552
CHAR_W = 0.47          # średnia szerokość znaku Jost w em
SIZES_INGR = [20, 19, 18, 17, 16]
SIZES_STEPS = [22, 21, 20, 19, 18, 17]
OWN_SCREEN = ("składniki", "przygotowanie")


def _n_lines(text: str, width: float, f: int) -> int:
    per = max(10, int(width / (CHAR_W * f)))
    lines = 0
    for word_line in text.split("\n"):
        lines += 1 + max(0, len(word_line) - 1) // per
    return lines


def _item(it: dict, num: int, f: int, width: float = 0) -> tuple[float, str, bool]:
    width = width or CONTENT_W
    text = escape(it["tekst"])
    lh = 1.32 * f
    sub = " class='sub'" if it.get("poziom") else ""
    indent = 26 if it.get("poziom") else 0
    if it["typ"] == "krok":
        h = 16 + lh * _n_lines(it["tekst"], width - 46 - indent, f)
        return h, f"<ol><li{sub}><b class='n'>{num}</b>{text}</li></ol>", False
    if it["typ"] == "punkt":
        h = 6 + lh * _n_lines(it["tekst"], width - 26 - indent, f)
        return h, f"<ul><li{sub}>{text}</li></ul>", False
    if it["typ"] == "h3":
        return 1.25 * f + 14, f"<h3>{text}</h3>", True
    return 8 + lh * _n_lines(it["tekst"], width, f), f"<p>{text}</p>", False


def _meta_unit(rec: dict) -> tuple[float, str, bool] | None:
    meta = [(k, rec[v]) for k, v in (("Czas", "czas"), ("Porcje", "porcje"), ("Piekarnik", "piekarnik")) if rec.get(v)]
    if not meta:
        return None
    rows = "".join(f"<div><b>{k}</b>{escape(v)}</div>" for k, v in meta)
    h = 36 + 26.4 * sum(_n_lines(v, CONTENT_W - 144, 20) for _, v in meta)
    return h, f"<div class='meta'>{rows}</div>", False


def _section_units(sec: dict, f: int, width: float = 0, title: bool = True) -> list[tuple[float, str, bool]]:
    units: list[tuple[float, str, bool]] = []
    if sec["tytul"] and title:
        units.append((50, f"<h2><span class='mark'></span>{escape(sec['tytul'])}</h2>", True))
    num = 0
    for it in sec["elementy"]:
        if it["typ"] == "krok" and not it.get("poziom"):
            num += 1
        units.append(_item(it, num, f, width))
    return units


def _screen_units(rec: dict, secs: list[dict], f: int, with_meta: bool) -> list[tuple[float, str, bool]]:
    units: list[tuple[float, str, bool]] = []
    if with_meta and (m := _meta_unit(rec)):
        units.append(m)
    for sec in secs:
        units.extend(_section_units(sec, f))
    return units


def _wrap(units: list, f: int) -> str:
    return f"<div style='font-size:{f}px'>" + "".join(u[1] for u in units) + "</div>"


def _fit(rec: dict, secs: list[dict], sizes: list[int], with_meta: bool) -> int | None:
    for f in sizes:
        if sum(u[0] for u in _screen_units(rec, secs, f, with_meta)) <= BUDGET_PX:
            return f
    return None


COL_GAP = 20
COL_W = (CONTENT_W - COL_GAP) / 2
TWO_COL_SIZES = [20, 19, 18, 17]


def _two_columns(rec: dict, sec: dict, with_meta: bool) -> tuple[int, str] | None:
    """Jedna sekcja (składniki) w dwóch kolumnach, podział przy nagłówkach H3 gdy się da."""
    for f in TWO_COL_SIZES:
        head: list = []
        if with_meta and (m := _meta_unit(rec)):
            head.append(m)
        if sec["tytul"]:
            head.append((50, f"<h2><span class='mark'></span>{escape(sec['tytul'])}</h2>", False))
        body = _section_units(sec, f, COL_W, title=False)
        # granice grup (nagłówek H3 trzyma się z następnym elementem)
        cuts = [i for i in range(1, len(body)) if not body[i - 1][2]]
        h3_cuts = [i for i in cuts if body[i][2]]
        best = None
        for pool in (h3_cuts, cuts):
            for i in pool:
                left = sum(u[0] for u in body[:i])
                right = sum(u[0] for u in body[i:])
                score = max(left, right)
                if best is None or score < best[0]:
                    best = (score, i)
            if best and sum(u[0] for u in head) + best[0] <= BUDGET_PX:
                break
        if best is None:
            return None
        if sum(u[0] for u in head) + best[0] <= BUDGET_PX:
            i = best[1]
            col = lambda us: "".join(u[1] for u in us)
            html = ("".join(u[1] for u in head) + f"<div style='font-size:{f}px'>"
                    "<table class='cols'><tr>"
                    f"<td>{col(body[:i])}</td><td class='gap'></td><td>{col(body[i:])}</td>"
                    "</tr></table></div>")
            return f, html
    return None


def recipe_screens(rec: dict) -> list[tuple[str, str]]:
    """Lista ekranów: (etykieta, html)."""
    plan: list[dict] = []  # {secs, f, meta}
    for i, sec in enumerate(rec["sekcje"]):
        name = sec["tytul"].strip().lower()
        sizes = SIZES_INGR if name == "składniki" else SIZES_STEPS
        if plan and name not in OWN_SCREEN:
            last = plan[-1]
            if last["f"] is not None and last["html"] is None:
                lower = [f for f in sizes if last["f"] - 2 <= f <= last["f"]]
                f = _fit(rec, last["secs"] + [sec], lower, last["meta"])
                if f is not None:
                    last["secs"].append(sec)
                    last["f"] = f
                    continue
        meta = not plan
        entry = {"secs": [sec], "f": None, "meta": meta, "min": sizes[-1],
                 "label": sec["tytul"] or rec["nazwa"], "html": None}
        big = [f for f in sizes if f >= 18]
        entry["f"] = _fit(rec, [sec], big, meta)
        if entry["f"] is None and name == "składniki":
            two = _two_columns(rec, sec, meta)
            if two:
                entry["f"], entry["html"] = two
        if entry["f"] is None:
            entry["f"] = _fit(rec, [sec], [f for f in sizes if f < 18], meta)
        plan.append(entry)
    if not plan:
        u = _meta_unit(rec)
        return [("", (u[1] if u else "") + "<div class='err'>Pusty przepis.</div>")]
    screens: list[tuple[str, str]] = []
    for sc in plan:
        if sc["html"]:
            screens.append((sc["label"], sc["html"]))
            continue
        if sc["f"] is not None:
            screens.append((sc["label"], _wrap(_screen_units(rec, sc["secs"], sc["f"], sc["meta"]), sc["f"])))
            continue
        f = sc["min"]  # nie mieści się nawet najmniejszą: dzielimy
        units = _screen_units(rec, sc["secs"], f, sc["meta"])
        parts = _paginate(units, BUDGET_PX)
        for k, part in enumerate(parts):
            label = sc["label"] + (f" {k + 1}/{len(parts)}" if len(parts) > 1 else "")
            screens.append((label, f"<div style='font-size:{f}px'>" + "".join(part) + "</div>"))
    return screens


DEBUG_JS = ("<script>var m=document.querySelector('.main');"
            "var h=m.clientHeight;m.style.height='auto';"
            "document.title='FIT '+m.offsetHeight+'/'+h;m.style.height='';</script>")


def recipe_page(rec: dict, screen: int, debug: bool = False) -> str:
    screens = recipe_screens(rec)
    s = max(0, min(screen, len(screens) - 1))
    href = f"{BASE}/przepisy/{rec['id']}?s="
    label = screens[s][0] or f"{s + 1} / {len(screens)}"
    nav = _nav(f"{href}{s - 1}" if s > 0 else None, label,
               f"{href}{s + 1}" if s + 1 < len(screens) else None)
    html = _page(rec["nazwa"], f"<a href='{BASE}/przepisy'>‹ lista</a>", screens[s][1], nav)
    if debug:
        html = html.replace("</body>", DEBUG_JS + "</body>")
    return html


def error_page(msg: str) -> str:
    return _page("Przepisy", f"<a href='{BASE}/menu'>‹ menu</a>", f"<div class='err'>{escape(msg)}</div>")
