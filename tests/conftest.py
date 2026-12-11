"""Hardware mocks so CircuitPython firmware modules run under host pytest."""

from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))


def _colorwheel(pos: int) -> int:
    """Reference implementation of CircuitPython rainbowio.colorwheel."""
    pos = int(pos) & 255
    if pos < 85:
        r, g, b = 255 - pos * 3, pos * 3, 0
    elif pos < 170:
        pos -= 85
        r, g, b = 0, 255 - pos * 3, pos * 3
    else:
        pos -= 170
        r, g, b = pos * 3, 0, 255 - pos * 3
    return (r << 16) | (g << 8) | b


class FakeEMC2101LUT:
    instances: list["FakeEMC2101LUT"] = []

    def __init__(self, i2c):
        self.i2c = i2c
        self.lut_enabled = True
        self.dac_output_enabled = True
        self.invert_fan_output = True
        self.pwm_frequency = 0
        self.pwm_frequency_divisor = 0
        self.tach_limit = 0
        self.manual_fan_speed = 0
        self._fan_speed = 1520.0
        self.raise_on_rpm = False
        self.speed_history: list[int] = []
        FakeEMC2101LUT.instances.append(self)

    @property
    def fan_speed(self):
        if self.raise_on_rpm:
            raise OSError("I2C tach read failed")
        return self._fan_speed

    @fan_speed.setter
    def fan_speed(self, value):
        self._fan_speed = value

    def __setattr__(self, name, value):
        super().__setattr__(name, value)
        if name == "manual_fan_speed" and hasattr(self, "speed_history"):
            self.speed_history.append(value)


class FakePWMOut:
    instances: list["FakePWMOut"] = []

    def __init__(self, pin, variable_frequency=False, duty_cycle=0):
        self.pin = pin
        self.variable_frequency = variable_frequency
        self.duty_cycle = duty_cycle
        self._frequency = 440
        self.raise_on_frequency = False
        self.frequency_history: list[int] = []
        FakePWMOut.instances.append(self)

    @property
    def frequency(self):
        return self._frequency

    @frequency.setter
    def frequency(self, value):
        if self.raise_on_frequency:
            raise ValueError("PWM frequency unsupported")
        self._frequency = value
        self.frequency_history.append(value)


class FakeDotStars:
    def __init__(self, count: int = 5):
        self._pixels = [0] * count
        self.brightness = 1.0
        self.auto_write = True
        self.show_calls = 0

    def __getitem__(self, idx: int) -> int:
        return self._pixels[idx]

    def __setitem__(self, idx: int, value: int) -> None:
        self._pixels[idx] = value

    def __len__(self) -> int:
        return len(self._pixels)

    def show(self) -> None:
        self.show_calls += 1


class FakePeripherals:
    def __init__(self):
        self.dotstars = FakeDotStars(5)
        self.button_up = False
        self.button_sel = False
        self.button_down = False
        self.captouch6 = False
        self.captouch7 = False
        self.captouch8 = False
        self.slider = None
        self.temperature = 25.0
        self.pressure = 1013.25


class FakeNetwork:
    def __init__(self):
        self.connect_calls = 0
        self.fail_connect = False
        self.fail_push = False
        self.pushed: list[tuple[str, object]] = []

    def connect(self):
        self.connect_calls += 1
        if self.fail_connect:
            raise RuntimeError("Wi-Fi unavailable")

    def push_to_io(self, feed, value):
        if self.fail_push:
            raise RuntimeError("IO timeout")
        self.pushed.append((feed, value))


class FakeFunHouse:
    last_instance: "FakeFunHouse | None" = None

    def __init__(self, default_bg=0x000000):
        self.default_bg = default_bg
        self.peripherals = FakePeripherals()
        self.network = FakeNetwork()
        self.splash: list[object] = []
        self.display = types.SimpleNamespace(shown=[], show=lambda grp: self.display.shown.append(grp))
        self.text_defs: list[dict[str, object]] = []
        self.text_values: dict[int, str] = {}
        self.set_text_calls: list[tuple[int, str]] = []
        FakeFunHouse.last_instance = self

    def add_text(self, **kwargs) -> int:
        idx = len(self.text_defs)
        self.text_defs.append(kwargs)
        self.text_values[idx] = str(kwargs.get("text", ""))
        return idx

    def set_text(self, value: str, index: int) -> None:
        self.text_values[index] = value
        self.set_text_calls.append((index, value))


class FakeSGP30:
    last_instance: "FakeSGP30 | None" = None

    def __init__(self, i2c):
        self.i2c = i2c
        self.iaq_inited = False
        self.baseline = None
        self.TVOC = 42
        FakeSGP30.last_instance = self

    def iaq_init(self):
        self.iaq_inited = True

    def set_iaq_baseline(self, eco2, tvoc):
        self.baseline = (eco2, tvoc)


def install_circuitpython_mocks() -> None:
    """Register lightweight CircuitPython hardware stand-ins in sys.modules."""
    emc_pkg = types.ModuleType("adafruit_emc2101")
    emc_lut = types.ModuleType("adafruit_emc2101.emc2101_lut")
    emc_lut.EMC2101_LUT = FakeEMC2101LUT  # type: ignore[attr-defined]
    emc_pkg.emc2101_lut = emc_lut  # type: ignore[attr-defined]

    rainbowio = types.ModuleType("rainbowio")
    rainbowio.colorwheel = _colorwheel  # type: ignore[attr-defined]

    pwmio = types.ModuleType("pwmio")
    pwmio.PWMOut = FakePWMOut  # type: ignore[attr-defined]

    board = types.ModuleType("board")
    board.I2C = lambda: object()  # type: ignore[attr-defined]
    board.SPEAKER = "SPEAKER_PIN"  # type: ignore[attr-defined]

    class FakeGroup(list):
        pass

    class FakePalette(list):
        def __init__(self, size: int):
            super().__init__([0] * size)

    class FakeTileGrid:
        def __init__(self, bmp, pixel_shader=None):
            self.bmp = bmp
            self.pixel_shader = pixel_shader
            self.x = 0
            self.y = 0

    displayio = types.ModuleType("displayio")
    displayio.Bitmap = object  # type: ignore[attr-defined]
    displayio.Palette = FakePalette  # type: ignore[attr-defined]
    displayio.TileGrid = FakeTileGrid  # type: ignore[attr-defined]
    displayio.Group = FakeGroup  # type: ignore[attr-defined]

    class FakeRectangle:
        def __init__(self, pixel_shader, width, height, x, y):
            self.pixel_shader = pixel_shader
            self.width = width
            self.height = height
            self.x = x
            self.y = y

    vectorio = types.ModuleType("vectorio")
    vectorio.Rectangle = FakeRectangle  # type: ignore[attr-defined]

    terminalio = types.ModuleType("terminalio")
    terminalio.FONT = "TERMINAL_FONT"  # type: ignore[attr-defined]

    imageload = types.ModuleType("adafruit_imageload")
    imageload.load = lambda path, bitmap=None, palette=None: (path, "PAL")  # type: ignore[attr-defined]

    sgp30 = types.ModuleType("adafruit_sgp30")
    sgp30.Adafruit_SGP30 = FakeSGP30  # type: ignore[attr-defined]

    funhouse_mod = types.ModuleType("adafruit_funhouse")
    funhouse_mod.FunHouse = FakeFunHouse  # type: ignore[attr-defined]

    for name, mod in {
        "adafruit_emc2101": emc_pkg,
        "adafruit_emc2101.emc2101_lut": emc_lut,
        "rainbowio": rainbowio,
        "pwmio": pwmio,
        "board": board,
        "displayio": displayio,
        "vectorio": vectorio,
        "terminalio": terminalio,
        "adafruit_imageload": imageload,
        "adafruit_sgp30": sgp30,
        "adafruit_funhouse": funhouse_mod,
    }.items():
        sys.modules[name] = mod


# Install before test collection imports fx_fan / fx_lights / fx_music.
install_circuitpython_mocks()


@pytest.fixture(autouse=True)
def reset_hardware_fakes():
    FakeEMC2101LUT.instances.clear()
    FakePWMOut.instances.clear()
    FakeFunHouse.last_instance = None
    FakeSGP30.last_instance = None
    yield


@pytest.fixture
def load_code_module():
    """Load root code.py under a non-stdlib module name."""
    def _loader():
        spec = importlib.util.spec_from_file_location("funhouse_code", ROOT / "code.py")
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    return _loader
