"""HMS St Herbert theme: a warm, nostalgic British sci-fi TV theme (numpy only).

Original composition in the spirit of classic British TV sci-fi themes: mid-tempo
(108 BPM), major 7th / 9th harmony, a singable A / B melody, bridge and turnaround,
20 bars = ~44 s. Arranged for
  * warm stereo string/synth pad (detuned band-limited saws, low-passed)
  * Rhodes-style electric piano (FM tines, syncopated comping + arpeggios)
  * warm electric bass (plucked, bouncing / walking)
  * soft drum kit (kick, brushed snare, hats, shaker, ride in the B section)
  * two lead voices: mellow chorus synth / muted brass (A, bridge) and warm electric guitar (B)
with stereo placement, convolution reverb and delay whose tails wrap around the loop
point, and gentle mastering.

Run `python3 music.py` to (re)render assets/sounds/theme.ogg (needs ffmpeg).
The game only loads the pre-rendered file, so there is no synthesis cost at startup.
"""
from __future__ import annotations

import os
import subprocess
import wave

import numpy as np

SR = 44100
BPM = 108.0
BEAT = 60.0 / BPM
BARS = 20
LOOP_N = int(round(BARS * 4 * BEAT * SR))
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "assets", "sounds", "theme.ogg")

rng = np.random.default_rng(2026)


def mtof(m):
    return 440.0 * 2 ** ((m - 69) / 12.0)


def bt(b):
    return b * BEAT


# ------------------------------------------------------------------------------------ filters
def _freq_filter(x, fn):
    n = len(x)
    N = 1 << int(np.ceil(np.log2(n + 1)))
    X = np.fft.rfft(x, N)
    f = np.fft.rfftfreq(N, 1 / SR)
    return np.fft.irfft(X * fn(f), N)[:n]


def lowpass(x, fc, order=2):
    return _freq_filter(x, lambda f: 1.0 / np.sqrt(1.0 + (f / fc) ** (2 * order)))


def highpass(x, fc, order=2):
    def fn(f):
        r = (np.maximum(f, 1e-9) / fc) ** order
        return r / np.sqrt(1.0 + r * r)
    return _freq_filter(x, fn)


def bandpass(x, lo, hi):
    return lowpass(highpass(x, lo), hi)


# ------------------------------------------------------------------------------------ oscillators
def _bl_saw(freq_arr, max_harm=40, tilt=1.0):
    n = len(freq_arr)
    ph = 2 * np.pi * np.cumsum(freq_arr) / SR
    fmax = float(np.max(freq_arr))
    nh = int(min(max_harm, (SR * 0.45) / max(fmax, 1.0)))
    out = np.zeros(n)
    for k in range(1, max(1, nh) + 1):
        out += np.sin(k * ph) / (k ** tilt)
    return out * (2 / np.pi)


def _adsr(n, a, d, s, r):
    t = np.arange(n) / SR
    env = np.ones(n)
    ai = max(1, min(n, int(a * SR)))
    env[:ai] = np.linspace(0, 1, ai)
    if d > 0:
        env *= s + (1 - s) * np.exp(-np.maximum(0, t - a) / d)
    ri = int(r * SR)
    if 0 < ri < n:
        env[n - ri:] *= np.linspace(1, 0, ri) ** 1.5
    elif ri >= n:
        env *= np.linspace(1, 0, n) ** 1.5
    return env


# ------------------------------------------------------------------------------------ instruments
def pad_note(m, dur, vel=1.0):
    rel = 0.9
    n = int((dur + rel) * SR)
    t = np.arange(n) / SR
    f = mtof(m)
    chans = []
    for side, det in ((0, -1), (1, 1)):
        w = np.zeros(n)
        for cents, lfo_ph in ((-7, 0.0), (0, 1.3), (7, 2.6)):
            fd = f * 2 ** ((cents + det * 2.5) / 1200)
            vib = 1 + 0.0025 * np.sin(2 * np.pi * (0.23 + 0.05 * side) * t + lfo_ph)
            w += _bl_saw(fd * vib, max_harm=28, tilt=1.0)
        w += 0.35 * np.sin(2 * np.pi * f * 0.5 * t)
        w = lowpass(w, 1500 if m < 60 else 2100, order=2)
        chans.append(w)
    env = _adsr(n, 0.55, 0, 1, rel)
    return [c * env * vel * 0.16 for c in chans]


def rhodes_note(m, dur, vel=1.0):
    n = int((dur + 0.85) * SR)
    t = np.arange(n) / SR
    f = mtof(m)
    decay = 1.1 + 1.2 * (60 - m) / 24.0
    amp = np.exp(-t / max(0.5, decay))
    idx = (1.6 + 1.2 * vel) * np.exp(-t / 0.18) + 0.25 * np.exp(-t / 1.2)
    body = np.sin(2 * np.pi * f * t + idx * np.sin(2 * np.pi * f * t))
    tine_idx = 0.9 * vel * np.exp(-t / 0.05)
    tine = np.sin(2 * np.pi * f * t + tine_idx * np.sin(2 * np.pi * 4 * f * t)) * np.exp(-t / 0.25)
    w = lowpass(body + 0.35 * tine, 4200, order=2)
    env = _adsr(n, 0.004, 0, 1, 0.55)
    trem = 1 + 0.06 * np.sin(2 * np.pi * 4.6 * t)
    return w * amp * env * trem * vel * 0.22


def bass_note(m, dur, vel=1.0):
    rel = 0.08
    n = int((dur + rel) * SR)
    t = np.arange(n) / SR
    f = mtof(m)
    w = (np.sin(2 * np.pi * f * t) + 0.42 * np.sin(4 * np.pi * f * t) * np.exp(-t / 0.25)
         + 0.18 * np.sin(6 * np.pi * f * t) * np.exp(-t / 0.12))
    w = lowpass(w, 700, order=2)
    return w * np.exp(-t / 0.55) * _adsr(n, 0.008, 0, 1, rel) * vel * 0.5


def lead_brass(m, dur, vel=1.0, bend_from=None):
    """Mellow chorus synth lead with a muted-brass colour: soft attack, vibrato, gentle scoop."""
    rel = 0.22
    n = int((dur + rel) * SR)
    t = np.arange(n) / SR
    f = mtof(m)
    scoop = np.zeros(n)
    k = int((0.07 if bend_from is not None else 0.05) * SR)
    scoop[:k] = np.linspace((bend_from - m) if bend_from is not None else -0.35, 0, k)
    vib = 1 + 0.006 * np.clip((t - 0.18) / 0.3, 0, 1) * np.sin(2 * np.pi * 5.2 * t)
    fr = f * 2 ** (scoop / 12) * vib
    w = np.zeros(n)
    for cents in (-6, 6):
        w += _bl_saw(fr * 2 ** (cents / 1200), max_harm=18, tilt=1.15)
    w += 0.5 * np.sin(2 * np.pi * np.cumsum(fr) / SR)
    w = lowpass(w, 2300, order=2)
    return w * _adsr(n, 0.06, 0.6, 0.78, rel) * vel * 0.2


def lead_guitar(m, dur, vel=1.0, bend_from=None):
    """Warm electric guitar: plucked harmonics, light saturation, vibrato on longer notes."""
    rel = 0.18
    n = int((dur + rel + 0.25) * SR)
    t = np.arange(n) / SR
    f = mtof(m)
    scoop = np.zeros(n)
    if bend_from is not None:
        k = int(0.09 * SR)
        scoop[:k] = np.linspace(bend_from - m, 0, k)
    vib_depth = 0.005 * np.clip((t - 0.25) / 0.3, 0, 1) if dur > 0.45 else 0
    fr = f * 2 ** (scoop / 12) * (1 + vib_depth * np.sin(2 * np.pi * 5.6 * t))
    ph = 2 * np.pi * np.cumsum(fr) / SR
    w = np.zeros(n)
    for k in range(1, 15):
        if k * f < SR * 0.45:
            w += np.sin(k * ph + 0.3 * k) / (k ** 1.25) * np.exp(-t * (1.2 + 1.1 * k))
    w = np.tanh(1.6 * lowpass(w, 3200, order=2)) / 1.6
    pick = highpass(rng.uniform(-1, 1, n), 2500) * np.exp(-t / 0.006) * 0.08
    return (w * _adsr(n, 0.005, 0, 1, rel) + pick) * vel * 0.26


def kick(vel=1.0):
    n = int(0.32 * SR)
    t = np.arange(n) / SR
    f = 46 + 80 * np.exp(-t / 0.035)
    w = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.16)
    click = lowpass(rng.uniform(-1, 1, n), 2500) * np.exp(-t / 0.004) * 0.25
    return np.tanh(1.3 * (w + click)) * _adsr(n, 0.001, 0, 1, 0.05) * vel * 0.62


def snare(vel=1.0):
    n = int(0.28 * SR)
    t = np.arange(n) / SR
    body = bandpass(rng.uniform(-1, 1, n), 1200, 6500) * np.exp(-t / 0.075)
    tone = (np.sin(2 * np.pi * 185 * t) + 0.6 * np.sin(2 * np.pi * 330 * t)) * np.exp(-t / 0.045)
    sweep = bandpass(rng.uniform(-1, 1, n), 2500, 8000) * np.exp(-t / 0.12) * 0.25
    return (body * 0.7 + tone * 0.25 + sweep) * _adsr(n, 0.002, 0, 1, 0.04) * vel * 0.34


def hat(vel=1.0, open_=False):
    n = int((0.26 if open_ else 0.07) * SR)
    t = np.arange(n) / SR
    w = highpass(rng.uniform(-1, 1, n), 7000, order=3) * np.exp(-t / (0.11 if open_ else 0.022))
    metal = sum(np.sin(2 * np.pi * fq * t) for fq in (6230, 8410, 9970)) * np.exp(-t / 0.03) * 0.08
    return (w + metal) * vel * 0.16


def shaker(vel=1.0):
    n = int(0.11 * SR)
    t = np.arange(n) / SR
    env = np.sin(np.pi * np.clip(t / 0.11, 0, 1)) ** 2
    return bandpass(rng.uniform(-1, 1, n), 4500, 10000) * env * vel * 0.12


def ride(vel=1.0):
    n = int(0.7 * SR)
    t = np.arange(n) / SR
    metal = sum(np.sin(2 * np.pi * fq * t + rng.uniform(0, 6)) for fq in (3150, 4270, 5330, 6890, 8120))
    w = metal * 0.12 * np.exp(-t / 0.35) + highpass(rng.uniform(-1, 1, n), 6000) * np.exp(-t / 0.18) * 0.5
    return w * _adsr(n, 0.001, 0, 1, 0.1) * vel * 0.13


# ------------------------------------------------------------------------------------ score
CH = {
    "Cmaj7": ([48, 55, 59, 64], [55, 59, 64, 67], 36),
    "Am7":   ([45, 52, 55, 60], [52, 55, 60, 64], 33),
    "Dm7":   ([50, 57, 60, 65], [53, 57, 60, 65], 38),
    "G9":    ([43, 53, 59, 64], [53, 57, 59, 64], 31),
    "Fmaj7": ([41, 53, 57, 64], [53, 57, 60, 64], 29),
    "G6":    ([43, 52, 59, 64], [52, 55, 59, 64], 31),
    "Em7":   ([40, 52, 55, 62], [52, 55, 59, 62], 28),
    "A7":    ([45, 55, 61, 64], [55, 57, 61, 64], 33),
    "Fm6":   ([41, 53, 56, 62], [53, 56, 62, 65], 29),
    "G13":   ([43, 53, 59, 64], [53, 59, 64, 69], 31),
}

# 20 bars: intro (2) | A (8) | B (6) | bridge + turnaround (4)
PROG = ["Fmaj7", "G9",
        "Cmaj7", "Am7", "Dm7", "G9", "Cmaj7", "Am7", "Fmaj7", "G6",
        "Em7", "A7", "Dm7", "G9", "Fmaj7", "G13",
        "Dm7", "Fm6", "Cmaj7", "G9"]
SECTION = ["intro"] * 2 + ["A"] * 8 + ["B"] * 6 + ["bridge"] * 4

MEL_A = [
    (0, 1, 67), (1, 0.5, 72), (1.5, 0.5, 76), (2, 1.5, 74), (3.5, 0.5, 72),
    (4, 1, 72), (5, 1, 71), (6, 2, 69),
    (8, 1, 69), (9, 0.5, 72), (9.5, 0.5, 74), (10, 1.5, 72), (11.5, 0.5, 69),
    (12, 1, 71), (13, 1, 69), (14, 2, 67),
    (16, 0.5, 67), (16.5, 0.5, 72), (17, 1, 76), (18, 1, 79), (19, 1, 76),
    (20, 1.5, 76), (21.5, 0.5, 74), (22, 1, 72), (23, 1, 69),
    (24, 1, 69), (25, 1, 72), (26, 0.5, 77), (26.5, 0.5, 76), (27, 1, 72),
    (28, 1.5, 74), (29.5, 0.5, 71), (30, 1.5, 74),
]
MEL_B = [
    (0, 0.5, 71), (0.5, 0.5, 74), (1, 1, 76), (2, 1, 79), (3, 1, 76),
    (4, 1, 76), (5, 0.5, 73), (5.5, 0.5, 76), (6, 2, 79),
    (8, 1, 77), (9, 1, 76), (10, 0.5, 74), (10.5, 0.5, 72), (11, 1, 74),
    (12, 1.5, 74), (13.5, 0.5, 71), (14, 1, 67), (15, 1, 71),
    (16, 1, 72), (17, 0.5, 74), (17.5, 0.5, 76), (18, 1, 77), (19, 1, 76),
    (20, 1, 76), (21, 1, 74), (22, 2, 71),
]
MEL_BR = [
    (0, 2, 74), (2, 1, 77), (3, 1, 76),
    (4, 1.5, 74), (5.5, 0.5, 72), (6, 2, 68),
    (8, 1, 67), (9, 1, 72), (10, 1, 76), (11, 1, 74),
    (12, 0.5, 74), (12.5, 0.5, 72), (13, 1, 71), (14, 1.5, 69),
]


class Bus:
    def __init__(self, tail_s=5.0):
        self.n = LOOP_N + int(tail_s * SR)
        self.L = np.zeros(self.n)
        self.R = np.zeros(self.n)

    def add(self, start_s, data, pan=0.0, gain=1.0):
        i = int(round(start_s * SR)) % LOOP_N
        if isinstance(data, list):
            l, r = data
            self.L[i:i + len(l)] += l[:self.n - i] * gain
            self.R[i:i + len(r)] += r[:self.n - i] * gain
            return
        ang = (pan + 1) * np.pi / 4
        n = min(len(data), self.n - i)
        self.L[i:i + n] += data[:n] * np.cos(ang) * gain
        self.R[i:i + n] += data[:n] * np.sin(ang) * gain


def render_stems():
    pad, keys, bass, drums, lead = Bus(), Bus(), Bus(), Bus(), Bus()
    for bar, name in enumerate(PROG):
        sec = SECTION[bar]
        b0 = bar * 4
        pv, kv, root = CH[name]
        nxt = CH[PROG[(bar + 1) % BARS]][2]
        for m in pv:
            pad.add(bt(b0), pad_note(m, bt(4) * 0.98, 0.9 if sec != "intro" else 0.8))
        if sec == "intro":
            arp = kv + [kv[1] + 12]
            for j, m in enumerate(arp):
                keys.add(bt(b0 + j * 0.75), rhodes_note(m, bt(1.2), 0.7), pan=-0.25 + 0.12 * j)
            keys.add(bt(b0 + 3.0), rhodes_note(kv[-1], bt(1), 0.55), pan=0.2)
        else:
            vel = 0.8 if sec != "bridge" else 0.7
            for j, m in enumerate(kv):
                keys.add(bt(b0 + 0.012 * j), rhodes_note(m, bt(1.4), 0.75 * vel), pan=-0.28)
            for j, m in enumerate(kv[1:]):
                keys.add(bt(b0 + 1.5 + 0.01 * j), rhodes_note(m + (12 if j == 2 else 0), bt(0.9), 0.55 * vel), pan=-0.22)
            for j, m in enumerate(kv):
                keys.add(bt(b0 + 2.5 + 0.012 * j), rhodes_note(m, bt(1.2), 0.68 * vel), pan=-0.3)
            if sec == "B":
                keys.add(bt(b0 + 3.5), rhodes_note(kv[-1] + 12, bt(0.5), 0.45), pan=-0.15)
        if sec == "intro":
            if bar == 1:
                bass.add(bt(b0), bass_note(root, bt(2.8), 0.7))
                bass.add(bt(b0 + 3), bass_note(root + 7, bt(0.9), 0.6))
        else:
            fifth = root + 7
            approach = nxt + (-1 if (nxt - root) % 12 <= 6 else 1) if nxt != root else root + 7
            if bar % 2 == 0:
                pattern = [(0, root, 1.4, 0.95), (1.5, root + 12, 0.45, 0.6), (2, fifth, 0.9, 0.8),
                           (3, root + 12 if bar % 4 == 0 else fifth, 0.45, 0.62), (3.5, approach, 0.45, 0.66)]
            else:
                pattern = [(0, root, 1.4, 0.95), (1.5, fifth, 0.45, 0.62), (2, root + 12, 0.9, 0.78),
                           (3, fifth, 0.45, 0.62), (3.5, approach, 0.45, 0.66)]
            for s, m, d, v in pattern:
                while m < 28:
                    m += 12
                while m > 50:
                    m -= 12
                bass.add(bt(b0 + s), bass_note(m, bt(d), v))
        if sec == "intro":
            if bar == 1:
                for s in (0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5):
                    drums.add(bt(b0 + s), shaker(0.6 if s % 1 else 0.9), pan=0.35)
                for s, v in ((3.0, 0.35), (3.5, 0.5), (3.75, 0.4)):
                    drums.add(bt(b0 + s), snare(v), pan=-0.05)
        else:
            drums.add(bt(b0), kick(0.95))
            drums.add(bt(b0 + 2.5), kick(0.7))
            if bar % 4 == 3:
                drums.add(bt(b0 + 3.5), kick(0.5))
            drums.add(bt(b0 + 1), snare(0.8), pan=-0.06)
            drums.add(bt(b0 + 3), snare(0.85), pan=-0.06)
            drums.add(bt(b0 + 2.75), snare(0.18), pan=-0.06)
            for s in (0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5):
                drums.add(bt(b0 + s), hat(0.9 if s % 1 == 0 else 0.55), pan=0.3)
                drums.add(bt(b0 + s + 0.25), shaker(0.45), pan=-0.38)
            if sec == "B":
                for s in (0, 1, 2, 3):
                    drums.add(bt(b0 + s), ride(0.8), pan=0.42)
            if bar % 4 == 3 and sec != "bridge":
                drums.add(bt(b0 + 3.5), hat(0.7, open_=True), pan=0.3)
            if bar == BARS - 1:
                for s, v in ((3.0, 0.45), (3.25, 0.35), (3.5, 0.55), (3.75, 0.45)):
                    drums.add(bt(b0 + s), snare(v), pan=-0.06)

    def melody(notes, start_beat, voice, pan, bend_limit):
        prev = None
        for s, d, m in notes:
            bend = prev if prev is not None and 0 < abs(prev - m) <= bend_limit else None
            lead.add(bt(start_beat + s), voice(m, bt(d) * 0.92, 0.88, bend), pan=pan)
            prev = m

    melody(MEL_A, 8, lead_brass, 0.12, 2)
    melody(MEL_B, 40, lead_guitar, -0.14, 3)
    melody(MEL_BR, 64, lead_brass, 0.1, 2)
    for s, d, m in ((2.0, 0.5, 64), (2.5, 0.5, 67), (3.0, 0.5, 69), (3.5, 0.5, 71)):
        lead.add(bt(4 + s), lead_guitar(m, bt(d) * 0.9, 0.6), pan=-0.1)
    return dict(pad=pad, keys=keys, bass=bass, drums=drums, lead=lead)


# ------------------------------------------------------------------------------------ reverb
def reverb_ir(decay_s=2.6, seed=7):
    n = int(decay_s * SR)
    t = np.arange(n) / SR
    r = np.random.default_rng(seed)
    irs = []
    for ch in range(2):
        nz = r.uniform(-1, 1, n) * np.exp(-6.9 * t / decay_s)
        dark = lowpass(nz, 3200, order=2)
        blend = np.clip(t / 0.6, 0, 1)
        ir = nz * (1 - blend) * 0.6 + dark * (0.4 + 0.6 * blend)
        ir = highpass(ir, 140)
        pre = int(0.018 * SR)
        ir[:pre] = 0
        for dly, g in ((0.011, 0.5), (0.019, 0.4), (0.027, 0.3), (0.037, 0.25)):
            ir[int((dly + 0.003 * ch) * SR)] += g * (1 if ch == 0 else -1) ** int(dly * 1000)
        irs.append(ir / np.sqrt(np.sum(ir ** 2)))
    return irs


def fftconv(x, h):
    n = len(x) + len(h) - 1
    N = 1 << int(np.ceil(np.log2(n)))
    return np.fft.irfft(np.fft.rfft(x, N) * np.fft.rfft(h, N), N)[:n]


def render():
    stems = render_stems()
    n = len(stems["pad"].L)
    mixL = np.zeros(n)
    mixR = np.zeros(n)
    sendL = np.zeros(n)
    sendR = np.zeros(n)
    levels = dict(pad=0.55, keys=1.35, bass=0.8, drums=1.35, lead=2.6)
    sends = dict(pad=0.30, keys=0.24, bass=0.04, drums=0.12, lead=0.26)
    for name, b in stems.items():
        mixL += b.L * levels[name]
        mixR += b.R * levels[name]
        sendL += b.L * sends[name]
        sendR += b.R * sends[name]
    lead = stems["lead"]
    d = int(bt(0.75) * SR)
    for k, g in ((1, 0.16), (2, 0.07)):
        sh = d * k
        mixR[sh:] += lead.L[:-sh] * g * 0.5
        mixL[sh:] += lead.R[:-sh] * g * 0.3
        sendR[sh:] += lead.L[:-sh] * g
        sendL[sh:] += lead.R[:-sh] * g * 0.6
    irL, irR = reverb_ir()
    mono_send = 0.5 * (sendL + sendR)
    rvL = fftconv(mono_send * 0.7 + sendL * 0.3, irL)
    rvR = fftconv(mono_send * 0.7 + sendR * 0.3, irR)
    wet = 0.5
    full_n = len(rvL)
    outL = np.zeros(full_n)
    outR = np.zeros(full_n)
    outL[:n] += mixL
    outR[:n] += mixR
    outL += rvL * wet
    outR += rvR * wet
    # wrap everything past the loop end (note releases + reverb tail) back to the start
    L = outL[:LOOP_N].copy()
    R = outR[:LOOP_N].copy()
    rest = full_n - LOOP_N
    L[:rest] += outL[LOOP_N:]
    R[:rest] += outR[LOOP_N:]
    L = highpass(lowpass(L, 15000, order=2), 32)
    R = highpass(lowpass(R, 15000, order=2), 32)
    st = np.stack([L, R], axis=1)
    st -= st.mean(axis=0)
    st = np.tanh(st / np.abs(st).max() * 1.3)
    st /= np.abs(st).max()
    rms = np.sqrt(np.mean(st ** 2))
    target = 10 ** (-16.0 / 20)
    if rms < target:
        drive = target / rms
        st = np.tanh(st * drive * 1.1) / np.tanh(1.1)
    st = st / np.abs(st).max() * 0.89
    return st


def write_wav(path, st, sr=SR):
    pcm = (np.clip(st, -1, 1) * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(2 if st.ndim == 2 else 1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def main():
    import time
    t0 = time.time()
    st = render()
    wav = "/tmp/hms_theme.wav"
    write_wav(wav, st)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-c:a", "libvorbis", "-q:a", "5", OUT], check=True)
    print(f"rendered {OUT} in {time.time() - t0:.1f}s, {os.path.getsize(OUT) / 1024:.0f} KB")


if __name__ == "__main__":
    main()
