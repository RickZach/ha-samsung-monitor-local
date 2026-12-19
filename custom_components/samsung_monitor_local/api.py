"""Small client for the Samsung Tizen local REST API (port 8001) and Wake-on-LAN."""

from __future__ import annotations

import asyncio
import logging
import socket
from typing import Any

import aiohttp

from .const import (
    API_PORT,
    LAUNCH_TIMEOUT,
    POWER_OFFLINE,
    POWER_ON,
    POWER_STANDBY,
    REQUEST_TIMEOUT,
    WOL_PORT,
)

_LOGGER = logging.getLogger(__name__)


class MonitorApiError(Exception):
    """Raised when the monitor can't be reached or returns an error."""


class AppNotFoundError(MonitorApiError):
    """Raised when the monitor doesn't know the requested app ID."""


def normalize_mac(mac: str) -> str:
    """Return a MAC address as lowercase colon-separated hex, or raise ValueError."""
    digits = "".join(ch for ch in mac if ch.isalnum()).lower()
    if len(digits) != 12 or any(ch not in "0123456789abcdef" for ch in digits):
        raise ValueError(f"Invalid MAC address: {mac}")
    return ":".join(digits[i : i + 2] for i in range(0, 12, 2))


def default_broadcast(host: str) -> str:
    """Guess the /24 broadcast address for a dotted IPv4 host."""
    parts = host.split(".")
    if len(parts) == 4 and all(p.isdigit() for p in parts):
        return ".".join([*parts[:3], "255"])
    return "255.255.255.255"


def _send_magic_packet(mac: str, broadcast: str, port: int) -> None:
    payload = bytes.fromhex("ff" * 6 + normalize_mac(mac).replace(":", "") * 16)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.sendto(payload, (broadcast, port))


class SamsungMonitorApi:
    """Talks to one monitor."""

    def __init__(self, session: aiohttp.ClientSession, host: str) -> None:
        self._session = session
        self.host = host
        self._base = f"http://{host}:{API_PORT}/api/v2"

    async def _request(
        self, method: str, path: str, timeout: float = REQUEST_TIMEOUT
    ) -> aiohttp.ClientResponse:
        url = f"{self._base}{path}"
        try:
            async with asyncio.timeout(timeout):
                resp = await self._session.request(method, url)
                await resp.read()
                return resp
        except (aiohttp.ClientError, TimeoutError, OSError) as err:
            detail = str(err) or type(err).__name__  # TimeoutError has no message
            raise MonitorApiError(f"{method} {url} failed: {detail}") from err

    async def get_device_info(self) -> dict[str, Any]:
        """Return the /api/v2/ document. Raises MonitorApiError if unreachable."""
        resp = await self._request("GET", "/")
        if resp.status != 200:
            raise MonitorApiError(f"Device info returned HTTP {resp.status}")
        try:
            return await resp.json(content_type=None)
        except ValueError as err:
            raise MonitorApiError("Device info was not valid JSON") from err

    async def get_power_state(self) -> tuple[str, dict[str, Any] | None]:
        """Return (power_state, device_info). Never raises: unreachable means offline."""
        try:
            info = await self.get_device_info()
        except MonitorApiError as err:
            _LOGGER.debug("Monitor %s unreachable: %s", self.host, err)
            return POWER_OFFLINE, None
        state = str(info.get("device", {}).get("PowerState", POWER_ON)).lower()
        if state not in (POWER_ON, POWER_STANDBY):
            # Some firmware reports other words for standby; anything not "on" is standby.
            state = POWER_STANDBY
        return state, info

    async def get_app(self, app_id: str) -> dict[str, Any]:
        """Return app status, e.g. {"running": true, "visible": false, ...}."""
        resp = await self._request("GET", f"/applications/{app_id}")
        if resp.status == 404:
            raise AppNotFoundError(f"App {app_id} not found on {self.host}")
        if resp.status != 200:
            raise MonitorApiError(f"App status returned HTTP {resp.status}")
        try:
            return await resp.json(content_type=None)
        except ValueError as err:
            raise MonitorApiError("App status was not valid JSON") from err

    async def launch_app(self, app_id: str) -> None:
        """Launch (or bring to the front) an app."""
        resp = await self._request("POST", f"/applications/{app_id}", LAUNCH_TIMEOUT)
        if resp.status == 404:
            raise AppNotFoundError(f"App {app_id} not found on {self.host}")
        if resp.status not in (200, 201):
            raise MonitorApiError(f"Launch returned HTTP {resp.status}")

    async def close_app(self, app_id: str) -> None:
        """Close an app."""
        resp = await self._request("DELETE", f"/applications/{app_id}")
        if resp.status == 404:
            raise AppNotFoundError(f"App {app_id} not found on {self.host}")
        if resp.status not in (200, 201):
            raise MonitorApiError(f"Close returned HTTP {resp.status}")

    @staticmethod
    async def wake(loop: asyncio.AbstractEventLoop, mac: str, broadcast: str) -> None:
        """Send a Wake-on-LAN magic packet (twice, as WoL is UDP and lossy)."""
        for _ in range(2):
            await loop.run_in_executor(None, _send_magic_packet, mac, broadcast, WOL_PORT)
            await asyncio.sleep(0.2)
