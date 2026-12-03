"""Genera los efectos de sonido sincronizados con la animación y los mezcla con la música.

Los momentos de cada sonido salen de window.SFX (render.mjs los guarda en <video>.sfx.json).
Los efectos se sintetizan acá mismo (sin bancos de sonido externos), sutiles y cortos.

Uso: python3 audio.py video.mp4 musica.mp3 [inicio_musica_seg] [salida.mp4]
"""
import json
import subprocess
import sys

import numpy as np
from scipy.signal import butter, sosfilt

SR = 48000
SFX_GAIN = 0.6  # volumen general de los efectos (~ -4,4 dB)
rng = np.random.default_rng(7)


def env(n, attack, decay):
    t = np.arange(n) / SR
    a = np.clip(t / max(attack, 1e-4), 0, 1)
    return a * np.exp(-np.maximum(t - attack, 0) / decay)


def bp(x, lo, hi):
    return sosfilt(butter(2, [lo, hi], 'band', fs=SR, output='sos'), x)


def hp(x, f):
    return sosfilt(butter(2, f, 'high', fs=SR, output='sos'), x)


def pop(v=0.7):
    n = int(0.16 * SR); t = np.arange(n) / SR
    f = 420 * np.exp(-t * 18) + 180
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.002, 0.05)
    click = hp(rng.standard_normal(n), 3000) * env(n, 0.0005, 0.004) * 0.25
    return (s + click) * 0.32 * v


def tone(freqs, dur, decay, gain):
    n = int(dur * SR); t = np.arange(n) / SR
    s = sum(np.sin(2 * np.pi * f * t) * a for f, a in freqs)
    return s * env(n, 0.003, decay) * gain


def notif():
    a = tone([(1318.5, 1), (2637, .2)], 0.35, 0.12, 0.16)
    b = tone([(1760, 1), (3520, .2)], 0.5, 0.18, 0.16)
    out = np.zeros(int(0.6 * SR)); out[:len(a)] += a
    o = int(0.09 * SR); out[o:o + len(b)] += b
    return out


def recv():
    a = tone([(987.8, 1), (1975.5, .25)], 0.3, 0.09, 0.15)
    b = tone([(1318.5, 1), (2637, .25)], 0.45, 0.15, 0.15)
    out = np.zeros(int(0.55 * SR)); out[:len(a)] += a
    o = int(0.075 * SR); out[o:o + len(b)] += b
    return out


def sent():
    n = int(0.14 * SR); t = np.arange(n) / SR
    f = 500 + 900 * (t / t[-1])
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.004, 0.035)
    sw = bp(rng.standard_normal(n), 1500, 6000) * env(n, 0.03, 0.04) * 0.08
    return (s * 0.2 + sw * 1.4)


def key():
    n = int(0.03 * SR)
    s = bp(rng.standard_normal(n), 1800, 7000) * env(n, 0.0005, 0.006)
    return s * rng.uniform(0.09, 0.13)


def whoosh(dur=0.5, gain=0.22):
    n = int(dur * SR); t = np.arange(n) / SR; x = rng.standard_normal(n)
    out = np.zeros(n); blk = 512
    centers = 400 * (12 ** np.sin(np.pi * t / dur))  # sube y baja
    for i in range(0, n, blk):
        c = centers[i]
        out[i:i + blk] = bp(x[max(0, i - 2048):i + blk], c * 0.6, min(c * 1.6, SR / 2 - 100))[-len(out[i:i + blk]):]
    shape = np.sin(np.pi * t / dur) ** 2
    return out * shape * gain


def hit():
    n = int(1.4 * SR); t = np.arange(n) / SR
    boom = np.sin(2 * np.pi * (55 + 40 * np.exp(-t * 12)) * t) * env(n, 0.004, 0.35) * 0.35
    shimmer = hp(rng.standard_normal(n), 6000) * env(n, 0.01, 0.4) * 0.03
    bell = tone([(1567.98, 1), (2349.3, .5), (3135.96, .25)], 1.4, 0.5, 0.06)
    return boom + shimmer + bell


GEN = {'pop': pop, 'notif': notif, 'recv': recv, 'sent': sent, 'key': key,
       'whoosh': whoosh, 'swish': lambda: whoosh(0.35, 0.12), 'hit': hit}


def main():
    video, music = sys.argv[1], sys.argv[2]
    start = float(sys.argv[3]) if len(sys.argv) > 3 else 0.0
    out = sys.argv[4] if len(sys.argv) > 4 else video.replace('.mp4', '-audio.mp4')
    meta = json.load(open(video.replace('.mp4', '.sfx.json')))
    dur = meta['duration']
    track = np.zeros(int((dur + 2) * SR))
    for e in meta['sfx']:
        s = GEN[e['type']](e['v']) if 'v' in e and e['type'] == 'pop' else GEN[e['type']]()
        i = int(e['t'] * SR)
        if i < 0: s, i = s[-i:], 0
        track[i:i + len(s)] += s[:len(track) - i]
    track = track[:int(dur * SR)] * SFX_GAIN
    st = np.stack([track, track], 1)
    sfx_wav = video.replace('.mp4', '.sfx.wav')
    import wave
    with wave.open(sfx_wav, 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(st, -1, 1) * 32767).astype('<i2').tobytes())
    fade_out = dur - 1.6
    flt = (f"[1:a]atrim=start={start}:duration={dur},asetpts=PTS-STARTPTS,aresample={SR},"
           f"volume=0.42,afade=t=in:d=0.25,afade=t=out:st={fade_out}:d=1.6[m];"
           f"[2:a]aresample={SR}[s];"
           f"[m][s]amix=inputs=2:normalize=0,alimiter=limit=0.95,loudnorm=I=-14:TP=-1.5:LRA=9[a]")
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', video, '-i', music, '-i', sfx_wav,
                    '-filter_complex', flt, '-map', '0:v', '-map', '[a]', '-c:v', 'copy',
                    '-c:a', 'aac', '-b:a', '192k', '-ar', str(SR), '-shortest', '-movflags', '+faststart', out], check=True)
    print('listo:', out)


if __name__ == '__main__':
    main()
