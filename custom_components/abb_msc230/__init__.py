"""ABB MSC230 speed controller integration."""

from __future__ import annotations

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .coordinator import MSC230Coordinator
from .msc230 import async_read_settings

PLATFORMS = [Platform.BINARY_SENSOR, Platform.FAN, Platform.NUMBER, Platform.SENSOR, Platform.SWITCH]

type MSC230ConfigEntry = ConfigEntry[MSC230Coordinator]


async def async_setup_entry(hass: HomeAssistant, entry: MSC230ConfigEntry) -> bool:
    """Set up from a config entry."""
    address = entry.unique_id
    ble_device = bluetooth.async_ble_device_from_address(hass, address, connectable=True)
    if not ble_device:
        raise ConfigEntryNotReady(f"Device {address} not found")
    try:
        settings, versions = await async_read_settings(ble_device)
    except Exception as err:  # noqa: BLE001
        raise ConfigEntryNotReady(f"Reading settings from {address} failed: {err}") from err

    coordinator = MSC230Coordinator(hass, entry, settings, versions)
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(coordinator.async_start())
    coordinator.async_apply_control_mode()
    entry.async_on_unload(coordinator.async_shutdown_writes)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: MSC230ConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_update_listener(hass: HomeAssistant, entry: MSC230ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
