"""Host tests for code.py HUD formatting and hardware-mocked main loop."""

import pytest

from conftest import FakeEMC2101LUT, FakeFunHouse, FakeSGP30


def test_temperature_and_hud_formatting(load_code_module):
    mod = load_code_module()

    assert mod.celsius_to_fahrenheit(0.0, offset_c=0.0) == pytest.approx(32.0)
    assert mod.celsius_to_fahrenheit(25.0, offset_c=0.0) == pytest.approx(77.0)
    assert mod.celsius_to_fahrenheit(25.0, offset_c=-5.0) == pytest.approx(68.0)

    assert mod.format_hud(25.0, 1013.25, offset_c=0.0) == "77F  1013hPa"
    assert mod.format_hud(29.0, 998.6, offset_c=-7.0) == "72F  999hPa"
    assert mod.format_fumes(125) == "125 PPB"
    assert mod.format_fan(80) == "80%"
    assert mod.format_rpm(1510) == "1510 rpm"


def test_status_line_formatting(load_code_module):
    mod = load_code_module()

    assert mod.format_status(False, "Off", "Pentatonic", False) == "show off"
    assert mod.format_status(True, "Rainbow", "Pentatonic", False) == "Rainbow  Pentatonic  ----"
    assert mod.format_status(True, "Pulse", "Blues", True) == "Pulse  Blues  BEAT"


def test_main_loop_offline_fan_hud_and_show_controls(load_code_module, monkeypatch):
    mod = load_code_module()

    # Drive a deterministic clock + input timeline through main()
    clock_ticks = iter([0.5, 1.5, 2.0, 2.1, 2.2, 3.2])

    def fake_monotonic():
        t = next(clock_ticks)
        fh = FakeFunHouse.last_instance
        if fh is not None:
            per = fh.peripherals
            # Reset all buttons each tick before applying scripted edges
            per.button_up = False
            per.button_sel = False
            per.button_down = False
            per.captouch6 = False
            per.captouch7 = False
            per.captouch8 = False
            per.slider = None

            if t == 0.5:
                # Startup screen: press DOWN -> run offline
                per.button_down = True
            elif t == 1.5:
                # Main screen: initial 1s sensor refresh + step fan down (100 -> 80)
                per.temperature = 25.0
                per.pressure = 1013.0
                FakeSGP30.last_instance.TVOC = 55
                FakeEMC2101LUT.instances[0].fan_speed = 1480
                per.button_down = True
            elif t == 2.0:
                # Press UP -> turn on Rainbow show
                per.button_up = True
            elif t == 2.1:
                # While show is on: tap cap6 (next scale), cap8 (toggle drums), touch slider
                per.captouch6 = True
                per.captouch8 = True
                per.slider = 0.5
            elif t == 2.2:
                # Step fan back up (80 -> 100)
                per.button_sel = True
            elif t == 3.2:
                # Second sensor refresh reflects updated fan speed
                FakeSGP30.last_instance.TVOC = 88
                FakeEMC2101LUT.instances[0].fan_speed = 1525
        return t

    monkeypatch.setattr(mod.time, "monotonic", fake_monotonic)

    mod.main(max_iters=6)

    fh = FakeFunHouse.last_instance
    assert fh is not None
    assert fh.network.connect_calls == 0
    assert fh.network.pushed == []
    # Text indices: 0=hud, 1=fume, 2=fan, 3=rpm, 4=status
    assert fh.text_values[0] == "77F  1013hPa"
    assert fh.text_values[1] == "88 PPB"
    assert fh.text_values[2] == "100%"
    assert fh.text_values[3] == "1525 rpm"
    assert fh.text_values[4] == "Rainbow  Minor Pent  BEAT"
    assert fh.peripherals.dotstars.show_calls >= 1


def test_main_loop_online_connect_and_io_push(load_code_module, monkeypatch):
    mod = load_code_module()

    clock_ticks = iter([0.5, 16.0])

    def fake_monotonic():
        t = next(clock_ticks)
        fh = FakeFunHouse.last_instance
        if fh is not None:
            per = fh.peripherals
            per.button_up = (t == 0.5)  # Startup: UP -> connect to Adafruit IO
            per.button_sel = False
            per.button_down = False
            FakeSGP30.last_instance.TVOC = 123
        return t

    monkeypatch.setattr(mod.time, "monotonic", fake_monotonic)

    mod.main(max_iters=2)

    fh = FakeFunHouse.last_instance
    assert fh is not None
    assert fh.network.connect_calls == 1
    assert fh.network.pushed == [("fumes", 123), ("fan-speed", 100)]


def test_main_loop_falls_back_to_offline_when_network_fails(load_code_module, monkeypatch):
    mod = load_code_module()

    clock_ticks = iter([0.5, 16.0])

    def fake_monotonic():
        t = next(clock_ticks)
        fh = FakeFunHouse.last_instance
        if fh is not None:
            fh.network.fail_connect = True
            fh.peripherals.button_sel = (t == 0.5)
        return t

    monkeypatch.setattr(mod.time, "monotonic", fake_monotonic)

    mod.main(max_iters=2)

    fh = FakeFunHouse.last_instance
    assert fh is not None
    assert fh.network.connect_calls == 1
    assert fh.network.pushed == []
