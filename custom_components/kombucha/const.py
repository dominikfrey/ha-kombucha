"""Constants for the Kombucha integration."""

from __future__ import annotations

from enum import StrEnum

DOMAIN = "kombucha"

CONF_F1_DAYS = "f1_days"
CONF_F2_DAYS = "f2_days"
CONF_TEMPERATURE_SENSOR = "temperature_sensor"

DEFAULT_F1_DAYS = 7
DEFAULT_F2_DAYS = 3

ATTR_PH = "ph"
ATTR_STARTED_AT = "started_at"
ATTR_FINISHED_AT = "finished_at"
PH_MIN = 0
PH_MAX = 14

SERVICE_START_F1 = "start_f1"
SERVICE_START_F2 = "start_f2"
SERVICE_FINISH = "finish"
SERVICE_LOG_PH = "log_ph"

EVENT_PHASE_CHANGED = "kombucha_phase_changed"
EVENT_DUE = "kombucha_due"


class Phase(StrEnum):
    """Fermentation phase of a vessel."""

    IDLE = "idle"
    F1 = "f1"
    F2 = "f2"
    DONE = "done"
