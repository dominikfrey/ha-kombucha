"""Config and options flow for the Kombucha integration."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_NAME, Platform
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_F1_DAYS,
    CONF_F2_DAYS,
    CONF_TEMPERATURE_SENSOR,
    DEFAULT_F1_DAYS,
    DEFAULT_F2_DAYS,
    DOMAIN,
)

DAYS_SELECTOR = selector.NumberSelector(
    selector.NumberSelectorConfig(
        min=0.5,
        max=90,
        step=0.5,
        unit_of_measurement="d",
        mode=selector.NumberSelectorMode.BOX,
    )
)

OPTIONS_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_F1_DAYS, default=DEFAULT_F1_DAYS): DAYS_SELECTOR,
        vol.Required(CONF_F2_DAYS, default=DEFAULT_F2_DAYS): DAYS_SELECTOR,
        vol.Optional(CONF_TEMPERATURE_SENSOR): selector.EntitySelector(
            selector.EntitySelectorConfig(
                filter=selector.EntityFilterSelectorConfig(
                    domain=Platform.SENSOR, device_class=SensorDeviceClass.TEMPERATURE
                )
            )
        ),
    }
)

USER_SCHEMA = vol.Schema({vol.Required(CONF_NAME): selector.TextSelector()}).extend(
    OPTIONS_SCHEMA.schema
)


class KombuchaConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a vessel."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> KombuchaOptionsFlow:
        """Return the options flow."""
        return KombuchaOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the name, the durations and the temperature sensor."""
        errors: dict[str, str] = {}
        if user_input is not None:
            options = dict(user_input)
            name = options.pop(CONF_NAME).strip()
            if not name:
                errors[CONF_NAME] = "name_required"
            elif any(
                entry.title.casefold() == name.casefold() for entry in self._async_current_entries()
            ):
                errors[CONF_NAME] = "name_exists"
            else:
                return self.async_create_entry(title=name, data={}, options=options)

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input),
            errors=errors,
        )


class KombuchaOptionsFlow(OptionsFlowWithReload):
    """Change the durations and the temperature sensor of a vessel."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show the options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA, self.config_entry.options
            ),
        )
