"""Host tests for I2C OSError resilience, sleep pacing, ticks wraparound, BMP cleanup, and IO backoff."""

from __future__ import annotations

import types
import weakref

import pytest

from conftest import FakeEMC2101LUT, FakeFunHouse, FakeSGP30


def test_ticks_ms_and_wraparound_with_supervisor_and_fallback(load_code_module, monkeypatch):
    mod = load_code_module()

    # Fallback when supervisor is absent uses time.monotonic()
    monkeypatch.setattr(mod, "supervisor", None)
    monkeypatch.setattr(mod.time, "monotonic", lambda: 12.345)
    assert mod.ticks_ms() == 12345
    assert mod.ticks_diff(12345, 10000) == 2345

    # Supervisor 29-bit ticks_ms wraparound math
    current_tick = [(1 << 29) - 10]
    monkeypatch.setattr(mod, "supervisor", types.SimpleNamespace(ticks_ms=lambda: current_tick[0]))
    t1 = mod.ticks_ms()
    current_tick[0] = 15  # Wrapped past 2^29
    t2 = mod.ticks_ms()
    assert mod.ticks_diff(t2, t1) == 25
    assert mod.ticks_diff(t1, t2) == -25


def test_backoff_schedule_doubles_and_caps_at_5_minutes(load_code_module):
    mod = load_code_module()

    assert mod.next_push_interval_ms(0) == 15000
    assert mod.next_push_interval_ms(1) == 30000
    assert mod.next_push_interval_ms(2) == 60000
    assert mod.next_push_interval_ms(3) == 120000
    assert mod.next_push_interval_ms(4) == 240000
    assert mod.next_push_interval_ms(5) == 300000
    assert mod.next_push_interval_ms(10) == 300000


def test_main_loop_survives_transient_i2c_oserrors_and_recovers(load_code_module, monkeypatch):
    mod = load_code_module()
    monkeypatch.setattr(mod.time, "sleep", lambda _s: None)

    class FlakySGP30(FakeSGP30):
        def __init__(self, i2c):
            super().__init__(i2c)
            self.fail_tvoc = False

        @property
        def TVOC(self):
            if self.fail_tvoc:
                raise OSError("SGP30 I2C read error")
            return self._tvoc

        @TVOC.setter
        def TVOC(self, val):
            self._tvoc = val

    monkeypatch.setattr(mod.adafruit_sgp30, "Adafruit_SGP30", FlakySGP30)

    # Track temperature/pressure failures on FakePeripherals
    clock_ticks = iter([0.5, 1.5, 2.6])

    def fake_monotonic():
        t = next(clock_ticks)
        fh = FakeFunHouse.last_instance
        if fh is not None:
            per = fh.peripherals
            per.button_up = False
            per.button_sel = False
            per.button_down = (t == 0.5)
            sgp = FlakySGP30.last_instance
            if t == 1.5:
                sgp.fail_tvoc = True
                # Raise OSError when reading temperature
                per_cls = type(per)
                monkeypatch.setattr(
                    per_cls,
                    "temperature",
                    property(lambda _self: (_ for _ in ()).throw(OSError("DPS310 NACK"))),
                    raising=False,
                )
            elif t == 2.6:
                sgp.fail_tvoc = False
                sgp.TVOC = 77
                per_cls = type(per)
                monkeypatch.delattr(per_cls, "temperature", raising=False)
                per.temperature = 24.0
                per.pressure = 1012.0
                FakeEMC2101LUT.instances[0].raise_on_rpm = True
        return t

    monkeypatch.setattr(mod.time, "monotonic", fake_monotonic)

    mod.main(max_iters=3)

    fh = FakeFunHouse.last_instance
    assert fh is not None
    assert fh.text_values[0] == "75F  1012hPa"
    assert fh.text_values[1] == "77 PPB"
    assert fh.text_values[3] == "-1 rpm"


def test_main_loop_sleeps_in_both_states_and_frees_startup_bmps(load_code_module, monkeypatch):
    mod = load_code_module()

    sleeps = []
    monkeypatch.setattr(mod.time, "sleep", lambda s: sleeps.append(s))

    loaded_tiles = {}

    class TrackedTile:
        def __init__(self, path):
            self.bmp = path
            self.pixel_shader = "PAL"
            self.x = 0
            self.y = 0

    def tracking_load(path):
        tile = TrackedTile(path)
        loaded_tiles[path] = weakref.ref(tile)
        return tile

    monkeypatch.setattr(mod, "_load", tracking_load)

    clock_ticks = iter([0.2, 0.5, 1.5])

    def fake_monotonic():
        t = next(clock_ticks)
        fh = FakeFunHouse.last_instance
        if fh is not None:
            fh.peripherals.button_down = (t == 0.5)
        return t

    monkeypatch.setattr(mod.time, "monotonic", fake_monotonic)

    mod.main(max_iters=3)

    # Sleep called once per loop iteration (2 in STATE_START, 1 in STATE_RUN)
    assert sleeps == [pytest.approx(0.02), pytest.approx(0.02), pytest.approx(0.02)]
    # Startup and connecting BMP TileGrids were released and garbage-collected
    assert loaded_tiles["/scene1_fume.bmp"]() is None
    assert loaded_tiles["/scene2_fume.bmp"]() is None
    assert loaded_tiles["/scene3_fume.bmp"]() is not None


def test_main_loop_push_exponential_backoff_and_icon_status(load_code_module, monkeypatch):
    mod = load_code_module()
    monkeypatch.setattr(mod.time, "sleep", lambda _s: None)

    push_attempts = []
    fail_flag = [True]

    # Timeline:
    # 0.5: connect -> enters STATE_RUN (last_push=0.5, icon=connect)
    # 16.0: +15.5s >= 15s -> push fails (#1), icon -> x_icon, backoff=30s
    # 32.0: +16.0s < 30s -> skipped!
    # 47.0: +31.0s >= 30s -> push fails (#2), backoff=60s
    # 78.0: +31.0s < 60s -> skipped!
    # 108.0: +61.0s >= 60s (now healthy) -> push succeeds, icon -> connect_icon, backoff=15s
    # 124.0: +16.0s >= 15s -> push succeeds again!
    timeline = iter([0.5, 16.0, 32.0, 47.0, 78.0, 108.0, 124.0])
    icons_seen = []

    def fake_monotonic():
        t = next(timeline)
        fh = FakeFunHouse.last_instance
        if fh is not None:
            fh.peripherals.button_up = (t == 0.5)
            if t == 108.0:
                fail_flag[0] = False
            fh.network.fail_push = fail_flag[0]
            if len(fh.splash) > 0 and len(fh.splash[0]) > 1:
                icons_seen.append((t, fh.splash[0][1].bmp))
        return t

    monkeypatch.setattr(mod.time, "monotonic", fake_monotonic)

    orig_fake_fh = mod.FunHouse

    class SpyFunHouse(orig_fake_fh):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            orig_push = self.network.push_to_io

            def spy_push(feed, val):
                push_attempts.append((feed, val, self.network.fail_push))
                return orig_push(feed, val)

            self.network.push_to_io = spy_push

    monkeypatch.setattr(mod, "FunHouse", SpyFunHouse)

    mod.main(max_iters=7)

    fh = FakeFunHouse.last_instance
    assert fh is not None
    # Pushed at t=16 (fail), t=47 (fail), t=108 (2 feeds ok), t=124 (2 feeds ok); NOT at t=32 or t=78
    assert push_attempts == [
        ("fumes", 42, True),
        ("fumes", 42, True),
        ("fumes", 42, False),
        ("fan-speed", 100, False),
        ("fumes", 42, False),
        ("fan-speed", 100, False),
    ]
    # Icon transitioned: connect (at 16.0 before fail) -> x_icon (32, 47, 78, 108) -> connect_icon (124)
    assert dict(icons_seen)[16.0] == "/connect_icon.bmp"
    assert dict(icons_seen)[32.0] == "/x_icon.bmp"
    assert dict(icons_seen)[108.0] == "/x_icon.bmp"
    assert dict(icons_seen)[124.0] == "/connect_icon.bmp"
    assert fh.splash[0][1].bmp == "/connect_icon.bmp"
