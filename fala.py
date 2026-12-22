"""Síntese antecipada, sem liberar som de comandos ainda não validados."""
from concurrent.futures import Future
from functools import lru_cache
import json
import re
from threading import Thread, Event
from time import monotonic

from comandos import RESPONSES
from voz import PRESETS, render, speech


FIXED = frozenset(RESPONSES.values()) | {"Estou aqui.", "À disposição.", "Confira o resultado no organizador."}


@lru_cache(maxsize=24)
def fixed_clip(text,params):
    rate,raw = speech(text)
    return rate,render(raw,rate,*params)


def warm_voice(closed):
    hz,_,mix,_ = PRESETS["Subsolo"]
    for text in (RESPONSES["pause"],RESPONSES["wake"],RESPONSES["hide"],RESPONSES["show"]):
        if closed.is_set():
            break
        fixed_clip(text,("Subsolo",mix,hz))


def sections(text):
    """Quebra em pausas naturais, preservando números e abreviações comuns."""
    start = 0
    for end in re.finditer(r'(?<=[.!?…])\s+|\n+|(?<=[,;])\s+',text):
        part = text[start:end.start()].strip()
        if not part or re.search(r"\b(?:Sr|Sra|Dr|Dra|Prof|Av|Ex|etc)\.$",part,re.I):
            continue
        if part.endswith((",", ";")) and len(part)<130:
            continue
        if len(part)<14 and "\n" not in end.group():
            continue
        yield part
        start = end.end()
    if text[start:].strip():
        yield text[start:].strip()


def preview_text(buffer, structured):
    if not structured:
        return buffer
    from gemini import no_speech
    # Só aceite a fala depois dos campos de roteamento. JSON fragmentado,
    # escapes incompletos ou outra ordem apenas adiam a síntese.
    for match in re.finditer(r',\s*"resposta"\s*:\s*"',buffer):
        try:
            head = json.loads(buffer[:match.start()]+"}")
            if (head.get("acao")!="nenhuma" or head.get("controle")!="nenhum"
                    or head.get("buscar")!="" or no_speech(head.get("pedido"))):
                return ""
            suffix = buffer[match.end()-1:]
            try:
                text,_ = json.JSONDecoder().raw_decode(suffix)
            except ValueError:
                text = json.loads(suffix+'"')
            return text
        except ValueError:
            continue
    return ""


class Narration:
    def __init__(self,params,cancel,trace):
        self.params = params
        self.cancel = cancel
        self.trace = trace
        self.preview = None
        self.stopped = Event()

    def clip(self,text):
        voice = self.params[0]
        start = monotonic()
        if voice=="Clássica":
            from classica import classic
            rate,audio = classic(text)
            split = monotonic()
        elif text in FIXED:
            rate,audio = fixed_clip(text,self.params)
            split = monotonic()
        else:
            rate,raw = speech(text)
            split = monotonic()
            if self.cancel.is_set():
                raise InterruptedError()
            audio = render(raw,rate,*self.params)
        return rate,audio,split-start,monotonic()-split

    def anticipate(self,buffer,structured):
        if self.preview or self.cancel.is_set():
            return
        from gemini import internal_reply, spoken_text
        text = spoken_text(preview_text(buffer,structured))
        parts = sections(text)
        first = next(parts,None)
        if not first or not next(parts,None) or internal_reply(first):
            return
        job = Future()
        self.preview = first,job
        def prepare():
            try:
                job.set_result(self.clip(first))
            except Exception as exc:
                job.set_exception(exc)
        Thread(target=prepare,daemon=True).start()

    def first(self,text):
        parts = iter([text]) if text in FIXED else sections(text)
        first = next(parts)
        if self.preview and self.preview[0]==first:
            result = self.preview[1].result()
        else:
            result = self.clip(first)
        rate,audio,tts,effect = result
        self.trace.times["Síntese inicial"] = tts
        self.trace.times["Vocoder inicial"] = effect
        return rate,audio,parts

    def feed(self,player,parts):
        player.finished = False
        def produce():
            try:
                for part in parts:
                    while len(player.pending)>=2 and not self.stopped.wait(.025):
                        if self.cancel.is_set():
                            return
                    if self.cancel.is_set() or self.stopped.is_set():
                        return
                    rate,clip,_,_ = self.clip(part)
                    if rate!=player.rate:
                        raise ValueError("A taxa de áudio mudou durante a reprodução.")
                    player.pending.append(clip)
            except Exception as exc:
                player.error = exc
            finally:
                player.finished = True
        Thread(target=produce,daemon=True).start()
