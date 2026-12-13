"""Coordinator for ABB MSC230."""

from __future__ import annotations

import asyncio
from dataclasses import replace
import logging
from typing import Any

from bleak.exc import BleakError

from homeassistant.components import bluetooth
from homeassistant.components.bluetooth.passive_update_coordinator import (
    PassiveBluetoothDataUpdateCoordinator,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_call_later

from .const import CONF_CONTROL_MODE, DOMAIN, MODE_ECO_SPEED, WRITE_DELAY, WRITE_RETRY_DELAYS
from .msc230 import (
    MANUFACTURER_ID,
    Advertisement,
    Settings,
    Versions,
    async_write_settings,
    parse_advertisement,
)

_LOGGER = logging.getLogger(__name__)


class MSC230Coordinator(PassiveBluetoothDataUpdateCoordinator):
    """Tracks advertisements and writes settings with a delay."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        settings: Settings,
        versions: Versions | None,
    ) -> None:
        """Initialize."""
        super().__init__(
            hass,
            _LOGGER,
            entry.unique_id,
            bluetooth.BluetoothScanningMode.PASSIVE,
            connectable=True,
        )
        self._entry = entry
        self.title = entry.title
        self.control_mode: str = entry.options.get(CONF_CONTROL_MODE, MODE_ECO_SPEED)
        self.settings = settings
        self.versions = versions
        self.advertisement: Advertisement | None = None
        self.min_speed = 0  # HA side minimum speed, set by the number entity
        self.led_follow = False  # LED brightness follows fan speed (switch entity)
        self.led_max = 100  # max LED brightness when following (number entity)
        self._pending: dict[str, Any] = {}
        self._unsub_write: CALLBACK_TYPE | None = None
        self._write_lock = asyncio.Lock()
        self._write_failures = 0
        self._shutdown = False

    @callback
    def _async_handle_bluetooth_event(
        self,
        service_info: bluetooth.BluetoothServiceInfoBleak,
        change: bluetooth.BluetoothChange,
    ) -> None:
        if (data := service_info.manufacturer_data.get(MANUFACTURER_ID)) and (
            adv := parse_advertisement(data)
        ):
            old = self.advertisement
            if not old or (old.speed, old.eco) != (adv.speed, adv.eco):
                _LOGGER.debug(
                    "Advertisement: speed %.1f %%, program %s",
                    adv.speed,
                    "eco" if adv.eco else "knob",
                )
            self.advertisement = adv
        super()._async_handle_bluetooth_event(service_info, change)

    @property
    def _issue_id(self) -> str:
        return f"write_failed_{self.address}"

    @property
    def pending(self) -> bool:
        """True while changes are waiting to be written."""
        return bool(self._pending)

    @property
    def target(self) -> Settings:
        """Settings including changes not yet written."""
        return replace(self.settings, **self._pending)

    @property
    def _speed_key(self) -> str:
        """Setting the fan speed controls in the current control mode."""
        return "eco_speed" if self.control_mode == MODE_ECO_SPEED else "power_min"

    @property
    def percentage(self) -> int:
        """Fan percentage in HA scale (the device can't be turned off)."""
        return max(1, self.from_device(getattr(self.target, self._speed_key)))

    def _mode_settings(self) -> dict[str, Any]:
        """Settings required by the control mode.

        In eco mode the device clamps the eco speed to power_min, so keep it at
        zero and let the HA side minimum speed handle the lower limit.
        """
        if self.control_mode == MODE_ECO_SPEED:
            return {"program_eco": True, "power_min": 0}
        return {"program_eco": False}

    @callback
    def async_apply_control_mode(self) -> None:
        """Write the settings required by the control mode if they differ."""
        target = self.target
        changes = {
            k: v for k, v in self._mode_settings().items() if getattr(target, k) != v
        }
        if changes:
            self.async_request(**changes)

    @callback
    def async_set_percentage(self, percentage: int) -> None:
        """Set fan speed."""
        percentage = max(1, percentage)
        changes = {
            **self._mode_settings(),
            self._speed_key: self.to_device(percentage),
        }
        if self.led_follow:
            changes["led_brightness"] = self._led_for(percentage)
        self.async_request(**changes)

    def _led_for(self, percentage: int) -> int:
        """LED brightness for a fan percentage when following."""
        return round(self.led_max * percentage / 100)

    @callback
    def async_set_led_follow(self, follow: bool) -> None:
        """Enable/disable LED following; current brightness becomes the max."""
        self.led_follow = follow
        if follow:
            self.led_max = self.target.led_brightness
            brightness = self._led_for(self.percentage)
            if brightness != self.target.led_brightness:
                self.async_request(led_brightness=brightness)
                return
        self.async_update_listeners()

    @callback
    def async_set_led_brightness(self, value: int) -> None:
        """Set LED brightness, or the max brightness when following."""
        if self.led_follow:
            self.led_max = value
            self.async_request(led_brightness=self._led_for(self.percentage))
        else:
            self.async_request(led_brightness=value)

    @callback
    def async_set_min_speed(self, value: int) -> None:
        """Change min speed keeping the HA percentage, rewriting the device value."""
        percentage = self.percentage
        self.min_speed = value
        speed = self.to_device(percentage)
        if speed != getattr(self.target, self._speed_key):
            self.async_request(**{self._speed_key: speed})
        else:
            self.async_update_listeners()

    def to_device(self, percentage: int) -> int:
        """Map HA percentage 0-100 to device speed min_speed-100."""
        if percentage <= 0:
            return 0
        return round(self.min_speed + (100 - self.min_speed) * percentage / 100)

    def from_device(self, speed: float) -> int:
        """Map device speed to HA percentage."""
        if speed <= 0:
            return 0
        pct = round((speed - self.min_speed) * 100 / (100 - self.min_speed))
        return max(1, min(pct, 100))

    @callback
    def async_request(self, **changes: Any) -> None:
        """Queue settings changes, written after WRITE_DELAY of no new changes.

        Values already in effect (device value or a queued change) are skipped,
        so repeating the same command doesn't connect to the device.
        """
        target = self.target
        changes = {k: v for k, v in changes.items() if getattr(target, k) != v}
        if not changes:
            return
        self._pending.update(changes)
        # Changes reverted back to the device value need no write. Not while a
        # write is running: the device may be getting the value just reverted.
        if not self._write_lock.locked():
            self._pending = {
                k: v
                for k, v in self._pending.items()
                if getattr(self.settings, k) != v
            }
        self._write_failures = 0
        if self._pending:
            self._schedule_write(WRITE_DELAY)
        else:
            self.async_cancel_write()
        self.async_update_listeners()

    @callback
    def _schedule_write(self, delay: float) -> None:
        self.async_cancel_write()
        if self._shutdown:
            return
        self._unsub_write = async_call_later(self.hass, delay, self._write_later)

    @callback
    def async_shutdown_writes(self) -> None:
        """Stop writing and clear a failure notice (on unload).

        A running write task is cancelled by the entry, as it was created with it.
        """
        self._shutdown = True
        self.async_cancel_write()
        ir.async_delete_issue(self.hass, DOMAIN, self._issue_id)

    @callback
    def async_cancel_write(self) -> None:
        """Cancel a scheduled write."""
        if self._unsub_write:
            self._unsub_write()
            self._unsub_write = None

    @callback
    def _write_later(self, _now: Any) -> None:
        self._unsub_write = None
        if self._shutdown:
            return
        self._entry.async_create_background_task(
            self.hass, self._async_write(), f"abb_msc230 write {self.address}"
        )

    async def _async_write(self) -> None:
        async with self._write_lock:
            pending = dict(self._pending)
            if not pending:
                return
            ble_device = bluetooth.async_ble_device_from_address(
                self.hass, self.address, connectable=True
            )
            try:
                if not ble_device:
                    raise BleakError("device not found")
                self.settings = await async_write_settings(ble_device, **pending)
            except Exception as err:  # noqa: BLE001
                if self._shutdown:
                    return
                unexpected = not isinstance(err, (BleakError, TimeoutError))
                self._write_failures += 1
                if self._write_failures <= len(WRITE_RETRY_DELAYS):
                    delay = WRITE_RETRY_DELAYS[self._write_failures - 1]
                    _LOGGER.warning(
                        "Writing settings to %s failed, retrying in %s s: %s",
                        self.address,
                        delay,
                        err,
                        exc_info=unexpected,
                    )
                    if not self._unsub_write:  # a new change may have scheduled one
                        self._schedule_write(delay)
                    return
                _LOGGER.error(
                    "Writing settings to %s failed, discarding changes: %s",
                    self.address,
                    err,
                    exc_info=unexpected,
                )
                self._write_failures = 0
                # Discard only what this write tried; keep changes made meanwhile
                # (a write for them is already scheduled)
                self._pending = {
                    k: v for k, v in self._pending.items() if pending.get(k) != v
                }
                ir.async_create_issue(
                    self.hass,
                    DOMAIN,
                    self._issue_id,
                    is_fixable=False,
                    severity=ir.IssueSeverity.WARNING,
                    translation_key="write_failed",
                    translation_placeholders={"name": self.title, "error": str(err)},
                )
                self.async_update_listeners()
                return
            self._write_failures = 0
            ir.async_delete_issue(self.hass, DOMAIN, self._issue_id)
            # Keep changes made during the write
            self._pending = {
                k: v for k, v in self._pending.items() if pending.get(k) != v
            }
            self.async_update_listeners()
