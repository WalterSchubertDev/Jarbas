"""Reprodução mono e análise do trecho que chega à saída de áudio."""
from time import monotonic
from collections import deque
import numpy as np
import sounddevice as sd


class Playback:
    def __init__(self, audio, rate):
        self.audio = np.ascontiguousarray(audio, dtype=np.float32).reshape(-1)
        self.rate = rate
        self.cursor = 0
        self.start = None
        self.first_audio = None
        self.pending = deque()
        self.finished = True
        self.error = None
        self.width = round(rate*.04)
        self.window = np.hanning(self.width)
        freqs = np.fft.rfftfreq(self.width, 1/rate)
        self.edges = np.searchsorted(freqs,np.geomspace(65,min(8000,rate/2),12))

    def output(self, out, frames, timing, flags):
        delay = timing.outputBufferDacTime - timing.currentTime
        when = monotonic() + max(0,delay)
        if self.first_audio is None:
            self.first_audio = when
        offset = 0
        out.fill(0)
        while offset < frames:
            if self.cursor >= len(self.audio):
                if not self.pending:
                    break
                self.audio = self.pending.popleft()
                self.cursor = 0
            if not self.cursor or flags.output_underflow:
                self.start = when + (offset-self.cursor)/self.rate
            n = min(frames-offset, len(self.audio)-self.cursor)
            out[offset:offset+n,0] = self.audio[self.cursor:self.cursor+n]
            self.cursor += n
            offset += n
        if self.finished and not self.pending and self.cursor >= len(self.audio):
            raise sd.CallbackStop

    def spectrum(self, now):
        silent = (0., np.zeros(11))
        start, audio = self.start, self.audio
        if start is None:
            return silent
        pos = int((now-start)*self.rate)
        if not 0 <= pos < len(audio):
            return silent
        left = pos-self.width//2
        chunk = audio[max(0,left):left+self.width]
        if len(chunk) < self.width:
            chunk = np.pad(chunk,(max(0,-left),max(0,left+self.width-len(self.audio))))
        level = float(np.sqrt(np.mean(chunk*chunk)))
        if level < .0005:
            return silent
        power = abs(np.fft.rfft(chunk*self.window)/self.width)**2
        bands = np.sqrt([power[a:b].sum() for a,b in zip(self.edges,self.edges[1:])])
        return min(1.,(level*5)**.65), np.clip(np.log1p(bands*450)/3.5,0,1)

    def play(self, cancel):
        with sd.OutputStream(samplerate=self.rate,channels=1,dtype="float32",
                             callback=self.output,blocksize=0,latency="low") as stream:
            while stream.active:
                if cancel.wait(.02):
                    stream.abort()
                    return False
        if self.error:
            raise self.error
        return not cancel.is_set()
