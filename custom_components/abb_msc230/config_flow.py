"""Config flow for ABB MSC230."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from bleak.exc import BleakError
import voluptuous as vol

from homeassistant.components.bluetooth import (
    BluetoothServiceInfoBleak,
    async_ble_device_from_address,
    async_discovered_service_info,
)
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import callback
from homeassistant.helpers.selector import SelectSelector, SelectSelectorConfig

from .agent import async_register_agent
from .const import CONF_CONTROL_MODE, DOMAIN, MODE_ECO_SPEED, MODE_MIN_SPEED
from .msc230 import MANUFACTURER_ID, async_write_settings, parse_advertisement

_LOGGER = logging.getLogger(__name__)


def _name(info: BluetoothServiceInfoBleak) -> str:
    adv = parse_advertisement(info.manufacturer_data.get(MANUFACTURER_ID, b""))
    return f"MSC230 {adv.name}" if adv and adv.name else "MSC230"


class MSC230ConfigFlow(ConfigFlow, domain=DOMAIN):
    """Config flow: discover, pair by turning the knob, fill calendar."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize."""
        self._info: BluetoothServiceInfoBleak | None = None
        self._discovered: dict[str, BluetoothServiceInfoBleak] = {}
        self._pair_task: asyncio.Task[bool] | None = None

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """Handle bluetooth discovery."""
        await self.async_set_unique_id(discovery_info.address)
        self._abort_if_unique_id_configured()
        self._info = discovery_info
        self.context["title_placeholders"] = {"name": _name(discovery_info)}
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm discovery."""
        if user_input is not None:
            return await self.async_step_pair()
        self._set_confirm_only()
        return self.async_show_form(
            step_id="bluetooth_confirm",
            description_placeholders={"name": _name(self._info)},
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick a discovered device."""
        if user_input is not None:
            address = user_input[CONF_ADDRESS]
            await self.async_set_unique_id(address, raise_on_progress=False)
            self._abort_if_unique_id_configured()
            self._info = self._discovered[address]
            return await self.async_step_pair()

        current = self._async_current_ids(include_ignore=False)
        for info in async_discovered_service_info(self.hass, connectable=True):
            if info.address not in current and MANUFACTURER_ID in info.manufacturer_data:
                self._discovered[info.address] = info
        if not self._discovered:
            return self.async_abort(reason="no_devices_found")
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ADDRESS): vol.In(
                        {a: f"{_name(i)} ({a})" for a, i in self._discovered.items()}
                    )
                }
            ),
        )

    async def async_step_pair(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Connect and wait for the user to confirm pairing with the knob."""
        if self._pair_task is None:
            self._pair_task = self.hass.async_create_task(self._async_pair())
        if not self._pair_task.done():
            return self.async_show_progress(
                step_id="pair", progress_action="pair", progress_task=self._pair_task
            )
        ok = self._pair_task.result()
        self._pair_task = None
        return self.async_show_progress_done(
            next_step_id="finish" if ok else "pair_failed"
        )

    async def _async_pair(self) -> bool:
        ble_device = (
            async_ble_device_from_address(self.hass, self._info.address, connectable=True)
            or self._info.device
        )
        unregister_agent = await async_register_agent()
        try:
            # Pair, then fill the calendar with eco program
            await async_write_settings(ble_device, fill_calendar=True, pair=True)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning(
                "Pairing with %s failed: %s",
                self._info.address,
                err,
                exc_info=not isinstance(err, (BleakError, TimeoutError)),
            )
            return False
        finally:
            if unregister_agent:
                await unregister_agent()
        return True

    async def async_step_pair_failed(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Offer to retry pairing."""
        if user_input is not None:
            return await self.async_step_pair()
        return self.async_show_form(step_id="pair_failed")

    async def async_step_finish(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Create the entry."""
        return self.async_create_entry(title=_name(self._info), data={})

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> OptionsFlow:
        """Get the options flow."""
        return MSC230OptionsFlow()


class MSC230OptionsFlow(OptionsFlow):
    """Options: control mode."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_CONTROL_MODE,
                        default=self.config_entry.options.get(
                            CONF_CONTROL_MODE, MODE_ECO_SPEED
                        ),
                    ): SelectSelector(
                        SelectSelectorConfig(
                            options=[MODE_ECO_SPEED, MODE_MIN_SPEED],
                            translation_key=CONF_CONTROL_MODE,
                        )
                    )
                }
            ),
        )
