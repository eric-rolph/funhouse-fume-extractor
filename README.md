# FunHouse Fume Extractor — Interactive Light + Sound Edition

CircuitPython firmware for an [Adafruit FunHouse](https://www.adafruit.com/product/4985)
(ESP32‑S2) driving a soldering **fume extractor**, extended into an interactive
light + chiptune show.

It started as the stock code from Adafruit's
[FunHouse Fume Extractor / IoT Air‑Quality Sensor](https://learn.adafruit.com/funhouse-fume-extractor-iot-air-quality-sensor)
guide (preserved in this repo's first commit) and grew:

- **Temperature (°F) + barometric pressure** in the top strip of the display.
- **Manual fan control** on the two lower buttons — 20 % steps from 20 → 100 %
  with a **live tach RPM** readout.
- A **light show** on the 5 DotStar LEDs, **mirrored on‑screen**, cycled with the
  UP button.
- The **capacitive slider** is a musical **pitch ribbon** that also drives the
  lights; the **three cap pads** change scale, palette, and a drum beat.
- Optional **Adafruit IO** logging of fumes + fan speed (fully works offline too).

## Controls

**Startup screen — “Send Fumes to Adafruit IO?”**

| Button | Action |
| --- | --- |
| UP / SELECT | **Yes** — connect to Adafruit IO |
| DOWN | **No** — run offline |

**Main screen**

| Input | Action |
| --- | --- |
| **UP** (by the globe) | Light/sound show: cycle `Off → Rainbow → Comet → Twinkle → Fire → Pulse → Plasma → Off …` |
| **SELECT** | Fan speed **up** (+20 %) |
| **DOWN** | Fan speed **down** (−20 %) |
| **Slider** | Pitch ribbon — play notes (quantized to the current scale) + highlight that LED |
| **Cap pad 6** | Change musical scale / mood |
| **Cap pad 7** | Change light palette |
| **Cap pad 8** | Toggle drum / bass beat |

The slider + cap pads are active only while the show is **on**. Fan control and the
temp/pressure/fume readouts work in every mode.

## About the fan (Noctua NF‑A14 5V PWM)

Measured on this board with the EMC2101 driving the fan:

- At 100 % duty the tach reads **~1500–1540 RPM** — that is the NF‑A14 5V PWM's
  **rated maximum**. There is no more RPM to unlock; it simply *is* a quiet fan.
- The fan draws only **~0.13 A**, so USB‑C 5 V is **not** a power limit.
- Below ~40 % duty it sits at its **~700 RPM floor** (Noctua fans never fully stop),
  so the 20 % and 40 % steps feel similar — that's the fan, not the code.
- `pwm_frequency = 23` (the library default, ~7.8 kHz) gives a smooth, monotonic
  curve on this fan; a ~22 kHz setting made the tach readings erratic. See
  [`fx_fan.py`](fx_fan.py).

**Wiring note:** the NF‑A14 5V **PWM** is a 4‑wire fan — it wants a *constant* 5 V
on its power pins and speed control on its separate PWM wire (to the EMC2101's
PWM/fan output), with the tach (green) wire on the EMC2101 tach input. Don't PWM
the fan's power line.

## About the sound

The FunHouse speaker is wired to **GPIO42**, a plain PWM pin — **not** one of the
ESP32‑S2's DAC pins (GPIO17/18), and this chip has no PWM‑audio backend in
CircuitPython. So the board **cannot play WAV/PCM** through the speaker; it can only
make square‑wave tones. This firmware embraces that with a small non‑blocking
**chiptune** engine ([`fx_music.py`](fx_music.py)) — pentatonic/blues/whole‑tone
scales so it always sounds musical.

## Layout

```
code.py         Main state machine, display HUD, input handling, networking
fx_fan.py       EMC2101 fan controller (4‑wire PWM, 20% steps, tach readout)
fx_music.py     Non‑blocking chiptune synth: slider ribbon + auto‑arpeggio + drums
fx_lights.py    Light show: 7 patterns × 5 palettes on the DotStars + on‑screen
fonts/          Arial‑Bold‑24 bitmap font
scene*_fume.bmp Display backgrounds (startup / connecting / main)
*_icon.bmp      Connected / offline status icons
lib/            Snapshot of the Adafruit CircuitPython libraries used
secrets.py.template  Copy to secrets.py and fill in (git‑ignored)
```

## Install

1. Flash **CircuitPython 7.x** for the Adafruit FunHouse (this was built and tested
   on **7.1.1**).
2. Copy everything except `secrets.py.template` onto the `CIRCUITPY` drive
   (`code.py`, the three `fx_*.py` modules, the `.bmp` assets, `fonts/`, and `lib/`).
3. Copy `secrets.py.template` to **`secrets.py`** and fill in your Wi‑Fi + Adafruit IO
   details. This is only needed if you want online logging — choose **No** at the
   startup screen to run fully offline.

Required libraries (in `lib/`, or install with `circup`): `adafruit_funhouse`,
`adafruit_portalbase`, `adafruit_emc2101`, `adafruit_sgp30`, `adafruit_dps310`,
`adafruit_ahtx0`, `adafruit_dotstar`, `adafruit_display_text`, `adafruit_bitmap_font`,
`adafruit_imageload`, `adafruit_io`, `adafruit_minimqtt`, `adafruit_requests`,
`adafruit_register`, `adafruit_bus_device`, `simpleio`, `neopixel`.

## Hardware

- Adafruit FunHouse (ESP32‑S2): 240×240 TFT, 5 DotStar LEDs, capacitive slider +
  3 cap pads, 3 buttons, buzzer/amp (GPIO42), DPS310 (pressure/temp) + AHT20
  (temp/humidity) sensors.
- Adafruit EMC2101 fan controller (I²C).
- SGP30 air‑quality sensor (eCO₂ / TVOC) — the fume reading.
- Noctua NF‑A14 5V PWM 140 mm fan.

## Credits

Based on Adafruit's FunHouse Fume Extractor guide by Liz Clark / Adafruit
Industries. Adafruit libraries are MIT‑licensed. Enhancements in this repo are
released under the MIT License.
