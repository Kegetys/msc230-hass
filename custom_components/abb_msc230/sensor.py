"""Actual speed sensor for ABB MSC230."""

from __future__ import annotations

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
    """Actual output speed from the advertisement."""

    _attr_translation_key = "speed"
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> float | None:
        """Return the speed."""
        adv = self.coordinator.advertisement
        return adv.speed if adv else None

    @property
    def extra_state_attributes(self) -> dict[str, str] | None:
        """Return the running program."""
        adv = self.coordinator.advertisement
        return {"program": "eco" if adv.eco else "knob"} if adv else None
