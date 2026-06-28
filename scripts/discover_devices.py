#!/usr/bin/env python3
"""Discover Enki devices and print anonymized API metadata.

Usage:
    python3 scripts/discover_devices.py <email> <password>
    python3 scripts/discover_devices.py <email> <password> --export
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
    """Load an ``enki`` submodule by path, without importing the package
    ``__init__`` (which pulls in Home Assistant and is unavailable here)."""
    full_name = f"enki.{name}"
    if full_name in sys.modules:
        return sys.modules[full_name]
    spec = importlib.util.spec_from_file_location(full_name, ENKI_DIR / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[full_name] = module
    spec.loader.exec_module(module)
    return module


# Register a minimal ``enki`` package so intra-package imports (``from .const``)
# resolve without executing the real ``enki/__init__.py``.
if "enki" not in sys.modules:
    pkg = ModuleType("enki")
    pkg.__path__ = [str(ENKI_DIR)]
    sys.modules["enki"] = pkg

EnkiAPI = _load_enki_module("api").EnkiAPI
_device_profile = _load_enki_module("device_profile")
profile_fingerprint = _device_profile.profile_fingerprint
profile_to_export_dict = _device_profile.profile_to_export_dict


async def main(username: str, password: str, export: bool) -> None:
    api = EnkiAPI(username, password)
    await api.async_connect()
    await api.async_get_devices()

    profiles = [
        profile_to_export_dict(
            record,
            integration_version="dev",
            ha_version="n/a",
        )
        for record in api.discovery_records
    ]

    if export:
        print(json.dumps(profiles, indent=2, sort_keys=True))
    else:
        for profile in profiles:
            profile["fingerprint"] = profile_fingerprint(profile)
            print(json.dumps(profile, indent=2, sort_keys=True))
            print("---")

    await api.async_close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Discover Enki devices")
    parser.add_argument("username")
    parser.add_argument("password")
    parser.add_argument(
        "--export",
        action="store_true",
        help="Output a single JSON array (anonymized profiles)",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    asyncio.run(main(args.username, args.password, args.export))
