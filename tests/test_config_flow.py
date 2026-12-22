"""Tests for the config and options flow."""

from __future__ import annotations

from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType

from custom_components.kombucha.const import DOMAIN

OPTIONS = {"f1_days": 8, "f2_days": 3, "temperature_sensor": "sensor.shelf"}


async def _add(hass, user_input):
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert flow["type"] is FlowResultType.FORM
    return await hass.config_entries.flow.async_configure(flow["flow_id"], user_input)


async def test_add_vessel(hass) -> None:
    """A vessel is created from the form."""
    result = await _add(hass, {"name": " Jar A ", **OPTIONS})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Jar A"
    assert result["options"] == OPTIONS


async def test_defaults(hass) -> None:
    """Only the name is needed."""
    result = await _add(hass, {"name": "Jar A"})
    assert result["options"] == {"f1_days": 7, "f2_days": 3}


async def test_name_errors(hass, config_entry) -> None:
    """Names must be unique and not blank; the form can be corrected."""
    assert (await _add(hass, {"name": "  "}))["errors"] == {"name": "name_required"}
    result = await _add(hass, {"name": "jar 1"})
    assert result["errors"] == {"name": "name_exists"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"name": "Jar 2"})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_options_reload_and_clear_sensor(hass, config_entry) -> None:
    """New durations apply to the running phase and the sensor can be removed."""
    await hass.services.async_call(
        DOMAIN, "start_f1", {"entity_id": "sensor.jar_1_phase"}, blocking=True
    )
    before = hass.states.get("sensor.jar_1_phase_due").state
    flow = await hass.config_entries.options.async_init(config_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        flow["flow_id"], {"f1_days": 9, "f2_days": 3}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert config_entry.options == {"f1_days": 9, "f2_days": 3}
    phase = hass.states.get("sensor.jar_1_phase")
    assert phase.state == "f1"
    assert phase.attributes["temperature_sensor"] is None
    assert hass.states.get("sensor.jar_1_phase_due").state > before
