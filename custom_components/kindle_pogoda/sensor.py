"""Czujnik baterii Kindle (poziom wysyłany przez skrypt przy pobieraniu obrazka)."""
from __future__ import annotations

from homeassistant.components.sensor import (
    RestoreSensor, SensorDeviceClass, SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, SIGNAL_BATTERY


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([KindleBattery(entry)])


class KindleBattery(RestoreSensor):
    _attr_has_entity_name = True
    _attr_name = "Bateria"
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_should_poll = False

    def __init__(self, entry: ConfigEntry) -> None:
        self._attr_unique_id = f"{entry.entry_id}_battery"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name="Kindle", manufacturer="Amazon",
            model="Paperwhite 4 (ekran kuchenny)",
        )
        self._attr_extra_state_attributes = {}

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_sensor_data()) is not None:
            self._attr_native_value = last.native_value
        if (state := await self.async_get_last_state()) is not None:
            self._attr_extra_state_attributes = {
                k: v for k, v in state.attributes.items() if k in ("ladowanie", "ostatni_kontakt")
            }
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_BATTERY, self._update))

    @callback
    def _update(self, level: int, charging: bool | None, when: str) -> None:
        self._attr_native_value = level
        self._attr_extra_state_attributes = {"ladowanie": charging, "ostatni_kontakt": when}
        self.async_write_ha_state()
