"""Base entity for ABB MSC230."""

from __future__ import annotations

from typing import Any

from homeassistant.components.bluetooth.passive_update_coordinator import (
    PassiveBluetoothCoordinatorEntity,
)
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo

from .coordinator import MSC230Coordinator


class MSC230Entity(PassiveBluetoothCoordinatorEntity[MSC230Coordinator]):
    """Base entity."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: MSC230Coordinator, key: str) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.address}_{key}"
        info: dict[str, Any] = {}
        if versions := coordinator.versions:
            info = {
                "hw_version": versions.hardware,
                "sw_version": f"{versions.software} (bootloader {versions.bootloader})",
                "model_id": str(versions.device_type),
            }
        self._attr_device_info = DeviceInfo(
            connections={(CONNECTION_BLUETOOTH, coordinator.address)},
            manufacturer="ABB",
            model="MSC230",
            name=coordinator.title,
            **info,
        )
