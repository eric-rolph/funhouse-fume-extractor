"""FunHouse Fume Extractor -- interactive light + sound edition.

Base project: Adafruit "FunHouse Fume Extractor / IoT Air-Quality Sensor"
(https://learn.adafruit.com/funhouse-fume-extractor-iot-air-quality-sensor).

What this build adds on top of the stock fume extractor:

  * Temp (deg F) + barometric pressure shown in the top strip, above the
    baked-in "Solder Fumes" title (clear of the title and the fan globe).
  * Manual fan control on the two lower buttons, in 20% steps 20->100%,
    with a live tach RPM readout. (The NF-A14 5V PWM maxes ~1500 RPM by
    design -- see fx_fan.py.)
  * A full light + chiptune show on the 5 DotStars, mirrored on-screen,
    toggled/cycled with the UP button (the one by the globe).
  * The capacitive slider is a musical pitch ribbon that also drives the
    lights; the three cap pads change scale, palette, and the drum beat.

Controls
--------
Startup screen ("Send Fumes to Adafruit IO?"):
    UP / SELECT = Yes, connect to Adafruit IO
    DOWN        = No, run offline

Main screen:
    UP      = light/sound show: cycle Off -> pattern -> pattern ...
    SELECT  = fan speed up (+20%)
    DOWN    = fan speed down (-20%)
    Slider  = pitch ribbon (plays notes) + highlights that LED
    Pad 6   = change musical scale/mood
    Pad 7   = change light palette
    Pad 8   = toggle drum/bass beat
"""

import time
import board
import displayio
import vectorio
import terminalio
import adafruit_imageload
import adafruit_sgp30
from adafruit_funhouse import FunHouse

from fx_fan import FanController, SPEED_STEPS  # noqa: F401
from fx_music import Synth
from fx_lights import LightShow

# Room-temp fudge: the on-board sensor reads warm from board self-heating.
# Leave at 0.0 for the raw sensor value; set e.g. -7.0 to approximate room temp.
TEMP_OFFSET_C = 0.0

STATE_START, STATE_RUN = 0, 1


def celsius_to_fahrenheit(temp_c, offset_c=TEMP_OFFSET_C):
    """Convert a board temperature reading in deg C to deg F with offset."""
    return (temp_c + offset_c) * 9 / 5 + 32


def format_hud(temp_c, pressure_hpa, offset_c=TEMP_OFFSET_C):
    """Format the top-strip temperature (deg F) and barometric pressure."""
    temp_f = celsius_to_fahrenheit(temp_c, offset_c)
    return "%.0fF  %.0fhPa" % (temp_f, pressure_hpa)


def format_fumes(tvoc_ppb):
    """Format SGP30 TVOC reading in parts per billion."""
    return "%d PPB" % tvoc_ppb


def format_fan(percent):
    """Format manual fan duty percentage."""
    return "%d%%" % percent


def format_rpm(rpm):
    """Format live tachometer reading."""
    return "%d rpm" % rpm


def format_status(is_on, pattern_name, scale_name, drum_mode):
    """Format the bottom status strip for the light/chiptune show."""
    if is_on:
        beat = "BEAT" if drum_mode else "----"
        return "%s  %s  %s" % (pattern_name, scale_name, beat)
    return "show off"


def _load(path):
    bmp, pal = adafruit_imageload.load(
        path, bitmap=displayio.Bitmap, palette=displayio.Palette
    )
    return displayio.TileGrid(bmp, pixel_shader=pal)


def main(max_iters=None):
    # ------------------------------------------------------------ hardware ---
    i2c = board.I2C()

    sgp30 = adafruit_sgp30.Adafruit_SGP30(i2c)
    sgp30.iaq_init()
    sgp30.set_iaq_baseline(0x8973, 0x8AAE)

    fan = FanController(i2c)

    funhouse = FunHouse(default_bg=0x000000)
    funhouse.peripherals.dotstars.brightness = 0.45
    funhouse.peripherals.dotstars.auto_write = False

    synth = Synth(board.SPEAKER)

    # ------------------------------------------------------------- display ---
    splash = funhouse.splash

    tile_start = _load("/scene1_fume.bmp")       # "Send Fumes to Adafruit IO?"
    tile_connecting = _load("/scene2_fume.bmp")  # "connecting..."
    tile_main = _load("/scene3_fume.bmp")        # "Solder Fumes" / "Fan Speed"
    icon_connected = _load("/connect_icon.bmp")
    icon_offline = _load("/x_icon.bmp")
    for icon in (icon_connected, icon_offline):
        icon.x = 2
        icon.y = 2

    # z-order: scene (back) -> visualizer blocks -> text (front)
    scene_group = displayio.Group()
    scene_group.append(tile_start)
    splash.append(scene_group)

    viz_group = displayio.Group()
    splash.append(viz_group)

    # 5 on-screen blocks mirroring the 5 DotStars, along the bottom.
    block_w, block_h, block_y, gap, start_x = 42, 28, 205, 4, 8
    block_palettes = []
    block_rects = []
    for i in range(5):
        _p = displayio.Palette(1)
        _p[0] = 0x0A0A0A
        _r = vectorio.Rectangle(
            pixel_shader=_p, width=block_w, height=block_h,
            x=start_x + i * (block_w + gap), y=block_y,
        )
        block_palettes.append(_p)
        block_rects.append(_r)

    def set_screen(colors):
        for i in range(5):
            c = colors[i]
            block_palettes[i][0] = c if c else 0x0A0A0A

    lights = LightShow(funhouse.peripherals.dotstars, set_screen)

    # Text fields (created empty; populated when we enter the main screen).
    hud_text = funhouse.add_text(
        text="", text_position=(120, 15), text_anchor_point=(0.5, 0.5),
        text_color=0x35D6FF, text_font=terminalio.FONT, text_scale=2,
    )
    fume_text = funhouse.add_text(
        text="", text_position=(118, 86), text_anchor_point=(0.5, 0.5),
        text_color=0xF57F20, text_font="fonts/Arial-Bold-24.pcf",
    )
    fan_text = funhouse.add_text(
        text="", text_position=(96, 168), text_anchor_point=(0.5, 0.5),
        text_color=0x7FFFFF, text_font="fonts/Arial-Bold-24.pcf",
    )
    rpm_text = funhouse.add_text(
        text="", text_position=(178, 172), text_anchor_point=(0.5, 0.5),
        text_color=0x4488AA, text_font=terminalio.FONT, text_scale=1,
    )
    status_text = funhouse.add_text(
        text="", text_position=(120, 197), text_anchor_point=(0.5, 0.5),
        text_color=0x9977CC, text_font=terminalio.FONT, text_scale=1,
    )

    funhouse.display.show(splash)

    text_cache = {}

    def show_text(index, value):
        if text_cache.get(index) != value:
            text_cache[index] = value
            funhouse.set_text(value, index)

    # --------------------------------------------------------------- state ---
    state = STATE_START
    connected = False

    prev = {"up": False, "sel": False, "down": False,
            "c6": False, "c7": False, "c8": False}
    last_frame = 0.0
    last_sensor = 0.0
    last_push = 0.0
    fumes = 0

    def rising(name, value):
        edge = value and not prev[name]
        prev[name] = value
        return edge

    def set_conn_icon():
        while len(scene_group) > 1:
            scene_group.pop()
        scene_group.append(icon_connected if connected else icon_offline)

    def update_status():
        show_text(
            status_text,
            format_status(
                lights.is_on,
                lights.pattern_name,
                synth.scale_name,
                synth.drum_mode,
            ),
        )

    def enter_main():
        nonlocal state, last_sensor
        scene_group[0] = tile_main
        set_conn_icon()
        for r in block_rects:
            viz_group.append(r)
        update_status()
        last_sensor = 0.0  # force an immediate sensor refresh
        state = STATE_RUN
        print("entering main; connected=", connected)

    # ----------------------------------------------------------- main loop ---
    print("FunHouse fume+show ready")

    iters = 0
    while max_iters is None or iters < max_iters:
        iters += 1
        now = time.monotonic()
        per = funhouse.peripherals

        up = rising("up", per.button_up)
        sel = rising("sel", per.button_sel)
        down = rising("down", per.button_down)

        if state == STATE_START:
            if up or sel:  # Yes -> connect
                scene_group[0] = tile_connecting
                try:
                    funhouse.network.connect()
                    connected = True
                    print("connected to Adafruit IO")
                except Exception as err:  # noqa: BLE001 -- fall back to offline
                    connected = False
                    print("connect failed, offline:", err)
                enter_main()
            elif down:  # No -> offline
                connected = False
                enter_main()
            continue

        # ---- STATE_RUN ----
        # Buttons: UP = show, SELECT/DOWN = fan (the two lower buttons).
        if up:
            name = lights.next_pattern()
            synth.set_enabled(lights.is_on)
            if not lights.is_on:
                lights.update(now)  # clear LEDs/blocks immediately
            update_status()
            print("show ->", name)
        if sel:
            print("fan ->", fan.step_up(), "%")
        if down:
            print("fan ->", fan.step_down(), "%")

        # Capacitive controls only act while the show is on.
        slider_pos = per.slider
        if lights.is_on:
            if rising("c6", per.captouch6):
                print("scale ->", synth.next_scale())
                update_status()
            if rising("c7", per.captouch7):
                print("palette ->", lights.next_palette())
            if rising("c8", per.captouch8):
                print("drums ->", synth.toggle_drums())
                update_status()
            synth.slider(slider_pos)
        else:
            # keep edge state fresh so nothing fires on the frame we turn on
            rising("c6", per.captouch6)
            rising("c7", per.captouch7)
            rising("c8", per.captouch8)

        synth.update(now)

        # Light show ~20 fps (LED SPI + a few palette writes -- cheap).
        if lights.is_on and (now - last_frame >= 0.05):
            last_frame = now
            lights.update(now, synth.level, synth.beat, slider_pos)

        # Sensors + readouts once a second (I2C reads; keep the loop snappy).
        if now - last_sensor >= 1.0:
            last_sensor = now
            fumes = sgp30.TVOC
            show_text(hud_text, format_hud(per.temperature, per.pressure, TEMP_OFFSET_C))
            show_text(fume_text, format_fumes(fumes))
            show_text(fan_text, format_fan(fan.percent))
            show_text(rpm_text, format_rpm(fan.rpm))

        # Push to Adafruit IO every 15 s when connected.
        if connected and (now - last_push >= 15.0):
            last_push = now
            try:
                funhouse.network.push_to_io("fumes", fumes)
                funhouse.network.push_to_io("fan-speed", fan.percent)
                print("data sent to Adafruit IO")
            except Exception as err:  # noqa: BLE001
                print("push failed:", err)


if __name__ == "__main__":
    main()
