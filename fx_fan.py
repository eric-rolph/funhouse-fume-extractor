"""fx_fan.py -- Noctua NF-A14 5V PWM control via the on-board EMC2101.

What the hardware actually does (measured on this exact board):

* At 100% PWM duty the NF-A14 5V PWM tops out at ~1500-1540 RPM. That is the
  fan's *rated maximum* -- there is no more RPM to unlock. It only draws about
  0.13 A, so USB-C 5V is nowhere near a current limit; you are not power
  limited. It just feels gentle because the NF-A14 is a premium quiet fan.
* The fan never fully stops: below ~40% duty it sits at its ~700 RPM floor.
* pwm_frequency = 23 (the library default, ~7.8 kHz) gives a clean, smooth,
  monotonic RPM curve on this fan. A ~22 kHz setting (pwm_frequency = 8) made
  the tach readings erratic, so we deliberately keep the default.

The two lower buttons step this through 20/40/60/80/100% ("20% gradients").
"""

from adafruit_emc2101.emc2101_lut import EMC2101_LUT

# Exactly the "20% gradient" steps the buttons cycle through.
SPEED_STEPS = (20, 40, 60, 80, 100)


class FanController:
    def __init__(self, i2c, start_index=len(SPEED_STEPS) - 1):
        self._emc = EMC2101_LUT(i2c)
        # Configure explicitly for a 4-wire PWM fan (Noctua NF-A14 5V PWM):
        self._emc.lut_enabled = False          # we set duty manually, no temp LUT
        self._emc.dac_output_enabled = False   # PWM output, not a DC voltage
        self._emc.invert_fan_output = False    # 100 command => 100% duty
        self._emc.pwm_frequency = 23           # ~7.8 kHz: smooth on the NF-A14
        self._emc.pwm_frequency_divisor = 1
        self._emc.tach_limit = 3000            # generous ceiling for the RPM read
        self._index = start_index
        self._dirty = False
        self.apply()

    @property
    def index(self):
        return self._index

    @property
    def percent(self):
        return SPEED_STEPS[self._index]

    @property
    def needs_sync(self):
        return self._dirty

    def apply(self):
        try:
            self._emc.manual_fan_speed = self.percent
            self._dirty = False
            return True
        except OSError as err:
            self._dirty = True
            print("Fan I2C write failed:", err)
            return False

    def sync(self):
        if self._dirty:
            return self.apply()
        return True

    def step_up(self):
        if self._index < len(SPEED_STEPS) - 1:
            self._index += 1
            self.apply()
        return self.percent

    def step_down(self):
        if self._index > 0:
            self._index -= 1
            self.apply()
        return self.percent

    @property
    def rpm(self):
        """Live tach reading in RPM (needs the fan's tach wire on the EMC2101)."""
        try:
            return int(self._emc.fan_speed)
        except Exception:
            return -1
