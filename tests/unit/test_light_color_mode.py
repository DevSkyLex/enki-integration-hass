"""Unit tests for Enki light supported-color-mode selection.

Home Assistant rejects an entity that lists a color mode together with
BRIGHTNESS or ONOFF in supported_color_modes (a color mode already implies
brightness). select_light_color_mode must collapse to a single mode.
"""

from __future__ import annotations

from enki.helpers import select_light_color_mode


def test_color_temp_wins_over_brightness() -> None:
    # Regression: this combination raised HomeAssistantError "invalid
    # supported color modes {brightness, color_temp}".
    assert (
        select_light_color_mode(has_color_temp=True, has_brightness=True)
        == "color_temp"
    )


def test_color_temp_only() -> None:
    assert (
        select_light_color_mode(has_color_temp=True, has_brightness=False)
        == "color_temp"
    )


def test_brightness_only() -> None:
    assert (
        select_light_color_mode(has_color_temp=False, has_brightness=True)
        == "brightness"
    )


def test_onoff_fallback() -> None:
    assert (
        select_light_color_mode(has_color_temp=False, has_brightness=False)
        == "onoff"
    )
