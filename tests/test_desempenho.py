from datetime import datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

import numpy as np
import sounddevice as sd

from agenda import Agenda
from conexoes import Services
from consultas import ReadCache
from desempenho import Trace, current
from escuta import capture
from fala import Narration, preview_text, sections
from gemini import ask, context, summary
from memoria import Memory
from reproducao import Playback


class PerformanceTests(TestCase):
    def setUp(self):
        self.store = Memory(Path(self.enterContext(TemporaryDirectory()))/"test.db")
        self.history = self.store.load()
        self.cancel = self.history.cancel = Event()
        self.trace = Trace()
        token = current.set(self.trace)
        self.addCleanup(current.reset,token)

    def test_endpoint(self):
        for speech,delay in [([True]*20,.39),([True]*60,.54),([True]*150,.78),
                             ([True]*10+[False]*9+[True]*10,.78)]:
            with self.subTest(delay=delay),patch("escuta.webrtcvad.Vad") as vad:
                vad.return_value.is_speech.side_effect = speech+[False]*90
                gate = Mock(speaking=True)
                gate.feed.return_value = .5
                data = capture([bytes(960)]*300,None,lambda _:None,endpoint=self.trace.endpoint,gate=gate)
                self.assertEqual(self.trace.times["Silêncio final"],delay)
                self.assertEqual(len(data),(len(speech)+6)*480)

    def test_call_alone_keeps_its_wait(self):
        with patch("escuta.webrtcvad.Vad") as vad:
            vad.return_value.is_speech.return_value = False
            gate = Mock(heard=True)
            gate.feed.return_value = 0.
            capture([bytes(960)]*90,Mock(),lambda _:None,endpoint=self.trace.endpoint,gate=gate)
            self.assertEqual(self.trace.times["Silêncio final"],2.16)

    def test_local_audio(self):
        for phrase in ("que horas são","meus alarmes","me acorde daqui a vinte minutos"):
            with patch("comandos.short_pause",return_value=phrase),patch("gemini.api_key",side_effect=AssertionError):
                self.assertTrue(ask(np.ones(24000),self.history))
        self.assertEqual(len(Agenda(self.store).alarms()),1)
        self.assertEqual(self.trace.calls,0)

    def test_cache_and_event(self):
        day = datetime.now().date()
        service = Services(Agenda(self.store),{})
        with patch.object(service,"google",return_value="token"),patch("conexoes.fetch",return_value={"items":[]} ) as fetch:
            service.calendar(day)
            service.calendar(day)
            self.assertEqual(fetch.call_count,1)
            self.assertEqual(self.trace.hits,1)
            service.event("Teste",datetime.now(),30)
            service.calendar(day)
            self.assertEqual(fetch.call_count,3)
            service.disconnect("Agenda")
            service.calendar(day)
            self.assertEqual(fetch.call_count,4)

    def test_cache_expiry_and_errors(self):
        cache = ReadCache()
        read = Mock(side_effect=[OSError,"A","B"])
        with patch("consultas.monotonic",return_value=0) as clock:
            with self.assertRaises(OSError):
                cache.read("Gmail","x",60,read)
            self.assertEqual(cache.read("Gmail","x",60,read),"A")
            clock.return_value = 61
            self.assertEqual(cache.read("Gmail","x",60,read),"B")

    def test_context(self):
        history = [(str(i),"texto"*400) for i in range(25)]
        history[15] = ("[Consulta externa]","privado")
        compact = context(history)
        self.assertEqual(compact[0][0],"0")
        self.assertEqual(compact[-1][0],"24")
        self.assertLessEqual(sum(len(q)+len(a) for q,a in compact),14000)
        self.assertNotIn("privado",summary(history))
        self.assertEqual(len(history),25)

    @patch("gemini.api_key",return_value="fake")
    @patch("gemini.client_for")
    def test_stream_and_queue(self,client,key):
        voice = Narration(("Subsolo",80,73),self.cancel,self.trace)
        self.history.anticipate = voice.anticipate
        first = 'A palavra "teste" tem cinco letras.'
        second = "A primeira delas é um T."
        data = json.dumps(dict(pedido="Teste",acao="nenhuma",controle="nenhum",
                               buscar="",resposta=first+" "+second))
        started = Event()
        def synth(text):
            started.set()
            return 16000,np.full(480,1 if text==first else 2,dtype="f"),.01,.01
        def chunks():
            cut = data.index("primeira")
            yield Mock(text=data[:6])
            yield Mock(text=data[6:cut])
            self.assertTrue(started.wait(1))
            yield Mock(text=data[cut:])
        client.return_value.models.generate_content_stream.return_value = chunks()
        with patch.object(voice,"clip",side_effect=synth) as clip:
            answer = ask("Teste",self.history)
            rate,audio,parts = voice.first(answer)
            player = Playback(audio,rate)
            voice.feed(player,parts)
            until = monotonic()+1
            while not player.finished and monotonic()<until:
                sleep(.005)
            self.assertEqual(clip.call_count,2)
            out = np.empty((1024,1))
            with self.assertRaises(sd.CallbackStop):
                player.output(out,len(out),SimpleNamespace(outputBufferDacTime=0,currentTime=0),
                              SimpleNamespace(output_underflow=False))
            np.testing.assert_array_equal(out[:,0],np.repeat([1,2,0],[480,480,64]))
            self.assertIsNotNone(player.first_audio)
        self.assertEqual(self.trace.calls,1)
        self.assertIn("Primeiro trecho Gemini",self.trace.times)

    def test_safe_preview(self):
        for field,value in (("controle","exit"),("acao","evento"),("buscar","férias")):
            data = dict(pedido="pedido",acao="nenhuma",controle="nenhum",buscar="",
                        resposta="Primeira frase pronta. Segunda frase.")
            data[field] = value
            self.assertFalse(preview_text(json.dumps(data),True))
        self.assertEqual(list(sections("O Dr. Silva pagou 3.50 reais. Outra frase.")),
                         ["O Dr. Silva pagou 3.50 reais.","Outra frase."])

    def test_interrupted_stream(self):
        self.history.anticipate = Mock()
        def chunks():
            yield Mock(text='{"pedido":')
            self.cancel.set()
            yield Mock(text='"apareça"}')
        with patch("gemini.api_key",return_value="x"),patch("gemini.client_for") as client:
            client.return_value.models.generate_content_stream.return_value = chunks()
            with self.assertRaises(InterruptedError):
                ask("Teste",self.history)
        self.assertFalse(self.history)
        self.assertFalse(hasattr(self.history,"control"))
