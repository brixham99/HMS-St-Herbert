"""Procedural retro sci-fi sound effects and ship ambience (numpy -> pygame.mixer)."""
from __future__ import annotations

import os
import wave

import numpy as np

RATE = 22050
HERE = os.path.dirname(os.path.abspath(__file__))
SOUND_DIR = os.path.join(HERE, "assets", "sounds")

_rng = np.random.default_rng(1984)


def _t(dur):
    return np.arange(int(RATE * dur)) / RATE


def _env(n, attack=0.005, decay=None):
    e = np.ones(n)
    a = max(1, int(attack * RATE))
    e[:a] = np.linspace(0, 1, a)
    if decay is None:
        d = n - a
        e[a:] = np.linspace(1, 0, d) ** 1.5
    return e


def tone(freq, dur, kind="square", vol=0.5, attack=0.004, sweep=None):
    t = _t(dur)
    f = np.full_like(t, freq) if sweep is None else np.linspace(freq, sweep, len(t))
    ph = 2 * np.pi * np.cumsum(f) / RATE
    if kind == "square":
        w = np.sign(np.sin(ph))
    elif kind == "saw":
        w = 2 * ((ph / (2 * np.pi)) % 1) - 1
    elif kind == "tri":
        w = 2 * np.abs(2 * ((ph / (2 * np.pi)) % 1) - 1) - 1
    else:
        w = np.sin(ph)
    return w * _env(len(t), attack) * vol


def noise(dur, vol=0.4, low=None):
    n = int(RATE * dur)
    w = _rng.uniform(-1, 1, n)
    if low:
        k = max(1, int(RATE / low))
        w = np.convolve(w, np.ones(k) / k, mode="same")
    return w * _env(n) * vol


def mix(*parts):
    n = max(len(p) for p in parts)
    out = np.zeros(n)
    for p in parts:
        out[:len(p)] += p
    return out


def seq(notes, step, kind="square", vol=0.4, gap=0.0):
    chunks = []
    for f in notes:
        chunks.append(tone(f, step, kind, vol))
        if gap:
            chunks.append(np.zeros(int(RATE * gap)))
    return np.concatenate(chunks)


def _band(w, lo_k, hi_k):
    """Crude band-pass: signal low-passed with a lo_k window minus low-passed with a hi_k window."""
    lp_lo = np.convolve(w, np.ones(lo_k) / lo_k, mode="same")
    lp_hi = np.convolve(w, np.ones(hi_k) / hi_k, mode="same")
    return lp_lo - lp_hi


def door_whoosh(opening=True):
    """Pneumatic sci-fi blast door: latch click, filtered air sweep, settling clunk.
    Opening is airy and rising; closing is deeper and ends with a heavier latch."""
    dur = 0.62 if opening else 0.7
    n = int(RATE * dur)
    t = np.arange(n) / RATE
    raw = _rng.uniform(-1, 1, n)
    out = np.zeros(n)
    chunks = 24
    for i in range(chunks):
        a = int(n * i / chunks)
        b = min(n, int(n * (i + 1) / chunks))
        f = i / (chunks - 1)
        if opening:
            k_lo = int(round(14 - 11 * f))
            k_hi = int(round(60 - 30 * f))
        else:
            k_lo = int(round(5 + 16 * f))
            k_hi = int(round(30 + 50 * f))
        lo = max(0, a - 60)
        hi = min(n, b + 60)
        filt = _band(raw[lo:hi], max(2, k_lo), max(3, k_hi))
        out[a:b] = filt[a - lo:a - lo + (b - a)]
    env = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** (1.2 if opening else 1.0)
    env *= np.where(t < 0.04, t / 0.04, 1.0)
    air = out * env
    if opening:
        hyd = tone(140, dur, "sine", 0.16, sweep=320) * env
    else:
        hyd = tone(260, dur, "sine", 0.18, sweep=90) * env
    click = np.zeros(n)
    c = mix(noise(0.025, 0.7, low=6000), tone(1800 if opening else 1400, 0.025, "square", 0.25))
    click[:len(c)] += c
    end = int(RATE * (dur - 0.09))
    k = mix(noise(0.07, 0.55, low=1200), tone(110 if opening else 80, 0.08, "tri", 0.5, sweep=60))
    click[end:end + len(k)] += k[:n - end]
    return air * 1.2 + hyd + click * (0.55 if opening else 0.75)


def build():
    s = {}
    s["step"] = mix(noise(0.07, 0.35, low=1800), tone(140, 0.06, "tri", 0.25))
    s["step2"] = mix(noise(0.07, 0.3, low=1500), tone(120, 0.06, "tri", 0.25))
    hiss = noise(0.55, 0.5, low=3000)
    hiss *= np.concatenate([np.linspace(0.2, 1, len(hiss) // 3), np.linspace(1, 0, len(hiss) - len(hiss) // 3)])
    s["door"] = mix(hiss, tone(300, 0.5, "sine", 0.15, sweep=90))
    s["door_open"] = door_whoosh(True)
    s["door_close"] = door_whoosh(False)
    s["pickup"] = seq([880, 1175, 1568], 0.07, "square", 0.3)
    s["drop"] = seq([784, 587], 0.08, "tri", 0.35)
    s["repair_robot"] = np.concatenate([seq([523, 659, 784, 1046], 0.09, "square", 0.3), tone(1318, 0.3, "square", 0.3)])
    s["boot"] = np.concatenate([seq([392, 494, 587, 784, 988], 0.08, "tri", 0.4), tone(1175, 0.35, "sine", 0.35)])
    s["chirp"] = mix(tone(1400, 0.12, "sine", 0.3, sweep=2200), tone(1800, 0.1, "square", 0.08, sweep=2600))
    s["warn"] = np.concatenate([tone(988, 0.12, "square", 0.3), np.zeros(int(RATE * 0.06)), tone(740, 0.16, "square", 0.3)])
    zap = mix(noise(0.3, 0.5, low=5000), tone(220, 0.3, "saw", 0.35, sweep=50))
    s["zap"] = zap
    s["deny"] = seq([220, 180], 0.1, "square", 0.3)
    s["unlock"] = np.concatenate([noise(0.2, 0.4, low=900), seq([440, 554, 659], 0.1, "tri", 0.35)])
    s["heal"] = seq([659, 784, 988, 1318], 0.1, "sine", 0.4)
    whoosh = noise(2.2, 0.6, low=2500)
    tt = np.linspace(0, 1, len(whoosh))
    whoosh *= np.sin(np.pi * tt) ** 0.7
    s["hyperspace"] = mix(whoosh, tone(80, 2.2, "saw", 0.3, sweep=900), tone(160, 2.2, "sine", 0.2, sweep=1800))
    s["win"] = np.concatenate([seq([523, 659, 784, 1046, 784, 1046, 1318], 0.14, "square", 0.28), tone(1568, 0.6, "tri", 0.3)])
    s["gameover"] = seq([392, 330, 262, 196], 0.25, "tri", 0.4)
    s["swap"] = seq([660, 990], 0.06, "tri", 0.35)
    s["select"] = tone(740, 0.06, "square", 0.25)
    # ambience: low engine drone with a slow pulse, loopable
    dur = 8.0
    t = _t(dur)
    amb = (np.sin(2 * np.pi * 55 * t) * 0.35 + np.sin(2 * np.pi * 55.5 * t) * 0.3 + np.sin(2 * np.pi * 110 * t) * 0.12
           + np.sin(2 * np.pi * 82.5 * t) * 0.08)
    amb *= 0.8 + 0.2 * np.sin(2 * np.pi * 0.25 * t)
    hum = np.convolve(_rng.uniform(-1, 1, len(t)), np.ones(40) / 40, mode="same") * 0.25
    amb = (amb + hum) * 0.5
    fade = int(RATE * 0.2)
    amb[:fade] *= np.linspace(0, 1, fade)
    amb[-fade:] *= np.linspace(1, 0, fade)
    s["ambience"] = amb
    # title theme: simple minor-key arpeggio loop
    notes = [220, 262, 330, 392, 330, 262, 196, 247, 294, 370, 294, 247, 175, 220, 262, 330]
    lead = seq(notes, 0.22, "square", 0.16)
    bass = np.concatenate([tone(f / 2, 0.88, "tri", 0.22) for f in [220, 196, 175, 165]])
    s["title_theme"] = mix(lead, bass)
        # runaway robot: garbled beep-babble, three short bursts
    def babble(seed, notes):
        rnd = np.random.default_rng(seed)
        parts = []
        for f in notes:
            dur = float(rnd.uniform(0.05, 0.11))
            kind = rnd.choice(["square", "saw", "tri"])
            sweep = float(f * rnd.uniform(0.6, 1.6))
            parts.append(tone(float(f), dur, kind, 0.32, sweep=sweep))
            if rnd.random() < 0.5:
                parts.append(np.zeros(int(RATE * rnd.uniform(0.015, 0.04))))
        return np.concatenate(parts)

    s["robot_babble_0"] = babble(11, [620, 880, 540, 1200, 760, 430])
    s["robot_babble_1"] = babble(23, [980, 420, 760, 1400, 660])
    s["robot_babble_2"] = babble(37, [500, 1500, 700, 900, 380, 1100, 640])

    return s

def write_all(force=False):
    os.makedirs(SOUND_DIR, exist_ok=True)
    sounds = build()
    for name, data in sounds.items():
        path = os.path.join(SOUND_DIR, name + ".wav")
        if os.path.exists(path) and not force:
            continue
        peak = np.max(np.abs(data)) or 1.0
        pcm = (data / peak * 0.85 * 32767).astype(np.int16)
        with wave.open(path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(pcm.tobytes())


class Sounds:
    def __init__(self):
        import pygame
        self.ok = False
        self.muted = False
        self.amb_on = True
        self.s = {}
        self.theme_loaded = False
        self.rooms = None
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(RATE, -16, 2, 512)
            elif pygame.mixer.get_init()[2] == 1:
                # stereo output for the stereo theme music (mono effects play on both sides)
                pygame.mixer.quit()
                pygame.mixer.init(RATE, -16, 2, 512)
            write_all()
            try:
                import roomsfx
                roomsfx.write_all()
            except Exception:
                pass
            for f in os.listdir(SOUND_DIR):
                if f.endswith(".wav"):
                    self.s[f[:-4]] = pygame.mixer.Sound(os.path.join(SOUND_DIR, f))
            theme = os.path.join(SOUND_DIR, "theme.ogg")
            if os.path.exists(theme):
                # new warm stereo soundtrack plays on the title screen only (gameplay
                # uses the subtle engine drone plus room/creature SFX)
                try:
                    music = pygame.mixer.Sound(theme)
                    self.s["title_theme"] = music
                    self.theme_loaded = True
                except Exception:
                    self.theme_loaded = False
            self.ok = True
            try:
                import roomsfx
                self.rooms = roomsfx.RoomSounds(self)
            except Exception:
                self.rooms = None
            self.amb_chan = pygame.mixer.Channel(0)
            self.music_chan = pygame.mixer.Channel(1)
        except Exception:
            self.ok = False

    def play(self, name, vol=1.0):
        if self.ok and not self.muted and name in self.s:
            snd = self.s[name]
            snd.set_volume(vol)
            snd.play()

    def ambience(self, on=True, name="ambience"):
        if not self.ok:
            return
        self.amb_chan.stop()
        if on and self.amb_on and not self.muted and name in self.s:
            if self.theme_loaded and name == "title_theme":
                self.s[name].set_volume(0.6)
            else:
                self.s[name].set_volume(0.35 if name == "ambience" else 0.5)
            self.amb_chan.play(self.s[name], loops=-1)

    def toggle_mute(self):
        self.muted = not self.muted
        if self.ok and self.muted:
            import pygame
            pygame.mixer.stop()
        return self.muted
