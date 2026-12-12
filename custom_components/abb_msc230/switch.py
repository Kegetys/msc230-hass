"""Switches for ABB MSC230."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import STATE_ON, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import MSC230ConfigEntry
from .entity import MSC230Entity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MSC230ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the switch."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            MSC230KnobOff(coordinator, "knob_off"),
            MSC230LedFollow(coordinator, "led_follow"),
        ]
    )


class MSC230KnobOff(MSC230Entity, SwitchEntity):
    """Allow turning the fan off with the knob off position at any time."""

    _attr_translation_key = "knob_off"
    _attr_entity_category = EntityCategory.CONFIG

    @property
    def is_on(self) -> bool:
        """Return the state."""
        return self.coordinator.target.knob_off

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on."""
        self.coordinator.async_request(knob_off=True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off."""
        self.coordinator.async_request(knob_off=False)


class MSC230LedFollow(MSC230Entity, SwitchEntity, RestoreEntity):
    """LED brightness follows the fan speed (Home Assistant side setting)."""

    _attr_translation_key = "led_follow"
    _attr_entity_category = EntityCategory.CONFIG

    async def async_added_to_hass(self) -> None:
        """Restore the previous state."""
        await super().async_added_to_hass()
        if (state := await self.async_get_last_state()) is not None:
            self.coordinator.led_follow = state.state == STATE_ON
            # The LED brightness number shows a different value when following
            self.coordinator.async_update_listeners()

    @property
    def is_on(self) -> bool:
        """Return the state."""
        return self.coordinator.led_follow

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on."""
        self.coordinator.async_set_led_follow(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off."""
        self.coordinator.async_set_led_follow(False)
