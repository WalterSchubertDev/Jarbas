"""Validação de fala local com Silero VAD v6.2, mono, 16 kHz."""
from collections import deque
from functools import lru_cache

import numpy as np
import onnxruntime as ort

from voz import ROOT


@lru_cache(maxsize=1)
def vad_model():
    path = ROOT/"models/silero_vad.onnx"
    if not path.is_file():
        raise FileNotFoundError("Falta o detector de fala Silero. Execute instalar.ps1.")
    options = ort.SessionOptions()
    options.inter_op_num_threads = options.intra_op_num_threads = 1
    return ort.InferenceSession(str(path),sess_options=options,providers=["CPUExecutionProvider"])


class SpeechGate:
    """Compartilha só o modelo. Estado e amostras pertencem a uma captura."""
    def __init__(self):
        self.model = vad_model()
        self.rate = np.array(16000,dtype=np.int64)
        self.state = np.zeros((2,1,128),dtype=np.float32)
        self.samples = np.zeros(64,dtype=np.float32)
        self.confidence = 0.
        self.recent = deque(maxlen=6)
        self.age = 100

    def feed(self, block):
        # Microfone de 30 ms -> janelas de 32 ms com 64 amostras de contexto.
        audio = np.frombuffer(block,"<i2").astype("f")/32768
        self.samples = np.concatenate((self.samples,audio))
        self.age += 1
        if len(self.samples)>=576:
            output,self.state = self.model.run(None,dict(input=self.samples[None,:576],
                                                          state=self.state,sr=self.rate))
            self.samples = self.samples[512:]
            self.confidence = float(output[0,0])
            self.recent.append(self.confidence>=.65)
            if sum(self.recent)>=3:
                self.age = 0
        return self.confidence

    @property
    def speaking(self):
        return self.age<=2

    @property
    def heard(self):
        # O reconhecimento do nome pode chegar depois do fim da palavra.
        return self.age<=42
