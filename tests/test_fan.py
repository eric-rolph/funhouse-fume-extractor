"""Host tests for fx_fan.FanController (EMC2101 4-wire PWM + 20% steps)."""

from conftest import FakeEMC2101LUT
from fx_fan import SPEED_STEPS, FanController


def test_speed_steps_are_20_percent_increments():
    assert SPEED_STEPS == (20, 40, 60, 80, 100)


def test_init_configures_emc2101_for_4wire_pwm_at_100_percent():
    i2c = object()
    fan = FanController(i2c)

    assert len(FakeEMC2101LUT.instances) == 1
    emc = FakeEMC2101LUT.instances[0]
    assert emc.i2c is i2c
    assert emc.lut_enabled is False
    assert emc.dac_output_enabled is False
    assert emc.invert_fan_output is False
    assert emc.pwm_frequency == 23
    assert emc.pwm_frequency_divisor == 1
    assert emc.tach_limit == 3000
    assert fan.index == 4
    assert fan.percent == 100
    assert emc.manual_fan_speed == 100


def test_step_down_and_step_up_clamp_at_bounds():
    fan = FanController(object())
    emc = FakeEMC2101LUT.instances[0]

    # Step all the way down through 80, 60, 40, 20, then stay clamped at 20
    assert [fan.step_down() for _ in range(6)] == [80, 60, 40, 20, 20, 20]
    assert fan.index == 0
    assert fan.percent == 20

    # Step all the way back up through 40, 60, 80, 100, then stay clamped at 100
    assert [fan.step_up() for _ in range(6)] == [40, 60, 80, 100, 100, 100]
    assert fan.index == 4
    assert fan.percent == 100

    # Clamped presses should not redundantly rewrite manual_fan_speed
    assert emc.speed_history == [100, 80, 60, 40, 20, 40, 60, 80, 100]


def test_custom_start_index():
    fan = FanController(object(), start_index=1)
    assert fan.percent == 40
    assert FakeEMC2101LUT.instances[0].manual_fan_speed == 40


def test_rpm_returns_integer_or_negative_one_on_i2c_error():
    fan = FanController(object())
    emc = FakeEMC2101LUT.instances[0]
    emc.fan_speed = 1523.7

    assert fan.rpm == 1523

    emc.raise_on_rpm = True
    assert fan.rpm == -1
