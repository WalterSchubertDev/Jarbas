from concurrent.futures import Future
from datetime import datetime
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch
import wave

import numpy as np

from agenda import Agenda
from avisos import Notifications
from clima import ALERTS, FORECAST, weather, weather_query
from escuta import capture, TIMEOUT_STATUS, WAKE_STATUS
from gemini import ask
from main import Studio
from memoria import Memory
from sinais import tone


class WeatherTests(TestCase):
    def setUp(self):
        self.now = datetime(2026,12,19,12,10)
        self.store = Memory(Path(self.enterContext(TemporaryDirectory()))/"test.db")
        self.forecast = dict(current=dict(temperature_2m=26,apparent_temperature=29,weather_code=2),
            hourly=dict(time=["2026-12-19T09:00","2026-12-19T14:00","2026-12-20T14:00"],
                        precipitation_probability=[98,65,10]),
            daily=dict(time=["2026-12-19","2026-12-20"],weather_code=[2,0],
                       temperature_2m_min=[18,21],temperature_2m_max=[31,33]))
        warn = dict(id_aviso=7,inicio="2026-12-19 08:00",fim="2026-12-19 16:00",
                    descricao="Tempestade",severidade="Perigo",geocodes="1234567,4314902")
        self.alerts = dict(hoje=[warn,dict(warn,id_aviso=8,geocodes="14314902"),
                                 dict(warn,id_aviso=9,fim="2026-12-19 10:00"),
                                 dict(warn,id_aviso=10,encerrado=True)],futuro=[])
        self.data = {ALERTS:self.alerts,FORECAST:self.forecast}
        self.enterContext(patch("clima.download",side_effect=self.data.get))
        self.enterContext(patch("clima.local_now",return_value=self.now))

    @patch("gemini.api_key",side_effect=AssertionError)
    def test_porto_alegre(self,_):
        h = self.store.load()
        reply = ask("Jarbas, como está o tempo em Porto Alegre?",h)
        self.assertIn("26 graus",reply)
        self.assertIn("sensação de 29",reply)
        self.assertIn("65 por cento",reply)
        self.assertNotIn("98 por cento",reply)
        self.assertEqual(reply.count("tempestade"),1)
        self.assertIn("10 por cento",ask("E amanhã?",h.copy()))
        for text in ("Quanto tempo falta?", "Temperatura do PC", "Vai chover em Recife?"):
            self.assertIsNone(weather_query(text,h))

    @patch("comandos.short_pause",return_value=None)
    @patch("gemini.api_key",return_value="fake")
    @patch("gemini.client_for")
    def test_weather_voice(self,client,*_):
        client.return_value.models.generate_content.return_value.text = json.dumps(
            dict(pedido="Preciso de guarda-chuva hoje?",resposta="Talvez",acao="nenhuma"))
        self.assertIn("65 por cento",ask(np.zeros(480),self.store.load()))

    @patch("gemini.api_key",side_effect=AssertionError)
    def test_alert_followup(self,key):
        self.alerts["hoje"][0].update(inicio="2026-12-19 08:40",fim="2026-12-19 23:59")
        h = self.store.load()
        first = ask("Como está o tempo?",h)
        with patch("clima.download",side_effect=AssertionError):
            h = h.copy()
            answer = ask("o aviso de tempestade é para que horas?",h)
            self.assertNotEqual(first,answer)
            self.assertIn("08:40",answer)
            self.assertIn("23:59",answer)
            self.assertNotIn("graus",answer)
            self.assertNotIn("chuva",answer)
            h = h.copy()
            self.assertIn("23:59",ask("E até quando vale?",h))
            self.assertIn("perigo",ask("E o nível?",h))
            self.assertIn("29 graus",ask("E a sensação térmica?",h))
            self.assertIn("65 por cento",ask("Qual a chance de chuva?",h))

    @patch("comandos.short_pause",return_value=None)
    @patch("gemini.api_key",return_value="fake")
    @patch("gemini.client_for")
    def test_voice_repeated_action(self,client,*_):
        h = self.store.load()
        ask("Como está o tempo?",h)
        client.return_value.models.generate_content.return_value.text = json.dumps(
            dict(pedido="O aviso de tempestade é para que horas?",resposta="...",acao="clima"))
        with patch("clima.download",side_effect=AssertionError):
            answer = ask(np.zeros(480),h.copy())
        self.assertIn("16:00",answer)
        self.assertNotIn("graus",answer)

    def test_focused_first_question(self):
        reply = ask("O aviso de tempestade é para que horas?",self.store.load())
        self.assertIn("16:00",reply)
        self.assertNotIn("graus",reply)

    @patch("gemini.client_for")
    @patch("gemini.api_key",return_value="fake")
    def test_explanation_not_another_report(self,key,client):
        h = self.store.load()
        ask("Como está o tempo?",h)
        generate = client.return_value.models.generate_content
        generate.side_effect = [Mock(text=json.dumps(dict(pedido="",acao="clima",resposta="..."))),
                                Mock(text="O aviso abrange um período maior que a previsão por hora.")]
        with patch("clima.download",side_effect=AssertionError):
            answer = ask("Como pode ter alerta se a chance de chuva é baixa?",h.copy())
        self.assertIn("período maior",answer)
        self.assertIn("tempestade",generate.call_args.kwargs["contents"])
        self.assertIn("65 por cento",generate.call_args.kwargs["contents"])

    def test_multiple_alerts(self):
        self.alerts["hoje"].append(dict(self.alerts["hoje"][0],id_aviso=15,descricao="Granizo",fim="2026-12-19 18:00"))
        h = self.store.load()
        ask("Como está o tempo?",h)
        self.assertIn("qual deles",ask("Até quando vale o alerta?",h))
        self.assertIn("18:00",ask("O segundo",h))
        self.assertIn("18:00",ask("E quando termina?",h))
        self.assertIn("16:00",ask("O de tempestade",h))
        self.assertIn("16:00",ask("E o aviso de tempestade é para que horas?",h))

    def test_failures(self):
        self.data[ALERTS] = None
        self.assertIn("Não consegui verificar",weather())
        self.data[ALERTS] = self.alerts
        self.data[FORECAST] = None
        self.assertIn("tempestade",weather())
        self.assertIn("Não consegui consultar",weather())

    @patch("avisos.local_now")
    def test_proactive(self,clock):
        clock.return_value = self.now
        app = Notifications()
        app.agenda = Agenda(self.store)
        app.busy = app.capturing = app.follow = app.confirm_listening = False
        app.queued_audio = None
        app.toast = Mock()
        app.run = Mock()
        messages = weather(automatic=True)
        self.assertEqual(set(messages),{"inmet-7","rain"})
        for _ in range(2):
            app.weather_after = 0
            app.weather_pending = Future()
            app.weather_pending.set_result(messages)
            app.weather_tick()
        app.toast.assert_called_once()
        app.run.assert_called_once()
        app.weather_after = 0
        app.agenda.set("mode","silêncio")
        self.assertFalse(app.weather_tick())
        self.assertIsNone(app.weather_pending)


class ChimeTests(TestCase):
    def test_optional_wake(self):
        for follow in (True,"continuous"):
            for called in (False,True):
                with self.subTest(follow=follow,called=called):
                    events = []
                    detector = Mock()
                    detector.accept.side_effect = [False]*10+[called]*130
                    with patch("escuta.webrtcvad.Vad") as vad:
                        vad.return_value.is_speech.side_effect = [True]*30+[False]*110
                        gate = Mock(speaking=True,heard=True)
                        gate.feed.return_value = .5
                        audio = capture([bytes(960)]*140,None,events.append,follow,detector,gate=gate)
                    self.assertIsNotNone(audio)
                    self.assertEqual(events.count(WAKE_STATUS),int(called))

    @patch("sinais.sd.query_hostapis",return_value=[{"name":"Windows WASAPI","default_output_device":14}])
    @patch("sinais.sd.query_devices")
    @patch("sinais.sd.OutputStream")
    def test_warm_output_and_mapper(self,stream,devices,hosts):
        from sinais import CuePlayer
        mapper = dict(index=3,name="Microsoft Sound Mapper - Output",max_output_channels=2,
                      default_samplerate=44100)
        devices.side_effect = lambda *args:mapper if args else [mapper]
        ready = Mock(active=True)
        stream.side_effect = [OSError("ocupado"),ready]
        player = CuePlayer()
        self.assertTrue(player.prepare())
        self.assertEqual([c.kwargs["device"] for c in stream.call_args_list],[14,3])
        out = np.zeros((512,2),dtype="f")
        player.play(True)
        player.output(out,len(out),None,None)
        self.assertGreater(out.max(),.25)
        np.testing.assert_array_equal(out[:,0],out[:,1])
        self.assertEqual(stream.call_count,2)
        player.close()
        ready.close.assert_called_once()

    def test_tones(self):
        self.assertNotEqual(tone(True),tone(False))
        for opening in (True,False):
            with wave.open(BytesIO(tone(opening))) as wav:
                self.assertLess(wav.getnframes()/wav.getframerate(),.25)
                self.assertGreater(np.frombuffer(wav.readframes(wav.getnframes()),"<i2").std(),100)

    def test_timeout_only(self):
        events = []
        silent = [bytes(960)]*500
        capture(silent[:-1],None,events.append,follow=True)
        capture(silent,None,events.append,follow="continuous")
        self.assertNotIn(TIMEOUT_STATUS,events)
        capture(silent,None,events.append,follow=True)
        self.assertEqual(events.count(TIMEOUT_STATUS),1)
        detector = Mock()
        detector.accept.return_value = True
        capture(silent,detector,events.append)
        self.assertNotIn(WAKE_STATUS,events)

    def test_tone_routing(self):
        token = Event()
        ui = Mock(listener=token,listen_sounds=True)
        sound = ui.cues.play
        def wake(cancel,status,**kwargs):
            status(WAKE_STATUS)
        with patch("main.listen",side_effect=wake):
            Studio.listen_loop(ui,token,None,False)
            sound.assert_called_once_with(True)
            Studio.listener_event(ui,token,"status",WAKE_STATUS)
            ui.listen_sounds = False
            Studio.listen_loop(ui,token,None,False)
            ui.listen_sounds = True
            token.set()
            Studio.listen_loop(ui,token,None,False)
            token.clear()
        Studio.listener_event(ui,token,"status",TIMEOUT_STATUS)
        self.assertEqual([c.args[0] for c in sound.call_args_list],[True,False])
        ui.listen_sounds = False
        Studio.listener_event(ui,token,"status",TIMEOUT_STATUS)
        token.set()
        Studio.listener_event(ui,token,"status",TIMEOUT_STATUS)
        self.assertEqual(sound.call_count,2)

    @patch("sinais.winsound.PlaySound")
    @patch("sinais.sd.RawOutputStream")
    def test_output_fallback(self,stream,windows):
        from sinais import _play
        _play(True)
        stream.return_value.__enter__.return_value.write.assert_called_once()
        windows.assert_not_called()
        stream.side_effect = OSError()
        _play(True)
        self.assertEqual(windows.call_args.args[0],tone(True))
