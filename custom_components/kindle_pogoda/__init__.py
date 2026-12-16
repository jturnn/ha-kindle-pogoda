"""Kindle Pogoda: obrazek PNG z pogodą dla czytnika e-ink."""
from __future__ import annotations

import logging
import time

from aiohttp import web

from homeassistant.components.http import HomeAssistantView
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import CACHE_SECONDS, CONF_ROTATE, CONF_WEATHER, DEFAULT_ROTATE, DOMAIN, IMAGE_URL
from .render import render

_LOGGER = logging.getLogger(__name__)


class NoWeatherData(Exception):
    """Pogoda chwilowo niedostępna (np. tuż po restarcie HA)."""


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    data = hass.data.setdefault(DOMAIN, {})
    data["entry"] = entry
    data["cache"] = None
    if not data.get("view_registered"):
        hass.http.register_view(KindlePogodaView(hass))
        data["view_registered"] = True
    entry.async_on_unload(entry.add_update_listener(_reload))
    return True


async def _reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    data = hass.data.get(DOMAIN, {})
    data["entry"] = None
    data["cache"] = None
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
    """Obrazek bez logowania (jak /local). Zawiera wyłącznie pogodę."""

    url = IMAGE_URL
    name = "api:kindle_pogoda:image"
    requires_auth = False

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def get(self, request: web.Request) -> web.Response:
        data = self.hass.data.get(DOMAIN, {})
        entry = data.get("entry")
        if entry is None:
            return web.Response(status=404, text="Kindle Pogoda nie jest skonfigurowana")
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
