"""Sensors for the Kombucha integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_TEMPERATURE_SENSOR, Phase
from .entity import KombuchaEntity
from .vessel import KombuchaConfigEntry, Vessel

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class KombuchaSensorEntityDescription(SensorEntityDescription):
    """Describes a Kombucha sensor."""

    value_fn: Callable[[Vessel], str | int | datetime | None]
    attributes_fn: Callable[[Vessel], dict[str, Any] | None] = lambda vessel: None


SENSORS: tuple[KombuchaSensorEntityDescription, ...] = (
    KombuchaSensorEntityDescription(
        key="phase",
        translation_key="phase",
        device_class=SensorDeviceClass.ENUM,
        options=[phase.value for phase in Phase],
        value_fn=lambda vessel: vessel.batch.phase.value,
        # Lets dashboards find the linked temperature sensor.
        attributes_fn=lambda vessel: {CONF_TEMPERATURE_SENSOR: vessel.temperature_sensor},
    ),
    KombuchaSensorEntityDescription(
        key="days_in_phase",
        translation_key="days_in_phase",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.DAYS,
        suggested_display_precision=0,
        value_fn=lambda vessel: vessel.days_in_phase,
    ),
    KombuchaSensorEntityDescription(
        key="phase_due",
        translation_key="phase_due",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda vessel: vessel.phase_due,
    ),
    KombuchaSensorEntityDescription(
        key="bottled",
        translation_key="bottled",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda vessel: vessel.batch.f2_start,
    ),
    KombuchaSensorEntityDescription(
        key="finished",
        translation_key="finished",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda vessel: vessel.batch.finished,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KombuchaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors of a vessel."""
    async_add_entities(KombuchaSensor(entry.runtime_data, description) for description in SENSORS)


class KombuchaSensor(KombuchaEntity, SensorEntity):
    """A Kombucha sensor."""

    entity_description: KombuchaSensorEntityDescription

    @property
    def native_value(self) -> str | int | datetime | None:
        """Return the sensor value."""
        return self.entity_description.value_fn(self.vessel)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the extra attributes."""
        return self.entity_description.attributes_fn(self.vessel)
