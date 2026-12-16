"""Rysowanie ekranu pogody dla Kindle, styl Bauhaus (Pillow, bez zależności od Home Assistant)."""
from __future__ import annotations

import io
import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1448, 1072
M = 60

BLACK, DARK, GRAY, WHITE = 0, 68, 221, 255

FONT_FILE = Path(__file__).parent / "fonts" / "Jost[wght].ttf"
_FONTS: dict = {}

DNI = ["poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela"]
MIESIACE = ["stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca",
            "sierpnia", "września", "października", "listopada", "grudnia"]
OPIS = {
    "sunny": "bezchmurnie", "clear-night": "bezchmurna noc", "partlycloudy": "częściowo słonecznie",
    "cloudy": "pochmurno", "rainy": "deszcz", "pouring": "ulewa", "snowy": "śnieg",
    "snowy-rainy": "deszcz ze śniegiem", "hail": "grad", "lightning": "burza",
    "lightning-rainy": "burza z deszczem", "fog": "mgła", "windy": "wietrznie",
    "windy-variant": "wietrznie", "exceptional": "uwaga, zjawiska",
}


def font(size: int, weight: int = 400) -> ImageFont.FreeTypeFont:
    key = (size, weight)
    if key not in _FONTS:
        f = ImageFont.truetype(str(FONT_FILE), size)
        try:
            f.set_variation_by_axes([weight])
        except Exception:  # FreeType bez obsługi czcionek zmiennych
            pass
        _FONTS[key] = f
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
    if v >= 10 or abs(v - round(v)) < 0.05:
        return f"{v:.0f}"
    return f"{v:.1f}".replace(".", ",")


def sun_times(day: date, lat: float, lon: float, tz):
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
    if not -1 <= cos_ha <= 1:
        return None, None
    ha = math.degrees(math.acos(cos_ha))
    base = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    rise = base + timedelta(minutes=720 - 4 * (lon + ha) - eqt)
    sett = base + timedelta(minutes=720 - 4 * (lon - ha) - eqt)
    return rise.astimezone(tz), sett.astimezone(tz)


def is_night(now: datetime, lat, lon, tz) -> bool:
    if lat is None or lon is None:
        return now.hour < 7 or now.hour >= 17
    rise, sett = sun_times(now.date(), lat, lon, tz)
    if rise is None:
        return False
    return not (rise <= now <= sett)


# ---------- prymitywy ----------

def dashed_line(d, pts, width=3, fill=BLACK, dash=14, gap=9):
    on, left = True, dash
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        seg = math.hypot(x2 - x1, y2 - y1)
        pos = 0.0
        while pos < seg:
            step = min(left, seg - pos)
            if on:
                a, b = pos / seg, (pos + step) / seg
                d.line([(x1 + (x2 - x1) * a, y1 + (y2 - y1) * a),
                        (x1 + (x2 - x1) * b, y1 + (y2 - y1) * b)], fill=fill, width=width)
            pos += step
            left -= step
            if left <= 0:
                on = not on
                left = dash if on else gap


def rot(points, cx, cy, ang):
    c, s = math.cos(ang), math.sin(ang)
    return [(cx + x * c - y * s, cy + x * s + y * c) for x, y in points]


def wind_arrow(d, cx, cy, size, angle_deg):
    """Pełna strzałka (grot + krótki ogon) skierowana w stronę angle_deg (0 = góra)."""
    s = size
    shape = [(0, -s * 0.5), (s * 0.36, s * 0.22), (s * 0.08, s * 0.08), (s * 0.08, s * 0.5),
             (-s * 0.08, s * 0.5), (-s * 0.08, s * 0.08), (-s * 0.36, s * 0.22)]
    d.polygon(rot(shape, cx, cy, math.radians(angle_deg)), fill=BLACK)


# ---------- ikony (pełne, czarne) ----------

def _cloud_shapes(cx, cy, s, grow=0.0):
    circles = [(cx - s * 0.22, cy + s * 0.05, s * 0.19 + grow),
               (cx + s * 0.02, cy - s * 0.08, s * 0.25 + grow),
               (cx + s * 0.24, cy + s * 0.07, s * 0.17 + grow)]
    rect = (cx - s * 0.22, cy + s * 0.02 - grow, cx + s * 0.24, cy + s * 0.24 + grow)
    return circles, rect


def _cloud(d, cx, cy, s, gap=0.0, fill=BLACK):
    if gap:
        circles, rect = _cloud_shapes(cx, cy, s, gap)
        for x, y, r in circles:
            d.ellipse([x - r, y - r, x + r, y + r], fill=WHITE)
        d.rectangle(rect, fill=WHITE)
    circles, rect = _cloud_shapes(cx, cy, s)
    for x, y, r in circles:
        d.ellipse([x - r, y - r, x + r, y + r], fill=fill)
    d.rectangle(rect, fill=fill)


def _sun(d, cx, cy, s):
    r = s * 0.22
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=BLACK)
    for i in range(8):
        a = math.radians(i * 45)
        tri = [(0, -s * 0.45), (s * 0.065, -s * 0.33), (-s * 0.065, -s * 0.33)]
        d.polygon(rot(tri, cx, cy, a), fill=BLACK)


def _moon(d, cx, cy, s, bg=WHITE):
    r = s * 0.34
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=BLACK)
    o = r * 0.42
    r2 = r * 0.92
    d.ellipse([cx - r2 + o, cy - r2 - o * 0.35, cx + r2 + o, cy + r2 - o * 0.35], fill=bg)


def _rain_bars(d, cx, top, s, n=3):
    w, h, skew = s * 0.085, s * 0.2, s * 0.07
    span = s * 0.5
    for i in range(n):
        x = cx - span / 2 + i * span / (n - 1)
        d.polygon([(x + skew, top), (x + skew + w, top), (x + w, top + h), (x, top + h)], fill=BLACK)


def _asterisk(d, x, y, r, w):
    for a in (90, 30, 150):
        t = math.radians(a)
        d.line([(x - math.cos(t) * r, y - math.sin(t) * r), (x + math.cos(t) * r, y + math.sin(t) * r)],
               fill=BLACK, width=w)


def _bolt(d, x, y, s, gap):
    pts = [(0.06, -0.02), (-0.13, 0.26), (0.0, 0.26), (-0.1, 0.5), (0.17, 0.16), (0.04, 0.16), (0.15, -0.02)]
    poly = [(x + px * s, y + py * s) for px, py in pts]
    d.line(poly + [poly[0]], fill=WHITE, width=int(gap * 2), joint="curve")
    d.polygon(poly, fill=BLACK)


def draw_icon(d, cond: str | None, cx: float, cy: float, s: float, night: bool = False):
    cond = cond or "cloudy"
    gap = max(3.0, s * 0.035)
    if cond == "sunny":
        _sun(d, cx, cy, s)
    elif cond == "clear-night":
        _moon(d, cx, cy, s)
    elif cond == "partlycloudy":
        if night:
            _moon(d, cx + s * 0.18, cy - s * 0.15, s * 0.7)
        else:
            _sun(d, cx + s * 0.17, cy - s * 0.14, s * 0.72)
        _cloud(d, cx - s * 0.07, cy + s * 0.07, s * 0.85, gap=gap)
    elif cond == "fog":
        bh = s * 0.085
        for i, (x0, x1) in enumerate(((-0.22, 0.4), (-0.4, 0.22), (-0.22, 0.4), (-0.4, 0.22))):
            y = cy - s * 0.3 + i * s * 0.2
            d.rectangle([cx + x0 * s, y, cx + x1 * s, y + bh], fill=BLACK)
    elif cond in ("windy", "windy-variant"):
        bh = s * 0.075
        for i, ln in enumerate((0.7, 0.85, 0.55)):
            y = cy - s * 0.2 + i * s * 0.2
            d.rounded_rectangle([cx - s * 0.42, y, cx - s * 0.42 + s * ln, y + bh], radius=bh / 2, fill=BLACK)
    else:
        lifted = cond != "cloudy" and cond != "exceptional"
        ccy = cy - s * 0.12 if lifted else cy
        _cloud(d, cx, ccy, s)
        below = ccy + s * 0.3
        if cond in ("rainy", "pouring"):
            _rain_bars(d, cx, below, s, 4 if cond == "pouring" else 3)
        elif cond == "snowy":
            for i in range(3):
                _asterisk(d, cx - s * 0.22 + i * s * 0.22, below + s * 0.1 + (i % 2) * s * 0.04,
                          s * 0.07, max(3, int(s * 0.04)))
        elif cond == "snowy-rainy":
            _rain_bars(d, cx, below, s, 3)
            d.rectangle([cx - s * 0.05, below - 2, cx + s * 0.12, below + s * 0.22], fill=WHITE)
            _asterisk(d, cx + s * 0.03, below + s * 0.1, s * 0.075, max(3, int(s * 0.04)))
        elif cond == "hail":
            for i in range(3):
                r = s * 0.05
                x = cx - s * 0.2 + i * s * 0.2
                d.ellipse([x - r, below + s * 0.08 - r, x + r, below + s * 0.08 + r], fill=BLACK)
        elif cond in ("lightning", "lightning-rainy"):
            _bolt(d, cx + s * 0.02, ccy + s * 0.1, s, gap)
            if cond == "lightning-rainy":
                _rain_bars(d, cx - s * 0.24, below, s * 0.45, 2)
        elif cond == "exceptional":
            d.text((cx, cy + s * 0.07), "!", font=font(int(s * 0.32), 700), fill=WHITE, anchor="mm")


# ---------- sekcje ----------

def _big_temp(d, t):
    box = (M, 44, 500, 468)
    d.rectangle(box, fill=BLACK)
    txt = t_int(t)
    for size in range(380, 120, -10):
        f = font(size, 600)
        fd = font(int(size * 0.62), 600)
        bb = d.textbbox((0, 0), txt, font=f, anchor="ls")
        db = d.textbbox((0, 0), "°", font=fd, anchor="ls")
        total = (bb[2] - bb[0]) + (db[2] - db[0]) + 6
        if total <= (box[2] - box[0]) - 50:
            break
    x = (box[0] + box[2]) / 2 - total / 2 - bb[0]
    y = (box[1] + box[3]) / 2 - (bb[1] + bb[3]) / 2
    d.text((x, y), txt, font=f, fill=WHITE, anchor="ls")
    digit_top = y + bb[1]
    d.text((x + bb[2] + 6 - db[0], digit_top - db[1]), "°", font=fd, fill=WHITE, anchor="ls")


def _header(d, now):
    x0 = 540
    d.text((x0, 104), f"{DNI[now.weekday()]} {now.day} {MIESIACE[now.month - 1]}",
           font=font(82, 600), fill=BLACK, anchor="ls")
    d.text((W - M, 100), f"{now:%H:%M}", font=font(32), fill=BLACK, anchor="rs")
    d.rectangle([x0, 132, W - M, 146], fill=BLACK)


def _middle(d, cur, today, night):
    cond = cur.get("condition")
    draw_icon(d, cond, 668, 300, 260, night=night)
    opis = OPIS.get(cond or "", cond or "")
    if cond == "partlycloudy" and night:
        opis = "częściowo pochmurno"
    d.text((540, 455), opis, font=font(40, 500), fill=BLACK, anchor="ls")

    t = cur.get("temperature")
    if today:
        ax, ay, ro, ri = 1000, 315, 137, 90
        d.pieslice([ax - ro, ay - ro, ax + ro, ay + ro], 180, 360, fill=BLACK)
        d.pieslice([ax - ri, ay - ri, ax + ri, ay + ri], 180, 360, fill=WHITE)
        lo, hi = today.get("templow"), today.get("temperature")
        if t is not None and lo is not None and hi is not None:
            frac = 0.5 if hi <= lo else max(0.0, min(1.0, (t - lo) / (hi - lo)))
            frac = 0.1 + 0.8 * frac  # kropka nie wchodzi na podpisy pod końcami łuku
            ang = math.radians(180 + 180 * frac)
            rm = (ro + ri) / 2
            px, py = ax + rm * math.cos(ang), ay + rm * math.sin(ang)
            d.ellipse([px - 32, py - 32, px + 32, py + 32], fill=WHITE)
            d.ellipse([px - 22, py - 22, px + 22, py + 22], fill=BLACK)
        p = today.get("precipitation") or 0.0
        d.text((ax, ay - 4), f"{fmt_mm(p)} mm", font=font(40, 500), fill=BLACK, anchor="ms")
        d.text((ax - (ro + ri) / 2, 378), f"{t_int(lo)}°", font=font(52, 400), fill=BLACK, anchor="ms")
        d.text((ax + (ro + ri) / 2, 378), f"{t_int(hi)}°", font=font(52, 700), fill=BLACK, anchor="ms")

    hum = cur.get("humidity")
    if hum is not None:
        ax = 1000
        lab, val = "wilgotność", f"{int(round(hum))}%"
        fl, fv = font(30), font(46, 700)
        wl, wv = d.textlength(lab, font=fl), d.textlength(val, font=fv)
        x = ax - (wl + 12 + wv) / 2
        d.text((x, 455), lab, font=fl, fill=BLACK, anchor="ls")
        d.text((x + wl + 12, 455), val, font=fv, fill=BLACK, anchor="ls")


def _right(d, cur, today):
    x = 1185
    lab, val = font(29), font(64, 700)
    t = cur.get("temperature")
    feels = cur.get("apparent_temperature")
    if feels is None and t is not None:
        feels = apparent_temperature(t, cur.get("humidity"), cur.get("wind_speed"))
    d.text((x, 196), "odczuwalna", font=lab, fill=BLACK, anchor="ls")
    d.text((x, 258), f"{t_int(feels)}°", font=val, fill=BLACK, anchor="ls")

    d.text((x, 302), "wiatr km/h", font=lab, fill=BLACK, anchor="ls")
    ws = t_int(cur.get("wind_speed"))
    d.text((x, 360), ws, font=val, fill=BLACK, anchor="ls")
    bearing = cur.get("wind_bearing")
    if bearing is not None:
        wx = x + d.textlength(ws, font=val) + 40
        wind_arrow(d, wx, 337, 46, (bearing + 180) % 360)

    d.text((x, 403), "uv", font=lab, fill=BLACK, anchor="ls")
    uv_max = (today or {}).get("uv_index")
    if uv_max is None:
        uv_max = cur.get("uv_index")
    uv_txt = t_int(uv_max) if uv_max is not None else "–"
    d.text((x, 462), uv_txt, font=val, fill=BLACK, anchor="ls")
    uv_now = cur.get("uv_index") or 0.0
    bx = x + d.textlength(uv_txt, font=val) + 16
    bw, gap, bh = 8, 4, 40
    for i in range(11):
        r = [bx + i * (bw + gap), 462 - bh, bx + i * (bw + gap) + bw, 462]
        if i < round(uv_now):
            d.rectangle(r, fill=BLACK)
        else:
            d.rectangle(r, outline=BLACK, width=2)


def _chart(d, img, hourly, tz, lat, lon):
    pts = hourly[:25]
    if len(pts) < 2:
        return
    x0, x1, y0, y1 = M, W - M, 495, 822
    times = [_local(p["datetime"], tz) for p in pts]
    temps = [p["temperature"] for p in pts]
    feels = [feels_of(p) for p in pts]
    precs = [p.get("precipitation") or 0.0 for p in pts]
    t_start, t_end = times[0], times[-1]
    span = (t_end - t_start).total_seconds()
    n = len(pts)

    def XT(t):
        return x0 + (x1 - x0) * (t - t_start).total_seconds() / span

    def X(i):
        return x0 + (x1 - x0) * i / (n - 1)

    lo = min(temps + feels + [0])
    hi = max(temps + feels + [0])
    rng = max(6.0, hi - lo)
    lo -= rng * 0.12
    hi += rng * 0.28

    def Y(v):
        return y1 - (y1 - y0) * (v - lo) / (hi - lo)

    # tło nocy i białe „słońce” od wschodu do zachodu
    layer = Image.new("L", (x1 - x0, y1 - y0), GRAY)
    ld = ImageDraw.Draw(layer)
    sun_labels = []
    if lat is not None and lon is not None:
        day = t_start.date() - timedelta(days=1)
        while day <= t_end.date() + timedelta(days=1):
            rise, sett = sun_times(day, lat, lon, tz)
            if rise and sett and sett > t_start and rise < t_end:
                xr, xs = XT(rise) - x0, XT(sett) - x0
                r = (xs - xr) / 2
                cx = (xr + xs) / 2
                ry = min(r, (y1 - y0) * 0.95)
                ld.ellipse([cx - r, (y1 - y0) - ry, cx + r, (y1 - y0) + ry], fill=WHITE)
                if t_start < rise < t_end:
                    sun_labels.append((XT(rise) - 12, "rs", f"{rise.hour}:{rise.minute:02d}"))
                if t_start < sett < t_end:
                    sun_labels.append((XT(sett) + 12, "ls", f"{sett.hour}:{sett.minute:02d}"))
            day += timedelta(days=1)
    img.paste(layer, (x0, y0))

    busy = []
    for x, anc, txt in sun_labels:
        x = min(max(x, x0 + 10), x1 - 10)
        if anc == "rs" and x - d.textlength(txt, font=font(32, 600)) < x0 + 10:
            anc, x = "ls", x0 + 10
        d.text((x, y1 - 14), txt, font=font(32, 600), fill=BLACK, anchor=anc)
        busy.append(d.textbbox((x, y1 - 14), txt, font=font(32, 600), anchor=anc))

    if lo < 0 < hi:
        d.line([(x0, Y(0)), (x1, Y(0))], fill=BLACK, width=2)
        d.text((x0 + 14, Y(0) + 8), "0°", font=font(30), fill=BLACK, anchor="lt")
        busy.append(d.textbbox((x0 + 14, Y(0) + 8), "0°", font=font(30), anchor="lt"))

    # opady
    total = sum(precs)
    if total > 0:
        pmax = max(1.5, max(precs))
        bar_h = (y1 - y0) * 0.2
        bw = (x1 - x0) / (n - 1) * 0.72
        last_x = None
        for i, p in enumerate(precs):
            if p <= 0:
                continue
            h = max(5, bar_h * p / pmax)
            d.rectangle([X(i) - bw / 2, y1 - h, X(i) + bw / 2, y1], fill=BLACK)
            busy.append((X(i) - bw / 2, y1 - h, X(i) + bw / 2, y1))
            last_x = X(i) + bw / 2
        txt = f"{fmt_mm(total)} mm"
        f = font(34, 700)
        lx = min(last_x + 14, x1 - d.textlength(txt, font=f) - 10)
        bb = d.textbbox((lx, y1 - 14), txt, font=f, anchor="ls")
        if any(_overlap(bb, b) for b in busy):
            lx = max(x0 + 10, min(x1 - 200, last_x - bw * 3))
            bb = d.textbbox((lx, y1 - bar_h - 30), txt, font=f, anchor="ls")
            d.text((lx, y1 - bar_h - 30), txt, font=f, fill=BLACK, anchor="ls")
        else:
            d.text((lx, y1 - 14), txt, font=f, fill=BLACK, anchor="ls")
        busy.append(bb)

    # linie
    dashed_line(d, [(X(i), Y(v)) for i, v in enumerate(feels)], width=3)
    d.line([(X(i), Y(v)) for i, v in enumerate(temps)], fill=BLACK, width=10, joint="curve")

    def series_hits(bb):
        for j in range(41):
            xx = bb[0] + (bb[2] - bb[0]) * j / 40
            k = (xx - x0) / (x1 - x0) * (n - 1)
            a = int(min(n - 2, max(0, math.floor(k))))
            for s in (temps, feels):
                yy = Y(s[a] + (s[a + 1] - s[a]) * (k - a))
                if bb[1] - 10 <= yy <= bb[3] + 10:
                    return True
        return False

    # podpisy temperatury
    labels = {0, n - 1}
    peaks = [i for i in range(1, n - 1) if temps[i] >= temps[i - 1] and temps[i] >= temps[i + 1]]
    valleys = [i for i in range(1, n - 1) if temps[i] <= temps[i - 1] and temps[i] <= temps[i + 1]]
    for group, pick in ((peaks, max), (valleys, min)):
        if group:
            i = pick(group, key=lambda k: temps[k])
            if round(temps[i]) not in (round(temps[0]), round(temps[-1])):
                labels.add(i)
    f = font(52, 700)
    placed = []
    for i in sorted(labels):
        x = X(i)
        if any(abs(x - px) < 110 for px in placed):
            continue
        placed.append(x)
        anchor = "ls" if i == 0 else ("rs" if i == n - 1 else "ms")
        xo = 14 if i == 0 else (-14 if i == n - 1 else 0)
        pos = (x + xo, Y(temps[i]) - 22)
        d.text(pos, f"{t_int(temps[i])}°", font=f, fill=BLACK, anchor=anchor)
        busy.append(d.textbbox(pos, f"{t_int(temps[i])}°", font=f, anchor=anchor))

    # podpis odczuwalnej (przy minimum, w wolnym miejscu)
    i_fmin = min(range(n), key=lambda i: feels[i])
    ftxt = f"odczuwalna {t_int(feels[i_fmin])}°"
    ff = font(32)
    tw = d.textlength(ftxt, font=ff)
    xs = list(range(int(x0 + tw / 2 + 10), int(x1 - tw / 2 - 10), 30))
    xs.sort(key=lambda x: abs(x - X(i_fmin)))

    def fy(xx):
        k = min(n - 1, max(0, round((xx - x0) / (x1 - x0) * (n - 1))))
        return Y(feels[k])

    for fx in xs:
        ys = [fy(fx - tw / 2), fy(fx), fy(fx + tw / 2)]
        for pos, anc in (((fx, max(ys) + 16), "mt"), ((fx, min(ys) - 16), "mb")):
            bb = d.textbbox(pos, ftxt, font=ff, anchor=anc)
            if bb[1] < y0 + 6 or bb[3] > y1 - 6 or series_hits(bb) or any(_overlap(bb, b) for b in busy):
                continue
            d.text(pos, ftxt, font=ff, fill=BLACK, anchor=anc)
            break
        else:
            continue
        break

    # oś czasu
    d.rectangle([x0, y1, x1, y1 + 6], fill=BLACK)
    for i, t in enumerate(times):
        if i % 3:
            continue
        anchor = "lt" if i == 0 else ("rt" if i == n - 1 else "mt")
        d.text((X(i), y1 + 16), f"{t.hour}", font=font(34, 700 if i == 0 else 400), fill=BLACK, anchor=anchor)


def _overlap(a, b, pad=6):
    return a[0] < b[2] + pad and a[2] > b[0] - pad and a[1] < b[3] + pad and a[3] > b[1] - pad


def _days(d, days, tz):
    if not days:
        return
    cw = (W - 2 * M + 25) / len(days)
    for i, day in enumerate(days):
        cx = M + cw * i
        d.rectangle([cx, 888, cx + cw - 25, 898], fill=BLACK)
        t = _local(day["datetime"], tz)
        d.text((cx, 942), DNI[t.weekday()], font=font(36, 700), fill=BLACK, anchor="ls")
        draw_icon(d, day.get("condition"), cx + 50, 1002, 92)
        tx = cx + 112
        hi = f"{t_int(day.get('temperature'))}°"
        fh = font(58, 700)
        d.text((tx, 1000), hi, font=fh, fill=BLACK, anchor="ls")
        d.text((tx + d.textlength(hi, font=fh) + 10, 1000), f"{t_int(day.get('templow'))}°",
               font=font(42), fill=BLACK, anchor="ls")
        p = day.get("precipitation") or 0.0
        if p >= 0.1:
            d.text((tx, 1036), f"{fmt_mm(p)} mm", font=font(29), fill=BLACK, anchor="ls")


def _local(dt, tz):
    if isinstance(dt, str):
        dt = datetime.fromisoformat(dt)
    return dt.astimezone(tz) if tz else dt


# ---------- główna funkcja ----------

def render(current: dict, hourly: list[dict], daily: list[dict], now: datetime, tz=None,
           lat: float | None = None, lon: float | None = None, rotate: int = 90) -> bytes:
    img = Image.new("L", (W, H), WHITE)
    d = ImageDraw.Draw(img)
    today = daily[0] if daily else None
    if today and _local(today["datetime"], tz).date() != now.date():
        today = None
    night = is_night(now, lat, lon, tz)

    _big_temp(d, current.get("temperature"))
    _header(d, now)
    _middle(d, current, today, night)
    _right(d, current, today)
    _chart(d, img, hourly, tz, lat, lon)
    _days(d, daily[1:6] if today else daily[0:5], tz)

    if rotate:
        img = img.rotate(rotate, expand=True)
    img = img.point(lambda v: min(255, int(round(v / 17.0)) * 17))
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
