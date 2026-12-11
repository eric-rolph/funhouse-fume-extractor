"""Host tests for fx_lights.LightShow (DotStar + on-screen visualizer logic)."""

import random

from conftest import FakeDotStars
import fx_lights
from fx_lights import PALETTES, PATTERNS, LightShow


def test_color_helpers_scale_lerp_and_palette():
    assert fx_lights._scale(0xFF8040, 0.0) == 0
    assert fx_lights._scale(0xFF8040, -1.0) == 0
    assert fx_lights._scale(0xFF8040, 2.0) == 0xFF8040
    assert fx_lights._scale(0x804020, 0.5) == 0x402010

    assert fx_lights._lerp(0x000000, 0xFFFFFF, 0.0) == 0x000000
    assert fx_lights._lerp(0x000000, 0xFFFFFF, 1.0) == 0xFFFFFF
    assert fx_lights._lerp(0x000000, 0xFE8040, 0.5) == 0x7F4020

    pal = PALETTES[0][1]
    assert fx_lights._pal(pal, 0.0) == pal[0]
    assert fx_lights._pal(pal, 1.0) == pal[0]


def test_pattern_and_palette_cycling_wraps_cleanly():
    ds = FakeDotStars(5)
    screen_frames = []
    show = LightShow(ds, lambda buf: screen_frames.append(list(buf)))

    assert show.pattern_name == "Off"
    assert show.is_on is False
    assert show.palette_name == "Aurora"

    seen_patterns = [show.next_pattern() for _ in range(len(PATTERNS))]
    assert seen_patterns == list(PATTERNS[1:]) + ["Off"]
    assert show.is_on is False

    seen_palettes = [show.next_palette() for _ in range(len(PALETTES))]
    expected_palettes = [p[0] for p in PALETTES[1:]] + [PALETTES[0][0]]
    assert seen_palettes == expected_palettes


def test_off_pattern_clears_dotstars_and_mirrors_screen():
    ds = FakeDotStars(5)
    for i in range(5):
        ds[i] = 0x123456
    screen_frames = []
    show = LightShow(ds, lambda buf: screen_frames.append(list(buf)))

    show.update(now=1.0, slider=0.5)

    assert [ds[i] for i in range(5)] == [0, 0, 0, 0, 0]
    assert ds.show_calls == 1
    assert screen_frames == [[0, 0, 0, 0, 0]]


def test_all_active_patterns_render_valid_rgb_and_mirror_screen():
    random.seed(1234)
    ds = FakeDotStars(5)
    screen_frames = []
    show = LightShow(ds, lambda buf: screen_frames.append(list(buf)))

    for expected_name in PATTERNS[1:]:
        assert show.next_pattern() == expected_name
        assert show.is_on is True
        show.update(now=2.5, level=0.8, beat=True, slider=None)
        ds_colors = [ds[i] for i in range(5)]
        assert screen_frames[-1] == ds_colors
        assert all(0 <= c <= 0xFFFFFF for c in ds_colors)

    assert ds.show_calls == len(PATTERNS) - 1


def test_pulse_pattern_beat_envelope_decays_over_time():
    ds = FakeDotStars(5)
    show = LightShow(ds, lambda _buf: None)
    while show.pattern_name != "Pulse":
        show.next_pattern()

    show.update(now=1.0, level=0.0, beat=True)
    peak_sum = sum(ds[i] for i in range(5))

    for step in range(1, 10):
        show.update(now=1.0 + step * 0.05, level=0.0, beat=False)
    decayed_sum = sum(ds[i] for i in range(5))

    assert peak_sum > decayed_sum


def test_slider_cursor_brightens_led_and_clamps_out_of_range_positions():
    ds = FakeDotStars(5)
    show = LightShow(ds, lambda _buf: None)
    show.next_pattern()  # Rainbow

    show.update(now=0.0, slider=None)
    base_mid = ds[2]

    show.update(now=0.0, slider=0.5)
    assert ds[2] == fx_lights._lerp(base_mid, 0xFFFFFF, 0.7)

    # Out-of-bounds slider values must clamp without raising IndexError
    show.update(now=0.0, slider=-0.5)
    show.update(now=0.0, slider=1.5)
    assert ds.show_calls == 4
