"""State of one fermentation vessel: phases, persistence, due timer and events."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_F1_DAYS,
    CONF_F2_DAYS,
    CONF_TEMPERATURE_SENSOR,
    DOMAIN,
    EVENT_DUE,
    EVENT_PHASE_CHANGED,
    Phase,
)

type KombuchaConfigEntry = ConfigEntry[Vessel]

STORAGE_VERSION = 1

# From which phases each phase can be entered. F1 can be finished directly, which covers
# batches without a second fermentation and batches that are thrown away. F2 can start in an
# empty vessel, which covers bottles that are tracked apart from the jar they are filled from.
ALLOWED_FROM: dict[Phase, tuple[Phase, ...]] = {
    Phase.F1: (Phase.IDLE, Phase.DONE),
    Phase.F2: (Phase.IDLE, Phase.F1, Phase.DONE),
    Phase.DONE: (Phase.F1, Phase.F2),
}


def get_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Return the store of a vessel."""
    return Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}")


@dataclass
class Batch:
    """The current batch, as persisted."""

    phase: Phase = Phase.IDLE
    f1_start: datetime | None = None
    f2_start: datetime | None = None
    finished: datetime | None = None
    ph: float | None = None
    due_fired: bool = False  # the due event was already sent for the current phase
    tea: str | None = None
    f1_sugar: float | None = None  # grams in the whole vessel
    f2_sugar: float | None = None  # grams per bottle
    additions: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Batch:
        """Restore a batch from storage."""
        return cls(
            phase=Phase(data["phase"]),
            f1_start=dt_util.parse_datetime(data["f1_start"]) if data["f1_start"] else None,
            f2_start=dt_util.parse_datetime(data["f2_start"]) if data["f2_start"] else None,
            # Missing in files written before version 0.3.0.
            finished=dt_util.parse_datetime(data["finished"]) if data.get("finished") else None,
            ph=data["ph"],
            due_fired=data["due_fired"],
            # Missing in files written before version 0.4.0.
            tea=data.get("tea"),
            f1_sugar=data.get("f1_sugar"),
            f2_sugar=data.get("f2_sugar"),
            additions=data.get("additions"),
        )

    def as_dict(self) -> dict[str, Any]:
        """Return the batch in its storage format."""
        return {
            "phase": self.phase.value,
            "f1_start": self.f1_start.isoformat() if self.f1_start else None,
            "f2_start": self.f2_start.isoformat() if self.f2_start else None,
            "finished": self.finished.isoformat() if self.finished else None,
            "ph": self.ph,
            "due_fired": self.due_fired,
            "tea": self.tea,
            "f1_sugar": self.f1_sugar,
            "f2_sugar": self.f2_sugar,
            "additions": self.additions,
        }


class Vessel:
    """A fermentation vessel and its current batch."""

    def __init__(self, hass: HomeAssistant, entry: KombuchaConfigEntry) -> None:
        """Initialize the vessel."""
        self.hass = hass
        self.entry = entry
        self.batch = Batch()
        self._store = get_store(hass, entry.entry_id)
        self._listeners: set[CALLBACK_TYPE] = set()
        self._cancel_timer: CALLBACK_TYPE | None = None
        self._cancel_at_started: CALLBACK_TYPE | None = None
        self._running = False

    async def async_load(self) -> None:
        """Restore the batch from storage."""
        if (data := await self._store.async_load()) is not None:
            self.batch = Batch.from_dict(data)

    @callback
    def async_start(self) -> None:
        """Start tracking time once Home Assistant is up.

        A phase can become due while Home Assistant is down. Waiting for the start makes
        sure the automations that listen for the due event are loaded.
        """

        async def _started(_hass: HomeAssistant) -> None:
            self._running = True
            await self._async_refresh()

        self._cancel_at_started = async_at_started(self.hass, _started)

    @callback
    def async_stop(self) -> None:
        """Stop tracking time."""
        self._running = False
        if self._cancel_at_started:
            self._cancel_at_started()
            self._cancel_at_started = None
        self._async_cancel_timer()

    @property
    def temperature_sensor(self) -> str | None:
        """Return the entity ID of the linked temperature sensor."""
        return self.entry.options.get(CONF_TEMPERATURE_SENSOR)

    @property
    def phase_start(self) -> datetime | None:
        """Return when the current fermentation started, None while idle or done."""
        if self.batch.phase is Phase.F1:
            return self.batch.f1_start
        if self.batch.phase is Phase.F2:
            return self.batch.f2_start
        return None

    @property
    def phase_due(self) -> datetime | None:
        """Return when the current fermentation reaches its configured duration."""
        if (start := self.phase_start) is None:
            return None
        key = CONF_F1_DAYS if self.batch.phase is Phase.F1 else CONF_F2_DAYS
        return start + timedelta(days=self.entry.options[key])

    @property
    def is_due(self) -> bool:
        """Return whether the current fermentation reached its configured duration."""
        return (due := self.phase_due) is not None and dt_util.utcnow() >= due

    @property
    def days_in_phase(self) -> int | None:
        """Return the full days since the current fermentation started."""
        if (start := self.phase_start) is None:
            return None
        return max((dt_util.utcnow() - start).days, 0)

    @callback
    def async_add_listener(self, listener: CALLBACK_TYPE) -> Callable[[], None]:
        """Call listener whenever the vessel changes. Returns the unsubscribe function."""
        self._listeners.add(listener)
        return lambda: self._listeners.discard(listener)

    @callback
    def async_validate_phase(self, phase: Phase, at: datetime | None = None) -> None:
        """Raise if the phase cannot be entered now, e.g. when an NFC tag is scanned twice.

        at is for a change that happened earlier than it is recorded.
        """
        if self.batch.phase not in ALLOWED_FROM[phase]:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key=f"cannot_enter_{phase}",
                translation_placeholders={"vessel": self.entry.title},
            )
        if at is None:
            return
        if at > dt_util.utcnow():
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="time_in_future"
            )
        if self.phase_start and at < self.phase_start:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="time_before_phase",
                translation_placeholders={"vessel": self.entry.title},
            )

    async def async_set_phase(self, phase: Phase, at: datetime | None = None) -> None:
        """Enter a phase, now or at an earlier time."""
        self.async_validate_phase(phase, at)
        old_phase = self.batch.phase
        at = at or dt_util.utcnow()
        # What was entered in an idle vessel already belongs to the batch that starts now.
        if old_phase is Phase.DONE:
            self.batch = Batch()
        self.batch.phase = phase
        self.batch.due_fired = False
        if phase is Phase.F1:
            self.batch.f1_start = at
        elif phase is Phase.F2:
            self.batch.f2_start = at
        else:
            self.batch.finished = at
        await self._async_save()
        self.hass.bus.async_fire(
            EVENT_PHASE_CHANGED,
            {**self._event_data(), "from_phase": old_phase.value, "to_phase": phase.value},
        )
        await self._async_refresh()

    async def async_log_ph(self, value: float) -> None:
        """Record a manual pH reading."""
        await self.async_update_batch(ph=value)

    async def async_update_batch(self, **values: float | str | None) -> None:
        """Change details of the current batch, such as the recipe."""
        for key, value in values.items():
            setattr(self.batch, key, value)
        await self._async_save()
        self._async_notify()

    async def _async_refresh(self, _now: datetime | None = None) -> None:
        """Update entities, send the due event if needed and schedule the next refresh."""
        self._async_cancel_timer()
        self._async_notify()
        if not self._running or (due := self.phase_due) is None:
            return

        now = dt_util.utcnow()
        start = self.phase_start
        next_refresh = start + timedelta(days=self.days_in_phase + 1)
        if now < due:
            next_refresh = min(next_refresh, due)
        self._cancel_timer = async_track_point_in_utc_time(
            self.hass, self._async_refresh, next_refresh
        )

        # A longer duration can make a due phase not due again, so follow both directions.
        if (is_due := now >= due) == self.batch.due_fired:
            return
        self.batch.due_fired = is_due
        if is_due:
            self.hass.bus.async_fire(
                EVENT_DUE,
                {
                    **self._event_data(),
                    "phase": self.batch.phase.value,
                    "started_at": start.isoformat(),
                    "due_at": due.isoformat(),
                },
            )
        await self._async_save()

    def _event_data(self) -> dict[str, Any]:
        """Return the event data that identifies this vessel."""
        device = dr.async_get(self.hass).async_get_device_by_identifier(
            (DOMAIN, self.entry.entry_id), self.entry.entry_id
        )
        return {"vessel": self.entry.title, "device_id": device.id if device else None}

    async def _async_save(self) -> None:
        await self._store.async_save(self.batch.as_dict())

    @callback
    def _async_notify(self) -> None:
        for listener in list(self._listeners):
            listener()

    @callback
    def _async_cancel_timer(self) -> None:
        if self._cancel_timer:
            self._cancel_timer()
            self._cancel_timer = None
