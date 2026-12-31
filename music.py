"""HMS St Herbert title theme: an original, jaunty 8-bit space tune (numpy only).

Upbeat chiptune in the spirit of classic Spectrum-era title music: 140 BPM,
G mixolydian, 24 bars = ~41 s. Arranged for
  * a warm square-wave lead blended with a triangle, with delayed vibrato, carrying a bouncy, hummable melody
  * a fast 16th-note arpeggio (softened square and triangle) cycling chord tones
  * a jumpy octave bass (50% square with a touch of triangle body)
  * light noise percussion (kick, snare, hats) and a soft echo on the lead
with stereo placement, a short dotted-eighth delay and a small reverb whose tails wrap
around the loop point so the loop is seamless.

Run `python3 music.py` to (re)render assets/sounds/theme.ogg (needs ffmpeg).
The game only loads the pre-rendered file, so there is no synthesis cost at startup.
"""
from __future__ import annotations

import os
import subprocess
import wave

import numpy as np

SR = 44100
BPM = 140.0
BEAT = 60.0 / BPM
BARS = 24
LOOP_N = int(round(BARS * 4 * BEAT * SR))
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "assets", "sounds", "theme.ogg")

rng = np.random.default_rng(1407)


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
def pulse(freq, duty=0.5, max_harm=40):
    """Band-limited pulse wave from an instantaneous frequency array (Hz per sample)."""
    n = len(freq)
    ph = np.cumsum(freq) / SR
    nh = int(min(max_harm, (SR * 0.45) / max(float(np.max(freq)), 1.0)))
    out = np.zeros(n)
    for k in range(1, max(1, nh) + 1):
        a = (2.0 / (k * np.pi)) * np.sin(np.pi * k * duty)
        if abs(a) > 1e-4:
            out += a * np.cos(2 * np.pi * k * ph)
    return out


def env_pluck(n, attack=0.003, decay=0.0, sustain=1.0, release=0.03):
    t = np.arange(n) / SR
    e = np.ones(n)
    ai = max(1, min(n, int(attack * SR)))
    e[:ai] = np.linspace(0, 1, ai)
    if decay > 0:
        e *= sustain + (1 - sustain) * np.exp(-np.maximum(0, t - attack) / decay)
    ri = min(n, int(release * SR))
    if ri > 0:
        e[n - ri:] *= np.linspace(1, 0, ri)
    return e


# ------------------------------------------------------------------------------------ instruments
def triangle(freq, max_harm=9):
    """Band-limited triangle wave."""
    n = len(freq)
    ph = np.cumsum(freq) / SR
    out = np.zeros(n)
    for k in range(1, max_harm + 1, 2):
        out += ((-1) ** ((k - 1) // 2)) / (k * k) * np.cos(2 * np.pi * k * ph)
    return out * (8 / np.pi ** 2)


def lead_note(m, dur, vel=1.0):
    rel = 0.035
    n = int((dur * 0.94 + rel) * SR)
    t = np.arange(n) / SR
    f = mtof(m)
    vib_on = np.clip((t - 0.14) / 0.12, 0, 1) if dur > 0.3 else 0.0
    vib = 1 + 0.0075 * vib_on * np.sin(2 * np.pi * 5.8 * t)
    # tiny upward blip at the start, like a chip pitch envelope
    blip = 1 + 0.012 * np.exp(-t / 0.012)
    fr = f * vib * blip
    w = 0.6 * pulse(fr, 0.5, 24) + 0.5 * triangle(fr)
    e = env_pluck(n, 0.004, 0.35, 0.72, rel)
    return lowpass(w, 2400, order=1) * e * vel * 0.30


def arp_note(m, dur, vel=1.0):
    rel = 0.012
    n = int((dur * 0.9 + rel) * SR)
    f = np.full(n, mtof(m))
    w = 0.5 * pulse(f, 0.5, 16) + 0.5 * triangle(f)
    e = env_pluck(n, 0.003, 0.09, 0.45, rel)
    return lowpass(w, 1800, order=1) * e * vel * 0.16


def bass_note(m, dur, vel=1.0):
    rel = 0.02
    n = int((dur * 0.85 + rel) * SR)
    t = np.arange(n) / SR
    f = mtof(m)
    w = pulse(np.full(n, f), 0.5, 30)
    tri = 0.6 * np.sin(2 * np.pi * f * t)
    e = env_pluck(n, 0.003, 0.22, 0.6, rel)
    return lowpass(w + tri, 2400, order=2) * e * vel * 0.34


def kick(vel=1.0):
    n = int(0.16 * SR)
    t = np.arange(n) / SR
    f = 48 + 120 * np.exp(-t / 0.025)
    tone = np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * 0.5 + 0.5 * np.sin(2 * np.pi * np.cumsum(f) / SR)
    click = highpass(rng.uniform(-1, 1, n), 3000) * np.exp(-t / 0.004) * 0.3
    return (tone * np.exp(-t / 0.07) + click) * env_pluck(n, 0.001, 0, 1, 0.02) * vel * 0.55


def snare(vel=1.0):
    n = int(0.14 * SR)
    t = np.arange(n) / SR
    noise = bandpass(rng.uniform(-1, 1, n), 1400, 8000) * np.exp(-t / 0.045)
    tone = pulse(np.full(n, 190.0) * (1 - 0.3 * t / 0.14), 0.5, 10) * np.exp(-t / 0.025) * 0.35
    return (noise * 0.8 + tone) * env_pluck(n, 0.001, 0, 1, 0.02) * vel * 0.32


def hat(vel=1.0, open_=False):
    n = int((0.12 if open_ else 0.04) * SR)
    t = np.arange(n) / SR
    w = lowpass(highpass(rng.uniform(-1, 1, n), 6500, order=2), 9000, order=2) * np.exp(-t / (0.05 if open_ else 0.012))
    return w * vel * 0.23


# ------------------------------------------------------------------------------------ score
# chord: (arp tones low to high, bass root)
CH = {
    "G":  ([55, 59, 62, 67, 71], 43),
    "F":  ([53, 57, 60, 65, 69], 41),
    "C":  ([52, 55, 60, 64, 67], 36),
    "Am": ([57, 60, 64, 69, 72], 45),
    "Em": ([52, 55, 59, 64, 67], 40),
    "Dm": ([50, 53, 57, 62, 65], 38),
}

# 24 bars: intro (2) | A (8) | B (8) | A reprise (4) | turnaround (2)
PROG = ["G", "F",
        "G", "F", "C", "G", "Em", "F", "C", "G",
        "C", "F", "G", "Dm", "C", "Am", "F", "G",
        "G", "F", "C", "G",
        "Am", "F"]

# (start beat, length beats, midi)
MEL_A = [
    # G
    (0, .5, 74), (.5, .5, 79), (1, .5, 83), (1.5, .5, 79), (2, .75, 81), (2.75, .25, 79), (3, .5, 76), (3.5, .5, 74),
    # F
    (4, .5, 77), (4.5, .5, 81), (5, 1, 84), (6, .5, 81), (6.5, .5, 79), (7, 1, 77),
    # C
    (8, .5, 76), (8.5, .5, 79), (9, .5, 84), (9.5, .5, 83), (10, 1, 79), (11, .5, 76), (11.5, .5, 79),
    # G
    (12, .75, 83), (12.75, .25, 81), (13, .5, 79), (13.5, .5, 76), (14, 1.5, 74), (15.5, .5, 71),
    # Em
    (16, .5, 71), (16.5, .5, 76), (17, .5, 79), (17.5, .5, 83), (18, .75, 84), (18.75, .25, 83), (19, 1, 79),
    # F
    (20, .5, 81), (20.5, .5, 79), (21, .5, 77), (21.5, .5, 76), (22, 1, 77), (23, .5, 81), (23.5, .5, 84),
    # C
    (24, .5, 86), (24.5, .5, 84), (25, .5, 83), (25.5, .5, 81), (26, .75, 79), (26.75, .25, 81), (27, 1, 83),
    # G
    (28, .5, 81), (28.5, .5, 79), (29, 1, 76), (30, 1.5, 79), (31.5, .5, 74),
]
MEL_B = [
    # C
    (0, .5, 84), (.5, .25, 84), (.75, .25, 83), (1, .5, 84), (1.5, .5, 79), (2, .5, 76), (2.5, .5, 79), (3, 1, 84),
    # F
    (4, .5, 81), (4.5, .5, 84), (5, .75, 86), (5.75, .25, 84), (6, .5, 81), (6.5, .5, 77), (7, 1, 81),
    # G
    (8, .5, 83), (8.5, .5, 86), (9, 1, 83), (10, .5, 79), (10.5, .5, 83), (11, .5, 86), (11.5, .5, 88),
    # Dm
    (12, 1, 86), (13, .5, 84), (13.5, .5, 81), (14, .75, 77), (14.75, .25, 81), (15, 1, 84),
    # C
    (16, .5, 79), (16.5, .5, 84), (17, .5, 88), (17.5, .5, 84), (18, .75, 86), (18.75, .25, 84), (19, 1, 83),
    # Am
    (20, .5, 81), (20.5, .5, 84), (21, .5, 81), (21.5, .5, 76), (22, 1, 72), (23, .5, 76), (23.5, .5, 81),
    # F
    (24, .5, 84), (24.5, .5, 81), (25, .5, 77), (25.5, .5, 81), (26, 1, 84), (27, .5, 81), (27.5, .5, 79),
    # G
    (28, .5, 83), (28.5, .5, 81), (29, .5, 79), (29.5, .5, 76), (30, 1, 74), (31, .5, 71), (31.5, .5, 74),
]
MEL_END = [
    # Am
    (0, .5, 76), (.5, .5, 81), (1, .5, 84), (1.5, .5, 81), (2, 1, 79), (3, .5, 76), (3.5, .5, 72),
    # F
    (4, .5, 74), (4.5, .5, 77), (5, .5, 81), (5.5, .5, 79), (6, .5, 77), (6.5, .5, 76), (7, .5, 74), (7.5, .5, 71),
]
INTRO = [  # rising fanfare over the intro arpeggios
    (4, .25, 67), (4.25, .25, 71), (4.5, .25, 74), (4.75, .25, 79), (5, .5, 83), (5.5, .5, 81),
    (6, .5, 79), (6.5, .5, 81), (7, .5, 83), (7.5, .25, 81), (7.75, .25, 79),
]


class Bus:
    def __init__(self, tail_s=3.0):
        self.n = LOOP_N + int(tail_s * SR)
        self.L = np.zeros(self.n)
        self.R = np.zeros(self.n)

    def add(self, start_s, data, pan=0.0, gain=1.0):
        i = int(round(start_s * SR)) % LOOP_N
        ang = (pan + 1) * np.pi / 4
        n = min(len(data), self.n - i)
        self.L[i:i + n] += data[:n] * np.cos(ang) * gain
        self.R[i:i + n] += data[:n] * np.sin(ang) * gain


def render_stems():
    lead, arp, bass, drums = Bus(), Bus(), Bus(), Bus()
    for bar, name in enumerate(PROG):
        b0 = bar * 4
        tones, root = CH[name]
        intro = bar < 2
        # arpeggio: 16th notes running up and down the chord tones plus the octave
        seq = tones + [tones[1] + 12]
        order = [0, 1, 2, 3, 4, 5, 4, 3, 2, 1, 2, 3, 4, 5, 3, 1]
        if bar % 2 == 1:
            order = [0, 2, 1, 3, 2, 4, 3, 5, 4, 3, 5, 4, 2, 3, 1, 2]
        for j in range(16):
            m = seq[order[j]]
            vel = 0.95 if j % 4 == 0 else (0.7 if j % 2 == 0 else 0.6)
            arp.add(bt(b0 + j * 0.25), arp_note(m, bt(0.25), vel), pan=-0.35)
        # jumpy octave bass in eighth notes
        if intro and bar == 0:
            for j, (off, iv) in enumerate(((0, 0), (1, 12), (2, 0), (3, 12))):
                bass.add(bt(b0 + off), bass_note(root + iv, bt(0.9), 0.8))
        else:
            pat = [(0, 0), (.5, 12), (1, 0), (1.5, 12), (2, 7), (2.5, 19), (3, 12), (3.5, 7 if bar % 2 == 0 else 10)]
            if bar % 4 == 3:  # little run-up into the next chord
                nxt = CH[PROG[(bar + 1) % BARS]][1]
                pat[6] = (3, nxt - root + 12 if nxt != root else 12)
                pat[7] = (3.5, nxt - root + (11 if nxt > root else 13) if nxt != root else 14)
            for off, iv in pat:
                m = root + iv
                while m > 55:
                    m -= 12
                bass.add(bt(b0 + off), bass_note(m, bt(0.5), 1.0 if off % 1 == 0 else 0.8))
        # light percussion
        if not (intro and bar == 0):
            drums.add(bt(b0), kick(1.0))
            drums.add(bt(b0 + 2), kick(0.9))
            if bar % 2 == 1:
                drums.add(bt(b0 + 2.75), kick(0.6))
            drums.add(bt(b0 + 1), snare(0.9), pan=0.05)
            drums.add(bt(b0 + 3), snare(0.9), pan=0.05)
        for j in range(8):
            drums.add(bt(b0 + j * 0.5 + 0.25), hat(0.8 if j % 2 else 0.55), pan=0.4)
        if bar % 4 == 3:
            drums.add(bt(b0 + 3.5), hat(0.7, open_=True), pan=0.4)
        if bar == BARS - 1:
            for s, v in ((3.0, .5), (3.25, .4), (3.5, .6), (3.75, .5)):
                drums.add(bt(b0 + s), snare(v), pan=0.05)

    def melody(notes, start_beat, gain=1.0):
        for s, d, m in notes:
            lead.add(bt(start_beat + s), lead_note(m - 12, bt(d), 0.95), pan=0.08, gain=gain)

    melody(INTRO, 0, 0.85)
    melody(MEL_A, 8)
    melody(MEL_B, 40)
    # reprise of the first half of A
    melody([n for n in MEL_A if n[0] < 16], 72)
    melody(MEL_END, 88)
    return dict(lead=lead, arp=arp, bass=bass, drums=drums)


# ------------------------------------------------------------------------------------ space / reverb
def reverb_ir(decay_s=1.2, seed=7):
    n = int(decay_s * SR)
    t = np.arange(n) / SR
    r = np.random.default_rng(seed)
    irs = []
    for ch in range(2):
        nz = r.uniform(-1, 1, n) * np.exp(-6.9 * t / decay_s)
        ir = lowpass(nz, 6000, order=2)
        ir[:int(0.012 * SR)] = 0
        irs.append(ir / np.sqrt(np.sum(ir ** 2)))
    return irs


def fftconv(x, h):
    n = len(x) + len(h) - 1
    N = 1 << int(np.ceil(np.log2(n)))
    return np.fft.irfft(np.fft.rfft(x, N) * np.fft.rfft(h, N), N)[:n]


def render():
    stems = render_stems()
    n = len(stems["lead"].L)
    levels = dict(lead=0.91, arp=1.08, bass=0.72, drums=0.8)
    mixL = sum(stems[k].L * g for k, g in levels.items())
    mixR = sum(stems[k].R * g for k, g in levels.items())
    # dotted-eighth echo of the lead, bouncing to the other side
    lead = stems["lead"]
    d = int(bt(0.75) * SR)
    for k, g in ((1, 0.22), (2, 0.10), (3, 0.045)):
        sh = d * k
        if k % 2:
            mixR[sh:] += lead.L[:-sh] * g
            mixL[sh:] += lead.R[:-sh] * g * 0.5
        else:
            mixL[sh:] += lead.L[:-sh] * g
            mixR[sh:] += lead.R[:-sh] * g * 0.5
    # a touch of echo on the arpeggio too
    da = int(bt(0.5) * SR)
    mixR[da:] += stems["arp"].L[:-da] * 0.12
    irL, irR = reverb_ir()
    send = 0.5 * (mixL + mixR)
    rvL = fftconv(send, irL)
    rvR = fftconv(send, irR)
    full_n = len(rvL)
    outL = np.zeros(full_n)
    outR = np.zeros(full_n)
    outL[:n] += mixL
    outR[:n] += mixR
    outL += rvL * 0.16
    outR += rvR * 0.16
    # wrap everything past the loop end (releases, echoes, reverb tail) back to the start
    L = outL[:LOOP_N].copy()
    R = outR[:LOOP_N].copy()
    rest = full_n - LOOP_N
    L[:rest] += outL[LOOP_N:]
    R[:rest] += outR[LOOP_N:]
    L = highpass(lowpass(L, 16000, order=2), 30)
    R = highpass(lowpass(R, 16000, order=2), 30)
    st = np.stack([L, R], axis=1)
    st -= st.mean(axis=0)
    st = np.tanh(st * 1.1 / np.abs(st).max())
    st /= np.abs(st).max()
    # match the previous version's loudness without adding distortion
    target = 10 ** (-14.17 / 20)
    gain = min(0.89, target / np.sqrt(np.mean(st ** 2)))
    return st * gain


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
