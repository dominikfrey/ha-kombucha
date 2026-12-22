"""Binary sensor for the Kombucha integration."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import KombuchaEntity
from .vessel import KombuchaConfigEntry

PARALLEL_UPDATES = 0

DUE_DESCRIPTION = BinarySensorEntityDescription(key="due", translation_key="due")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KombuchaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the due sensor of a vessel."""
    async_add_entities([KombuchaDueSensor(entry.runtime_data, DUE_DESCRIPTION)])


class KombuchaDueSensor(KombuchaEntity, BinarySensorEntity):
    """On once the current phase reached its configured duration."""

    @property
    def is_on(self) -> bool:
        """Return whether the phase is due."""
        return self.vessel.is_due
