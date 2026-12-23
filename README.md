# FunHouse Fume Extractor — Interactive Light + Sound Edition

CircuitPython firmware that turns an [Adafruit FunHouse](https://www.adafruit.com/product/4985) board into the control panel for a soldering fume extractor, with a light and chiptune show on the side.

- **On screen:** solder fumes, fan speed, live fan RPM, temperature (°F) and air pressure.
- **Fan:** you set the speed by hand, from 20% to 100% in 20% steps. It does not speed up by itself when fumes rise.
- **Show:** six light patterns on the board's 5 LEDs, copied on the screen, with music you play on the touch slider.
- **Offline or online:** at start-up it asks whether to send fumes and fan speed to Adafruit IO. Nothing is sent unless you choose **Yes**.

It started from Adafruit's [FunHouse Fume Extractor / IoT Air-Quality Sensor](https://learn.adafruit.com/funhouse-fume-extractor-iot-air-quality-sensor) guide, which shows the original build.

> [!NOTE]
> Don't use the fume number to decide whether the air is safe. The sensor starts from a fixed baseline, not one measured in your room, and if it stops answering the last number stays on the screen.

## Hardware

| Part | What it does here |
| --- | --- |
| Adafruit FunHouse (ESP32-S2) | Runs everything. It has the 240×240 screen, 5 DotStar LEDs, touch slider, 3 touch pads, 3 buttons, speaker, and the pressure (DPS310) and temperature/humidity (AHT20) sensors |
| SGP30 air-quality sensor | The fume reading, shown as total volatile compounds (TVOC) in parts per billion |
| Adafruit EMC2101 fan controller | Sets the fan speed and reads its RPM |
| Noctua NF-A14 5V **PWM**, 140 mm | Pulls the fumes away. The 4-wire PWM version, not the 3-wire one |

You also need a USB-C cable and supply. The fan draws only about 0.13 A, so USB-C power is enough.

## Wiring

The SGP30 and EMC2101 boards share the FunHouse's I²C connection. Work with the power off.

| Connect | To | Notes |
| --- | --- | --- |
| SGP30 | FunHouse I²C | Address `0x58` |
| EMC2101 | FunHouse I²C | Address `0x4C` |
| Fan ground (black) | Ground | Shared with the EMC2101 and FunHouse |
| Fan power (yellow) | **Constant 5 V** | Never switch or PWM this wire |
| Fan RPM signal (green) | EMC2101 tach input | Gives the live RPM |
| Fan speed signal (blue) | EMC2101 PWM/fan output | Sets the speed |

The firmware needs both I²C boards. It stops at start-up if either one is missing.

## Install

1. Flash **CircuitPython 7.x** for the FunHouse. This was built and tested on **7.1.1**, and the bundled libraries are for 7.x.
2. Copy these onto the `CIRCUITPY` drive: `code.py`, the three `fx_*.py` files, all five `.bmp` files, `fonts/` and `lib/`.
3. Copy `secrets.py.template` to the drive as **`secrets.py`**. Do this even if you stay offline, because the FunHouse library won't start without the file.
4. To log online, put your Wi-Fi and Adafruit IO details in `secrets.py`. To stay offline, leave the placeholders as they are.

`secrets.py` holds your Wi-Fi password and Adafruit IO key in plain text. Git ignores it here. Keep it out of anything you share.

## Controls

**Start-up screen**

<img src="scene1_fume.bmp" width="200" alt="Start-up screen asking Send Fumes to Adafruit IO, with Yes at the upper left and No at the lower left">

| Button | Action |
| --- | --- |
| UP or SELECT | **Yes**, connect to Adafruit IO |
| DOWN | **No**, run offline |

**Main screen**

| Input | Action |
| --- | --- |
| **UP** (by the globe) | Next light pattern: `Off → Rainbow → Comet → Twinkle → Fire → Pulse → Plasma → Off …` |
| **SELECT** | Fan speed up 20% |
| **DOWN** | Fan speed down 20% |
| **Slider** | Play notes in the current scale and light the LED under your finger |
| **Touch pad 6** | Change the musical scale |
| **Touch pad 7** | Change the light colors. Rainbow and Fire keep their own |
| **Touch pad 8** | Drum and bass beat on or off |

The fan starts at 100%. The slider and touch pads work only while the show is on. The fan buttons and readings work all the time.

When online, it sends the `fumes` and `fan-speed` feeds every 15 seconds. If a send fails, it waits longer between tries, up to 5 minutes, and carries on.

## If something goes wrong

Open the serial console on the USB port first. The firmware prints its errors there.

| What you see | Likely cause |
| --- | --- |
| `No I2C device at address: 0x58` | The SGP30 isn't connected |
| `No I2C device at address: 0x4c` | The EMC2101 isn't connected |
| `WiFi settings are kept in secrets.py` and then an error | `secrets.py` is missing from the drive |
| Offline icon after you chose Yes | Wi-Fi didn't connect. Check `secrets.py`, then restart to try again |
| `-1 rpm` | The RPM could not be read from the EMC2101 |
| 20% and 40% feel the same | Normal for this fan. See below |
| Temperature reads high | The board warms its own sensor. Set `TEMP_OFFSET_C` in [`code.py`](code.py), for example `-7.0` |

## About the fan

Measured on this board with the EMC2101 driving the NF-A14 5V PWM:

- At 100% it runs at **about 1500–1540 RPM**, which is its **rated maximum**. There is no more RPM to unlock. It simply *is* a quiet fan.
- Below about 40% it sits at its **floor of about 700 RPM** and never fully stops.
- `pwm_frequency = 23` (the library default, about 7.8 kHz) gives a smooth curve. A setting of about 22 kHz made the RPM readings erratic. See [`fx_fan.py`](fx_fan.py).

## About the sound

The FunHouse speaker is on **GPIO42**, a plain PWM pin. It is not one of the ESP32-S2's DAC pins (GPIO17 and 18), and CircuitPython has no PWM audio for this chip. So the board **cannot play WAV files**. It can only make square-wave tones.

This firmware embraces that with a small **chiptune** engine, [`fx_music.py`](fx_music.py). It plays five scales (Pentatonic, Minor Pent, Blues, Whole Tone and Lydian), so any note you slide to fits.

## Files

| File | What it is |
| --- | --- |
| `code.py` | Main program: screen, buttons, sensors and network |
| `fx_fan.py` | Fan speed steps and RPM reading |
| `fx_music.py` | Slider notes, automatic melody and drums |
| `fx_lights.py` | Six patterns plus Off, and five color palettes |
| `scene*_fume.bmp`, `*_icon.bmp` | Screen backgrounds, and the connected and offline icons |
| `fonts/`, `lib/` | Arial Bold 24 font and a snapshot of the Adafruit libraries |
| `secrets.py.template` | Copy to `secrets.py` and fill in |
| `tests/` | Tests that run on a PC without the board. Install `pytest`, then run `pytest` |

<details>
<summary>Libraries used, if you install them with <code>circup</code> instead</summary>

`adafruit_funhouse`, `adafruit_portalbase`, `adafruit_emc2101`, `adafruit_sgp30`, `adafruit_dps310`, `adafruit_ahtx0`, `adafruit_dotstar`, `adafruit_display_text`, `adafruit_bitmap_font`, `adafruit_imageload`, `adafruit_io`, `adafruit_minimqtt`, `adafruit_requests`, `adafruit_register`, `adafruit_bus_device`, `simpleio`, `neopixel`

</details>

## Credits

Based on Adafruit's FunHouse Fume Extractor guide by Liz Clark / Adafruit Industries. Adafruit libraries are MIT-licensed. Enhancements in this repo are released under the [MIT License](LICENSE).
