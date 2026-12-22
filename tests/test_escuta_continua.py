import tkinter as tk
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic,sleep
from unittest.mock import patch

import numpy as np

from main import Studio
from memoria import Memory


class ContinuousTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        folder = self.enterContext(TemporaryDirectory())
        self.listen = self.enterContext(patch("main.listen"))
        self.ui = Studio(self.root,Memory(Path(folder)/"db"))
        self.addCleanup(self.shutdown)
        self.ui.agenda.set("mode","silêncio")
        self.calls = []
        self.in_use = 0
        self.concurrent = False
        self.listen.side_effect = self.input

    def shutdown(self):
        self.ui.automatic = False
        self.ui.stop()
        self.wait(lambda: self.ui.listener is None and not self.ui.busy)
        self.ui.close()
        self.assertFalse(self.concurrent)

    def wait(self,condition):
        end = monotonic()+5
        while not condition():
            self.root.update()
            sleep(.01)
            if monotonic()>end:
                self.fail(f"Tempo excedido: {self.calls}, {self.ui.status.cget('text')}")

    def input(self, stop, status, **opts):
        self.concurrent |= bool(self.in_use)
        self.in_use += 1
        try:
            return self.capture(stop,status,opts)
        finally:
            self.in_use -= 1

    def capture(self,stop,status,opts):
        if opts.get("test"):
            self.calls.append("teste")
            return "Microfone OK"
        self.calls.append("auto")
        status("À escuta")
        stop.wait(6)

    @patch("main.api_key", return_value="teste")
    @patch("main.ask")
    def test_confirmation_without_wake_or_click(self, ask_mock, _):
        from compromissos import respond
        def reply(audio,h):
            if ask_mock.call_count == 1:
                return respond(h,"Marcar","Confirmar?",object())
            self.assertIsNotNone(h.proposal)
            return respond(h,"Sim","Agendado")
        ask_mock.side_effect = reply
        def capture(stop,status,opts):
            self.calls.append((opts["automatic"],opts.get("follow",False)))
            return np.ones(480)
        self.capture = capture
        self.ui.manual("mic")
        self.wait(lambda:ask_mock.call_count==2 and not self.ui.busy)
        self.assertEqual(self.calls,[(False,False),(False,True)])
        self.assertIsNone(self.ui.listener)
        self.assertFalse(self.ui.automatic)
        self.assertFalse(self.ui.confirm_listening)

    @patch("avisos.winsound.MessageBeep")
    @patch("main.Playback.play",return_value=True)
    @patch("main.speech",return_value=(16000,np.zeros(480)))
    @patch("main.render",return_value=np.zeros(480))
    def test_spoken_alarm_and_resume(self,render,speech,play,beep):
        from datetime import datetime,timedelta
        self.ui.switch()
        self.wait(lambda:self.ui.waiting)
        now = datetime.now()
        self.ui.agenda.schedule("Hora de acordar",now,now=now-timedelta(seconds=1))
        self.wait(lambda:play.called and not self.ui.busy)
        self.assertIn("hora de acordar",speech.call_args.args[0].lower())
        self.assertEqual(render.call_args.args[2],"Subsolo")
        self.assertIsNone(self.ui.listener)
        self.assertFalse(self.ui.history)
        self.assertTrue(beep.called)
        next(b for b in self.ui.alert.winfo_children() if isinstance(b,tk.Button) and b["text"]=="Adiar 5 min").invoke()
        self.wait(lambda:self.ui.waiting)
        self.assertFalse(self.ui.agenda.due(datetime.now()))
        self.assertTrue(self.ui.agenda.alarms())

    @patch("avisos.winsound.MessageBeep")
    @patch("main.Playback.play",return_value=True)
    @patch("main.speech",return_value=(16000,np.zeros(480)))
    @patch("main.render",return_value=np.zeros(480))
    @patch("lembretes.Services.calendar_range")
    def test_calendar_voice(self,calendar,render,speech,play,beep):
        from datetime import datetime
        self.ui.agenda.set("mode","normal")
        self.ui.agenda.set("auth_Agenda","fake")
        calendar.return_value = ([dict(id="teste",summary="Reunião semanal",
                                   start={"dateTime":datetime.now().astimezone().isoformat()})],False)
        self.wait(lambda:play.called and not self.ui.busy)
        self.assertIn("Reunião semanal começa agora",speech.call_args.args[0])
        self.assertFalse(self.ui.history)
        next(b for b in self.ui.alert.winfo_children() if isinstance(b,tk.Button) and b["text"]=="Concluir").invoke()
        self.assertIsNone(self.ui.calendar_watch.due(datetime.now()))
        self.assertFalse(self.ui.agenda.alarms())

    def test_windows_test_and_pause(self):
        app = self.ui
        app.switch()
        self.wait(lambda:app.waiting)
        app.organizer()
        app.panel.hide_panel()
        app.show_history()
        app.transcript.winfo_toplevel().destroy()
        app.choose("Original")
        app.hide()
        app.restore_window()
        self.assertEqual(self.calls,["auto"])
        app.manual("test")
        self.wait(lambda:app.waiting and len(self.calls)>=3)
        self.assertEqual(self.calls,["auto","teste","auto"])
        app.clear()
        self.wait(lambda:app.waiting and len(self.calls)>=4)
        app.select_input(None)
        self.wait(lambda:app.waiting and len(self.calls)>=5)
        app.switch()
        self.wait(lambda:app.listener is None)
        app.resume()
        self.assertFalse(app.automatic)
        self.assertIsNone(app.listener)

    @patch("main.ask")
    def test_pause_and_voice_resume(self,ask):
        from escuta import WAKE_STATUS
        def reply(audio,history):
            np.testing.assert_array_equal(audio,np.ones(480))
            history.append(("Jarbar","Estou aqui."))
            return "Estou aqui."
        ask.side_effect = reply
        app = self.ui
        app.listen_sounds = False
        for mode in ("continuous","timed"):
            self.calls.clear()
            def capture(stop,status,opts):
                self.calls.append(opts["follow"])
                if opts["automatic"] and len(self.calls)==2:
                    status(WAKE_STATUS)
                    return np.ones(480)
                status("À escuta")
                stop.wait(6)
            self.capture = capture
            app.apply_control(mode)
            self.wait(lambda:app.waiting)
            app.toggle.invoke()
            self.assertTrue(app.automatic)
            self.assertFalse(app.continuous or app.active.get())
            self.wait(lambda:len(self.calls)>=3 and not app.busy and app.waiting)
            expected = "continuous" if mode=="continuous" else True
            self.assertEqual(self.calls[0],expected)
            self.assertFalse(self.calls[1])
            self.assertEqual(self.calls[-1],expected)
            app.apply_control("privacy")
            self.wait(lambda:app.listener is None)
        self.assertEqual(ask.call_count,2)

    def test_next_call_during_slow_request(self):
        release = Event()
        def capture(stop,status,opts):
            self.calls.append(opts["automatic"])
            if len(self.calls)<=2:
                return np.ones(480)*len(self.calls)
            status("À escuta")
            stop.wait(6)
        self.capture = capture
        def reply(q,h):
            if q[0]==1:
                release.wait(4)
            h.append((str(int(q[0])),"ok"))
            return "ok"
        with patch("main.ask",side_effect=reply):
            self.ui.switch()
            self.wait(lambda:self.ui.queued_audio is not None and self.ui.busy)
            release.set()
            self.wait(lambda:len(self.ui.history)==2 and self.ui.waiting)
        self.assertEqual(self.ui.history,[("1","ok"),("2","ok")])

    @patch("main.Playback.play")
    @patch("main.ask",return_value=None)
    def test_ignored_turn_does_not_reply(self,ask,play):
        self.ui.agenda.set("mode","normal")
        def capture(stop,status,opts):
            self.calls.append(opts["follow"])
            if len(self.calls)==1:
                return np.zeros(16000)
            status("Escuta contínua")
            stop.wait(6)
        self.capture = capture
        self.ui.apply_control("continuous")
        self.wait(lambda:ask.called and not self.ui.busy and self.calls[-1]=="continuous")
        play.assert_not_called()
        self.assertFalse(self.ui.history)
        self.assertFalse(self.ui.store.load())
        self.assertTrue(self.ui.continuous)

    def test_recover_driver_and_api_error(self):
        def capture(stop,status,opts):
            self.calls.append("auto")
            if len(self.calls)==1:
                raise OSError("driver")
            if len(self.calls)==2:
                return np.ones(480)
            status("À escuta")
            stop.wait(6)
        self.capture = capture
        failure = RuntimeError()
        failure.code = 403
        with patch("main.ask",side_effect=failure):
            self.ui.switch()
            self.wait(lambda:len(self.calls)>=3 and self.ui.waiting)
        self.assertTrue(self.ui.automatic)
        self.assertIn("403",self.ui.heard.cget("text"))
