"""Comparação local da pronúncia com três exemplos do usuário."""
from collections import deque
from pathlib import Path
from zipfile import BadZipFile

import numpy as np
from scipy.fft import dct

PROFILE = Path(__file__).resolve().parent / "dados" / "chamado.npz"
WINDOW = np.hanning(480)
FREQ = np.fft.rfftfreq(512, 1/16000)
EDGES = np.geomspace(800, 8200, 28) - 700
BANK = np.array([np.maximum(0, np.minimum((FREQ-a)/(b-a), (c-FREQ)/(c-b)))
                 for a,b,c in zip(EDGES,EDGES[1:],EDGES[2:])])


def features(block):
    x = np.frombuffer(block, "<i2").astype(float)
    level = np.sqrt(np.mean(x*x))
    power = abs(np.fft.rfft(WINDOW * np.diff(x, prepend=x[0]), 512))**2
    mel = BANK @ power
    vector = dct(np.log(mel + max(1,mel.max()*1e-5)),norm="ortho")[1:15]
    vector[:2] *= .5
    return level, vector / max(1e-6,np.linalg.norm(vector))


def distance(pattern, sample):
    # Alinhamento temporal com variação limitada na velocidade da fala.
    costs = np.maximum(0, 1 - pattern @ sample.T)
    prev = np.arange(len(sample)+1)*.65
    for row in costs:
        step = row + np.minimum(prev[:-1],prev[1:]+.12)
        step[1:] = np.minimum(step[1:],step[:-1]+row[1:]+.12)
        prev = np.r_[prev[0]+.65,step]
    return prev[-1]/max(len(pattern),len(sample))


def extract(frames):
    levels = np.array([a for a,_ in frames])
    if not len(levels) or levels.max() < 65:
        raise ValueError("Sinal baixo. Aproxime-se do microfone e tente novamente.")
    idx = np.flatnonzero(levels > max(30,levels.max()*.085))
    lo, hi = max(0,idx[0]-2), min(len(levels),idx[-1]+3)
    if not 10 <= hi-lo <= 44:
        raise ValueError("Diga apenas Jarbas, uma vez por etapa.")
    return np.array([v for _,v in frames[lo:hi]])


def calibrate(blocks, status, path=PROFILE):
    samples = []
    for n in range(3):
        status(f"Calibração {n+1}/3 • prepare-se em silêncio…")
        noise = [features(b)[0] for _,b in zip(range(23),blocks)]
        if len(noise)<23:
            return
        threshold = max(60, np.median(noise)*3)
        status(f"Calibração {n+1}/3 • diga “Jarbas” agora, uma vez.")
        frames = deque(maxlen=5)
        spoken = []
        quiet = 0
        for _,block in zip(range(200),blocks):
            volume, vector = features(block)
            if not spoken:
                frames.append((volume,vector))
                if volume < threshold:
                    continue
                spoken = list(frames)
            else:
                spoken.append((volume,vector))
            quiet = quiet+1 if volume < threshold else 0
            if quiet >= 13 or len(spoken)>=60:
                break
        else:
            return "Calibração incompleta. Confira o microfone e tente novamente."
        try:
            samples.append(extract(spoken))
        except ValueError as exc:
            return str(exc)
    if max(distance(samples[i],samples[j]) for i,j in ((0,1),(1,2),(0,2))) > .40:
        return "As três pronúncias ficaram muito diferentes. Repita em um local silencioso."
    path.parent.mkdir(exist_ok=True)
    temp = path.with_suffix(".tmp.npz")
    np.savez_compressed(temp,*samples)
    temp.replace(path)
    return "Calibração salva neste PC. Use Testar microfone para conferir."


class Matcher:
    def __init__(self, path=PROFILE):
        self.samples = []
        self.frames = deque(maxlen=60)
        self.count = 0
        try:
            with np.load(path,allow_pickle=False) as f:
                samples = [f[f"arr_{i}"] for i in range(3)]
            if all(s.ndim==2 and s.shape[1]==14 and 10<=len(s)<=44 for s in samples):
                self.samples = samples
        except (OSError,ValueError,KeyError,BadZipFile,EOFError):
            pass

    def accept(self,block):
        if not self.samples:
            return False
        self.frames.append(features(block))
        self.count += 1
        if self.count%3 or len(self.frames)<10:
            return False
        frames = list(self.frames)
        if max(a for a,_ in frames[-10:]) < 60:
            return False
        vectors = np.array([v for _,v in frames])
        scores = []
        for sample in self.samples:
            scores.append(min(distance(sample,vectors[-round(len(sample)*ratio):])
                              for ratio in (.8,1,1.2)))
        return sorted(scores)[1] < .235
