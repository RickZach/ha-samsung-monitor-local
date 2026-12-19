"""Tests for Samsung Smart Monitor Local."""
from datetime import timedelta

import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.samsung_monitor_local.const import DOMAIN

HOST = "10.0.20.160"
BASE = f"http://{HOST}:8001/api/v2"
APP = "111299001912"
DEVICE = {
    "device": {
        "PowerState": "on",
        "modelName": "LS43AM702UNXZA",
        "model": "20_KANTSU2_43UHD_MNT",
        "name": "[Monitor] Office tv",
        "wifiMac": "54:3A:D6:F6:55:72",
        "duid": "uuid:d40ae921-922f-4f6e-8380-1c413fda2a68",
        "networkType": "wireless",
    }
}


def device(power="on"):
    d = {"device": dict(DEVICE["device"])}
    d["device"]["PowerState"] = power
    return d


def mock_monitor(aioclient_mock, power="on", app=None, offline=False):
    aioclient_mock.clear_requests()
    if offline:
        aioclient_mock.get(f"{BASE}/", exc=TimeoutError())
    else:
        aioclient_mock.get(f"{BASE}/", json=device(power))
    aioclient_mock.get(
        f"{BASE}/applications/{APP}",
        json=app or {"id": APP, "name": "YouTube", "running": False, "visible": False},
    )
    aioclient_mock.post(f"{BASE}/applications/{APP}", text="true")
    aioclient_mock.delete(f"{BASE}/applications/{APP}", text="true")


def posts(aioclient_mock):
    return [c for c in aioclient_mock.mock_calls if c[0] == "POST"]


async def setup_entry(hass, options=None):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Office tv",
        unique_id="54:3a:d6:f6:55:72",
        data={"host": HOST, "mac": "54:3a:d6:f6:55:72", "broadcast_address": "10.0.20.255"},
        options=options or {},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def tick(hass, seconds=11):
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=seconds))
    await hass.async_block_till_done()


async def test_config_flow(hass: HomeAssistant, aioclient_mock) -> None:
    mock_monitor(aioclient_mock)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": HOST})
    assert result["step_id"] == "details"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"name": "Office tv", "mac": "54:3A:D6:F6:55:72", "broadcast_address": "10.0.20.255"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["mac"] == "54:3a:d6:f6:55:72"
    assert result["result"].unique_id == "54:3a:d6:f6:55:72"


async def test_config_flow_cannot_connect(hass: HomeAssistant, aioclient_mock) -> None:
    mock_monitor(aioclient_mock, offline=True)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": HOST})
    assert result["errors"] == {"base": "cannot_connect"}


async def test_config_flow_bad_mac(hass: HomeAssistant, aioclient_mock) -> None:
    mock_monitor(aioclient_mock)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": HOST})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"name": "x", "mac": "nope", "broadcast_address": "10.0.20.255"}
    )
    assert result["errors"] == {"mac": "invalid_mac"}


async def test_setup_offline_then_entities(hass: HomeAssistant, aioclient_mock) -> None:
    mock_monitor(aioclient_mock, offline=True)
    await setup_entry(hass)
    states = {s.entity_id: s.state for s in hass.states.async_all() if "office_tv" in s.entity_id}
    print(states)
    assert states["binary_sensor.office_tv_power"] == "off"
    assert states["sensor.office_tv_power_state"] == "offline"
    assert states["switch.office_tv_auto_launch_youtube"] == "on"
    assert "button.office_tv_wake" in states
    assert "button.office_tv_launch_youtube" in states
    assert "button.office_tv_wake_and_launch_youtube" in states


async def test_auto_launch_on_power_on(hass: HomeAssistant, aioclient_mock) -> None:
    mock_monitor(aioclient_mock, offline=True)
    await setup_entry(hass, {"window_start": "", "window_end": "", "auto_launch_delay": 0})
    mock_monitor(aioclient_mock, power="on")
    await tick(hass)
    await tick(hass, 1)
    assert hass.states.get("binary_sensor.office_tv_power").state == "on"
    assert len(posts(aioclient_mock)) == 1


async def test_no_auto_launch_on_first_poll(hass: HomeAssistant, aioclient_mock) -> None:
    mock_monitor(aioclient_mock, power="on")
    await setup_entry(hass, {"window_start": "", "window_end": "", "auto_launch_delay": 0})
    await tick(hass)
    assert posts(aioclient_mock) == []


async def test_no_auto_launch_when_switch_off(hass: HomeAssistant, aioclient_mock) -> None:
    mock_monitor(aioclient_mock, power="standby")
    await setup_entry(hass, {"window_start": "", "window_end": "", "auto_launch_delay": 0})
    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.office_tv_auto_launch_youtube"}, blocking=True)
    mock_monitor(aioclient_mock, power="on")
    await tick(hass)
    await tick(hass, 1)
    assert posts(aioclient_mock) == []


async def test_window_blocks(hass: HomeAssistant, aioclient_mock, freezer) -> None:
    freezer.move_to("2026-12-18 20:00:00-05:00")
    mock_monitor(aioclient_mock, power="standby")
    await setup_entry(hass, {"auto_launch_delay": 0})  # default window 05:00-11:00
    mock_monitor(aioclient_mock, power="on")
    await tick(hass)
    await tick(hass, 1)
    assert posts(aioclient_mock) == []


async def test_app_state(hass: HomeAssistant, aioclient_mock) -> None:
    mock_monitor(aioclient_mock, power="on", app={"running": True, "visible": False})
    await setup_entry(hass)
    assert hass.states.get("sensor.office_tv_youtube_state").state == "background"


async def test_launch_action(hass: HomeAssistant, aioclient_mock) -> None:
    mock_monitor(aioclient_mock, power="on")
    entry = await setup_entry(hass)
    await hass.services.async_call(DOMAIN, "launch_app", {"config_entry_id": entry.entry_id}, blocking=True)
    assert len(posts(aioclient_mock)) == 1
    await hass.services.async_call("button", "press", {"entity_id": "button.office_tv_launch_youtube"}, blocking=True)
    assert len(posts(aioclient_mock)) == 2


async def test_options_flow(hass: HomeAssistant, aioclient_mock) -> None:
    mock_monitor(aioclient_mock, power="on")
    entry = await setup_entry(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"app_id": APP, "app_name": "YouTube", "auto_launch_delay": 5}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["window_start"] == ""


async def test_window_allows(hass: HomeAssistant, aioclient_mock, freezer) -> None:
    await hass.config.async_set_time_zone("America/New_York")
    freezer.move_to("2026-12-18 07:30:00-05:00")
    mock_monitor(aioclient_mock, power="standby")
    await setup_entry(hass, {"auto_launch_delay": 0})  # default window 05:00-11:00
    mock_monitor(aioclient_mock, power="on")
    await tick(hass)
    await tick(hass, 1)
    assert len(posts(aioclient_mock)) == 1


async def test_start_wakes_then_launches(hass: HomeAssistant, aioclient_mock, monkeypatch) -> None:
    sent = []
    monkeypatch.setattr(
        "custom_components.samsung_monitor_local.api._send_magic_packet",
        lambda mac, bc, port: sent.append((mac, bc, port)),
    )
    mock_monitor(aioclient_mock, offline=True)
    entry = await setup_entry(hass, {"auto_launch_delay": 0})
    coordinator = entry.runtime_data
    calls = {"n": 0}

    async def fake_power():
        calls["n"] += 1
        return ("on", device()) if calls["n"] >= 3 else ("offline", None)

    monkeypatch.setattr(coordinator.api, "get_power_state", fake_power)
    monkeypatch.setattr("custom_components.samsung_monitor_local.coordinator.START_POLL_INTERVAL", 0)
    mock_monitor(aioclient_mock, power="on")
    await hass.services.async_call(DOMAIN, "start", {"config_entry_id": entry.entry_id}, blocking=True)
    assert sent and sent[0] == ("54:3a:d6:f6:55:72", "10.0.20.255", 9)
    assert len(posts(aioclient_mock)) == 1


def test_magic_packet_bytes(monkeypatch):
    from custom_components.samsung_monitor_local import api
    captured = {}

    class FakeSock:
        def __init__(self, *a): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def setsockopt(self, *a): pass
        def sendto(self, data, addr): captured["data"], captured["addr"] = data, addr

    monkeypatch.setattr(api.socket, "socket", FakeSock)
    api._send_magic_packet("54:3A:D6:F6:55:72", "10.0.20.255", 9)
    assert captured["addr"] == ("10.0.20.255", 9)
    assert captured["data"][:6] == b"\xff" * 6
    assert captured["data"][6:12] == bytes.fromhex("543ad6f65572")
    assert len(captured["data"]) == 102


async def test_auto_launch_retries(hass: HomeAssistant, aioclient_mock, monkeypatch) -> None:
    monkeypatch.setattr("custom_components.samsung_monitor_local.coordinator.LAUNCH_RETRY_DELAY", 0)
    mock_monitor(aioclient_mock, power="standby")
    entry = await setup_entry(hass, {"window_start": "", "window_end": "", "auto_launch_delay": 0})
    api = entry.runtime_data.api
    attempts = {"n": 0}
    real_launch = api.launch_app

    async def flaky(app_id):
        attempts["n"] += 1
        if attempts["n"] < 3:
            from custom_components.samsung_monitor_local.api import MonitorApiError
            raise MonitorApiError("POST failed: TimeoutError")
        await real_launch(app_id)

    monkeypatch.setattr(api, "launch_app", flaky)
    mock_monitor(aioclient_mock, power="on")
    await tick(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert attempts["n"] == 3
    assert len(posts(aioclient_mock)) == 1


async def test_auto_launch_unknown_app_not_retried(
    hass: HomeAssistant, aioclient_mock, monkeypatch, caplog
) -> None:
    monkeypatch.setattr("custom_components.samsung_monitor_local.coordinator.LAUNCH_RETRY_DELAY", 0)
    mock_monitor(aioclient_mock, power="standby")
    await setup_entry(hass, {"window_start": "", "window_end": "", "auto_launch_delay": 0})
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{BASE}/", json=device("on"))
    aioclient_mock.get(f"{BASE}/applications/{APP}", status=404)
    aioclient_mock.post(f"{BASE}/applications/{APP}", status=404)
    await tick(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(posts(aioclient_mock)) == 1
    assert "Auto-launch of YouTube failed: App" in caplog.text
    assert "attempts" not in caplog.text


async def test_timeout_error_has_message(hass: HomeAssistant, aioclient_mock) -> None:
    from custom_components.samsung_monitor_local.api import MonitorApiError, SamsungMonitorApi
    from homeassistant.helpers.aiohttp_client import async_get_clientsession
    aioclient_mock.post(f"{BASE}/applications/{APP}", exc=TimeoutError())
    api = SamsungMonitorApi(async_get_clientsession(hass), HOST)
    with pytest.raises(MonitorApiError, match="TimeoutError"):
        await api.launch_app(APP)
