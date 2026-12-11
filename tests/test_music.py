"""Host tests for fx_music.Synth (chiptune ribbon, arpeggio, scales, drums)."""

import pytest

from conftest import FakePWMOut
from fx_music import SCALES, VOLUME, Synth, _midi_to_hz


def test_midi_to_hz_matches_equal_temperament():
    assert _midi_to_hz(69) == pytest.approx(440.0)
    assert _midi_to_hz(57) == pytest.approx(220.0)
    assert _midi_to_hz(81) == pytest.approx(880.0)


def test_scale_and_drum_controls():
    synth = Synth("SPEAKER")
    assert synth.scale_name == "Pentatonic"
    assert synth.drum_mode is False
    assert synth.level == 0.0

    cycled = [synth.next_scale() for _ in range(len(SCALES))]
    assert cycled == [s[0] for s in SCALES[1:]] + [SCALES[0][0]]

    assert synth.toggle_drums() is True
    assert synth.toggle_drums() is False


def test_slider_ribbon_plays_quantized_scale_and_silences_on_release():
    synth = Synth("SPEAKER", root_midi=57)
    pwm = FakePWMOut.instances[0]

    # Ignored while disabled
    synth.slider(0.5)
    assert synth.level == 0.0
    assert pwm.duty_cycle == 0

    synth.set_enabled(True)
    synth.slider(0.0)
    assert synth.level == 1.0
    assert pwm.duty_cycle == VOLUME
    assert synth.current_hz == int(_midi_to_hz(57))  # A3 = 220 Hz

    # Top of 3-octave Pentatonic (root 57 + 24 + 9 = 90)
    synth.slider(1.0)
    assert synth.current_hz == int(_midi_to_hz(90))

    # Out-of-range slider floats clamp cleanly without IndexError
    synth.slider(-0.2)
    assert synth.current_hz == int(_midi_to_hz(57))
    synth.slider(1.4)
    assert synth.current_hz == int(_midi_to_hz(90))

    # Releasing slider turns note off
    synth.slider(None)
    assert synth.level == 0.0
    assert pwm.duty_cycle == 0
    assert synth.current_hz == 0.0


def test_auto_arpeggio_and_drum_kick_timing():
    synth = Synth("SPEAKER", root_midi=57)
    pwm = FakePWMOut.instances[0]
    synth.set_enabled(True)
    synth.toggle_drums()

    # Step 0 (beat_count=0): drum mode triggers low kick (root - 12 = MIDI 45 -> 110 Hz)
    synth.update(now=0.20)
    assert synth.beat is True
    assert synth.level == 1.0
    assert synth.current_hz == int(_midi_to_hz(45))

    # After 50 ms kick gate expires, note turns off
    synth.update(now=0.26)
    assert synth.beat is False
    assert synth.level == 0.0
    assert pwm.duty_cycle == 0

    # Next step at +150 ms plays first arpeggio note (root = MIDI 57 -> 220 Hz)
    synth.update(now=0.36)
    assert synth.level == 1.0
    assert synth.current_hz == int(_midi_to_hz(57))
    assert synth.beat is False  # beat_count was 1 (odd)

    # Disabling silences active note immediately
    synth.set_enabled(False)
    assert synth.level == 0.0
    assert pwm.duty_cycle == 0


def test_ribbon_takes_priority_over_sequencer():
    synth = Synth("SPEAKER", root_midi=57)
    synth.set_enabled(True)
    synth.slider(0.0)
    held_hz = synth.current_hz

    synth.update(now=1.0)
    assert synth.current_hz == held_hz
    assert synth.beat is False


def test_frequency_clamping_and_pwm_error_tolerance():
    synth = Synth("SPEAKER")
    pwm = FakePWMOut.instances[0]

    synth._note_on(10)
    assert synth.current_hz == 80
    synth._note_on(50000)
    assert synth.current_hz == 12000

    pwm.raise_on_frequency = True
    synth._note_off()
    synth._note_on(440)
    assert synth.level == 0.0
