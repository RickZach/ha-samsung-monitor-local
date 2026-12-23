"""Constants for Samsung Smart Monitor Local."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "samsung_monitor_local"

# Config entry data
CONF_MAC: Final = "mac"
CONF_BROADCAST_ADDRESS: Final = "broadcast_address"
CONF_REMOTE_TOKEN: Final = "remote_token"  # saved after the monitor allows remote keys

# Options
CONF_APP_ID: Final = "app_id"
CONF_APP_NAME: Final = "app_name"
CONF_AUTO_LAUNCH_DELAY: Final = "auto_launch_delay"
CONF_WINDOW_START: Final = "window_start"
CONF_WINDOW_END: Final = "window_end"
CONF_LAUNCH_KEYS: Final = "launch_keys"
CONF_LAUNCH_KEYS_DELAY: Final = "launch_keys_delay"

DEFAULT_APP_ID: Final = "111299001912"  # YouTube on Tizen
DEFAULT_APP_NAME: Final = "YouTube"
DEFAULT_AUTO_LAUNCH_DELAY: Final = 3
DEFAULT_WINDOW_START: Final = "05:00:00"
DEFAULT_WINDOW_END: Final = "11:00:00"
DEFAULT_LAUNCH_KEYS_DELAY: Final = 8

API_PORT: Final = 8001
WOL_PORT: Final = 9
REQUEST_TIMEOUT: Final = 3
# Launching an app right after power-on can take several seconds to answer
LAUNCH_TIMEOUT: Final = 10
LAUNCH_ATTEMPTS: Final = 5
LAUNCH_RETRY_DELAY: Final = 3

# Remote keys go over a separate websocket, which the monitor asks the user to allow once
REMOTE_PORT: Final = 8002
REMOTE_NAME: Final = "Samsung Monitor Local"  # shown in the monitor's Allow prompt
REMOTE_TIMEOUT: Final = 40  # includes time to answer the Allow prompt
KEY_DELAY: Final = 1

SCAN_INTERVAL: Final = timedelta(seconds=10)

# How long the "start" action waits for the monitor to report on after waking it
START_TIMEOUT: Final = 60
START_POLL_INTERVAL: Final = 2

# Power states
POWER_ON: Final = "on"
POWER_STANDBY: Final = "standby"
POWER_OFFLINE: Final = "offline"
POWER_STATES: Final = [POWER_ON, POWER_STANDBY, POWER_OFFLINE]

# App states
APP_FOREGROUND: Final = "foreground"
APP_BACKGROUND: Final = "background"
APP_NOT_RUNNING: Final = "not_running"
APP_UNKNOWN: Final = "unknown"
APP_STATES: Final = [APP_FOREGROUND, APP_BACKGROUND, APP_NOT_RUNNING, APP_UNKNOWN]

# Actions
SERVICE_LAUNCH_APP: Final = "launch_app"
SERVICE_CLOSE_APP: Final = "close_app"
SERVICE_START: Final = "start"
ATTR_CONFIG_ENTRY_ID: Final = "config_entry_id"
ATTR_APP_ID: Final = "app_id"
