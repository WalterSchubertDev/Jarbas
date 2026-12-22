from functools import lru_cache
from pathlib import Path
from threading import Lock

import numpy as np
from scipy import signal
from scipy.io import wavfile

ROOT = Path(__file__).resolve().parent
DEMO = "Boa noite. Aqui é o Jarbas. Sistemas ligados. Vamos fazer um pouco de música?"
# frequência, intervalos em semitons, mistura processada, bandas
PRESETS = {
    "Disco": (110, (0, 7, 12, 15), 88, 24),
    "Neon": (147, (0, 4, 7, 11), 93, 28),
    "Subsolo": (73, (0, 0.12, 12), 80, 20),
    "Circuito": (123, (0, 12), 100, 16),
    "Original": (110, (0,), 0, 24),
}


@lru_cache(maxsize=1)
def engine():
    from piper_tts import PiperVoice
    return PiperVoice.load(str(ROOT / "models/pt_BR-faber-medium.onnx"))


_synthesis = Lock()


@lru_cache(maxsize=1)
def speech(text):
    with _synthesis:
        voice = engine()
        chunks = [c.audio_float_array for c in voice.synthesize(text)]
    if not chunks:
        raise ValueError("Digite uma frase com palavras.")
    return voice.config.sample_rate, np.concatenate(chunks).astype(float)


def rms(x):
    return np.sqrt(np.mean(x*x)) + 1e-9


@lru_cache(maxsize=8)
def filters(rate,bands):
    smooth = signal.butter(2, 42, fs=rate, output="sos")
    edges = np.geomspace(75, min(8500, rate*.46), bands+1)
    return smooth, [signal.butter(2,[lo,hi],"bandpass",fs=rate,output="sos")
                    for lo,hi in zip(edges,edges[1:])]


def render(x, rate, preset, mix=None, hz=None):
    freq, notes, wet, bands = PRESETS[preset]
    amount = (wet if mix is None else mix) / 100
    if not amount:
        return x.astype(np.float32)
    t = np.arange(len(x)) / rate
    carrier = sum(2 * ((t * (hz or freq) * 2**(n/12)) % 1) - 1 for n in notes)
    # Ruído ajuda a articular S, F e outras consoantes sem tom definido.
    carrier += np.random.default_rng(42).normal(0, .085, len(t))
    smooth,bank = filters(rate,bands)
    out = np.zeros_like(t)
    for filt in bank:
        mod = signal.sosfilt(filt, x)
        env = signal.sosfilt(smooth, abs(mod))
        tone = signal.sosfilt(filt, carrier)
        out += env * tone / rms(tone)
    out = out * rms(x) / rms(out)
    y = (1-amount)*x + amount*out
    y = np.tanh(y*1.5)
    return (y * min(.94/(np.max(abs(y))+1e-9), .12/rms(y))).astype(np.float32)


def save(path, rate, audio):
    wavfile.write(path, rate, (np.clip(audio, -1, 1)*32767).astype("<i2"))


if __name__ == "__main__":
    dest = ROOT / "amostras"
    dest.mkdir(exist_ok=True)
    sr, raw = speech(DEMO)
    for name in PRESETS:
        save(dest / f"{name}.wav", sr, render(raw, sr, name))
        print(name, flush=True)
