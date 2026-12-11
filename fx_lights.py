"""fx_lights.py -- the light show: 5 DotStar LEDs, mirrored on-screen.

The same 5 colors are pushed to the physical DotStars *and* handed to a
callback that paints 5 on-screen blocks, so the screen animates in sync with
the LEDs. The UP button cycles the pattern (including Off); cap pad 7 cycles
the color palette. The slider highlights one of the 5 LEDs/blocks -- a natural
map, since the 5-pad slider lines up with the 5 LEDs.
"""

import math
import random
from rainbowio import colorwheel

PATTERNS = ("Off", "Rainbow", "Comet", "Twinkle", "Fire", "Pulse", "Plasma")

PALETTES = (
    ("Aurora", (0x00FF88, 0x0088FF, 0x8800FF, 0x00FFCC)),
    ("Inferno", (0xFF2200, 0xFF8800, 0xFFDD00, 0xFF0044)),
    ("Ocean", (0x0033FF, 0x00CCFF, 0x00FFAA, 0x0022AA)),
    ("Candy", (0xFF00AA, 0x00FFFF, 0xFFFF00, 0xFF66FF)),
    ("Mono", (0xFFFFFF, 0xFFAA00, 0x222222, 0xFFFFFF)),
)


def _scale(color, b):
    if b <= 0:
        return 0
    if b > 1:
        b = 1
    r = int(((color >> 16) & 0xFF) * b)
    g = int(((color >> 8) & 0xFF) * b)
    bl = int((color & 0xFF) * b)
    return (r << 16) | (g << 8) | bl


def _lerp(c1, c2, t):
    r1 = (c1 >> 16) & 0xFF
    g1 = (c1 >> 8) & 0xFF
    b1 = c1 & 0xFF
    r2 = (c2 >> 16) & 0xFF
    g2 = (c2 >> 8) & 0xFF
    b2 = c2 & 0xFF
    r = int(r1 + (r2 - r1) * t)
    g = int(g1 + (g2 - g1) * t)
    b = int(b1 + (b2 - b1) * t)
    return (r << 16) | (g << 8) | b


def _pal(colors, t):
    """Sample a palette at position t (wraps around 0..1)."""
    t = t - math.floor(t)
    n = len(colors)
    x = t * n
    i = int(x) % n
    j = (i + 1) % n
    return _lerp(colors[i], colors[j], x - int(x))


_FIRE = (0xFF3300, 0xFF7700, 0xFFCC00, 0xFF1100)


class LightShow:
    NUM = 5

    def __init__(self, dotstars, set_screen):
        self._ds = dotstars
        self._set_screen = set_screen  # callback(list[5] of packed 0xRRGGBB)
        self._pattern = 0              # start Off
        self._palette = 0
        self._buf = [0] * self.NUM
        self._spark_b = [0.0] * self.NUM
        self._spark_c = [0] * self.NUM
        self._beat_env = 0.0

    @property
    def pattern_name(self):
        return PATTERNS[self._pattern]

    @property
    def palette_name(self):
        return PALETTES[self._palette][0]

    @property
    def is_on(self):
        return self._pattern != 0

    def next_pattern(self):
        self._pattern = (self._pattern + 1) % len(PATTERNS)
        return self.pattern_name

    def next_palette(self):
        self._palette = (self._palette + 1) % len(PALETTES)
        return self.palette_name

    def _render(self, now, level, beat, slider):
        pal = PALETTES[self._palette][1]
        buf = self._buf
        p = self._pattern

        if p == 0:  # Off
            for i in range(self.NUM):
                buf[i] = 0

        elif p == 1:  # Rainbow
            base = int(now * 60) & 255
            for i in range(self.NUM):
                buf[i] = colorwheel((base + i * 36) & 255)

        elif p == 2:  # Comet / scanner
            pos = (now * 3.0) % self.NUM
            tint = _pal(pal, now * 0.2)
            for i in range(self.NUM):
                d = abs(i - pos)
                d = min(d, self.NUM - d)
                buf[i] = _scale(tint, 1.0 - d * 0.55)

        elif p == 3:  # Twinkle
            for i in range(self.NUM):
                self._spark_b[i] *= 0.80
            if random.random() < 0.35:
                j = random.randint(0, self.NUM - 1)
                self._spark_b[j] = 1.0
                self._spark_c[j] = _pal(pal, random.random())
            for i in range(self.NUM):
                buf[i] = _scale(self._spark_c[i], self._spark_b[i])

        elif p == 4:  # Fire (thematic for solder fumes)
            for i in range(self.NUM):
                flick = 0.45 + 0.55 * random.random()
                c = _pal(_FIRE, i / self.NUM * 0.5 + now * 0.15)
                buf[i] = _scale(c, flick)

        elif p == 5:  # Pulse / VU (reacts to the music beat)
            if beat:
                self._beat_env = 1.0
            else:
                self._beat_env *= 0.85
            b = 0.18 + 0.82 * max(self._beat_env, level * 0.5)
            for i in range(self.NUM):
                buf[i] = _scale(_pal(pal, i / self.NUM + now * 0.1), b)

        elif p == 6:  # Plasma
            for i in range(self.NUM):
                v = 0.5 + 0.5 * math.sin(now * 2.0 + i * 0.9)
                buf[i] = _pal(pal, v + now * 0.05)

        # Slider cursor: brighten the LED/block under the finger.
        if slider is not None and p != 0:
            idx = max(0, min(self.NUM - 1, int(slider * (self.NUM - 1) + 0.5)))
            buf[idx] = _lerp(buf[idx], 0xFFFFFF, 0.7)

    def update(self, now, level=0.0, beat=False, slider=None):
        self._render(now, level, beat, slider)
        for i in range(self.NUM):
            self._ds[i] = self._buf[i]
        self._ds.show()
        self._set_screen(self._buf)
