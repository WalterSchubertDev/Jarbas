import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from agenda import Agenda
from gemini import ask
from lembretes import CalendarNotice, CalendarWatch, WAKE, announcement, reminder_request, upcoming
from memoria import Memory


class ReminderTests(TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.store = Memory(Path(folder)/"teste.db")
        self.db = Agenda(self.store)
        self.now = datetime(2026,12,18,23,50)

    @patch("gemini.api_key",side_effect=AssertionError)
    def test_wake_offline(self,key):
        with patch("ferramentas.datetime",wraps=datetime) as clock:
            clock.now.return_value = self.now
            reply = ask("Jarbas, me acorde daqui a 20 minutos.",self.store.load())
        self.assertIn("00:10",reply)
        self.assertFalse(self.db.due(self.now+timedelta(minutes=19,seconds=59)))
        row = self.db.due(self.now+timedelta(minutes=20))[0]
        self.assertEqual(row[2],WAKE)
        with patch.dict(os.environ,JARBAS_NOME="Teste"):
            self.assertIn("Teste, hora de acordar",announcement(row[2]))

    def test_clock(self):
        self.assertEqual(reminder_request("Me acorde às 6h30",self.now)["quando"],"2026-12-19T06:30:00")
        note = reminder_request("Me lembre de tomar água amanhã às 15:10",self.now)
        self.assertEqual(note["titulo"],"tomar água")
        self.assertEqual(note["quando"],"2026-12-19T15:10:00")
        self.assertIsNone(reminder_request("Não me acorde daqui a 20 minutos"))
        self.assertIsNone(reminder_request("Como faço para me acordar daqui a 20 minutos?"))

    @patch("comandos.short_pause",return_value=None)
    @patch("gemini.api_key",return_value="fake")
    @patch("gemini.client_for")
    def test_wake_transcription(self,client,*_):
        client.return_value.models.generate_content.return_value.text = json.dumps(dict(
            pedido="Jarbas, me acorda daqui a vinte minutos",acao="nenhuma",resposta="..."))
        ask(np.zeros(480),self.store.load())
        self.assertEqual(self.db.alarms()[0][2],WAKE)
        self.assertEqual(len(self.db.alarms()),1)

    @patch("conexoes.Services.calendar_range")
    def test_calendar_filters_and_snooze(self,request):
        start = self.now + timedelta(minutes=10)
        event = dict(id="exemplo",start={"dateTime":start.astimezone().isoformat()},summary="Reunião")
        request.return_value = ([event,dict(event,status="cancelled"),
            dict(event,attendees=[dict(self=True,responseStatus="declined")]),
            dict(event,start={"date":"2026-12-19"})],False)
        notices = upcoming(self.db,self.now)
        self.assertEqual(notices,[CalendarNotice("exemplo",start,"Reunião")])
        self.db.set("auth_Agenda","fake")
        watch = CalendarWatch(self.db)
        watch.events = notices
        watch.refresh_at = float("inf")
        self.assertIsNone(watch.due(self.now))
        self.db.set("calendar_alert","10 min antes")
        item = watch.due(self.now)
        self.assertIn("meia-noite",item.message(self.now))
        watch.finish(item,True,self.now)
        self.assertIsNone(watch.due(self.now+timedelta(minutes=4)))
        self.assertEqual(watch.due(self.now+timedelta(minutes=5)),item)
        watch.finish(item,False,start)
        self.assertIsNone(watch.due(start))
        self.assertNotIn("Reunião",str(self.db.sql("SELECT * FROM calendar_alerts")))
        watch.events = [CalendarNotice("exemplo",start+timedelta(minutes=3),"Reunião")]
        self.assertIsNotNone(watch.due(start))
        self.db.set("calendar_alert","Desativado")
        self.assertIsNone(watch.due(start))
