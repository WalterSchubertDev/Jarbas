import json
import tkinter as tk
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np
import sounddevice as sd

from comandos import parse_command, semantic_command, short_pause
from escuta import capture, VoiceMeter
from visual import WaveMotion, orb_image
from gemini import ask
from main import Studio
from memoria import Memory
from reproducao import Playback
from tests.test_assistente import blocks


class AudioTests(TestCase):
    def test_voice_indicator_filters_isolated_noise(self):
        meter = VoiceMeter()
        block = np.full(480,2000,dtype="<i2").tobytes()
        with patch.object(meter.vad,"is_speech",side_effect=[True,False,False]+[True]*6):
            for _ in range(3):
                meter.sample(block)
            self.assertEqual(meter.read(),(2000,False))
            for _ in range(6):
                meter.sample(block)
            self.assertEqual(meter.read(),(2000,True))
        for _ in range(6):
            meter.sample(bytes(960))
        self.assertEqual(meter.read(),(0,False))

    def test_wave_expands_moves_and_settles(self):
        motion = WaveMotion()
        playback = SimpleNamespace(spectrum=lambda now:(.8,np.ones(11)*.3))
        def frame():
            return np.asarray(orb_image(180,motion.level,motion.bands,motion.phase))
        idle = frame()
        motion.advance(None,0.)
        self.assertEqual(motion.level,0.)
        for i in range(1,31):
            motion.advance(playback,i/60)
        loud = frame()
        def width(image):
            return np.ptp(np.where(np.any(image!=idle[0,0],axis=2))[1])
        self.assertGreater(width(loud),1.5*width(idle))
        motion.advance(playback,.55)
        self.assertFalse(np.array_equal(loud,frame()))
        previous = motion.level
        motion.advance(None,.57)
        self.assertTrue(0 < motion.level < previous)
        for i in range(36,100):
            motion.advance(None,i/60)
        np.testing.assert_array_equal(idle,frame())

    def test_spectrum_and_clock(self):
        sr = 22050
        t = np.arange(sr)/sr
        y = np.concatenate((np.sin(t*2*np.pi*180)*.02, np.zeros(sr), np.sin(t*2*np.pi*2500)*.2))
        playback = Playback(y,sr)
        out = np.empty((512,1))
        timing = SimpleNamespace(currentTime=2.,outputBufferDacTime=2.1)
        flags = SimpleNamespace(output_underflow=False)
        with patch("reproducao.monotonic",return_value=10):
            playback.output(out,len(out),timing,flags)
        self.assertAlmostEqual(playback.start,10.1)
        np.testing.assert_allclose(out[:,0],y[:512],atol=1e-7)
        low,bass = playback.spectrum(10.6)
        high,treble = playback.spectrum(12.6)
        self.assertGreater(high,low)
        self.assertGreater(treble.argmax(),bass.argmax())
        for instant in (10.,11.6,14.):
            amp,spectrum = playback.spectrum(instant)
            self.assertEqual(amp,0)
            self.assertFalse(spectrum.any())
        playback.cursor = len(y)-1
        with self.assertRaises(sd.CallbackStop):
            playback.output(out,len(out),timing,flags)
        self.assertFalse(out[1:].any())

    def test_continuous_wait(self):
        audio = capture([bytes(960)]*600+blocks("Bom dia"), None,lambda _:None,follow="continuous")
        self.assertIsNotNone(audio)
        self.assertLess(len(audio),16000*4)


class CommandTests(TestCase):
    def setUp(self):
        path = self.enterContext(TemporaryDirectory())
        self.store = Memory(Path(path)/"demo.db")

    def test_phrases(self):
        for command, action in [("Jarbas, desligar microfone!","wake"),
                ("Fique em plano de fundo","hide"),("Jarbas, apareça.","show"),
                ("Modo conversa","continuous"),("modo privacidade","privacy"),
                ("mude para a voz clássica","voice:Clássica"),("fechar o programa","exit")]:
            h = self.store.load()
            with patch("gemini.api_key",side_effect=AssertionError):
                ask(command,h)
            self.assertEqual(h.control,action)
        for question in ("Não feche o programa","Explique o modo conversa","Anote: fechar o programa"):
            self.assertIsNone(parse_command(question))

    def test_semantic_variations(self):
        cases = {
            "pause":["desligue", "Jarbas, pare de escutar!", "Pode parar de me ouvir, por favor?",
                     "Jarbas, você poderia interromper a escuta agora?", "Jarbar, desligue a escuta ativa",
                     "pausar escuta", "desative o modo conversação"],
            "privacy":["Deixe de gravar.", "modo privacidade","desligue totalmente o microfone"],
            "wake":["Prefiro que daqui em diante você só responda quando eu chamar pelo seu nome.",
                    "Só me ouça quando eu chamar", "Jarbas, aguarde meu chamado"],
            "hide":["Por favor, minimize para a bandeja"],
            "repeat":["Pode falar isso de novo?"],
            "continuous":["Continue me ouvindo", "Vamos bater um papo"],
        }
        for expected, examples in cases.items():
            for text in examples:
                with self.subTest(text=text):
                    self.assertEqual(parse_command(text),expected)

    def test_no_control(self):
        for text in ["Não pare de escutar","Como desligar o microfone?",
                     "Desligue a TV","O que significa desligue?", "Escreva: pare de ouvir",
                     "Desligue o computador", "Se eu disser desligue o microfone, o que acontece?"]:
            self.assertIsNone(parse_command(text))
            self.assertIsNone(semantic_command(text,"privacy"))
        self.assertIsNone(semantic_command("Desligue","exit"))

    def test_short_audio(self):
        from voz import speech
        from scipy.signal import resample_poly
        def sample(text):
            rate,x = speech(text)
            return resample_poly(x,16000,rate)
        for sentence in ["Ligue","Não desligue","Desligue a luz","Não pare de escutar"]:
            self.assertIsNone(short_pause(sample(sentence)),sentence)
        h = self.store.load()
        with patch("gemini.api_key",side_effect=AssertionError):
            ask(sample("Jarbas, desligue."),h)
        self.assertEqual(h.control,"pause")

    @patch("gemini.api_key",return_value="fake")
    @patch("gemini.client_for")
    def test_semantic_effect(self,client,_):
        root = tk.Tk()
        root.withdraw()
        ui = Studio(root,self.store)
        self.addCleanup(ui.close)
        root.update()
        ui.apply_control("continuous")
        generate = client.return_value.models.generate_content
        for text,op in [("Suspenda a captação de áudio por enquanto","privacy"),
                        ("Não pare de escutar","privacy")]:
            h = self.store.load()
            generate.return_value.text = json.dumps(dict(pedido=text,controle=op,
                                                        resposta="Entendido.",acao="nenhuma"))
            ask(np.zeros(480),h)
            if hasattr(h,"control"):
                ui.events.put(("control",h.control))
                ui.process_events()
            self.assertEqual(ui.automatic,text.startswith("Não"))
            self.assertEqual(ui.continuous,ui.automatic)
            ui.apply_control("continuous")

    @patch("gemini.api_key",return_value="fake")
    @patch("gemini.client_for")
    def test_voice_command(self,client,_):
        h = self.store.load()
        client.return_value.models.generate_content.return_value.text=json.dumps(
            dict(pedido="Jarbas, fique em segundo plano.",resposta="...",acao="nenhuma"))
        ask(np.zeros(480),h)
        self.assertEqual(h.control,"hide")

    def test_animation_channels(self):
        root = tk.Tk()
        root.attributes("-alpha",0)
        errors = []
        root.report_callback_exception = lambda kind, error, tb: errors.append(error)
        with patch("estudio.orb_image",wraps=orb_image) as paint:
            ui = Studio(root,self.store)
            self.addCleanup(ui.close)
            ui.manual_input = True
            ui.update_meter((30000,True))
            root.after(650,root.quit)
            root.mainloop()
            self.assertFalse(errors)
            self.assertTrue(paint.called)
            self.assertTrue(all(len(call.args)==1 for call in paint.call_args_list))
            ui.playback = SimpleNamespace(spectrum=lambda now:(.6,np.ones(11)*.4))
            root.after(300,root.quit)
            root.mainloop()
            self.assertFalse(errors)
            self.assertGreater(sum(len(call.args)>1 for call in paint.call_args_list),1)

    def test_interface(self):
        root = tk.Tk()
        root.withdraw()
        ui = Studio(root,self.store)
        root.update()
        self.addCleanup(ui.close)
        ui.apply_control("continuous")
        self.assertTrue(ui.automatic and ui.continuous)
        ui.change_mode()
        self.assertFalse(ui.continuous)
        ui.apply_control("timed")
        self.assertTrue(ui.active.get())
        ui.apply_control("wake")
        self.assertTrue(ui.automatic and not ui.active.get() and not ui.continuous)
        ui.apply_control("privacy")
        ui.resume()
        self.assertFalse(ui.automatic)
        self.assertIsNone(ui.listener)
        ui.apply_control("voice:Disco")
        self.assertEqual(ui.name,"Disco")
        ui.apply_control("online")
        self.assertTrue(ui.panel.online.winfo_manager())
        with patch.object(ui,"tray") as tray:
            ui.apply_control("hide")
            tray.assert_called_once()
        ui.apply_control("help")
        self.assertTrue(ui.guide.winfo_exists())
        ui.apply_control("exit")
        self.assertTrue(ui.exiting)
