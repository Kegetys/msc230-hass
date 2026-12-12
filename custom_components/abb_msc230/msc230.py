"""BLE protocol for the ABB MSC230 speed controller."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import logging
from struct import unpack_from

from bleak import BleakClient
from bleak.backends.device import BLEDevice
from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection

_LOGGER = logging.getLogger(__name__)

MANUFACTURER_ID = 1162  # Taelek Oy

CHAR_VERSIONS = "2be32db1-5f6b-4cbd-8813-8d6dfb164900"
CHAR_POWER = "2be32db1-5f6b-5bd8-8138-d6dfb1649000"
CHAR_SETTINGS = "2be32db1-5f6b-5bd8-8238-d6dfb1649000"
CHAR_CALENDAR_WEEKEND = "2be32db1-5f6b-5bd8-8338-d6dfb1649000"
CHAR_COMMAND = "2be32db1-5f6b-5bd8-8a38-d6dfb1649000"
CHAR_CALENDAR_WEEKDAYS = "2be32db1-5f6b-5bd8-8d8d-6dfb16490000"

CMD_APPLY = 0x83

# CHAR_SETTINGS offsets
SETTINGS_ECO_SPEED = 0
SETTINGS_KNOB_OFF = 5  # 0 = knob off position turns the fan off
SETTINGS_PROGRAM = 15
PROGRAM_KNOB = 0x01
PROGRAM_ECO = 0x02

# CHAR_POWER offsets
POWER_MIN = 4
POWER_MAX = 5
POWER_LED_BRIGHTNESS = 8

ADV_FLAG_ECO = 0x40

OPERATION_TIMEOUT = 30  # seconds for connect + read/write
PAIR_TIMEOUT = 60  # extra time for the user to turn the knob


@dataclass(frozen=True)
class Advertisement:
    """Data from the advertisement packet."""

    speed: float  # actual output 0-100 %
    eco: bool  # True = eco program running, False = knob
    serial: int
    name: str


@dataclass(frozen=True)
class Settings:
    """Device settings."""

    eco_speed: int  # 0-100 %
    program_eco: bool  # True = eco program, False = knob
    knob_off: bool  # knob off position turns the fan off
    power_min: int  # 0-100 %
    led_brightness: int  # 0-100 %


@dataclass(frozen=True)
class Versions:
    """Device version information."""

    hardware: str
    software: int
    bootloader: int
    device_type: int


def _parse_versions(data: bytes) -> Versions | None:
    """Last bytes: hardware string (4), software, bootloader, device type."""
    if len(data) < 7:
        return None
    return Versions(
        hardware=data[-7:-3].split(b"\x00", 1)[0].decode(errors="ignore").strip(),
        software=data[-3],
        bootloader=data[-2],
        device_type=data[-1],
    )


def parse_advertisement(data: bytes) -> Advertisement | None:
    """Parse manufacturer data (without company id)."""
    if len(data) < 18:
        return None
    speed, flags, _, serial = unpack_from("<HBBI", data)
    name = data[8:18].decode(errors="ignore").strip()
    return Advertisement(speed / 10, flags == ADV_FLAG_ECO, serial, name)


def _check_lengths(power: bytes, settings: bytes) -> None:
    """Raise if the registers are shorter than the offsets used."""
    if len(power) <= POWER_LED_BRIGHTNESS or len(settings) <= SETTINGS_PROGRAM:
        raise BleakError(
            f"Unexpected register lengths: power {power.hex()}, settings {settings.hex()}"
        )


def _parse_settings(power: bytes, settings: bytes) -> Settings:
    _check_lengths(power, settings)
    return Settings(
        eco_speed=min(settings[SETTINGS_ECO_SPEED], 100),
        program_eco=settings[SETTINGS_PROGRAM] == PROGRAM_ECO,
        knob_off=settings[SETTINGS_KNOB_OFF] == 0,
        power_min=min(power[POWER_MIN], 100),
        led_brightness=min(power[POWER_LED_BRIGHTNESS], 100),
    )


async def _connect(ble_device: BLEDevice, require_pair: bool = False) -> BleakClient:
    """Connect and pair.

    A failed pair is ignored unless require_pair is set (device already bonded).
    """
    client = await establish_connection(
        BleakClientWithServiceCache, ble_device, ble_device.name or ble_device.address
    )
    try:
        await client.pair()
    except Exception as err:  # noqa: BLE001
        if require_pair:
            await client.disconnect()
            raise BleakError(f"Pairing failed: {err}") from err
        _LOGGER.debug("Pair failed (may be already paired): %s", err)
    return client


async def async_read_settings(
    ble_device: BLEDevice,
) -> tuple[Settings, Versions | None]:
    """Connect and read settings and version information."""
    async with asyncio.timeout(OPERATION_TIMEOUT):
        return await _async_read_settings(ble_device)


async def _async_read_settings(
    ble_device: BLEDevice,
) -> tuple[Settings, Versions | None]:
    client = await _connect(ble_device)
    try:
        settings = _parse_settings(
            await client.read_gatt_char(CHAR_POWER),
            await client.read_gatt_char(CHAR_SETTINGS),
        )
        try:
            data = await client.read_gatt_char(CHAR_VERSIONS)
            _LOGGER.debug("Versions register: %s", data.hex())
            versions = _parse_versions(data)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Reading versions failed: %s", err)
            versions = None
        return settings, versions
    finally:
        await client.disconnect()


async def async_write_settings(
    ble_device: BLEDevice,
    *,
    eco_speed: int | None = None,
    program_eco: bool | None = None,
    knob_off: bool | None = None,
    power_min: int | None = None,
    led_brightness: int | None = None,
    fill_calendar: bool = False,
    pair: bool = False,
) -> Settings:
    """Connect, change given settings, apply and return the new settings.

    With pair set, pairing must succeed (initial setup).
    """
    async with asyncio.timeout(OPERATION_TIMEOUT + (PAIR_TIMEOUT if pair else 0)):
        return await _async_write_settings(
            ble_device,
            eco_speed=eco_speed,
            program_eco=program_eco,
            knob_off=knob_off,
            power_min=power_min,
            led_brightness=led_brightness,
            fill_calendar=fill_calendar,
            pair=pair,
        )


async def _async_write_settings(
    ble_device: BLEDevice,
    *,
    eco_speed: int | None,
    program_eco: bool | None,
    knob_off: bool | None,
    power_min: int | None,
    led_brightness: int | None,
    fill_calendar: bool,
    pair: bool,
) -> Settings:
    client = await _connect(ble_device, require_pair=pair)
    try:
        power = bytearray(await client.read_gatt_char(CHAR_POWER))
        settings = bytearray(await client.read_gatt_char(CHAR_SETTINGS))
        _check_lengths(power, settings)
        new_power = bytearray(power)
        new_settings = bytearray(settings)

        if eco_speed is not None:
            new_settings[SETTINGS_ECO_SPEED] = max(0, min(eco_speed, 100))
        if program_eco is not None:
            new_settings[SETTINGS_PROGRAM] = PROGRAM_ECO if program_eco else PROGRAM_KNOB
        if knob_off is not None:
            new_settings[SETTINGS_KNOB_OFF] = 0 if knob_off else 1
        if power_min is not None:
            new_power[POWER_MIN] = max(0, min(power_min, new_power[POWER_MAX]))
        if led_brightness is not None:
            new_power[POWER_LED_BRIGHTNESS] = max(0, min(led_brightness, 100))

        changed = False
        if new_settings != settings:
            changed = True
            _LOGGER.debug("Write settings %s -> %s", settings.hex(), new_settings.hex())
            await client.write_gatt_char(CHAR_SETTINGS, new_settings)
        if new_power != power:
            changed = True
            _LOGGER.debug("Write power %s -> %s", power.hex(), new_power.hex())
            await client.write_gatt_char(CHAR_POWER, new_power)
        if fill_calendar:
            # Every bit is one hour, set = eco program
            for char in (CHAR_CALENDAR_WEEKEND, CHAR_CALENDAR_WEEKDAYS):
                cal = await client.read_gatt_char(char)
                if any(b != 0xFF for b in cal):
                    changed = True
                    _LOGGER.debug("Fill calendar %s (was %s)", char, cal.hex())
                    await client.write_gatt_char(char, b"\xff" * len(cal))

        if changed:
            await client.write_gatt_char(CHAR_COMMAND, bytes([CMD_APPLY]))
        return _parse_settings(new_power, new_settings)
    finally:
        await client.disconnect()
