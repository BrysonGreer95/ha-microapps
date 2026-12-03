"""Config flow for Micro Apps: one entry, no options."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult


class MicroAppsConfigFlow(ConfigFlow, domain="microapps"):
    """Add Micro Apps with one click."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Confirm, then create the entry."""
        if user_input is not None:
            return self.async_create_entry(title="Micro Apps", data={})
        return self.async_show_form(step_id="user")
