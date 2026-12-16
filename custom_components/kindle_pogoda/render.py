"""Rysowanie ekranu pogody dla Kindle (Pillow, bez zależności od Home Assistant)."""
from __future__ import annotations

import io
import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1448, 1072
M = 60

BLACK, DARK, MID, LIGHT, NIGHT, WHITE = 0, 68, 119, 187, 225, 255

FONT_DIR = Path(__file__).parent / "fonts"
SERIF = FONT_DIR / "SourceSerif4[opsz,wght].ttf"
_FONTS: dict = {}

DNI = ["poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela"]
MIESIACE = ["stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca",
            "sierpnia", "września", "października", "listopada", "grudnia"]


def serif(size: int, weight: int = 700, opsz: int | None = None) -> ImageFont.FreeTypeFont:
    key = ("serif", size, weight, opsz)
    if key not in _FONTS:
        f = ImageFont.truetype(str(SERIF), size)
        try:
            # kolejność osi w pliku: Weight, Optical Size
            f.set_variation_by_axes([weight, opsz or max(8, min(60, size // 2))])
        except Exception:  # FreeType bez obsługi czcionek zmiennych
            pass
        _FONTS[key] = f
    return _FONTS[key]


def sans(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    key = ("sans", size, bold)
    if key not in _FONTS:
        _FONTS[key] = ImageFont.truetype(str(FONT_DIR / ("Lato-Bold.ttf" if bold else "Lato-Regular.ttf")), size)
    return _FONTS[key]


# ---------- dane ----------

def apparent_temperature(t: float, rh: float | None, wind_kmh: float | None) -> float:
    """Temperatura odczuwalna (wzór Steadmana, jak w Open-Meteo / BoM)."""
    if rh is None or wind_kmh is None:
        return t
    e = rh / 100.0 * 6.105 * math.exp(17.27 * t / (237.7 + t))
    return t + 0.33 * e - 0.70 * (wind_kmh / 3.6) - 4.0


def feels_of(p: dict) -> float:
    if p.get("apparent_temperature") is not None:
        return p["apparent_temperature"]
    return apparent_temperature(p["temperature"], p.get("humidity"), p.get("wind_speed"))


def t_int(v: float | None) -> str:
    if v is None:
        return "–"
    r = int(round(v))
    return str(r).replace("-", "−") if r != 0 else "0"


def fmt_mm(v: float) -> str:
    if v >= 10:
        return f"{v:.0f}"
    if abs(v - round(v)) < 0.05:
        return f"{v:.0f}"
    return f"{v:.1f}".replace(".", ",")


def sun_times(day: date, lat: float, lon: float, tz) -> tuple[datetime | None, datetime | None]:
    """Wschód i zachód słońca (algorytm NOAA, dokładność ~1 min)."""
    n = day.timetuple().tm_yday
    g = 2 * math.pi / 365 * (n - 1)
    eqt = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g)
                    - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    decl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
            + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    la = math.radians(lat)
    cos_ha = (math.cos(math.radians(90.833)) / (math.cos(la) * math.cos(decl))
              - math.tan(la) * math.tan(decl))
    if cos_ha > 1 or cos_ha < -1:
        return None, None
    ha = math.degrees(math.acos(cos_ha))
    base = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    rise = base + timedelta(minutes=720 - 4 * (lon + ha) - eqt)
    sett = base + timedelta(minutes=720 - 4 * (lon - ha) - eqt)
    return rise.astimezone(tz), sett.astimezone(tz)


# ---------- prymitywy ----------

def dotted_line(d, pts, r=2.6, spacing=11, fill=BLACK):
    acc = 0.0
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        seg = math.hypot(x2 - x1, y2 - y1)
        pos = acc
        while pos <= seg:
            x = x1 + (x2 - x1) * pos / seg
            y = y1 + (y2 - y1) * pos / seg
            d.ellipse([x - r, y - r, x + r, y + r], fill=fill)
            pos += spacing
        acc = pos - seg


def arrow(d, cx, cy, length, angle_deg, width=5, fill=BLACK):
    """Strzałka o środku (cx, cy) skierowana w stronę angle_deg (0 = góra, zgodnie z zegarem)."""
    a = math.radians(angle_deg)
    dx, dy = math.sin(a), -math.cos(a)
    x1, y1 = cx - dx * length / 2, cy - dy * length / 2
    x2, y2 = cx + dx * length / 2, cy + dy * length / 2
    d.line([(x1, y1), (x2, y2)], fill=fill, width=width)
    head = length * 0.42
    for side in (-1, 1):
        b = a + math.pi + side * math.radians(32)
        d.line([(x2, y2), (x2 + math.sin(b) * head, y2 - math.cos(b) * head)], fill=fill, width=width)
    d.ellipse([x2 - width / 2, y2 - width / 2, x2 + width / 2, y2 + width / 2], fill=fill)


def text_w(d, txt, f):
    return d.textlength(txt, font=f)


# ---------- ikony ----------

def _cloud(d, cx, cy, s, w, stripes=True):
    """Chmura z konturem i poziomymi kreskami w dolnej części (styl z projektu)."""
    circles = [(cx - s * 0.27, cy + s * 0.04, s * 0.17),
               (cx - s * 0.03, cy - s * 0.09, s * 0.25),
               (cx + s * 0.25, cy + s * 0.04, s * 0.17)]
    body = (cx - s * 0.27, cy + s * 0.04, cx + s * 0.25, cy + s * 0.21)
    mask = Image.new("L", d.im.size, 0)
    md = ImageDraw.Draw(mask)
    for x, y, r in circles:
        md.ellipse([x - r, y - r, x + r, y + r], fill=255)
    md.rounded_rectangle([body[0] - s * 0.17, body[1], body[2] + s * 0.17, body[3]], radius=s * 0.17, fill=255)
    # kontur: maska powiększona minus maska
    from PIL import ImageFilter
    grown = mask.filter(ImageFilter.MaxFilter(2 * w + 1))
    img = d._image
    img.paste(BLACK, (0, 0), grown)
    img.paste(WHITE, (0, 0), mask)
    if stripes:
        y = cy + s * 0.04
        step = s * 0.06
        k = 0
        while y < body[3] - step * 0.3:
            x_left = cx - s * (0.36 - 0.05 * (k % 2))
            x_right = cx + s * (0.40 - 0.02 * k)
            if k == 0:
                x_left = cx + s * 0.05
            elif k == 1:
                x_left = cx - s * 0.20
            line = Image.new("L", img.size, 0)
            ImageDraw.Draw(line).line([(x_left, y), (x_right, y)], fill=255, width=max(2, w - 1))
            # kreski tylko wewnątrz chmury
            from PIL import ImageChops
            line = ImageChops.multiply(line, mask)
            img.paste(BLACK, (0, 0), line)
            y += step
            k += 1


def _sun(d, cx, cy, s, w):
    r = s * 0.17
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=BLACK, width=w)
    for i in range(8):
        a = math.radians(i * 45)
        d.line([(cx + math.cos(a) * r * 1.55, cy + math.sin(a) * r * 1.55),
                (cx + math.cos(a) * r * 2.15, cy + math.sin(a) * r * 2.15)], fill=BLACK, width=w)


def _moon(d, cx, cy, s, w):
    r = s * 0.27
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=BLACK)
    o = r * 0.55
    r2 = r * 0.95
    d.ellipse([cx - r2 + o, cy - r2 - o * 0.6, cx + r2 + o, cy + r2 - o * 0.6], fill=WHITE)


def _flake(d, x, y, r, w):
    for a in (0, 60, 120):
        t = math.radians(a)
        d.line([(x - math.cos(t) * r, y - math.sin(t) * r), (x + math.cos(t) * r, y + math.sin(t) * r)],
               fill=BLACK, width=w)


def _bolt(d, x, y, s):
    pts = [(x + s * 0.05, y - s * 0.1), (x - s * 0.12, y + s * 0.18), (x, y + s * 0.18),
           (x - s * 0.08, y + s * 0.42), (x + s * 0.16, y + s * 0.08), (x + s * 0.03, y + s * 0.08),
           (x + s * 0.12, y - s * 0.1)]
    d.polygon(pts, fill=BLACK)


def draw_icon(d: ImageDraw.ImageDraw, cond: str | None, cx: float, cy: float, s: float):
    w = max(3, int(s / 24))
    cond = cond or "cloudy"
    up = s * 0.10
    if cond == "sunny":
        _sun(d, cx, cy, s, w)
    elif cond == "clear-night":
        _moon(d, cx, cy, s, w)
    elif cond == "partlycloudy":
        _sun(d, cx + s * 0.18, cy - s * 0.12, s * 0.8, w)
        _cloud(d, cx - s * 0.06, cy + s * 0.08, s * 0.82, w)
    elif cond in ("cloudy", "exceptional"):
        _cloud(d, cx, cy, s, w)
        if cond == "exceptional":
            d.text((cx, cy), "!", font=sans(int(s * 0.3), True), fill=BLACK, anchor="mm")
    elif cond == "fog":
        _cloud(d, cx, cy - up, s * 0.9, w, stripes=False)
        for i, k in enumerate((0.25, 0.36)):
            d.line([(cx - s * 0.34 + i * s * 0.08, cy + s * k), (cx + s * 0.34 - i * s * 0.08, cy + s * k)],
                   fill=BLACK, width=w)
    elif cond in ("rainy", "pouring", "lightning-rainy", "snowy-rainy", "hail"):
        _cloud(d, cx, cy - up, s, w)
        n = 4 if cond == "pouring" else 3
        for i in range(n):
            x = cx - s * 0.2 + i * s * (0.4 / (n - 1))
            y = cy + s * 0.22
            if cond == "hail":
                r = s * 0.035
                d.ellipse([x - r, y + s * 0.05 - r, x + r, y + s * 0.05 + r], fill=BLACK)
            elif cond == "snowy-rainy" and i % 2:
                _flake(d, x, y + s * 0.07, s * 0.06, max(2, w - 1))
            else:
                d.line([(x + s * 0.035, y), (x - s * 0.03, y + s * 0.13)], fill=BLACK, width=w)
        if cond == "lightning-rainy":
            _bolt(d, cx + s * 0.05, cy + s * 0.18, s * 0.5)
    elif cond == "snowy":
        _cloud(d, cx, cy - up, s, w)
        for i in range(3):
            _flake(d, cx - s * 0.2 + i * s * 0.2, cy + s * 0.3, s * 0.07, max(2, w - 1))
    elif cond == "lightning":
        _cloud(d, cx, cy - up, s, w)
        _bolt(d, cx, cy + s * 0.18, s * 0.6)
    elif cond in ("windy", "windy-variant"):
        for k, ln in ((-0.15, 0.6), (0.0, 0.75), (0.15, 0.5)):
            y = cy + s * k
            x0 = cx - s * 0.38
            d.line([(x0, y), (x0 + s * ln, y)], fill=BLACK, width=w)
            r = s * 0.07
            d.arc([x0 + s * ln - r, y - 2 * r, x0 + s * ln + r, y], 270, 180, fill=BLACK, width=w)
    else:
        _cloud(d, cx, cy, s, w)


def _drop(d, cx, cy, s, w):
    r = s * 0.32
    top = (cx, cy - s * 0.5)
    d.arc([cx - r, cy - r + s * 0.12, cx + r, cy + r + s * 0.12], -30, 210, fill=BLACK, width=w)
    a1 = math.radians(-30)
    a2 = math.radians(210)
    p1 = (cx + r * math.cos(a1), cy + s * 0.12 + r * math.sin(a1))
    p2 = (cx + r * math.cos(a2), cy + s * 0.12 + r * math.sin(a2))
    d.line([p1, top], fill=BLACK, width=w)
    d.line([p2, top], fill=BLACK, width=w)


# ---------- sekcje ----------

def _header(d, now: datetime):
    d.text((M, 40), f"{DNI[now.weekday()]}, {now.day} {MIESIACE[now.month - 1]}",
           font=serif(54, 700, 36), fill=BLACK, anchor="lt")
    d.text((W - M, 56), f"stan z {now:%H:%M}", font=sans(30), fill=DARK, anchor="rt")


def _top(d, cur: dict, today: dict | None):
    # duża temperatura
    t = cur.get("temperature")
    big = serif(330, 700, 60)
    txt = t_int(t)
    d.text((M - 8, 410), txt, font=big, fill=BLACK, anchor="ls")
    bx = d.textbbox((M - 8, 410), txt, font=big, anchor="ls")
    deg = serif(250, 400, 60)
    db = d.textbbox((0, 0), "°", font=deg, anchor="lt")
    d.text((bx[2] + 14 - db[0], bx[1] - db[1]), "°", font=deg, fill=BLACK, anchor="lt")

    # ikona
    draw_icon(d, cur.get("condition"), 560, 245, 230)

    # łuk dnia
    if today:
        ax, ay, r = 855, 270, 108
        lo, hi = today.get("templow"), today.get("temperature")
        start, end = 125, 415  # stopnie PIL (0 = prawo, zgodnie z zegarem); otwarcie u dołu
        d.arc([ax - r, ay - r, ax + r, ay + r], start, end, fill=BLACK, width=11)
        if t is not None and lo is not None and hi is not None and hi > lo:
            frac = max(0.0, min(1.0, (t - lo) / (hi - lo)))
            ang = math.radians(start + (end - start) * frac)
            px, py = ax + r * math.cos(ang), ay + r * math.sin(ang)
            d.ellipse([px - 17, py - 17, px + 17, py + 17], fill=BLACK)
            d.ellipse([px - 9, py - 9, px + 9, py + 9], fill=BLACK)
        _drop(d, ax, ay - 38, 50, 4)
        p = today.get("precipitation") or 0.0
        d.text((ax, ay + 18), f"{fmt_mm(p)} mm", font=sans(36), fill=BLACK, anchor="mm")
        d.text((ax - r + 4, ay + r + 22), f"{t_int(lo)}°", font=serif(48, 400), fill=DARK, anchor="mm")
        d.text((ax + r - 4, ay + r + 22), f"{t_int(hi)}°", font=serif(48, 700), fill=BLACK, anchor="mm")

    # tabela po prawej
    x0, x1 = 1035, W - M
    rows = [150, 240, 330]
    lab = sans(32)
    feels = cur.get("apparent_temperature")
    if feels is None and t is not None:
        feels = apparent_temperature(t, cur.get("humidity"), cur.get("wind_speed"))
    # odczuwalna
    d.text((x0, rows[0] + 34), "odczuwalna", font=lab, fill=DARK, anchor="lm")
    d.text((x1, rows[0] + 34), f"{t_int(feels)}°", font=serif(54, 700), fill=BLACK, anchor="rm")
    d.line([(x0, rows[0] + 78), (x1, rows[0] + 78)], fill=LIGHT, width=2)
    # wiatr
    d.text((x0, rows[1] + 34), "wiatr", font=lab, fill=DARK, anchor="lm")
    bearing = cur.get("wind_bearing")
    ax_ = x1 - 20
    if bearing is not None:
        arrow(d, ax_, rows[1] + 34, 38, (bearing + 180) % 360, width=5)
    unit_x = ax_ - 34
    d.text((unit_x, rows[1] + 40), "km/h", font=sans(30), fill=BLACK, anchor="rm")
    uw = text_w(d, "km/h", sans(30))
    d.text((unit_x - uw - 12, rows[1] + 34), t_int(cur.get("wind_speed")), font=serif(54, 700),
           fill=BLACK, anchor="rm")
    d.line([(x0, rows[1] + 78), (x1, rows[1] + 78)], fill=LIGHT, width=2)
    # UV
    uv = cur.get("uv_index")
    d.text((x0, rows[2] + 34), "UV", font=lab, fill=DARK, anchor="lm")
    bars, bw, gap = 11, 11, 4
    bx0 = x1 - bars * (bw + gap) + gap
    uvv = 0 if uv is None else uv
    for i in range(bars):
        h = 14 + i * 3.2
        bx = bx0 + i * (bw + gap)
        box = [bx, rows[2] + 56 - h, bx + bw, rows[2] + 56]
        if i < round(uvv):
            d.rectangle(box, fill=BLACK)
        else:
            d.rectangle(box, outline=BLACK, width=2)
    d.text((bx0 - 18, rows[2] + 34), t_int(uv) if uv is not None else "–", font=serif(54, 700),
           fill=BLACK, anchor="rm")


def _chart(d, hourly: list[dict], tz, lat, lon):
    pts = hourly[:25]
    if len(pts) < 2:
        return
    x0, x1, y0, y1 = M, W - M, 440, 800
    times = [_local(p["datetime"], tz) for p in pts]
    temps = [p["temperature"] for p in pts]
    feels = [feels_of(p) for p in pts]
    precs = [p.get("precipitation") or 0.0 for p in pts]
    t_start, t_end = times[0], times[-1]
    span = (t_end - t_start).total_seconds()

    def XT(t):
        return x0 + (x1 - x0) * (t - t_start).total_seconds() / span

    def X(i):
        return x0 + (x1 - x0) * i / (len(pts) - 1)

    lo = min(temps + feels + [0])
    hi = max(temps + feels + [0])
    pad = max(1.5, (hi - lo) * 0.12)
    lo -= pad
    hi += pad * 2.2  # miejsce na podpisy nad linią

    def Y(v):
        return y1 - (y1 - y0) * (v - lo) / (hi - lo)

    # noc / dzień
    d.rectangle([x0, y0, x1, y1], fill=NIGHT)
    if lat is not None and lon is not None:
        day = t_start.date() - timedelta(days=1)
        while day <= t_end.date():
            rise, sett = sun_times(day, lat, lon, tz)
            if rise and sett and sett > t_start and rise < t_end:
                a = max(x0, XT(max(rise, t_start)))
                b = min(x1, XT(min(sett, t_end)))
                d.rectangle([a, y0, b, y1], fill=WHITE)
                f = sans(30)
                if t_start < rise < t_end:
                    d.text((XT(rise) + 14, y0 + 14), f"wschód {rise:%-H:%M}", font=f, fill=BLACK, anchor="lt")
                if t_start < sett < t_end:
                    d.text((XT(sett) - 14, y0 + 14), f"zachód {sett:%-H:%M}", font=f, fill=BLACK, anchor="rt")
            day += timedelta(days=1)

    # linia 0°
    if lo < 0 < hi:
        d.line([(x0, Y(0)), (x1, Y(0))], fill=MID, width=2)
        d.text((x0 + 14, Y(0) + 8), "0°", font=sans(30), fill=BLACK, anchor="lt")

    # opady
    busy = []  # zajęte prostokąty (do omijania podpisami)
    total = sum(precs)
    if total > 0:
        pmax = max(1.5, max(precs))
        bar_h = (y1 - y0) * 0.22
        bw = (x1 - x0) / (len(pts) - 1) * 0.7
        last_x = None
        for i, p in enumerate(precs):
            if p <= 0:
                continue
            h = max(5, bar_h * p / pmax)
            d.rectangle([X(i) - bw / 2, y1 - h, X(i) + bw / 2, y1], fill=BLACK)
            busy.append((X(i) - bw / 2, y1 - h, X(i) + bw / 2, y1))
            last_x = X(i) + bw / 2
        if last_x is not None:
            lx = min(last_x + 16, x1 - 140)
            pos = (lx, y1 - 14)
            d.text(pos, f"{fmt_mm(total)} mm", font=sans(34, True), fill=BLACK, anchor="lb")
            busy.append(d.textbbox(pos, f"{fmt_mm(total)} mm", font=sans(34, True), anchor="lb"))

    # odczuwalna – kropki i jeden podpis przy minimum
    dotted_line(d, [(X(i), Y(v)) for i, v in enumerate(feels)])
    i_fmin = min(range(len(feels)), key=lambda i: feels[i])
    ftxt = f"odczuwalna {t_int(feels[i_fmin])}°"
    ff = sans(32)

    def hits(bb):
        if bb[3] > y1 - 6 or bb[1] < y0 + 50:
            return True
        n = 40
        for j in range(n + 1):  # linia temperatury nie może przechodzić przez podpis
            xx = bb[0] + (bb[2] - bb[0]) * j / n
            k = (xx - x0) / (x1 - x0) * (len(pts) - 1)
            a = int(min(len(pts) - 2, max(0, math.floor(k))))
            for series in (temps, feels):
                yy = Y(series[a] + (series[a + 1] - series[a]) * (k - a))
                if bb[1] - 10 <= yy <= bb[3] + 10:
                    return True
        return any(bb[0] < b[2] + 10 and bb[2] > b[0] - 10 and bb[1] < b[3] + 6 and bb[3] > b[1] - 6
                   for b in busy)

    tw = text_w(d, ftxt, ff)
    candidates = []
    xs = [x for x in range(int(x0 + tw / 2 + 10), int(x1 - tw / 2 - 10), 30)]
    xs.sort(key=lambda x: abs(x - X(i_fmin)))
    for fx in xs:
        lo_y = max(Y(feels[min(len(pts) - 1, max(0, round((xx - x0) / (x1 - x0) * (len(pts) - 1))))])
                   for xx in (fx - tw / 2, fx, fx + tw / 2))
        hi_y = min(Y(feels[min(len(pts) - 1, max(0, round((xx - x0) / (x1 - x0) * (len(pts) - 1))))])
                   for xx in (fx - tw / 2, fx, fx + tw / 2))
        candidates.append(((fx, lo_y + 18), "mt"))
        candidates.append(((fx, hi_y - 18), "mb"))
    for pos, anc in candidates:
        bb = d.textbbox(pos, ftxt, font=ff, anchor=anc)
        if not hits(bb):
            d.text(pos, ftxt, font=ff, fill=BLACK, anchor=anc)
            break

    # temperatura
    d.line([(X(i), Y(v)) for i, v in enumerate(temps)], fill=BLACK, width=8, joint="curve")

    # podpisy: start, koniec, ekstrema lokalne
    n = len(temps)
    labels = {0, n - 1}
    peaks = [i for i in range(1, n - 1) if temps[i] >= temps[i - 1] and temps[i] >= temps[i + 1]]
    valleys = [i for i in range(1, n - 1) if temps[i] <= temps[i - 1] and temps[i] <= temps[i + 1]]
    picks = []
    if peaks:
        picks.append(max(peaks, key=lambda i: temps[i]))
    if valleys:
        picks.append(min(valleys, key=lambda i: temps[i]))
    for i in picks:
        r = round(temps[i])
        if r != round(temps[0]) and r != round(temps[-1]):
            labels.add(i)
    f = serif(50, 700)
    placed = []
    for i in sorted(labels):
        x = X(i)
        if any(abs(x - px) < 110 for px in placed):
            continue
        placed.append(x)
        anchor = "lb" if i == 0 else ("rb" if i == len(temps) - 1 else "mb")
        xo = 14 if i == 0 else (-14 if i == len(temps) - 1 else 0)
        d.text((x + xo, Y(temps[i]) - 18), f"{t_int(temps[i])}°", font=f, fill=BLACK, anchor=anchor)

    # oś X
    d.line([(x0, y1), (x1, y1)], fill=BLACK, width=3)
    for i, t in enumerate(times):
        if i % 3:
            continue
        anchor = "lt" if i == 0 else ("rt" if i == len(times) - 1 else "mt")
        d.text((X(i), y1 + 16), f"{t.hour}", font=sans(34, i == 0), fill=BLACK, anchor=anchor)


def _days(d, days: list[dict], tz):
    if not days:
        return
    y = 880
    cw = (W - 2 * M) / len(days)
    for i, day in enumerate(days):
        cx = M + cw * i
        t = _local(day["datetime"], tz)
        d.text((cx, y), DNI[t.weekday()], font=serif(44, 700, 30), fill=BLACK, anchor="lt")
        draw_icon(d, day.get("condition"), cx + 48, y + 115, 100)
        tx = cx + 108
        hi = f"{t_int(day.get('temperature'))}°"
        fh = serif(64, 700, 48)
        d.text((tx, y + 130), hi, font=fh, fill=BLACK, anchor="ls")
        d.text((tx + text_w(d, hi, fh) + 10, y + 130), f"{t_int(day.get('templow'))}°",
               font=serif(44, 400, 36), fill=DARK, anchor="ls")
        p = day.get("precipitation") or 0.0
        if p >= 0.1:
            d.text((tx, y + 145), f"{fmt_mm(p)} mm", font=sans(32), fill=BLACK, anchor="lt")


def _local(dt, tz):
    if isinstance(dt, str):
        dt = datetime.fromisoformat(dt)
    return dt.astimezone(tz) if tz else dt


# ---------- główna funkcja ----------

def render(current: dict, hourly: list[dict], daily: list[dict], now: datetime, tz=None,
           lat: float | None = None, lon: float | None = None, rotate: int = 90) -> bytes:
    img = Image.new("L", (W, H), WHITE)
    d = ImageDraw.Draw(img)
    d._image = img
    today = daily[0] if daily else None
    if today and _local(today["datetime"], tz).date() != now.date():
        today = None
    _header(d, now)
    _top(d, current, today)
    _chart(d, hourly, tz, lat, lon)
    _days(d, daily[1:6] if today else daily[0:5], tz)

    if rotate:
        img = img.rotate(rotate, expand=True)
    img = img.point(lambda v: min(255, int(round(v / 17.0)) * 17))
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
