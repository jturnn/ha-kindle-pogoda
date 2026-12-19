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
CHARS_PER_LINE = 48
LINE_PX = 29
BUDGET_PX = 610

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
.main { padding: 14px 24px 0; height: 640px; overflow: hidden; }
.nav { display: table; width: 100%%; border-top: 4px solid #000; height: 76px; table-layout: fixed; }
.nav > * { display: table-cell; vertical-align: middle; text-align: center; font-size: 24px; font-weight: 600; }
.nav .off { color: #bbb; }
.nav .mid { font-weight: 400; font-size: 20px; }
h2 { font-size: 25px; font-weight: 700; margin: 10px 0 6px; text-transform: uppercase; letter-spacing: 1px; }
h2 .mark { display: inline-block; width: 16px; height: 16px; background: #000; margin-right: 10px; vertical-align: 1px; }
h3 { font-size: 21px; font-weight: 600; margin: 8px 0 2px; border-bottom: 2px solid #000; display: inline-block; }
ul, ol { margin: 0 0 4px; padding: 0; list-style: none; }
li { margin: 3px 0; padding-left: 26px; position: relative; }
ul li:before { content: ''; position: absolute; left: 4px; top: 11px; width: 9px; height: 9px; border-radius: 50%%; background: #000; }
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


def _lines(text: str, chars: int = CHARS_PER_LINE) -> int:
    return 1 + len(text) // chars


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
            sub = " · ".join(x for x in (r["czas"], r["porcje"]) if x)
            small = f"<small>{escape(sub[:60])}</small>" if sub else ""
            cost = (80 if sub else 56) + (LINE_PX if len(r["nazwa"]) > 40 else 0)
            units.append((cost,
                          f"<a class='item' href='{BASE}/przepisy/{r['id']}'>{escape(r['nazwa'])}{small}</a>",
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

def _item_html(it: dict, num: int) -> tuple[int, str]:
    text = escape(it["tekst"])
    sub = " class='sub'" if it.get("poziom") else ""
    if it["typ"] == "krok":
        return 16 + LINE_PX * _lines(it["tekst"], CHARS_PER_LINE - 4), f"<ol><li{sub}><b class='n'>{num}</b>{text}</li></ol>"
    if it["typ"] == "punkt":
        return 6 + LINE_PX * _lines(it["tekst"]), f"<ul><li{sub}>{text}</li></ul>"
    if it["typ"] == "h3":
        return 42, f"<h3>{text}</h3>"
    return 8 + LINE_PX * _lines(it["tekst"]), f"<p>{text}</p>"


def recipe_page(rec: dict, screen: int) -> str:
    units: list[tuple[int, str, bool]] = []
    meta = [(k, rec[v]) for k, v in (("Czas", "czas"), ("Porcje", "porcje"), ("Piekarnik", "piekarnik")) if rec[v]]
    if meta:
        rows = "".join(f"<div><b>{k}</b>{escape(v)}</div>" for k, v in meta)
        units.append((34 + 28 * sum(1 + len(v) // 36 for _, v in meta), f"<div class='meta'>{rows}</div>", False))
    for sec in rec["sekcje"]:
        if sec["tytul"]:
            units.append((50, f"<h2><span class='mark'></span>{escape(sec['tytul'])}</h2>", True))
        num = 0
        for it in sec["elementy"]:
            if it["typ"] == "krok" and not it.get("poziom"):
                num += 1
            cost, html = _item_html(it, num)
            units.append((cost, html, it["typ"] == "h3"))
    screens = _paginate(units, BUDGET_PX) if units else [["<div class='err'>Pusty przepis.</div>"]]
    s = max(0, min(screen, len(screens) - 1))
    href = f"{BASE}/przepisy/{rec['id']}?s="
    nav = _nav(f"{href}{s - 1}" if s > 0 else None, f"{s + 1} / {len(screens)}",
               f"{href}{s + 1}" if s + 1 < len(screens) else None)
    return _page(rec["nazwa"], f"<a href='{BASE}/przepisy'>‹ lista</a>", "".join(screens[s]), nav)


def error_page(msg: str) -> str:
    return _page("Przepisy", f"<a href='{BASE}/menu'>‹ menu</a>", f"<div class='err'>{escape(msg)}</div>")
