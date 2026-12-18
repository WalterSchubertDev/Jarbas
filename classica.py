"""Síntese por formantes, mono PCM, sem usar o dispositivo de som do eSpeak."""
import ctypes as c
from functools import lru_cache
from pathlib import Path
from threading import Lock

import espeakng_loader
import numpy as np

_lock = Lock()
Callback = c.CFUNCTYPE(c.c_int, c.c_void_p, c.c_int, c.c_void_p)


@lru_cache(maxsize=1)
def _engine():
    lib = c.CDLL(espeakng_loader.get_library_path())
    path = str(Path(espeakng_loader.get_data_path()).parent).encode()
    rate = lib.espeak_Initialize(2, 0, path, 0x8000)  # AUDIO_OUTPUT_SYNCHRONOUS
    if rate <= 0 or lib.espeak_SetVoiceByName(b"pt-br"):
        raise RuntimeError("Voz brasileira do eSpeak indisponível.")
    for param, value in [(1, 145), (3, 36), (4, 7)]:  # velocidade, altura, variação
        lib.espeak_SetParameter(param, value, 0)
    lib.espeak_Synth.argtypes = [c.c_char_p, c.c_size_t, c.c_uint, c.c_int,
                                 c.c_uint, c.c_uint, c.c_void_p, c.c_void_p]
    return lib, rate


def classic(text):
    data = text.encode("utf-8")
    chunks = []

    @Callback
    def collect(ptr, count, events):
        if ptr and count > 0:
            chunks.append(c.string_at(ptr, count * 2))
        return 0

    with _lock:
        lib, rate = _engine()
        lib.espeak_SetSynthCallback(collect)
        try:
            result = lib.espeak_Synth(data, len(data)+1, 0, 1, 0, 1, None, None)
        finally:
            lib.espeak_SetSynthCallback(None)
    if result or not chunks:
        raise ValueError("Não foi possível sintetizar a frase.")
    return rate, np.frombuffer(b"".join(chunks), "<i2").astype("f") / 32768
