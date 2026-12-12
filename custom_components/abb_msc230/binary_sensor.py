"""Synchronized binary sensor for ABB MSC230."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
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
    """Set up the binary sensor."""
    async_add_entities([MSC230Synchronized(entry.runtime_data, "synchronized")])


class MSC230Synchronized(MSC230Entity, BinarySensorEntity):
    """On when all changes have been written to the device."""

    _attr_translation_key = "synchronized"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def is_on(self) -> bool:
        """Return true if nothing is waiting to be written."""
        return not self.coordinator.pending
