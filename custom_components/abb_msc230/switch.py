"""Knob off switch for ABB MSC230."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MSC230ConfigEntry
from .entity import MSC230Entity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MSC230ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the switch."""
    async_add_entities([MSC230KnobOff(entry.runtime_data, "knob_off")])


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
