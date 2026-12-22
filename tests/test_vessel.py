"""Tests for phases, actions, events and persistence."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from pytest_homeassistant_custom_component.common import (
    async_capture_events,
    async_fire_time_changed,
)
import voluptuous as vol

from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import CoreState
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util

from .conftest import make_entry
from custom_components.kombucha.const import DOMAIN, EVENT_DUE, EVENT_PHASE_CHANGED

START = datetime(2026, 12, 1, 8, 0, tzinfo=dt_util.UTC)
JAR = {"entity_id": "sensor.jar_1_phase"}


@pytest.fixture(autouse=True)
def frozen(freezer):
    """Start every test at a fixed time."""
    freezer.move_to(START)
    return freezer


def _state(hass, entity: str) -> str:
    domain, key = entity.split(".")
    return hass.states.get(f"{domain}.jar_1_{key}").state


async def _call(hass, service: str, target=JAR, **data) -> None:
    await hass.services.async_call(DOMAIN, service, {**target, **data}, blocking=True)
    await hass.async_block_till_done()


async def _go_to(hass, freezer, **delta) -> None:
    freezer.move_to(START + timedelta(**delta))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def test_idle(hass, config_entry) -> None:
    """A new vessel is idle and has no batch data."""
    assert _state(hass, "sensor.phase") == "idle"
    assert _state(hass, "sensor.days_in_phase") == "unknown"
    assert _state(hass, "sensor.phase_due") == "unknown"
    assert _state(hass, "binary_sensor.due") == "off"
    assert _state(hass, "number.ph") == "unknown"
    assert hass.states.get("sensor.jar_1_phase").attributes["temperature_sensor"] == "sensor.shelf"


async def test_full_batch(hass, config_entry, freezer) -> None:
    """A batch runs through all phases with the right values and events."""
    changes = async_capture_events(hass, EVENT_PHASE_CHANGED)
    dues = async_capture_events(hass, EVENT_DUE)
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, config_entry.entry_id), config_entry.entry_id
    )

    await _call(hass, "start_f1")
    assert _state(hass, "sensor.phase") == "f1"
    assert _state(hass, "sensor.days_in_phase") == "0"
    assert _state(hass, "sensor.phase_due") == "2026-12-08T08:00:00+00:00"

    await _go_to(hass, freezer, days=1)
    assert _state(hass, "sensor.days_in_phase") == "1"
    await _go_to(hass, freezer, days=6, hours=23)
    assert _state(hass, "binary_sensor.due") == "off"
    assert not dues

    await _go_to(hass, freezer, days=7)
    assert _state(hass, "binary_sensor.due") == "on"
    assert _state(hass, "sensor.days_in_phase") == "7"
    assert [event.data for event in dues] == [
        {
            "vessel": "Jar 1",
            "device_id": device.id,
            "phase": "f1",
            "started_at": "2026-12-01T08:00:00+00:00",
            "due_at": "2026-12-08T08:00:00+00:00",
        }
    ]
    # Overdue: days keep counting, the event is not repeated.
    await _go_to(hass, freezer, days=8)
    assert _state(hass, "sensor.days_in_phase") == "8"
    assert len(dues) == 1

    await _call(hass, "start_f2")
    assert _state(hass, "binary_sensor.due") == "off"
    assert _state(hass, "sensor.phase_due") == "2026-12-11T20:00:00+00:00"
    # Half days: due falls between two day changes.
    await _go_to(hass, freezer, days=10, hours=12)
    assert _state(hass, "binary_sensor.due") == "on"
    assert _state(hass, "sensor.days_in_phase") == "2"
    assert [event.data["phase"] for event in dues] == ["f1", "f2"]

    await _call(hass, "finish")
    assert _state(hass, "sensor.phase") == "done"
    assert _state(hass, "sensor.days_in_phase") == "unknown"
    assert _state(hass, "binary_sensor.due") == "off"
    assert [(e.data["from_phase"], e.data["to_phase"]) for e in changes] == [
        ("idle", "f1"),
        ("f1", "f2"),
        ("f2", "done"),
    ]
    assert changes[0].data["device_id"] == device.id


async def test_invalid_transitions(hass, config_entry) -> None:
    """Actions that do not fit the phase fail and change nothing."""
    changes = async_capture_events(hass, EVENT_PHASE_CHANGED)
    with pytest.raises(ServiceValidationError):
        await _call(hass, "finish")
    await _call(hass, "start_f1")
    due = _state(hass, "sensor.phase_due")
    with pytest.raises(ServiceValidationError):
        await _call(hass, "start_f1")
    assert _state(hass, "sensor.phase_due") == due
    assert len(changes) == 1

    await _call(hass, "start_f2")
    for service in ("start_f1", "start_f2"):
        with pytest.raises(ServiceValidationError):
            await _call(hass, service)
    assert len(changes) == 2


async def test_start_earlier(hass, config_entry, freezer) -> None:
    """A phase can be recorded later than it began."""
    dues = async_capture_events(hass, EVENT_DUE)
    await hass.config.async_set_time_zone("Europe/Zurich")
    # Without an offset it is local time.
    await _call(hass, "start_f1", started_at="2026-11-29 20:00:00")
    assert _state(hass, "sensor.days_in_phase") == "1"
    assert _state(hass, "sensor.phase_due") == "2026-12-06T19:00:00+00:00"
    assert not dues

    with pytest.raises(ServiceValidationError, match="before the current phase"):
        await _call(hass, "start_f2", started_at="2026-11-29 19:59:00")
    assert _state(hass, "sensor.phase") == "f1"

    # Already due when recorded: the event follows right away, once.
    await _go_to(hass, freezer, days=5)
    await _call(hass, "start_f2", started_at="2026-12-03T08:00:00+00:00")
    assert _state(hass, "sensor.days_in_phase") == "3"
    assert _state(hass, "binary_sensor.due") == "on"
    assert [event.data["started_at"] for event in dues] == ["2026-12-03T08:00:00+00:00"]


async def test_invalid_start_time(hass, config_entry) -> None:
    """A start in the future is refused, and finish takes an end time instead."""
    with pytest.raises(ServiceValidationError, match="future"):
        await _call(hass, "start_f1", started_at="2026-12-01T08:01:00+00:00")
    with pytest.raises(vol.Invalid):
        await _call(hass, "start_f1", started_at="yesterday")
    assert _state(hass, "sensor.phase") == "idle"
    await _call(hass, "start_f1")
    with pytest.raises(vol.Invalid):
        await _call(hass, "finish", started_at="2026-12-01T08:00:00+00:00")
    assert _state(hass, "sensor.phase") == "f1"


async def test_bottles(hass, config_entry, freezer) -> None:
    """Bottles run F2 on their own while the jar takes the next F1."""
    entry = make_entry("Bottles")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    bottles = {"entity_id": "sensor.bottles_phase"}

    def bottle_state(key: str) -> str:
        return hass.states.get(f"sensor.bottles_{key}").state

    await _call(hass, "start_f1")
    await _go_to(hass, freezer, days=7)
    await _call(hass, "finish")
    await _call(hass, "start_f2", bottles)
    await _call(hass, "start_f1")
    assert _state(hass, "sensor.phase") == "f1"
    assert _state(hass, "sensor.finished") == "unknown"
    assert bottle_state("phase") == "f2"
    assert bottle_state("bottled") == "2026-12-08T08:00:00+00:00"
    assert bottle_state("phase_due") == "2026-12-10T20:00:00+00:00"

    await _go_to(hass, freezer, days=10)
    await _call(hass, "log_ph", bottles, ph=3.0)
    with pytest.raises(ServiceValidationError, match="before the current phase"):
        await _call(hass, "finish", bottles, finished_at="2026-12-08T07:00:00+00:00")
    await _call(hass, "finish", bottles, finished_at="2026-12-10T21:00:00+00:00")
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert bottle_state("phase") == "done"
    assert bottle_state("bottled") == "2026-12-08T08:00:00+00:00"
    assert bottle_state("finished") == "2026-12-10T21:00:00+00:00"

    # The next filling is a new batch.
    await _go_to(hass, freezer, days=14)
    await _call(hass, "start_f2", bottles)
    assert bottle_state("bottled") == "2026-12-15T08:00:00+00:00"
    assert bottle_state("finished") == "unknown"
    assert hass.states.get("number.bottles_ph").state == "unknown"


async def test_load_older_storage(hass, hass_storage) -> None:
    """A batch stored before the finish time existed is kept."""
    entry = make_entry()
    entry.add_to_hass(hass)
    key = f"{DOMAIN}.{entry.entry_id}"
    hass_storage[key] = {
        "version": 1,
        "minor_version": 1,
        "key": key,
        "data": {
            "phase": "f1",
            "f1_start": "2026-11-30T19:00:00+00:00",
            "f2_start": None,
            "ph": 3.4,
            "due_fired": False,
        },
    }
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert _state(hass, "sensor.phase") == "f1"
    assert _state(hass, "sensor.phase_due") == "2026-12-07T19:00:00+00:00"
    assert _state(hass, "sensor.finished") == "unknown"
    assert _state(hass, "text.tea") == ""
    assert _state(hass, "number.sugar_f1") == "unknown"


async def test_recipe(hass, config_entry) -> None:
    """The recipe is kept over a reload and cleared by the next batch."""
    recipe = {
        "text.tea": "Black and green",
        "number.sugar_f1": 210.0,
        "number.sugar_per_bottle": 2.5,
        "text.additions": "Ginger, lemon juice",
    }

    async def _set(entity: str, value) -> None:
        domain, key = entity.split(".")
        await hass.services.async_call(
            domain,
            "set_value",
            {"entity_id": f"{domain}.jar_1_{key}", "value": value},
            blocking=True,
        )

    await _call(hass, "start_f1")
    for entity, value in recipe.items():
        await _set(entity, value)
    await _call(hass, "start_f2")
    await _call(hass, "finish")
    assert await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    for entity, value in recipe.items():
        assert _state(hass, entity) == str(value)

    await _set("text.additions", " ")
    assert _state(hass, "text.additions") == ""

    await _call(hass, "start_f1")
    for entity in recipe:
        assert _state(hass, entity) == ("" if entity.startswith("text.") else "unknown")


async def test_recipe_entered_while_idle(hass, config_entry) -> None:
    """A recipe entered in an idle vessel survives the start."""
    await hass.services.async_call(
        "text", "set_value", {"entity_id": "text.jar_1_tea", "value": "Oolong"}, blocking=True
    )
    await _call(hass, "start_f1")
    assert _state(hass, "text.tea") == "Oolong"


async def test_ph(hass, config_entry) -> None:
    """The pH can be set through the action and the number, and resets with a new batch."""
    await _call(hass, "start_f1")
    await _call(hass, "log_ph", ph=3.42)
    assert _state(hass, "number.ph") == "3.42"
    await hass.services.async_call(
        "number", "set_value", {"entity_id": "number.jar_1_ph", "value": 3.1}, blocking=True
    )
    assert _state(hass, "number.ph") == "3.1"
    with pytest.raises(vol.Invalid):
        await _call(hass, "log_ph", ph=15)
    await _call(hass, "finish")
    assert _state(hass, "number.ph") == "3.1"
    await _call(hass, "start_f1")
    assert _state(hass, "number.ph") == "unknown"


async def test_targets(hass, config_entry) -> None:
    """A device target acts once per vessel; other vessels and targets are left alone."""
    other = make_entry("Jar 2")
    other.add_to_hass(hass)
    assert await hass.config_entries.async_setup(other.entry_id)
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, config_entry.entry_id), config_entry.entry_id
    )
    await _call(hass, "start_f1", {"device_id": device.id})
    assert _state(hass, "sensor.phase") == "f1"
    assert hass.states.get("sensor.jar_2_phase").state == "idle"

    # Jar 1 cannot start again, so jar 2 must not start either.
    both = {"entity_id": ["sensor.jar_1_phase", "sensor.jar_2_phase"]}
    with pytest.raises(ServiceValidationError):
        await _call(hass, "start_f1", both)
    assert hass.states.get("sensor.jar_2_phase").state == "idle"

    with pytest.raises(ServiceValidationError):
        await _call(hass, "start_f1", {"entity_id": "sensor.shelf"})

    assert await hass.config_entries.async_unload(other.entry_id)
    with pytest.raises(ServiceValidationError):
        await _call(hass, "start_f1", {"entity_id": "sensor.jar_2_phase"})


async def test_due_while_down(hass, config_entry, freezer) -> None:
    """A phase that got due during a restart sends the event once, after startup."""
    dues = async_capture_events(hass, EVENT_DUE)
    await _call(hass, "start_f1")
    await _call(hass, "log_ph", ph=3.4)
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await _go_to(hass, freezer, days=9)
    assert not dues

    hass.set_state(CoreState.starting)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert _state(hass, "sensor.phase") == "f1"
    assert _state(hass, "sensor.days_in_phase") == "9"
    assert _state(hass, "number.ph") == "3.4"
    assert _state(hass, "binary_sensor.due") == "on"
    assert not dues

    hass.set_state(CoreState.running)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STARTED)
    await hass.async_block_till_done()
    assert len(dues) == 1

    assert await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert len(dues) == 1


async def test_longer_duration_makes_due_again(hass, config_entry, freezer) -> None:
    """After extending a due phase, the event is sent again at the new time."""
    dues = async_capture_events(hass, EVENT_DUE)
    await _call(hass, "start_f1")
    await _go_to(hass, freezer, days=7)
    assert len(dues) == 1
    hass.config_entries.async_update_entry(
        config_entry, options={**config_entry.options, "f1_days": 9}
    )
    await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert _state(hass, "binary_sensor.due") == "off"
    await _go_to(hass, freezer, days=9)
    assert _state(hass, "binary_sensor.due") == "on"
    assert len(dues) == 2


async def test_remove_deletes_storage(hass, config_entry, hass_storage) -> None:
    """Removing a vessel removes its file."""
    await _call(hass, "start_f1")
    key = f"{DOMAIN}.{config_entry.entry_id}"
    assert hass_storage[key]["data"]["f1_start"] == START.isoformat()
    await hass.config_entries.async_remove(config_entry.entry_id)
    await hass.async_block_till_done()
    assert key not in hass_storage
