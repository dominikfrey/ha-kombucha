"""Number for the Kombucha integration."""

from __future__ import annotations

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import PH_MAX, PH_MIN
from .entity import KombuchaEntity
from .vessel import KombuchaConfigEntry

PARALLEL_UPDATES = 0

PH_DESCRIPTION = NumberEntityDescription(
    key="ph",
    device_class=NumberDeviceClass.PH,
    native_min_value=PH_MIN,
    native_max_value=PH_MAX,
    native_step=0.01,
    mode=NumberMode.BOX,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KombuchaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the pH number of a vessel."""
    async_add_entities([KombuchaPhNumber(entry.runtime_data, PH_DESCRIPTION)])


class KombuchaPhNumber(KombuchaEntity, NumberEntity):
    """The last manual pH reading."""

    @property
    def native_value(self) -> float | None:
        """Return the last reading of the current batch."""
        return self.vessel.batch.ph

    async def async_set_native_value(self, value: float) -> None:
        """Record a reading."""
        await self.vessel.async_log_ph(value)
