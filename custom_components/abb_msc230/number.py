"""Number entities for ABB MSC230."""

from __future__ import annotations

from homeassistant.components.number import NumberMode, RestoreNumber
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MSC230ConfigEntry
from .entity import MSC230Entity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MSC230ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the number."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            MSC230MinSpeed(coordinator, "min_speed"),
            MSC230LedBrightness(coordinator, "led_brightness"),
        ]
    )


class MSC230MinSpeed(MSC230Entity, RestoreNumber):
    """Device speed that fan 1 % maps to (Home Assistant side only)."""

    _attr_translation_key = "min_speed"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_min_value = 0
    _attr_native_max_value = 90
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.BOX

    async def async_added_to_hass(self) -> None:
        """Restore the previous value."""
        await super().async_added_to_hass()
        if (data := await self.async_get_last_number_data()) and data.native_value is not None:
            self.coordinator.min_speed = max(
                int(self._attr_native_min_value),
                min(int(data.native_value), int(self._attr_native_max_value)),
            )
            # Other entities may already show values computed with the default
            self.coordinator.async_update_listeners()

    @property
    def native_value(self) -> float:
        """Return the value."""
        return self.coordinator.min_speed

    async def async_set_native_value(self, value: float) -> None:
        """Set the value."""
        self.coordinator.async_set_min_speed(int(value))


class MSC230LedBrightness(MSC230Entity, RestoreNumber):
    """LED brightness, or the max brightness when it follows the fan speed."""

    _attr_translation_key = "led_brightness"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE

    async def async_added_to_hass(self) -> None:
        """Restore the max brightness used when following the fan speed."""
        await super().async_added_to_hass()
        if (data := await self.async_get_last_number_data()) and data.native_value is not None:
            self.coordinator.led_max = max(0, min(int(data.native_value), 100))

    @property
    def native_value(self) -> float:
        """Return the value."""
        if self.coordinator.led_follow:
            return self.coordinator.led_max
        return self.coordinator.target.led_brightness

    async def async_set_native_value(self, value: float) -> None:
        """Set the value."""
        self.coordinator.async_set_led_brightness(int(value))
