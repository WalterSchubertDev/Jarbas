from collections import deque
import json
import tkinter as tk
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from memoria import Memory
from unittest.mock import patch
from time import monotonic

import numpy as np
from scipy.signal import resample_poly

from escuta import Detector, capture, calls_jarbas
from gemini import ask
from main import Studio, request_reply
from threading import Event
from voz import speech
from chamado import Matcher, calibrate


def blocks(text):
    sr, raw = speech(text)
    data = (resample_poly(raw, 16000, sr) * 31000).astype("<i2").tobytes()
    return [bytes(960)] * 30 + [data[i:i+960] for i in range(0, len(data)-959, 960)] + [bytes(960)] * 110


class VoiceTests(unittest.TestCase):
    def test_jarbar_alias(self):
        self.assertTrue(calls_jarbas("oi jarbar"))
        self.assertFalse(calls_jarbas("bar"))
        for text,expected in [("Jarbar",True),("bar",False),("barba",False)]:
            detector = Detector()
            detector.matcher.samples = []
            with self.subTest(text=text):
                self.assertEqual(capture(blocks(text),detector,lambda _:None) is not None,expected)

    def test_calibration(self):
        from classica import classic

        def frames(text, speed=1.0):
            rate, x = classic(text)
            signal = resample_poly(x,round(16000*speed),rate)
            data = (np.r_[np.zeros(18000),signal,np.zeros(20000)]*30000).astype("<i2")
            return [f.tobytes() for f in data[:len(data)//480*480].reshape(-1,480)]

        folder = Path(self.enterContext(TemporaryDirectory()))
        path = folder/"profile.npz"
        examples = (b for scale in (1,.96,1.04) for b in frames("Jarbas",scale))
        self.assertIn("salva",calibrate(examples,lambda _:None,path))
        trained = Matcher(path)
        self.assertEqual(len(trained.samples),3)
        self.assertFalse(any(trained.accept(f) for f in frames("Bom dia")))
        self.assertTrue(any(trained.accept(f) for f in frames("Jarbas, bom dia",1.01)))
        self.assertFalse(any(trained.accept(f) for f in frames("Quero jantar")[80:]))
        old = path.read_bytes()
        calibrate(iter([bytes(960)]*240),lambda _:None,path)
        self.assertEqual(path.read_bytes(),old)

    def test_soft_wake(self):
        source = blocks("Jarbas, que horas são?")
        soft = [(np.frombuffer(b,"<i2")*.025).astype("<i2").tobytes() for b in source]
        detector = Detector()
        detector.matcher.samples = []
        self.assertIsNotNone(capture(soft,detector,lambda _:None))

    def test_native_input(self):
        from escuta import convert
        frames = blocks("Jarbas, que horas são?")
        def stereo():
            for frame in frames:
                raw = np.frombuffer(frame, "<i2")
                yield convert(np.repeat(raw, 6).tobytes(),1440,2)
        self.assertIsNotNone(capture(stereo(),Detector(),lambda msg:None))

    @patch("main.ask")
    def test_interruption(self, ask_mock):
        cancel, release = Event(), Event()
        def slow_reply(*args):
            cancel.set()
            release.wait(2)
            return "Resposta antiga"
        ask_mock.side_effect = slow_reply
        try:
            self.assertIsNone(request_reply("teste", deque(), cancel))
        finally:
            release.set()

    def test_wake(self):
        self.assertTrue(calls_jarbas("oi jarbas"))
        self.assertFalse(calls_jarbas("ele chamou jarbas"))
        self.assertFalse(calls_jarbas("já basta"))
        self.assertIsNone(capture([bytes(960)]*800, Detector(), print))
        self.assertIsNone(capture([bytes(960)]*200, None, print))

    def test_voice(self):
        events = []
        frames = blocks("Jarbas, que horas são?")
        audio = capture(frames, Detector(), events.append)
        self.assertIsNotNone(audio)
        self.assertGreater(len(audio), 10000)
        self.assertLess(len(audio), 16000*4)
        self.assertEqual(len(events), 2)
        self.assertIsNone(capture(blocks("Bom dia"), Detector(), events.append))

    @patch.dict("os.environ", GEMINI_API_KEY="test")
    @patch("google.genai.models.Models.generate_content")
    def test_memory(self, generate):
        history = []
        generate.return_value.text = json.dumps({"pedido": "Oi", "resposta": "Pois não?"})
        for i in range(6):
            self.assertEqual(ask(str(i), history), "Pois não?")
        contents = generate.call_args.kwargs["contents"]
        self.assertEqual(contents[0].parts[0].text, "0")
        self.assertEqual(len(contents), 11)

    def test_follow(self):
        self.assertIsNone(capture([bytes(960)]*500, None, print, follow=True))
        audio = capture(blocks("Pode explicar melhor?"), None, print, follow=True)
        self.assertIsNotNone(audio)

    def test_classic(self):
        from classica import classic
        for phrase in ["Olá, tudo bem?", "Hoje é sexta-feira."]:
            rate, audio = classic(phrase)
            self.assertGreater(len(audio), rate / 2)
            self.assertGreater(audio.std(), .01)

    @patch("fala.render", return_value=np.zeros(480))
    @patch("fala.speech", return_value=(16000,np.zeros(480)))
    @patch("main.api_key", return_value="teste")
    @patch("main.Playback.play", return_value=True)
    @patch("main.ask")
    @patch("main.listen")
    def test_cycle(self, listen, ask_mock, play, *_):
        root = tk.Tk()
        root.withdraw()
        folder = self.enterContext(TemporaryDirectory())
        ui = Studio(root, Memory(Path(folder)/"teste.db"))
        self.assertEqual(ui.name, "Subsolo")
        self.assertEqual((ui.hz.get(), ui.mix.get()), (73, 80))

        def fake_ask(q, history):
            history.append(("Oi", "Às ordens."))
            return history[-1][1]

        def fake_listen(cancel, status, automatic, follow=False, **kwargs):
            if listen.call_count <= 2:
                return np.zeros(16000)
            if listen.call_count == 3:
                return None
            cancel.wait(4)

        ask_mock.side_effect = fake_ask
        listen.side_effect = fake_listen
        ui.active.set(True)
        ui.change_mode()
        deadline = monotonic() + 9

        def check():
            if monotonic() > deadline:
                root.quit()
            elif listen.call_count >= 4 and ui.automatic:
                ui.switch()
                root.after(100, check)
            elif not ui.busy and not ui.automatic:
                root.quit()
            else:
                root.after(40, check)
        root.after(40, check)
        root.mainloop()
        ui.close()
        self.assertEqual([c.kwargs["automatic"] for c in listen.call_args_list],
                         [True, False, False, True])
        self.assertFalse(ui.busy)
        self.assertEqual(len(ui.history), 2)
        self.assertEqual(play.call_count, 2)
