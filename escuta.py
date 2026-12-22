"""Escuta local em blocos PCM mono de 30 ms. Nenhum arquivo de microfone."""
from collections import deque
from functools import lru_cache
from time import monotonic
import json
from scipy.signal import resample_poly

import numpy as np
import sounddevice as sd
import webrtcvad
from vosk import KaldiRecognizer, Model, SetLogLevel

from voz import ROOT
from chamado import Matcher, calibrate, features, distance, extract
from fala_detectada import SpeechGate

RATE = 16000
BLOCK = 480
WAKE_STATUS = "Estou ouvindo • reconheci Jarbas"
TIMEOUT_STATUS = "Conversa encerrada • aguardando Jarbas"
MODEL = ROOT / "models/vosk-model-small-pt-0.3"


@lru_cache(maxsize=1)
def model():
    SetLogLevel(-1)
    if not MODEL.is_dir():
        raise FileNotFoundError("Modelo de ativação ausente. Execute instalar.ps1.")
    return Model(str(MODEL))


def calls_jarbas(text):
    words = text.lower().removeprefix("[unk] ").split()
    if words and words[0] in {"ei", "oi", "olá", "ô", "hey"}:
        words = words[1:]
    return bool(words) and words[0] in {"jarbas","jarbar"}


@lru_cache(maxsize=1)
def jarbar_reference():
    # O vocabulário português do Vosk não contém Jarbar. Confira a pronúncia
    # inteira com uma referência sintética local antes de aceitar o sufixo.
    from voz import speech
    rate, audio = speech("Jarbar")
    pcm = (resample_poly(audio,RATE,rate)*30000).astype("<i2")
    return extract([features(b) for b in pcm[:len(pcm)//BLOCK*BLOCK].reshape(-1,BLOCK)])


class Detector:
    def __init__(self):
        # Os distratores reduzem ativações por palavras de som parecido.
        vocabulary = ["jarbas", "[unk]", "já basta", "barbas", "jardim", "já vai",
                      "já vamos", "casa", "água", "jogos", "chaves", "janeiro",
                      "jogador", "faz", "mais", "você", "que", "vamos", "dia",
                      "horas", "oi", "bom", "uma", "está", "me", "eu", "o", "a",
                      "os", "de", "e", "ei", "olá", "já", "basta", "jarra", "jardas", "já bar"]
        self.rec = KaldiRecognizer(model(), RATE, json.dumps(vocabulary, ensure_ascii=False))
        self.count = 0
        self.hits = 0
        self.lead = deque(maxlen=10)
        self.active = 0
        self.matcher = Matcher()
        self.last_text = ""
        self.peak = 0
        self.onset = []
        self.alias_match = None

    def called(self,text):
        if calls_jarbas(text):
            return True
        words = text.removeprefix("[unk] ").split()
        if words and words[0] in {"ei","oi","olá","já"}:
            words = words[1:]
        if words[:1]!=["bar"]:
            return False
        if self.alias_match is None:
            try:
                ref = jarbar_reference()
                vectors = np.array([features(b)[1] for b in self.onset])
                self.alias_match = any(
                    distance(ref,vectors[end-width:end]) < .29
                    for ratio in (1,.85,1.15,.72) for width in [round(len(ref)*ratio)]
                    for end in range(width,len(vectors)+1,2))
            except (ValueError,RuntimeError,OSError,ImportError):
                self.alias_match = False
        return self.alias_match

    def boost(self, block):
        samples = np.frombuffer(block, "<i2").astype("f")
        self.peak = max(self.peak*.975, float(np.max(np.abs(samples))))
        gain = min(8., 9000 / max(1,self.peak))
        if gain <= 1:
            return block
        return (samples*gain).astype("<i2").tobytes()

    def accept(self, block, talking):
        if self.matcher.accept(block):
            return True
        block = self.boost(block)
        # Em silêncio, só o VAD fica ativo. Recupere as primeiras consoantes.
        if not self.active:
            if not talking:
                self.lead.append(block)
                return False
            self.onset = list(self.lead)
            self.alias_match = None
            for frame in self.lead:
                self.rec.AcceptWaveform(frame)
            self.lead.clear()
        self.active = 40 if talking else self.active - 1
        if len(self.onset)<55:
            self.onset.append(block)
        hit = self.decode(block)
        if not self.active:
            final = json.loads(self.rec.FinalResult()).get("text","")
            if final:
                self.last_text = final
                hit = hit or self.called(final)
            # Um nome isolado às vezes não chega a formar uma palavra no Vosk.
            # Exija correspondência acústica mais estrita que a do sufixo "bar".
            if not hit and self.last_text in ("","vai","já","bar","[unk]") and self.count<85:
                try:
                    sample = extract([features(b) for b in self.onset])
                    hit = distance(jarbar_reference(),sample)<.19
                except (ValueError,RuntimeError,OSError,ImportError):
                    pass
            self.rec.Reset()
            self.hits = self.count = 0
        return hit

    def decode(self, block):
        self.count += 1
        end = self.rec.AcceptWaveform(block)
        if end:
            text = json.loads(self.rec.Result())["text"]
            self.count = 0
        elif self.count % 3 == 0:
            text = json.loads(self.rec.PartialResult())["partial"]
        else:
            return False
        if self.count >= 500:
            self.rec.Reset()
            self.hits = self.count = 0
        if text:
            self.last_text = text
        self.hits = self.hits + 1 if self.called(text) else 0
        return self.hits >= 3 or (end and self.hits > 0)


def silence_limit(spoken, hesitant):
    """Blocos de 30 ms desde a última fala detectada pelo VAD."""
    if hesitant or spoken >= 140:
        return 26
    return 13 if spoken <= 40 else 18


def capture(blocks, detector, status, follow=False, optional_wake=None, endpoint=None, gate=None):
    """Retorna áudio após ativação ou None em cancelamento/silêncio."""
    vad = webrtcvad.Vad(1 if detector else 2)
    gate = gate or SpeechGate()
    before = deque(maxlen=42)
    recording = detector is None
    frames = []
    quiet = elapsed = spoken = 0
    waiting_voice = deque(maxlen=10)
    cue_until = 0
    hesitant = False
    status("Escuta contínua • diga “modo espera” para terminar" if follow=="continuous" else
           "Conversa ativa • fale sem chamar Jarbas" if follow else
           "Fale agora…" if recording else "À escuta • diga “Jarbas” e faça seu pedido")
    for block in blocks:
        raw = vad.is_speech(block, RATE)
        probability = gate.feed(block)
        talking = probability>=.65 or (raw and probability>=.30)
        if not recording:
            before.append(block)
            # O Vosk precisa do ataque da primeira sílaba. Valide com o Silero
            # só depois do reconhecimento, sem atrasar a entrada do detector.
            if not detector.accept(block, raw) or not gate.heard:
                continue
            # Recupera o nome e o começo do pedido já falado durante a detecção.
            frames = list(before)
            recording = True
            status(WAKE_STATUS)
            cue_until = 10
            continue
        # Na conversa aberta, dizer o nome é opcional. Só procure no início
        # do pedido, sem exigir a palavra para começar a gravar.
        if optional_wake is not None and optional_wake.accept(block, raw) and gate.heard:
            optional_wake = None
            status(WAKE_STATUS)
            quiet = spoken = 0
            cue_until = (elapsed if frames else 0) + 10
            if not frames:
                frames = list(before)
                frames.append(block)
                elapsed = 0
                continue
        if follow and not frames:
            elapsed += 1
            waiting_voice.append(talking)
            if sum(waiting_voice)<6 or not gate.speaking:
                before.append(block)
                if elapsed >= 500 and follow != "continuous":
                    status(TIMEOUT_STATUS)
                    return None
                continue
            spoken = sum(waiting_voice)-1
            frames = list(before)[-16:]
            if follow == "continuous":
                status("Estou ouvindo • conversa contínua")
            elapsed = 0
        frames.append(block)
        elapsed += 1
        if elapsed >= 65:
            optional_wake = None
        # Preserve as primeiras amostras, mas o toque de ativação não conta como fala.
        if talking and elapsed > cue_until and (gate.speaking or spoken):
            if spoken and quiet >= 8:
                hesitant = True
            quiet = 0
            spoken += 1
        else:
            quiet += 1

        # Aguarda mais tempo quando houve apenas o chamado.
        if not cue_until and spoken < 6 and elapsed >= 200:
            return None
        if ((spoken >= 6 and quiet >= silence_limit(spoken,hesitant))
                or (cue_until and quiet >= 72) or elapsed >= 1200):
            if not cue_until and spoken < 6:
                return None
            if endpoint:
                endpoint(monotonic(),quiet*BLOCK/RATE)
            if quiet > 6:
                frames = frames[:-(quiet - 6)]
            return np.frombuffer(b"".join(frames), "<i2").astype("f") / 32768
    return None


def inputs():
    devices = {"Padrão do Windows": None}
    hosts = sd.query_hostapis()
    for i, info in enumerate(sd.query_devices()):
        if info["max_input_channels"]:
            label = f"{info['name']} • {hosts[info['hostapi']]['name']}"
            if label in devices:
                label += f" ({i})"
            devices[label] = i
    return devices


def open_input(device):
    info = sd.query_devices(device, "input")
    native = int(info["default_samplerate"])
    formats = [(RATE, 1), (native, 1), (native, min(2,info["max_input_channels"]))]
    for rate, channels in dict.fromkeys(formats):
        try:
            size = round(rate * .03)
            stream = sd.RawInputStream(device=device, samplerate=rate, channels=channels,
                                       dtype="int16", blocksize=size)
            return stream, size, channels
        except sd.PortAudioError as exc:
            failure = exc
    raise failure


def convert(block, size, channels):
    if size == BLOCK and channels == 1:
        return bytes(block)
    samples = np.frombuffer(block, "<i2").reshape(-1, channels).mean(axis=1)
    samples = resample_poly(samples, BLOCK, size)
    return np.clip(samples, -32768, 32767).astype("<i2").tobytes()


class VoiceMeter:
    """Filtro visual independente do reconhecimento e da gravação."""
    def __init__(self):
        self.vad = webrtcvad.Vad(3)
        self.recent = deque(maxlen=6)
        self.peak = 0

    def sample(self, block):
        samples = np.frombuffer(block, "<i2").astype("i")
        peak = int(np.abs(samples).max())
        self.peak = max(self.peak, peak)
        self.recent.append(self.vad.is_speech(block, RATE) and peak >= 120)

    def read(self):
        peak, self.peak = self.peak, 0
        return peak, sum(self.recent) >= 4


def listen(stop, status, automatic=True, follow=False, device=None, meter=None, test=False, train=False, endpoint=None):
    detector = Detector() if not train and (automatic or test) else None
    optional_wake = Detector() if follow and detector is None and not train else None
    if stop.is_set():
        return None
    gate = None if train or test else SpeechGate()
    stream, size, channels = open_input(device)
    with stream:
        def blocks():
            count = 0
            indicator = VoiceMeter() if meter else None
            while not stop.is_set():
                # Alguns drivers deixam de produzir blocos após suspensão ou reconexão USB.
                deadline = monotonic() + 2
                while stream.read_available < size:
                    if stop.wait(.01):
                        return
                    if monotonic() >= deadline:
                        raise sd.PortAudioError("Sem dados do microfone por dois segundos")
                raw, overflow = stream.read(size)
                if stop.is_set():
                    return
                block = convert(raw, size, channels)
                count += 1
                if indicator:
                    indicator.sample(block)
                    if count % 3 == 0:
                        peak,voice = indicator.read()
                        meter((peak,voice and (gate is None or gate.speaking)))
                if overflow and count % 33 == 0:
                    status("Microfone sobrecarregado • verifique a carga do computador")
                yield block
        if train:
            return calibrate(blocks(),status)
        if not test:
            return capture(blocks(), detector, status, follow, optional_wake,endpoint,gate)
        status("Teste local • diga “Jarbas” e aguarde até 8 segundos.")
        vad = webrtcvad.Vad(1)
        speech_frames = 0
        for i, block in enumerate(blocks()):
            talking = vad.is_speech(block, RATE)
            speech_frames += int(talking)
            if detector.accept(block, talking):
                status(WAKE_STATUS)
                return "Microfone OK • reconheci “Jarbas”. Teste encerrado."
            if i >= 266:
                break
        if speech_frames >= 5:
            guess = detector.last_text.replace("[unk]","").strip()
            detail = f"Última hipótese local: “{guess[:50]}”." if guess else "Sem hipótese de palavra."
            return f"Detectei fala. {detail} Use Calibrar Jarbas."
        return "Não detectei fala. Confira a entrada escolhida, o volume e o botão de mute."
