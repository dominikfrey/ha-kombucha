"""Numbers for the Kombucha integration."""

from __future__ import annotations

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.const import UnitOfMass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import PH_MAX, PH_MIN
from .entity import KombuchaEntity
from .vessel import KombuchaConfigEntry

PARALLEL_UPDATES = 0

# The keys are the names of the batch fields.
NUMBERS: tuple[NumberEntityDescription, ...] = (
    NumberEntityDescription(
        key="ph",
        device_class=NumberDeviceClass.PH,
        native_min_value=PH_MIN,
        native_max_value=PH_MAX,
        native_step=0.01,
        mode=NumberMode.BOX,
    ),
    NumberEntityDescription(
        key="f1_sugar",
        translation_key="f1_sugar",
        native_unit_of_measurement=UnitOfMass.GRAMS,
        native_min_value=0,
        native_max_value=10000,
        native_step=1,
        mode=NumberMode.BOX,
    ),
    NumberEntityDescription(
        key="f2_sugar",
        translation_key="f2_sugar",
        native_unit_of_measurement=UnitOfMass.GRAMS,
        native_min_value=0,
        native_max_value=100,
        native_step=0.1,
        mode=NumberMode.BOX,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KombuchaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the numbers of a vessel."""
    async_add_entities(KombuchaNumber(entry.runtime_data, description) for description in NUMBERS)


class KombuchaNumber(KombuchaEntity, NumberEntity):
    """A number of the current batch: the last pH reading or an amount of sugar."""

    @property
    def native_value(self) -> float | None:
        """Return the value of the current batch."""
        return getattr(self.vessel.batch, self.entity_description.key)

    async def async_set_native_value(self, value: float) -> None:
        """Record a value."""
        await self.vessel.async_update_batch(**{self.entity_description.key: value})
