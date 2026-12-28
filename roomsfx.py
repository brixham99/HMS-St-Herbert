"""Room sound effects for HMS St Herbert: arcing electrics, robot bleeps, scuttling
conduit crabs, wobbling jelly-spores, star-gremlin chitters, cryo hiss and reactor hum.

`python3 roomsfx.py` renders the effects into assets/sounds/ (22050 Hz mono WAV, matching
the other effects).  `RoomSounds` is the small runtime scheduler: it plays soft,
rate-limited one-shots for whatever is in the current room while the game is being
played, and stops them on pause, map, title, room fades and mute.
"""
from __future__ import annotations

import os
import wave

import numpy as np

RATE = 22050
HERE = os.path.dirname(os.path.abspath(__file__))
SOUND_DIR = os.path.join(HERE, "assets", "sounds")
rng = np.random.default_rng(4242)

NAMES = ["arc_crackle", "robot_sad", "robot_happy", "crab_scuttle", "jelly_wobble",
         "gremlin_chitter", "cryo_hiss", "reactor_hum"]


def _t(dur):
    return np.arange(int(RATE * dur)) / RATE


def _lp(x, fc, order=2):
    n = len(x)
    N = 1 << int(np.ceil(np.log2(n * 2 + 1)))
    f = np.fft.rfftfreq(N, 1 / RATE)
    return np.fft.irfft(np.fft.rfft(x, N) / np.sqrt(1 + (f / fc) ** (2 * order)), N)[:n]


def _hp(x, fc, order=2):
    n = len(x)
    N = 1 << int(np.ceil(np.log2(n * 2 + 1)))
    f = np.fft.rfftfreq(N, 1 / RATE)
    r = (np.maximum(f, 1e-9) / fc) ** order
    return np.fft.irfft(np.fft.rfft(x, N) * r / np.sqrt(1 + r * r), N)[:n]


def _bp(x, lo, hi):
    return _lp(_hp(x, lo), hi)


def _fade(x, a=0.005, r=0.03):
    x = x.copy()
    ai, ri = max(1, int(a * RATE)), max(1, int(r * RATE))
    x[:ai] *= np.linspace(0, 1, ai)
    x[-ri:] *= np.linspace(1, 0, ri)
    return x


def _place(buf, start, x):
    i = int(start * RATE)
    n = min(len(x), len(buf) - i)
    if n > 0:
        buf[i:i + n] += x[:n]


def _bleep(f0, f1, dur, vol=1.0, vib=0.0, vib_hz=18.0):
    """Soft rounded synth bleep with a pitch glide (sine + a little triangle colour)."""
    t = _t(dur)
    f = np.linspace(f0, f1, len(t))
    if vib:
        f = f * (1 + vib * np.sin(2 * np.pi * vib_hz * t))
    ph = 2 * np.pi * np.cumsum(f) / RATE
    w = np.sin(ph) + 0.18 * np.sin(3 * ph) / 3 + 0.08 * np.sin(2 * ph)
    env = np.minimum(1, t / 0.008) * np.exp(-t / (dur * 0.9))
    env[-int(0.01 * RATE):] *= np.linspace(1, 0, int(0.01 * RATE))
    return w * env * vol


def arc_crackle():
    dur = 0.55
    buf = np.zeros(int(RATE * dur))
    t0 = 0.0
    while t0 < dur - 0.05:
        n = int(RATE * rng.uniform(0.004, 0.03))
        tt = np.arange(n) / RATE
        spark = _bp(rng.uniform(-1, 1, n), 1800, 8000) * np.exp(-tt / 0.006)
        buzz_f = rng.uniform(90, 140)
        buzz = np.sign(np.sin(2 * np.pi * buzz_f * tt)) * np.exp(-tt / 0.012) * 0.25
        _place(buf, t0, (spark + _lp(buzz, 3000)) * rng.uniform(0.4, 1.0))
        t0 += rng.uniform(0.012, 0.07)
    zap_t = _t(0.12)
    zap = np.sin(2 * np.pi * np.cumsum(np.linspace(2600, 700, len(zap_t))) / RATE) * np.exp(-zap_t / 0.03) * 0.35
    _place(buf, rng.uniform(0.05, 0.3), zap)
    return _fade(_lp(buf, 7500), 0.002, 0.05)


def robot_sad():
    """Broken robot: a slow, melancholy descending pair of bleeps with a glitchy stutter."""
    buf = np.zeros(int(RATE * 0.95))
    _place(buf, 0.0, _bleep(660, 640, 0.22, 0.8, vib=0.01, vib_hz=7))
    _place(buf, 0.26, _bleep(520, 500, 0.2, 0.7))
    # glitch: the third note stutters and droops
    g = _bleep(392, 300, 0.36, 0.75, vib=0.02, vib_hz=11)
    gate = (np.sin(2 * np.pi * 23 * np.arange(len(g)) / RATE) > -0.2).astype(float)
    gate = _lp(gate, 400, order=1)
    _place(buf, 0.5, g * (0.35 + 0.65 * gate))
    return _fade(buf, 0.003, 0.06)


def robot_happy():
    """Repaired robot: cheerful rising bleep-boop phrase."""
    buf = np.zeros(int(RATE * 0.8))
    notes = [(0.00, 784, 880, 0.09), (0.10, 1175, 1175, 0.08), (0.19, 988, 1318, 0.12),
             (0.34, 1568, 1568, 0.07), (0.42, 1318, 1760, 0.2)]
    for s, a, b, d in notes:
        _place(buf, s, _bleep(a, b, d, 0.8))
    return _fade(buf, 0.003, 0.06)


def crab_scuttle():
    """Conduit crab: quick light chitinous ticks in little scurrying bursts."""
    dur = 0.6
    buf = np.zeros(int(RATE * dur))
    for burst_start in (0.0, 0.3):
        t0 = burst_start
        for i in range(int(rng.integers(5, 8))):
            n = int(RATE * rng.uniform(0.006, 0.014))
            tt = np.arange(n) / RATE
            tick = _bp(rng.uniform(-1, 1, n), 2200, 7000) * np.exp(-tt / 0.0025)
            ring_f = rng.uniform(2800, 4200)
            tick += np.sin(2 * np.pi * ring_f * tt) * np.exp(-tt / 0.003) * 0.35
            _place(buf, t0, tick * rng.uniform(0.5, 1.0))
            t0 += rng.uniform(0.025, 0.045)
    return _fade(buf, 0.002, 0.04)


def jelly_wobble():
    """Jelly-spore: eerie rubbery FM wobble with a soft boing."""
    dur = 1.1
    t = _t(dur)
    wob = np.sin(2 * np.pi * 3.2 * t)
    f = 230 * 2 ** (0.18 * wob) * (1 + 0.25 * np.exp(-t / 0.08))
    mod_idx = 1.8 + 1.2 * np.sin(2 * np.pi * 1.6 * t)
    ph = 2 * np.pi * np.cumsum(f) / RATE
    w = np.sin(ph + mod_idx * np.sin(ph * 1.5))
    w += 0.3 * np.sin(ph * 0.5)
    env = np.minimum(1, t / 0.12) * np.exp(-t / 0.7)
    return _fade(_lp(w * env, 2500), 0.02, 0.15)


def gremlin_chitter():
    """Star-gremlin: cheeky squeaky chitter."""
    buf = np.zeros(int(RATE * 0.55))
    t0 = 0.0
    base = rng.uniform(1500, 1800)
    for i in range(5):
        d = rng.uniform(0.035, 0.06)
        up = i % 2 == 0
        sq = _bleep(base * (1.0 if up else 1.35), base * (1.4 if up else 0.95), d, 0.7, vib=0.03, vib_hz=45)
        _place(buf, t0, sq)
        t0 += d + rng.uniform(0.02, 0.045)
    return _fade(_lp(buf, 6000), 0.002, 0.04)


def cryo_hiss():
    """Cryo chamber: soft cold vapour hiss."""
    dur = 1.8
    t = _t(dur)
    w = _bp(rng.uniform(-1, 1, len(t)), 2500, 8000)
    env = np.sin(np.pi * t / dur) ** 1.5
    return _fade(w * env, 0.05, 0.2)


def reactor_hum():
    """Reactor / engineering: soft pulsing low hum swell."""
    dur = 2.2
    t = _t(dur)
    w = (np.sin(2 * np.pi * 60 * t) + 0.5 * np.sin(2 * np.pi * 120 * t) + 0.2 * np.sin(2 * np.pi * 180.5 * t))
    w *= 0.75 + 0.25 * np.sin(2 * np.pi * 1.3 * t)
    env = np.sin(np.pi * t / dur) ** 1.5
    return _fade(w * env, 0.05, 0.2)


BUILDERS = dict(arc_crackle=arc_crackle, robot_sad=robot_sad, robot_happy=robot_happy,
                crab_scuttle=crab_scuttle, jelly_wobble=jelly_wobble, gremlin_chitter=gremlin_chitter,
                cryo_hiss=cryo_hiss, reactor_hum=reactor_hum)

# peak level of each effect in the file; playback volume scales it further
PEAKS = dict(arc_crackle=0.55, robot_sad=0.5, robot_happy=0.5, crab_scuttle=0.5,
             jelly_wobble=0.5, gremlin_chitter=0.45, cryo_hiss=0.3, reactor_hum=0.35)


def write_all(force=False):
    os.makedirs(SOUND_DIR, exist_ok=True)
    for name, fn in BUILDERS.items():
        path = os.path.join(SOUND_DIR, name + ".wav")
        if os.path.exists(path) and not force:
            continue
        data = fn()
        peak = np.max(np.abs(data)) or 1.0
        pcm = (data / peak * PEAKS[name] * 32767).astype(np.int16)
        with wave.open(path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(pcm.tobytes())


# ------------------------------------------------------------------------------------ runtime
class RoomSounds:
    """Rate-limited room atmosphere. Call update(game, dt) once per frame."""

    ROOM_GAP = 1.8           # minimum seconds between any two room sounds
    MAX_VOICES = 2           # simultaneous room sounds

    def __init__(self, snd):
        self.snd = snd
        self.timers = {}
        self.gap = 1.0
        self.room = None
        self.voices = []     # end time (s) of each playing room sound
        self.clock = 0.0
        self.calm_seen = {}
        self.log = []        # names played (used by the self-test)
        self.rng = np.random.default_rng()

    def _rand(self, a, b):
        return float(self.rng.uniform(a, b))

    def stop(self):
        for idx in (6, 7):
            try:
                import pygame
                if pygame.mixer.get_init() and pygame.mixer.get_num_channels() > idx:
                    pygame.mixer.Channel(idx).stop()
            except Exception:
                pass
        self.voices = []

    def _play(self, name, vol, pan_x=None, room_w=8.0):
        snd = self.snd
        if not snd.ok or snd.muted or name not in snd.s:
            return False
        self.voices = [e for e in self.voices if e > self.clock]
        if len(self.voices) >= self.MAX_VOICES:
            return False
        try:
            import pygame
            s = snd.s[name]
            # dedicated channels 6 and 7 so room sounds never cut off effects or the music
            if pygame.mixer.get_num_channels() < 8:
                pygame.mixer.set_num_channels(8)
            # (under the dummy audio driver channels can stay "busy" forever, so pick by voice slot)
            ch = pygame.mixer.Channel(6 + (len(self.voices) % 2))
            if pan_x is not None and pygame.mixer.get_init() and pygame.mixer.get_init()[2] == 2:
                p = float(np.clip(pan_x / max(room_w, 1.0), 0.0, 1.0))
                p = 0.2 + 0.6 * p
                ch.set_volume(vol * (1 - p) * 1.4, vol * p * 1.4)
            else:
                ch.set_volume(vol)
            ch.play(s)
            self.voices.append(self.clock + s.get_length())
            self.log.append(name)
            if len(self.log) > 200:
                del self.log[:100]
            return True
        except Exception:
            return False

    def update(self, game, dt):
        state = getattr(game, "state", None)
        if state != "play" or getattr(game, "fade_dir", 0) or self.snd.muted:
            if self.voices:
                self.stop()
            self.room = None
            return
        rid = game.room_id
        if rid != self.room:
            self.room = rid
            self.timers = {}
            self.gap = 0.8
            self.calm_seen = {}
        self.gap -= dt
        self.clock += dt
        for k in list(self.timers):
            self.timers[k] -= dt

        import ship
        room = game.room
        events = []   # (key, sound, volume, x, cooldown range)

        # arcing electrics: sparking floor conduits and offline computers / electronics / broken robots
        sparking = False
        sx = None
        for x, y, sid in ship.SPARKS.get(rid, []):
            if not game.fixed[sid]:
                sparking, sx = True, x
        for sid, s in ship.SYSTEMS.items():
            if s["room"] == rid and not game.fixed[sid]:
                sparking = True
                sx = s["pos"][0] if sx is None else sx
        if sparking:
            events.append(("arc", "arc_crackle", 0.32, sx, (3.0, 6.0)))

        # robots: broken ones bleep sadly now and then
        for sid, s in ship.SYSTEMS.items():
            if s["room"] == rid and s["kind"] == "robot" and not game.fixed[sid]:
                events.append(("sad", "robot_sad", 0.3, s["pos"][0], (6.0, 11.0)))
        # repaired patrol robots in this room: friendly bleeps, excited when calming an alien
        for rb in game.robots:
            if rb.room != rid:
                continue
            calming = any(a.calm > 2.2 for a in game.aliens.get(rid, [])
                          if (a.x - rb.x) ** 2 + (a.y - rb.y) ** 2 < 2.4 ** 2)
            key = "happy_" + rb.sid
            if calming and not self.calm_seen.get(rb.sid):
                self.calm_seen[rb.sid] = True
                self.timers[key] = min(self.timers.get(key, 0), 0.0)
            if not calming:
                self.calm_seen[rb.sid] = False
            events.append((key, "robot_happy", 0.32 if calming else 0.24, rb.x,
                           (2.5, 4.0) if calming else (6.0, 11.0)))

        # aliens
        species = {}
        for a in game.aliens.get(rid, []):
            species.setdefault(a.species, a)
        if "crab" in species:
            events.append(("crab", "crab_scuttle", 0.28, species["crab"].x, (2.8, 5.5)))
        if "jelly" in species:
            events.append(("jelly", "jelly_wobble", 0.26, species["jelly"].x, (4.5, 8.0)))
        if "gremlin" in species:
            events.append(("gremlin", "gremlin_chitter", 0.24, species["gremlin"].x, (4.0, 7.5)))

        style = getattr(room, "style", "")
        if style == "cryo":
            events.append(("cryo", "cryo_hiss", 0.22, None, (9.0, 15.0)))
        if style == "reactor":
            events.append(("reactor", "reactor_hum", 0.25, None, (8.0, 13.0)))

        for key, name, vol, x, (lo, hi) in events:
            if key not in self.timers:
                self.timers[key] = self._rand(0.4, 1.6) + (0.6 if key in ("cryo", "reactor") else 0)
                continue
            if self.timers[key] <= 0 and self.gap <= 0:
                if self._play(name, vol, x, getattr(room, "w", 8.0)):
                    self.gap = self.ROOM_GAP
                self.timers[key] = self._rand(lo, hi)


if __name__ == "__main__":
    write_all(force=True)
    print("wrote", ", ".join(NAMES))
