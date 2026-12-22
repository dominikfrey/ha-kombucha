"""The Kombucha integration."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN
from .services import async_setup_services
from .vessel import KombuchaConfigEntry, Vessel, get_store

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.NUMBER,
    Platform.SENSOR,
    Platform.TEXT,
]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the actions."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: KombuchaConfigEntry) -> bool:
    """Set up a vessel from a config entry."""
    vessel = Vessel(hass, entry)
    await vessel.async_load()
    entry.runtime_data = vessel
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    vessel.async_start()
    entry.async_on_unload(vessel.async_stop)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: KombuchaConfigEntry) -> bool:
    """Unload a vessel."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: KombuchaConfigEntry) -> None:
    """Delete the stored batch of a removed vessel."""
    await get_store(hass, entry.entry_id).async_remove()
