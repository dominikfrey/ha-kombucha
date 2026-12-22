"""Texts for the Kombucha integration."""

from __future__ import annotations

from homeassistant.components.text import TextEntity, TextEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import KombuchaEntity
from .vessel import KombuchaConfigEntry

PARALLEL_UPDATES = 0

# The keys are the names of the batch fields.
TEXTS: tuple[TextEntityDescription, ...] = (
    TextEntityDescription(key="tea", translation_key="tea"),
    TextEntityDescription(key="additions", translation_key="additions"),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KombuchaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the texts of a vessel."""
    async_add_entities(KombuchaText(entry.runtime_data, description) for description in TEXTS)


class KombuchaText(KombuchaEntity, TextEntity):
    """A free text of the current batch."""

    @property
    def native_value(self) -> str:
        """Return the text of the current batch.

        Empty instead of None: text fields on dashboards would show "unknown" as their content.
        """
        return getattr(self.vessel.batch, self.entity_description.key) or ""

    async def async_set_value(self, value: str) -> None:
        """Record a text; an empty one clears it."""
        await self.vessel.async_update_batch(**{self.entity_description.key: value.strip() or None})
