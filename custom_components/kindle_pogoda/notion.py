"""Przepisy z bazy Notion (tylko odczyt, bez zależności od Home Assistant)."""
from __future__ import annotations

import re
import time

import aiohttp

API = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"
LIST_TTL = 600  # s

SECTION_NAMES = ("składniki", "przygotowanie", "wskazówki")


def parse_id(value: str) -> str | None:
    """Identyfikator bazy z linku lub z samego ID."""
    if not value:
        return None
    value = value.split("?")[0].split("#")[0]  # bez ?v=<id widoku>
    m = re.findall(r"(?<![0-9a-f])([0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12})(?![0-9a-f])",
                   value.lower())
    return m[-1].replace("-", "") if m else None


def _plain(rich: list) -> str:
    return "".join(r.get("plain_text", "") for r in rich or []).strip()


def _prop_text(prop: dict | None) -> str:
    if not prop:
        return ""
    t = prop.get("type")
    if t in ("title", "rich_text"):
        return _plain(prop.get(t))
    if t == "select":
        return (prop.get("select") or {}).get("name", "")
    if t == "checkbox":
        return "tak" if prop.get("checkbox") else ""
    if t == "url":
        return prop.get("url") or ""
    return ""


class NotionError(Exception):
    pass


class NotionRecipes:
    def __init__(self, session: aiohttp.ClientSession, token: str, database_id: str) -> None:
        self._s = session
        self._h = {
            "Authorization": f"Bearer {token}",
            "Notion-Version": NOTION_VERSION,
            "Content-Type": "application/json",
        }
        self._db = database_id
        self._list: tuple[float, list[dict]] | None = None
        self._pages: dict[str, tuple[str, dict]] = {}  # id -> (last_edited, przepis)

    async def _req(self, method: str, path: str, **kw) -> dict:
        async with self._s.request(method, API + path, headers=self._h,
                                   timeout=aiohttp.ClientTimeout(total=20), **kw) as r:
            data = await r.json(content_type=None)
            if r.status != 200:
                raise NotionError(f"{r.status}: {data.get('message', data)}")
            return data

    async def recipes(self, fresh: bool = False) -> list[dict]:
        """Lista przepisów z zaznaczonym „Na Kindle”."""
        if self._list and not fresh and time.monotonic() - self._list[0] < LIST_TTL:
            return self._list[1]
        out: list[dict] = []
        body: dict = {
            "filter": {"property": "Na Kindle", "checkbox": {"equals": True}},
            "sorts": [{"property": "Nazwa", "direction": "ascending"}],
            "page_size": 100,
        }
        while True:
            data = await self._req("POST", f"/databases/{self._db}/query", json=body)
            for p in data.get("results", []):
                props = p.get("properties", {})
                out.append({
                    "id": p["id"].replace("-", ""),
                    "edited": p.get("last_edited_time", ""),
                    "nazwa": _prop_text(props.get("Nazwa")) or "bez nazwy",
                    "kategoria": _prop_text(props.get("Kategoria")) or "Inne",
                    "czas": _prop_text(props.get("Czas")),
                    "porcje": _prop_text(props.get("Porcje")),
                    "piekarnik": _prop_text(props.get("Piekarnik")),
                })
            if not data.get("has_more"):
                break
            body["start_cursor"] = data["next_cursor"]
        self._list = (time.monotonic(), out)
        return out

    async def _children(self, block_id: str, depth: int = 0) -> list[dict]:
        blocks: list[dict] = []
        cursor = None
        while True:
            q = "?page_size=100" + (f"&start_cursor={cursor}" if cursor else "")
            data = await self._req("GET", f"/blocks/{block_id}/children{q}")
            for b in data.get("results", []):
                if b.get("has_children") and depth < 2 and b["type"] != "child_page":
                    b["_children"] = await self._children(b["id"], depth + 1)
                blocks.append(b)
            if not data.get("has_more"):
                return blocks
            cursor = data["next_cursor"]

    async def recipe(self, page_id: str, fresh: bool = False) -> dict | None:
        lst = await self.recipes(fresh)
        meta = next((r for r in lst if r["id"] == page_id), None)
        if meta is None:
            return None
        cached = self._pages.get(page_id)
        if cached and cached[0] == meta["edited"] and not fresh:
            return cached[1]
        blocks = await self._children(page_id)
        rec = {**meta, "sekcje": parse_sections(blocks)}
        self._pages[page_id] = (meta["edited"], rec)
        return rec


def _flatten(blocks: list[dict], level: int = 0) -> list[dict]:
    """Bloki Notion -> proste elementy: {typ, tekst, poziom}."""
    items: list[dict] = []
    for b in blocks:
        t = b.get("type")
        body = b.get(t, {}) if t else {}
        text = _plain(body.get("rich_text", []))
        if t in ("heading_1", "heading_2", "heading_3"):
            items.append({"typ": "h" + t[-1], "tekst": text})
        elif t == "numbered_list_item":
            items.append({"typ": "krok", "tekst": text, "poziom": level})
        elif t in ("bulleted_list_item", "to_do"):
            items.append({"typ": "punkt", "tekst": text, "poziom": level})
        elif t in ("paragraph", "quote", "callout") and text:
            items.append({"typ": "tekst", "tekst": text, "poziom": level})
        if b.get("_children"):
            items.extend(_flatten(b["_children"], level + 1))
    return items


def parse_sections(blocks: list[dict]) -> list[dict]:
    """Podział na sekcje wg nagłówków H1/H2 (Składniki, Przygotowanie, Wskazówki...)."""
    sections: list[dict] = []
    cur: dict | None = None
    for it in _flatten(blocks):
        if it["typ"] in ("h1", "h2"):
            cur = {"tytul": it["tekst"], "elementy": []}
            sections.append(cur)
            continue
        if cur is None:
            cur = {"tytul": "", "elementy": []}
            sections.append(cur)
        cur["elementy"].append(it)
    return [s for s in sections if s["elementy"]]
