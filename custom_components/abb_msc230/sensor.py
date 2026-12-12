"""Actual speed sensor for ABB MSC230."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MSC230ConfigEntry
from .entity import MSC230Entity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MSC230ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the sensor."""
    async_add_entities([MSC230Speed(entry.runtime_data, "speed")])


class MSC230Speed(MSC230Entity, SensorEntity):
    """Actual speed from the advertisement, in the same scale as the fan."""

    _attr_translation_key = "speed"
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> float | None:
        """Return the speed scaled like the fan (0 = off, otherwise at least 1)."""
        if not (adv := self.coordinator.advertisement):
            return None
        if adv.speed <= 0:
            return 0
        min_speed = self.coordinator.min_speed
        scaled = (adv.speed - min_speed) * 100 / (100 - min_speed)
        return round(max(1.0, min(scaled, 100.0)), 1)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the unscaled device speed and the running program."""
        adv = self.coordinator.advertisement
        if not adv:
            return None
        return {"device_speed": adv.speed, "program": "eco" if adv.eco else "knob"}
