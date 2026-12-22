"""Fixtures for Kombucha tests."""

from __future__ import annotations

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.kombucha.const import (
    CONF_F1_DAYS,
    CONF_F2_DAYS,
    CONF_TEMPERATURE_SENSOR,
    DOMAIN,
)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable custom integrations in all tests."""
    return


def make_entry(title: str = "Jar 1") -> MockConfigEntry:
    """Return a config entry for a vessel."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=title,
        options={CONF_F1_DAYS: 7, CONF_F2_DAYS: 2.5, CONF_TEMPERATURE_SENSOR: "sensor.shelf"},
    )


@pytest.fixture
async def config_entry(hass) -> MockConfigEntry:
    """Return a vessel that is set up."""
    entry = make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry
