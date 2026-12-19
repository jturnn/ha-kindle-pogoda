"""Kindle Pogoda: obrazek PNG z pogodą i strony z przepisami dla czytnika e-ink."""
from __future__ import annotations

import logging
import time

from aiohttp import web

from homeassistant.components.http import HomeAssistantView
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.util import dt as dt_util

from . import pages
from .const import (
    CACHE_SECONDS, CONF_NOTION_DB, PLATFORMS, SIGNAL_BATTERY, CONF_NOTION_TOKEN, CONF_ROTATE, CONF_WEATHER,
    DEFAULT_ROTATE, DOMAIN, IMAGE_URL,
)
from .notion import NotionRecipes, parse_id
from .render import FONT_FILE, render

_LOGGER = logging.getLogger(__name__)


class NoWeatherData(Exception):
    """Pogoda chwilowo niedostępna (np. tuż po restarcie HA)."""


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    data = hass.data.setdefault(DOMAIN, {})
    data["entry"] = entry
    data["cache"] = None
    opts = {**entry.data, **entry.options}
    token, db = opts.get(CONF_NOTION_TOKEN), parse_id(opts.get(CONF_NOTION_DB, ""))
    data["notion"] = NotionRecipes(async_get_clientsession(hass), token, db) if token and db else None
    if not data.get("view_registered"):
        for view in (KindlePogodaView, MenuView, RecipeListView, RecipeView, StanView, FontView):
            hass.http.register_view(view(hass))
        data["view_registered"] = True
    entry.async_on_unload(entry.add_update_listener(_reload))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    data = hass.data.get(DOMAIN, {})
    data["entry"] = None
    data["cache"] = None
    data["notion"] = None
    return True


async def _forecast(hass: HomeAssistant, entity_id: str, kind: str) -> list[dict]:
    try:
        resp = await hass.services.async_call(
            "weather", "get_forecasts", {"type": kind},
            target={"entity_id": entity_id}, blocking=True, return_response=True,
        )
        return list(resp.get(entity_id, {}).get("forecast", []))
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning("Brak prognozy %s dla %s: %s", kind, entity_id, err)
        return []


async def build_image(hass: HomeAssistant, entry: ConfigEntry) -> bytes:
    opts = {**entry.data, **entry.options}
    entity_id = opts[CONF_WEATHER]
    state = hass.states.get(entity_id)
    current: dict = {}
    if state is not None:
        current = dict(state.attributes)
        current["condition"] = state.state
    if state is None or state.state in ("unavailable", "unknown"):
        raise NoWeatherData(f"{entity_id} niedostępna")
    hourly = await _forecast(hass, entity_id, "hourly")
    daily = await _forecast(hass, entity_id, "daily")

    now = dt_util.now()
    cutoff = now.replace(minute=0, second=0, microsecond=0)
    hourly = [h for h in hourly if dt_util.parse_datetime(h["datetime"]) >= cutoff]
    if not hourly or not daily:
        raise NoWeatherData("brak prognozy")

    tz = dt_util.get_default_time_zone()
    rotate = int(opts.get(CONF_ROTATE, DEFAULT_ROTATE))
    return await hass.async_add_executor_job(
        render, current, hourly, daily, now, tz,
        hass.config.latitude, hass.config.longitude, rotate,
    )


class KindlePogodaView(HomeAssistantView):
    """Obrazek bez logowania (jak /local). Zawiera wyłącznie pogodę.

    Skrypt na Kindle dopisuje ?bat=<0-100>&chg=<0|1>, co zasila czujnik baterii.
    """

    url = IMAGE_URL
    name = "api:kindle_pogoda:image"
    requires_auth = False

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    def _battery(self, request: web.Request) -> None:
        try:
            level = int(request.query.get("bat", ""))
        except ValueError:
            return
        if not 0 <= level <= 100:
            return
        chg = request.query.get("chg")
        charging = None if chg not in ("0", "1") else chg == "1"
        async_dispatcher_send(self.hass, SIGNAL_BATTERY, level, charging, dt_util.now().isoformat())

    async def get(self, request: web.Request) -> web.Response:
        data = self.hass.data.get(DOMAIN, {})
        entry = data.get("entry")
        if entry is None:
            return web.Response(status=404, text="Kindle Pogoda nie jest skonfigurowana")
        self._battery(request)
        cache = data.get("cache")
        if cache and time.monotonic() - cache[0] < CACHE_SECONDS and "fresh" not in request.query:
            png = cache[1]
        else:
            try:
                png = await build_image(self.hass, entry)
            except NoWeatherData as err:
                _LOGGER.info("Kindle Pogoda: %s, zwracam poprzedni obrazek", err)
                if cache:
                    png = cache[1]
                else:
                    return web.Response(status=503, text="pogoda chwilowo niedostępna")
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Błąd rysowania obrazka")
                if cache:
                    png = cache[1]
                else:
                    return web.Response(status=500, text="błąd rysowania")
            else:
                data["cache"] = (time.monotonic(), png)
        return web.Response(body=png, content_type="image/png",
                            headers={"Cache-Control": "no-store"})


# ---------- strony dla przeglądarki Kindle (bez logowania, tylko odczyt) ----------

def _html(text: str, status: int = 200) -> web.Response:
    return web.Response(text=text, status=status, content_type="text/html", charset="utf-8",
                        headers={"Cache-Control": "no-store"})


def _screen(request: web.Request) -> int:
    try:
        return int(request.query.get("s", 0))
    except ValueError:
        return 0


class _PageView(HomeAssistantView):
    requires_auth = False

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    def notion(self) -> NotionRecipes | None:
        return self.hass.data.get(DOMAIN, {}).get("notion")

    def seen(self, kind: str) -> None:
        """Ostatnio otwarta strona (dla skryptu na Kindle: kiedy zasnąć)."""
        self.hass.data.setdefault(DOMAIN, {})["last_page"] = (kind, time.monotonic())


class MenuView(_PageView):
    url = "/api/kindle_pogoda/menu"
    name = "api:kindle_pogoda:menu"

    async def get(self, request: web.Request) -> web.Response:
        # na razie tylko przepisy: menu od razu przekierowuje na listę
        raise web.HTTPFound(f"{pages.BASE}/przepisy")


class RecipeListView(_PageView):
    url = "/api/kindle_pogoda/przepisy"
    name = "api:kindle_pogoda:przepisy"

    async def get(self, request: web.Request) -> web.Response:
        self.seen("lista")
        notion = self.notion()
        if notion is None:
            return _html(pages.error_page("Brak tokenu lub bazy Notion w ustawieniach integracji."))
        try:
            recipes = await notion.recipes(fresh="fresh" in request.query)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Kindle Pogoda: Notion: %s", err)
            return _html(pages.error_page(f"Nie udało się pobrać przepisów: {err}"))
        return _html(pages.list_page(recipes, _screen(request)))


class RecipeView(_PageView):
    url = "/api/kindle_pogoda/przepisy/{page_id}"
    name = "api:kindle_pogoda:przepis"

    async def get(self, request: web.Request, page_id: str) -> web.Response:
        self.seen("przepis")
        notion = self.notion()
        if notion is None:
            return _html(pages.error_page("Brak tokenu lub bazy Notion w ustawieniach integracji."))
        try:
            rec = await notion.recipe(page_id.replace("-", "").lower(), fresh="fresh" in request.query)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Kindle Pogoda: Notion: %s", err)
            return _html(pages.error_page(f"Nie udało się pobrać przepisu: {err}"))
        if rec is None:
            return _html(pages.error_page("Nie ma takiego przepisu (albo nie jest „Na Kindle”)."), 404)
        return _html(pages.recipe_page(rec, _screen(request), debug="debug" in request.query))


class StanView(_PageView):
    """Dla skryptu na Kindle: "<rodzaj strony> <sekundy od otwarcia>"."""

    url = "/api/kindle_pogoda/stan"
    name = "api:kindle_pogoda:stan"

    async def get(self, request: web.Request) -> web.Response:
        last = self.hass.data.get(DOMAIN, {}).get("last_page")
        if not last:
            return web.Response(text="brak 999999\n")
        return web.Response(text=f"{last[0]} {int(time.monotonic() - last[1])}\n",
                            headers={"Cache-Control": "no-store"})


class FontView(_PageView):
    url = "/api/kindle_pogoda/jost.ttf"
    name = "api:kindle_pogoda:font"

    async def get(self, request: web.Request) -> web.Response:
        body = await self.hass.async_add_executor_job(FONT_FILE.read_bytes)
        return web.Response(body=body, content_type="font/ttf",
                            headers={"Cache-Control": "public, max-age=604800"})
