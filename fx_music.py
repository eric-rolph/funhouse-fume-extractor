"""fx_music.py -- a small non-blocking chiptune engine for the FunHouse.

The FunHouse speaker is a plain PWM pin (GPIO42), NOT a DAC, so this board
cannot play WAV/PCM audio -- only square-wave tones. So we lean into chiptune:

    * The capacitive SLIDER is a pitch ribbon. Touch it to play a note; the
      position is quantized to the current musical scale, so every note lands
      "in key" no matter how you slide.
    * When you are not touching the slider, a gentle auto-arpeggio keeps a
      musical bed going, so the show is never silent.
    * Cap pad 6 cycles the scale/mood. Cap pad 8 toggles a drum/bass beat.

Everything is time-sliced on one PWM channel and driven by update(now), which
you must call every main-loop pass. No time.sleep() anywhere.
"""

import pwmio

# Scales as semitone offsets from the root note. All are "no wrong notes"
# scales so random hits still sound musical.
SCALES = (
    ("Pentatonic", (0, 2, 4, 7, 9)),
    ("Minor Pent", (0, 3, 5, 7, 10)),
    ("Blues", (0, 3, 5, 6, 7, 10)),
    ("Whole Tone", (0, 2, 4, 6, 8, 10)),
    ("Lydian", (0, 2, 4, 6, 7, 9, 11)),
)

# Square-wave "loudness" via PWM duty cycle. 0x8000 (50%) is loudest; lower is
# quieter and reedier. Tune to taste.
VOLUME = 0x3200

_A4 = 440.0


def _midi_to_hz(midi):
    return _A4 * (2.0 ** ((midi - 69) / 12.0))


class Synth:
    def __init__(self, pin, root_midi=57):  # 57 = A3
        self._pwm = pwmio.PWMOut(pin, variable_frequency=True, duty_cycle=0)
        self._root = root_midi
        self._scale_idx = 0
        self._on = False
        self.current_hz = 0.0

        # sequencer (ambient bed)
        self._step_ms = 150
        self._last_step = 0.0
        self._arp_i = 0
        self._note_off_at = 0.0
        self._beat_count = 0
        self.beat = False  # pulses True on musical beats (for the light show)

        # ribbon (slider)
        self._ribbon_active = False
        self._ribbon_midi = None

        # modes
        self.drum_mode = False
        self._enabled = False

    # ---- controls ----
    @property
    def scale_name(self):
        return SCALES[self._scale_idx][0]

    def next_scale(self):
        self._scale_idx = (self._scale_idx + 1) % len(SCALES)
        return self.scale_name

    def toggle_drums(self):
        self.drum_mode = not self.drum_mode
        return self.drum_mode

    def set_enabled(self, on):
        if on == self._enabled:
            return
        self._enabled = on
        if not on:
            self._ribbon_active = False
            self._ribbon_midi = None
            self._note_off()

    # ---- note plumbing ----
    def _note_on(self, hz):
        hz = int(hz)
        if hz < 80:
            hz = 80
        elif hz > 12000:
            hz = 12000
        try:
            self._pwm.frequency = hz
            self._pwm.duty_cycle = VOLUME
            self._on = True
            self.current_hz = hz
        except (ValueError, RuntimeError):
            pass

    def _note_off(self):
        if self._on:
            self._pwm.duty_cycle = 0
            self._on = False
            self.current_hz = 0.0

    def _scale_notes(self, octaves):
        offs = SCALES[self._scale_idx][1]
        notes = []
        for o in range(octaves):
            for s in offs:
                notes.append(self._root + 12 * o + s)
        return notes

    # ---- ribbon: pos is 0.0..1.0, or None when the slider isn't touched ----
    def slider(self, pos):
        if not self._enabled:
            return
        if pos is None:
            if self._ribbon_active:
                self._ribbon_active = False
                self._ribbon_midi = None
                self._note_off()
            return
        notes = self._scale_notes(3)
        i = max(0, min(len(notes) - 1, int(pos * (len(notes) - 1) + 0.5)))
        midi = notes[i]
        self._ribbon_active = True
        if midi != self._ribbon_midi:
            self._ribbon_midi = midi
            self._note_on(_midi_to_hz(midi))

    # ---- call every loop ----
    def update(self, now):
        self.beat = False
        if not self._enabled:
            return
        # Ribbon has priority: sustain its note and let the sequencer rest.
        if self._ribbon_active:
            return

        if now - self._last_step >= self._step_ms / 1000.0:
            self._last_step = now
            notes = self._scale_notes(2)
            if self.drum_mode and (self._beat_count % 4 == 0):
                self._note_on(_midi_to_hz(self._root - 12))  # low "kick"
                self._note_off_at = now + 0.05
                self.beat = True
            else:
                midi = notes[self._arp_i % len(notes)]
                self._arp_i += 1
                self._note_on(_midi_to_hz(midi))
                self._note_off_at = now + (self._step_ms / 1000.0) * 0.6
                if self._beat_count % 2 == 0:
                    self.beat = True
            self._beat_count += 1

        if self._on and now >= self._note_off_at:
            self._note_off()

    @property
    def level(self):
        return 1.0 if self._on else 0.0
