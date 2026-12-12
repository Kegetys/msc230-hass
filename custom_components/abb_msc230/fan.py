"""Fan entity for ABB MSC230."""

from __future__ import annotations

from typing import Any

from homeassistant.components.fan import FanEntity, FanEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MSC230ConfigEntry
from .entity import MSC230Entity

async def async_setup_entry(
    hass: HomeAssistant,
    entry: MSC230ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the fan."""
    async_add_entities([MSC230Fan(entry.runtime_data, "fan")])


class MSC230Fan(MSC230Entity, FanEntity):
    """Fan controlled either by eco program speed or by minimum power.

    The device can't be turned off from software (zero speed still powers the
    motor a bit); it shows as off only when the physical knob has turned it off.
    """

    _attr_name = None
    _attr_supported_features = FanEntityFeature.SET_SPEED | FanEntityFeature.TURN_ON

    @property
    def is_on(self) -> bool:
        """Off only when the device reports zero speed (knob in off position)."""
        adv = self.coordinator.advertisement
        return adv is None or adv.speed > 0

    @property
    def percentage(self) -> int:
        """Return the set speed."""
        return self.coordinator.percentage

    async def async_set_percentage(self, percentage: int) -> None:
        """Set speed, 0 is treated as the minimum."""
        self.coordinator.async_set_percentage(percentage)

    async def async_turn_on(
        self,
        percentage: int | None = None,
        preset_mode: str | None = None,
        **kwargs: Any,
    ) -> None:
        """Set speed if given; the device is always running anyway."""
        if percentage is not None:
            self.coordinator.async_set_percentage(percentage)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Setting 0 % calls this; go to the minimum instead."""
        self.coordinator.async_set_percentage(1)
