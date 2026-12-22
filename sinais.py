"""Toques curtos de escuta, gerados localmente e sem bloquear o microfone."""
from functools import lru_cache
from io import BytesIO
from threading import Thread, Lock
from collections import deque
import wave
import winsound

import numpy as np
import sounddevice as sd


@lru_cache(maxsize=2)
def tone(opening, rate=48000):
    notes = (659,988) if opening else (784,523)
    samples = np.zeros(round(rate*.235))
    for index,hz in enumerate(notes):
        start = index*round(.073*rate)
        t = np.arange(len(samples)-start)/rate
        envelope = np.minimum(t/.004,1)*np.exp(-t*12)*np.minimum((t[-1]-t)/.028,1)
        phase = 2*np.pi*hz*t
        samples[start:] += .40*envelope*(np.sin(phase)+.12*np.sin(2*phase))
    data = BytesIO()
    with wave.open(data,"wb") as wav:
        wav.setparams((1,2,rate,0,"NONE","not compressed"))
        wav.writeframes((samples*32767).astype("<i2").tobytes())
    return data.getvalue()


def _play(opening, failed=None):
    data = tone(opening)
    try:
        with wave.open(BytesIO(data)) as wav, sd.RawOutputStream(
                samplerate=wav.getframerate(),channels=1,dtype="int16",latency="low") as stream:
            stream.write(wav.readframes(wav.getnframes()))
    except (sd.PortAudioError, ValueError, OSError, RuntimeError):
        try:
            winsound.PlaySound(data,winsound.SND_MEMORY | winsound.SND_NODEFAULT)
        except RuntimeError:
            if failed:
                failed()


def outputs():
    devices = {"Padrão do Windows": None}
    for host in sd.query_hostapis():
        if host["name"] == "Windows WASAPI":
            for index in host["devices"]:
                info = sd.query_devices(index)
                if info["max_output_channels"]:
                    devices[info["name"]] = index
    return devices


class CuePlayer:
    """Mantém a saída pronta enquanto o assistente aguarda a palavra."""
    def __init__(self, failed=None):
        self.failed = failed
        self.stream = None
        self.device = None
        self.lock = Lock()
        self.pending = deque(maxlen=1)
        self.current = np.empty(0)

    def output(self, out, frames, timing, flags):
        if self.pending:
            self.current = self.pending.popleft()
        out.fill(0)
        n = min(frames,len(self.current))
        if n:
            out[:n] = self.current[:n,None]
            self.current = self.current[n:]

    def close(self):
        with self.lock:
            self._release()

    def _release(self):
        if self.stream is not None:
            try:
                self.stream.close()
            except sd.PortAudioError:
                pass
            self.stream = None
        self.pending.clear()
        self.current = np.empty(0)

    def _open(self, device):
        info = sd.query_devices(device,"output")
        rate = int(info["default_samplerate"])
        self.clips = {}
        for opening in (True,False):
            with wave.open(BytesIO(tone(opening,rate))) as wav:
                raw = wav.readframes(wav.getnframes())
            self.clips[opening] = np.frombuffer(raw,"<i2").astype("f")/32768
        self.stream = sd.OutputStream(device=device,samplerate=rate,latency=.02,
            channels=min(2,info["max_output_channels"]),dtype="float32",callback=self.output)
        self.stream.start()

    def prepare(self):
        with self.lock:
            try:
                if self.stream is not None and self.stream.active:
                    return True
            except sd.PortAudioError:
                pass
            self._release()
            devices = [self.device]
            if self.device is None:
                devices = [h["default_output_device"] for h in sd.query_hostapis()
                           if h["name"]=="Windows WASAPI" and h["default_output_device"]>=0]
                # O mapeador do Windows pode continuar disponível mesmo se o
                # dispositivo anunciado como padrão estiver ocupado.
                devices.extend(d["index"] for d in sd.query_devices()
                               if d["name"].startswith("Microsoft Sound Mapper") and d["max_output_channels"])
                devices.append(None)
            for device in devices:
                try:
                    self._open(device)
                    return True
                except (sd.PortAudioError, ValueError, OSError, RuntimeError):
                    self._release()
            return False

    def play(self,opening):
        if self.prepare():
            self.pending.append(self.clips[opening])
        else:
            Thread(target=_play,args=(opening,self.failed),daemon=True).start()
