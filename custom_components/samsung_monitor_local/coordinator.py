"""Polling coordinator and the actions built on it."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import time
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .api import (
    AppNotFoundError,
    MonitorApiError,
    RemoteDeniedError,
    SamsungMonitorApi,
    parse_keys,
)
from .const import (
    APP_BACKGROUND,
    APP_FOREGROUND,
    APP_NOT_RUNNING,
    APP_UNKNOWN,
    CONF_APP_ID,
    CONF_APP_NAME,
    CONF_AUTO_LAUNCH_DELAY,
    CONF_BROADCAST_ADDRESS,
    CONF_LAUNCH_KEYS,
    CONF_LAUNCH_KEYS_DELAY,
    CONF_MAC,
    CONF_REMOTE_TOKEN,
    CONF_WINDOW_END,
    CONF_WINDOW_START,
    DEFAULT_APP_ID,
    DEFAULT_APP_NAME,
    DEFAULT_AUTO_LAUNCH_DELAY,
    DEFAULT_LAUNCH_KEYS_DELAY,
    DEFAULT_WINDOW_END,
    DEFAULT_WINDOW_START,
    DOMAIN,
    LAUNCH_ATTEMPTS,
    LAUNCH_RETRY_DELAY,
    POWER_OFFLINE,
    POWER_ON,
    SCAN_INTERVAL,
    START_POLL_INTERVAL,
    START_TIMEOUT,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class MonitorData:
    """One poll's worth of state."""

    power_state: str = POWER_OFFLINE
    device: dict[str, Any] = field(default_factory=dict)
    app_state: str = APP_UNKNOWN


type SamsungMonitorConfigEntry = ConfigEntry[SamsungMonitorCoordinator]


def _parse_time(value: str | None) -> time | None:
    if not value:
        return None
    try:
        return time.fromisoformat(value)
    except ValueError:
        return None


class SamsungMonitorCoordinator(DataUpdateCoordinator[MonitorData]):
    """Polls the monitor every few seconds and runs auto-launch."""

    config_entry: SamsungMonitorConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: SamsungMonitorConfigEntry,
        api: SamsungMonitorApi,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.data[CONF_HOST]}",
            update_interval=SCAN_INTERVAL,
        )
        self.api = api
        self.auto_launch_enabled = True
        self._previous_power: str | None = None
        self._auto_launch_task: asyncio.Task | None = None
        self._launch_keys_task: asyncio.Task | None = None

    # ---- options -------------------------------------------------------

    @property
    def app_id(self) -> str:
        return self.config_entry.options.get(CONF_APP_ID, DEFAULT_APP_ID)

    @property
    def app_name(self) -> str:
        return self.config_entry.options.get(CONF_APP_NAME, DEFAULT_APP_NAME)

    @property
    def launch_keys(self) -> list[str]:
        return parse_keys(self.config_entry.options.get(CONF_LAUNCH_KEYS, ""))

    @property
    def mac(self) -> str | None:
        return self.config_entry.data.get(CONF_MAC)

    @property
    def broadcast_address(self) -> str:
        return self.config_entry.data[CONF_BROADCAST_ADDRESS]

    # ---- polling -------------------------------------------------------

    async def _async_update_data(self) -> MonitorData:
        power, info = await self.api.get_power_state()
        data = MonitorData(power_state=power, device=(info or {}).get("device", {}))

        if power == POWER_ON:
            try:
                app = await self.api.get_app(self.app_id)
            except AppNotFoundError:
                data.app_state = APP_UNKNOWN
            except MonitorApiError as err:
                _LOGGER.debug("App status check failed: %s", err)
                data.app_state = APP_UNKNOWN
            else:
                if app.get("visible"):
                    data.app_state = APP_FOREGROUND
                elif app.get("running"):
                    data.app_state = APP_BACKGROUND
                else:
                    data.app_state = APP_NOT_RUNNING
        else:
            data.app_state = APP_NOT_RUNNING if power != POWER_OFFLINE else APP_UNKNOWN

        self._handle_power_transition(power)
        return data

    @callback
    def _handle_power_transition(self, power: str) -> None:
        previous, self._previous_power = self._previous_power, power
        # previous is None on the first poll after startup: don't treat an HA
        # restart as the monitor being switched on.
        if previous is None or previous == POWER_ON or power != POWER_ON:
            return
        _LOGGER.debug("Monitor %s powered on (was %s)", self.api.host, previous)
        if self.auto_launch_enabled and self._in_window():
            if self._auto_launch_task is None or self._auto_launch_task.done():
                self._auto_launch_task = self.config_entry.async_create_background_task(
                    self.hass, self._auto_launch(), f"{DOMAIN} auto-launch"
                )

    def _in_window(self) -> bool:
        start = _parse_time(self.config_entry.options.get(CONF_WINDOW_START, DEFAULT_WINDOW_START))
        end = _parse_time(self.config_entry.options.get(CONF_WINDOW_END, DEFAULT_WINDOW_END))
        if start is None or end is None or start == end:
            return True
        now = dt_util.now().time()
        if start < end:
            return start <= now < end
        return now >= start or now < end  # window crosses midnight

    async def _launch(self, app_id: str, *, retry: bool) -> None:
        """Launch an app, then press the configured keys if this started the default app."""
        # Check before launching: if the app is already running, there's no profile
        # screen, and a key press could pause what's playing.
        press_keys = (
            bool(self.launch_keys)
            and app_id == self.app_id
            and not await self._app_running(app_id)
        )
        if retry:
            await self._launch_with_retry(app_id)
        else:
            await self.api.launch_app(app_id)
        # Auto-launch and the start action can overlap; only press the keys once
        if press_keys and (self._launch_keys_task is None or self._launch_keys_task.done()):
            self._launch_keys_task = self.config_entry.async_create_background_task(
                self.hass, self._press_launch_keys(), f"{DOMAIN} launch keys"
            )

    async def _app_running(self, app_id: str) -> bool:
        try:
            app = await self.api.get_app(app_id)
        except MonitorApiError as err:
            # Usual right after power-on, when the app won't be running yet
            _LOGGER.debug("App status check before launch failed: %s", err)
            return False
        return bool(app.get("running") or app.get("visible"))

    async def _press_launch_keys(self) -> None:
        options = self.config_entry.options
        await asyncio.sleep(options.get(CONF_LAUNCH_KEYS_DELAY, DEFAULT_LAUNCH_KEYS_DELAY))
        token = self.config_entry.data.get(CONF_REMOTE_TOKEN)
        try:
            app = await self.api.get_app(self.app_id)
            if not app.get("visible"):
                _LOGGER.info("Not pressing keys: %s isn't on screen", self.app_name)
                return
            new_token = await self.api.send_keys(self.launch_keys, token)
        except RemoteDeniedError as err:
            new_token = None  # so the next attempt asks again
            _LOGGER.warning(
                "Couldn't press keys after launching %s: %s. Allow it in the monitor's "
                "device connection settings",
                self.app_name, err,
            )
        except MonitorApiError as err:
            _LOGGER.warning("Couldn't press keys after launching %s: %s", self.app_name, err)
            return
        else:
            _LOGGER.debug("Pressed %s after launching %s", self.launch_keys, self.app_name)
        if new_token != token:
            self.hass.config_entries.async_update_entry(
                self.config_entry,
                data={**self.config_entry.data, CONF_REMOTE_TOKEN: new_token},
            )

    async def _launch_with_retry(self, app_id: str) -> None:
        """Launch an app, retrying while the monitor finishes waking up.

        Right after power-on the API can report on before it's ready to launch apps,
        so a first attempt may time out or be refused.
        """
        for attempt in range(1, LAUNCH_ATTEMPTS + 1):
            try:
                await self.api.launch_app(app_id)
            except AppNotFoundError:
                raise
            except MonitorApiError as err:
                if attempt == LAUNCH_ATTEMPTS:
                    raise
                _LOGGER.debug(
                    "Launch attempt %s/%s failed, retrying in %ss: %s",
                    attempt, LAUNCH_ATTEMPTS, LAUNCH_RETRY_DELAY, err,
                )
                await asyncio.sleep(LAUNCH_RETRY_DELAY)
            else:
                if attempt > 1:
                    _LOGGER.debug("Launch succeeded on attempt %s", attempt)
                return

    async def _auto_launch(self) -> None:
        delay = self.config_entry.options.get(CONF_AUTO_LAUNCH_DELAY, DEFAULT_AUTO_LAUNCH_DELAY)
        await asyncio.sleep(delay)
        try:
            await self._launch(self.app_id, retry=True)
        except AppNotFoundError as err:
            # Not retried, so don't claim it was tried LAUNCH_ATTEMPTS times
            _LOGGER.warning("Auto-launch of %s failed: %s", self.app_name, err)
            return
        except MonitorApiError as err:
            _LOGGER.warning(
                "Auto-launch of %s failed after %s attempts: %s", self.app_name, LAUNCH_ATTEMPTS, err
            )
            return
        _LOGGER.info("Auto-launched %s on %s", self.app_name, self.api.host)
        await self.async_request_refresh()

    # ---- actions -------------------------------------------------------

    async def async_launch_app(self, app_id: str | None = None) -> None:
        try:
            await self._launch(app_id or self.app_id, retry=False)
        except MonitorApiError as err:
            raise HomeAssistantError(f"Couldn't launch app: {err}") from err
        await self.async_request_refresh()

    async def async_close_app(self, app_id: str | None = None) -> None:
        try:
            await self.api.close_app(app_id or self.app_id)
        except MonitorApiError as err:
            raise HomeAssistantError(f"Couldn't close app: {err}") from err
        await self.async_request_refresh()

    async def async_wake(self) -> None:
        if not self.mac:
            raise HomeAssistantError("No MAC address configured, so Wake-on-LAN isn't available")
        await self.api.wake(self.hass.loop, self.mac, self.broadcast_address)

    async def async_start(self, app_id: str | None = None) -> None:
        """Wake the monitor, wait until it reports on, then launch an app."""
        power, _ = await self.api.get_power_state()
        if power != POWER_ON:
            await self.async_wake()
            deadline = self.hass.loop.time() + START_TIMEOUT
            while power != POWER_ON:
                if self.hass.loop.time() > deadline:
                    raise HomeAssistantError(
                        f"Monitor didn't report on within {START_TIMEOUT} seconds of Wake-on-LAN"
                    )
                await asyncio.sleep(START_POLL_INTERVAL)
                power, _ = await self.api.get_power_state()
            await asyncio.sleep(
                self.config_entry.options.get(CONF_AUTO_LAUNCH_DELAY, DEFAULT_AUTO_LAUNCH_DELAY)
            )
        try:
            await self._launch(app_id or self.app_id, retry=True)
        except MonitorApiError as err:
            raise HomeAssistantError(f"Couldn't launch app: {err}") from err
        await self.async_request_refresh()
