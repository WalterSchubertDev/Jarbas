from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
import json

import numpy as np

from escuta import capture, TIMEOUT_STATUS, WAKE_STATUS
from gemini import ask
from memoria import Memory
from tests.test_assistente import blocks


class NoiseTests(TestCase):
    def test_noise_never_starts_a_turn(self):
        rng = np.random.default_rng(180)
        t = np.arange(500*480)/16000
        data = 450*np.sin(2*np.pi*60*t)+rng.normal(0,300,len(t))
        for i in range(8000,len(t),17000):
            data[i:i+500] += rng.normal(0,5000,len(data[i:i+500]))
        frames = [f.tobytes() for f in data.astype("<i2").reshape(-1,480)]
        for mode in (True,"continuous",False):
            with self.subTest(mode=mode),patch("escuta.webrtcvad.Vad") as vad:
                # Mesmo que o detector antigo interprete tudo como voz.
                vad.return_value.is_speech.return_value = True
                events = []
                self.assertIsNone(capture(frames,None,events.append,follow=mode))
                self.assertEqual(events.count(TIMEOUT_STATUS),int(mode is True))
                self.assertNotIn(WAKE_STATUS,events)
                self.assertFalse(any(e.startswith("Estou ouvindo") for e in events))

    def test_soft_short_reply_after_noise(self):
        rng = np.random.default_rng(10)
        prefix = [rng.normal(0,160,480).astype("<i2").tobytes() for _ in range(100)]
        for word in ("Sim","Não"):
            with self.subTest(word=word):
                speech = [(np.frombuffer(b,"<i2")*.025).astype("<i2").tobytes() for b in blocks(word)]
                audio = capture(prefix+speech,None,lambda _:None,follow=True)
                self.assertIsNotNone(audio)
                self.assertLess(len(audio),16000*2)

    @patch("comandos.short_pause",return_value=None)
    @patch("gemini.api_key",return_value="test")
    @patch("gemini.client_for")
    @patch("ferramentas.perform",side_effect=AssertionError)
    def test_empty_audio_cannot_trigger_actions(self,perform,client,key,local):
        folder = Path(self.enterContext(TemporaryDirectory()))
        history = Memory(folder/"test.db").load()
        history.append(("Oi","Olá"))
        generate = client.return_value.models.generate_content
        for text in ("", "...", "Jarbas", "[Ruído]", "(silêncio)", "Som ambiente", "Jarbas, [ruído]",
                     "sem fala detectada", "inaudível", None):
            with self.subTest(text=text):
                generate.return_value.text = json.dumps(dict(pedido=text,acao="alarme",
                    controle="hide",buscar="recente",resposta="Tudo silencioso por aqui."))
                self.assertIsNone(ask(np.zeros(16000),history))
                self.assertFalse(hasattr(history,"control"))
                self.assertEqual(list(history),[("Oi","Olá")])
        perform.assert_not_called()
        generate.return_value.text = json.dumps(dict(pedido="",resposta="Um lugar tranquilo."))
        self.assertEqual(ask("O que é silêncio?",history),"Um lugar tranquilo.")
