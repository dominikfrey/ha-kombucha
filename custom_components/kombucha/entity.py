"""Base entity for the Kombucha integration."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity, EntityDescription

from .const import DOMAIN
from .vessel import Vessel


class KombuchaEntity(Entity):
    """Common device info, unique ID and update handling."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, vessel: Vessel, description: EntityDescription) -> None:
        """Initialize the entity."""
        self.vessel = vessel
        self.entity_description = description
        self._attr_unique_id = f"{vessel.entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, vessel.entry.entry_id)}, name=vessel.entry.title
        )

    async def async_added_to_hass(self) -> None:
        """Follow changes of the vessel."""
        self.async_on_remove(self.vessel.async_add_listener(self.async_write_ha_state))
