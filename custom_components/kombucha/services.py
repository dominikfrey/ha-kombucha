"""Actions for the Kombucha integration."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_extract_config_entry_ids
from homeassistant.util import dt as dt_util

from .const import (
    ATTR_FINISHED_AT,
    ATTR_PH,
    ATTR_STARTED_AT,
    DOMAIN,
    PH_MAX,
    PH_MIN,
    SERVICE_FINISH,
    SERVICE_LOG_PH,
    SERVICE_START_F1,
    SERVICE_START_F2,
    Phase,
)
from .vessel import Vessel

PHASE_SERVICES: dict[str, Phase] = {
    SERVICE_START_F1: Phase.F1,
    SERVICE_START_F2: Phase.F2,
    SERVICE_FINISH: Phase.DONE,
}


async def _async_get_vessels(call: ServiceCall) -> list[Vessel]:
    """Return the targeted vessels, each once however many of its entities are targeted."""
    vessels: list[Vessel] = []
    for entry_id in await async_extract_config_entry_ids(call):
        entry = call.hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.domain != DOMAIN:
            continue
        if entry.state is not ConfigEntryState.LOADED:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="not_loaded",
                translation_placeholders={"vessel": entry.title},
            )
        vessels.append(entry.runtime_data)
    if not vessels:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_vessel")
    return vessels


async def _async_set_phase(call: ServiceCall) -> None:
    phase = PHASE_SERVICES[call.service]
    at = call.data.get(ATTR_FINISHED_AT if phase is Phase.DONE else ATTR_STARTED_AT)
    if at is not None:
        at = dt_util.as_utc(at)  # without an offset it is local time
    vessels = await _async_get_vessels(call)
    # Check all first, so a call for several vessels does not stop half way.
    for vessel in vessels:
        vessel.async_validate_phase(phase, at)
    for vessel in vessels:
        await vessel.async_set_phase(phase, at)


async def _async_log_ph(call: ServiceCall) -> None:
    for vessel in await _async_get_vessels(call):
        await vessel.async_log_ph(call.data[ATTR_PH])


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions."""
    for service, phase in PHASE_SERVICES.items():
        time_field = ATTR_FINISHED_AT if phase is Phase.DONE else ATTR_STARTED_AT
        hass.services.async_register(
            DOMAIN,
            service,
            _async_set_phase,
            schema=cv.make_entity_service_schema({vol.Optional(time_field): cv.datetime}),
        )
    hass.services.async_register(
        DOMAIN,
        SERVICE_LOG_PH,
        _async_log_ph,
        schema=cv.make_entity_service_schema(
            {vol.Required(ATTR_PH): vol.All(vol.Coerce(float), vol.Range(min=PH_MIN, max=PH_MAX))}
        ),
    )
