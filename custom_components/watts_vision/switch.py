"""Watts Vision switch platform for on/off receivers such as the BT-PR02-RF."""

import functools
import logging
from collections.abc import Callable
from datetime import timedelta
from typing import Any

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .const import API_CLIENT, DOMAIN
from .watts_api import WattsApi, is_on_off_device

_LOGGER = logging.getLogger(__name__)

SCAN_INTERVAL = timedelta(seconds=120)


async def async_setup_entry(
    hass: HomeAssistant, config_entry: ConfigEntry, async_add_entities: Callable
):
    """Set up the switch platform."""
    wattsClient: WattsApi = hass.data[DOMAIN][API_CLIENT]

    switches = [
        WattsVisionSwitch(
            wattsClient, smartHome["smarthome_id"], device, zone["zone_label"]
        )
        for smartHome in wattsClient.getSmartHomes() or []
        for zone in smartHome["zones"] or []
        for device in zone["devices"] or []
        if is_on_off_device(device)
    ]

    async_add_entities(switches, update_before_add=True)


class WattsVisionSwitch(SwitchEntity):
    """Representation of a Watts Vision on/off receiver."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_device_class = SwitchDeviceClass.OUTLET

    def __init__(
        self, wattsClient: WattsApi, smartHome: str, device: dict[str, Any], zone: str
    ):
        super().__init__()
        self.client = wattsClient
        self.smartHome = smartHome
        self.id = device["id"]
        self.deviceID = device["id_device"]
        self._attr_unique_id = "switch_" + self.id
        self._attr_device_info = {
            "identifiers": {
                # Serial numbers are unique identifiers within a specific domain
                (DOMAIN, self.id)
            },
            "manufacturer": "Watts",
            # A zone can hold several receivers, so use the name of the receiver
            "name": device["nom_appareil"],
            "model": "BT-PR02-RF",
            "via_device": (DOMAIN, smartHome),
            "suggested_area": zone,
        }

    async def async_update(self):
        """Read the state from the data that was last loaded from the API."""
        smartHomeDevice = self.client.getDevice(self.smartHome, self.id)
        on_off = smartHomeDevice["on_off"] if smartHomeDevice else None
        self._attr_available = on_off is not None
        self._attr_is_on = None if on_off is None else str(on_off) == "1"

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the receiver on."""
        await self._async_push("1")

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the receiver off."""
        await self._async_push("0")

    async def _async_push(self, value: str) -> None:
        func = functools.partial(
            self.client.pushOnOff, self.smartHome, self.deviceID, value
        )
        if not await self.hass.async_add_executor_job(func):
            raise HomeAssistantError(f"Watts Vision refused to switch {self.deviceID}")

        # Reloading the devices may take some time, meanwhile set the new value manually
        smartHomeDevice = self.client.getDevice(self.smartHome, self.id)
        if smartHomeDevice:
            smartHomeDevice["on_off"] = value
