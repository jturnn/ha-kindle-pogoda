"""Konfiguracja Kindle Pogoda w interfejsie HA."""
from __future__ import annotations

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import CONF_NOTION_DB, CONF_NOTION_TOKEN, CONF_ROTATE, CONF_WEATHER, DEFAULT_ROTATE, DOMAIN

ROTATE_SELECTOR = selector.SelectSelector(
    selector.SelectSelectorConfig(
        options=[
            selector.SelectOptionDict(value="90", label="obrót 90°"),
            selector.SelectOptionDict(value="270", label="obrót 270°"),
            selector.SelectOptionDict(value="0", label="bez obrotu (poziomy ekran)"),
        ],
        mode=selector.SelectSelectorMode.DROPDOWN,
    )
)


def _schema(defaults: dict) -> vol.Schema:
    return vol.Schema({
        vol.Required(CONF_WEATHER, default=defaults.get(CONF_WEATHER, vol.UNDEFINED)):
            selector.EntitySelector(selector.EntitySelectorConfig(domain="weather")),
        vol.Required(CONF_ROTATE, default=defaults.get(CONF_ROTATE, DEFAULT_ROTATE)): ROTATE_SELECTOR,
        vol.Optional(CONF_NOTION_TOKEN, description={"suggested_value": defaults.get(CONF_NOTION_TOKEN)}):
            selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)),
        vol.Optional(CONF_NOTION_DB, description={"suggested_value": defaults.get(CONF_NOTION_DB)}):
            selector.TextSelector(),
    })


class KindlePogodaConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="Kindle Pogoda", data=user_input)
        return self.async_show_form(step_id="user", data_schema=_schema({}))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return KindlePogodaOptionsFlow()


class KindlePogodaOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        current = {**self.config_entry.data, **self.config_entry.options}
        return self.async_show_form(step_id="init", data_schema=_schema(current))
