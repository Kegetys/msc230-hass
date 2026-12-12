"""Temporary BlueZ pairing agent.

BlueZ only allows bonding while an agent is registered, and Home Assistant does
not register one. This agent accepts everything; the user confirms pairing
with the knob on the device. Only relevant for local BlueZ adapters.
"""

# No "from __future__ import annotations": dbus_fast reads the signatures below.

import asyncio
from collections.abc import Awaitable, Callable
import logging

from dbus_fast import BusType, Message, MessageType
from dbus_fast.aio import MessageBus
from dbus_fast.service import ServiceInterface, method

_LOGGER = logging.getLogger(__name__)

AGENT_PATH = "/org/homeassistant/abb_msc230/agent"
AGENT_CAPABILITY = "NoInputNoOutput"


class _Agent(ServiceInterface):
    def __init__(self) -> None:
        super().__init__("org.bluez.Agent1")

    @method()
    def Release(self):  # noqa: N802
        _LOGGER.debug("Agent released")

    @method()
    def RequestConfirmation(self, device: "o", passkey: "u"):  # noqa: N802, F821
        _LOGGER.debug("Agent confirm %s %s", device, passkey)

    @method()
    def RequestAuthorization(self, device: "o"):  # noqa: N802, F821
        _LOGGER.debug("Agent authorize %s", device)

    @method()
    def AuthorizeService(self, device: "o", uuid: "s"):  # noqa: N802, F821
        _LOGGER.debug("Agent authorize service %s %s", device, uuid)

    @method()
    def Cancel(self):  # noqa: N802
        _LOGGER.debug("Agent cancel")


async def _call(bus: MessageBus, member: str, signature: str, body: list) -> None:
    reply = await bus.call(
        Message(
            destination="org.bluez",
            path="/org/bluez",
            interface="org.bluez.AgentManager1",
            member=member,
            signature=signature,
            body=body,
        )
    )
    if reply.message_type == MessageType.ERROR:
        raise RuntimeError(f"{member}: {reply.error_name} {reply.body}")


async def async_register_agent() -> Callable[[], Awaitable[None]] | None:
    """Register the agent as default; returns an unregister coroutine function."""
    try:
        bus = await MessageBus(bus_type=BusType.SYSTEM).connect()
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("No system D-Bus, not registering agent: %s", err)
        return None
    try:
        bus.export(AGENT_PATH, _Agent())
        async with asyncio.timeout(5):
            await _call(bus, "RegisterAgent", "os", [AGENT_PATH, AGENT_CAPABILITY])
            await _call(bus, "RequestDefaultAgent", "o", [AGENT_PATH])
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning("Registering BlueZ pairing agent failed: %s", err)
        bus.disconnect()
        return None
    _LOGGER.debug("Pairing agent registered")

    async def _unregister() -> None:
        try:
            async with asyncio.timeout(5):
                await _call(bus, "UnregisterAgent", "o", [AGENT_PATH])
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Unregistering agent failed: %s", err)
        bus.disconnect()
        _LOGGER.debug("Pairing agent unregistered")

    return _unregister
