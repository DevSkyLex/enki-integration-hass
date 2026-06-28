#!/usr/bin/env python3
"""Diagnose Enki light colour fields.

Dumps the raw ``lastReportedValue`` of every light node so we can see the exact
field names the bulb reports for hue/saturation/colour. Optionally sends a test
colour command and re-reads the state to confirm which fields actually change.

Usage:
    python3 scripts/debug_light_color.py <email> <password>
    python3 scripts/debug_light_color.py <email> <password> --set-hue 0.33 --set-sat 1.0
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

ENKI_DIR = Path(__file__).resolve().parents[1] / "custom_components" / "enki"


def _load_enki_module(name: str) -> ModuleType:
    full_name = f"enki.{name}"
    if full_name in sys.modules:
        return sys.modules[full_name]
    spec = importlib.util.spec_from_file_location(full_name, ENKI_DIR / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[full_name] = module
    spec.loader.exec_module(module)
    return module


if "enki" not in sys.modules:
    pkg = ModuleType("enki")
    pkg.__path__ = [str(ENKI_DIR)]
    sys.modules["enki"] = pkg

EnkiAPI = _load_enki_module("api").EnkiAPI
_const = _load_enki_module("const")
DEVICE_TYPE_LIGHTS = _const.DEVICE_TYPE_LIGHTS
ENKI_BASE_URL = _const.ENKI_BASE_URL
ENKI_LIGHTS_API_KEY = _const.ENKI_LIGHTS_API_KEY


async def _raw_change_light_state(api, light, payload: dict) -> tuple[int, str]:
    """POST change-light-state with an explicit payload; return (status, body)."""
    await api._ensure_token()
    session = await api._get_session()
    url = (
        f"{ENKI_BASE_URL}/api-enki-lighting-prod/v1/lighting/"
        f"{light.node_id}/change-light-state"
    )
    headers = api._auth_headers(
        {"X-Gateway-APIKey": ENKI_LIGHTS_API_KEY, "homeId": light.home_id}
    )
    async with session.post(url, headers=headers, json=payload) as response:
        return response.status, await response.text()


def _probe_variants(last: dict) -> list[tuple[str, dict]]:
    """Several candidate payloads for setting a green-ish colour, to find the
    shape the firmware actually honours. Each is (label, payload)."""
    base = {k: v for k, v in last.items() if k != "colorTemperature"}
    base["power"] = "ON"
    green_h_norm, green_s_norm = 0.33, 1.0
    green_h_deg, green_s_pct = 120, 100
    return [
        ("hs mode + float 0-1", {**base, "colorMode": "hs", "hue": green_h_norm,
                                 "saturation": green_s_norm}),
        ("hs mode + int deg/pct", {**base, "colorMode": "hs", "hue": green_h_deg,
                                   "saturation": green_s_pct}),
        ("color mode + float", {**base, "colorMode": "color", "hue": green_h_norm,
                                "saturation": green_s_norm}),
        ("no mode + float", {**base, "hue": green_h_norm, "saturation": green_s_norm}),
        ("nested color obj", {**base, "colorMode": "hs",
                              "color": {"hue": green_h_norm, "saturation": green_s_norm}}),
        ("keep colorTemperature + hs", {**last, "power": "ON", "colorMode": "hs",
                                        "hue": green_h_norm, "saturation": green_s_norm}),
    ]


async def main(
    username: str,
    password: str,
    set_hue: float | None,
    set_sat: float | None,
    set_mode: str | None,
    probe: bool,
) -> None:
    api = EnkiAPI(username, password)
    await api.async_connect()
    devices = await api.async_get_devices()

    lights = [d for d in devices if d.device_type == DEVICE_TYPE_LIGHTS]
    if not lights:
        print("No light devices found.")
        await api.async_close()
        return

    if probe:
        light = lights[0]
        print(f"=== PROBE on {light.device_name} (node {light.node_id}) ===")
        print("Watch the bulb: tell me which variant turns it green.\n")
        for label, payload in _probe_variants(
            (await api._get_light_state(light.home_id, light.node_id)).get(
                "lastReportedValue", {}
            )
        ):
            status, body = await _raw_change_light_state(api, light, payload)
            await asyncio.sleep(2.5)
            after = (await api._get_light_state(light.home_id, light.node_id)).get(
                "lastReportedValue", {}
            )
            print(f"[{label}] -> HTTP {status} body={body!r}")
            print(f"    payload: {json.dumps(payload, sort_keys=True)}")
            print(f"    AFTER:   {json.dumps(after, sort_keys=True)}\n")
        await api.async_close()
        return

    for light in lights:
        print(f"=== {light.device_name} (node {light.node_id}) ===")
        state = await api._get_light_state(light.home_id, light.node_id)
        last = state.get("lastReportedValue", {})
        print("lastReportedValue:")
        print(json.dumps(last, indent=2, sort_keys=True))

        if set_hue is not None or set_sat is not None or set_mode is not None:
            payload = dict(last)
            payload["power"] = "ON"
            if set_mode is not None:
                payload["colorMode"] = set_mode
            if set_hue is not None:
                payload["hue"] = set_hue
            if set_sat is not None:
                payload["saturation"] = set_sat
            payload.pop("colorTemperature", None)

            status, body = await _raw_change_light_state(api, light, payload)
            print("\n-> POST change-light-state payload:")
            print(json.dumps(payload, indent=2, sort_keys=True))
            print(f"-> HTTP {status}")
            print(f"-> response body: {body!r}")

            await asyncio.sleep(2)
            after = await api._get_light_state(light.home_id, light.node_id)
            print("lastReportedValue AFTER:")
            print(json.dumps(after.get("lastReportedValue", {}), indent=2, sort_keys=True))
        print("---")

    await api.async_close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Debug Enki light colour fields")
    parser.add_argument("username")
    parser.add_argument("password")
    parser.add_argument("--set-hue", type=float, default=None, help="Enki hue 0.0-1.0")
    parser.add_argument("--set-sat", type=float, default=None, help="Enki saturation 0.0-1.0")
    parser.add_argument("--set-mode", default=None, help="colorMode value, e.g. 'hs' or 'ct'")
    parser.add_argument(
        "--probe", action="store_true", help="Try several colour payload shapes on the first bulb"
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    asyncio.run(
        main(
            args.username,
            args.password,
            args.set_hue,
            args.set_sat,
            args.set_mode,
            args.probe,
        )
    )
