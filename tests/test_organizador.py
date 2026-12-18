import json
import unittest
import numpy as np
from unittest.mock import patch
import tkinter as tk
from pathlib import Path
from datetime import datetime, timedelta
from tempfile import TemporaryDirectory

from agenda import Agenda, stamp
from memoria import Memory
from ferramentas import execute, perform
from gemini import ask
from conexoes import Services, ServiceError
from main import Studio


class OrganizerTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory()))/"base.db"
        self.store = Memory(self.path)
        self.db = Agenda(self.store)
        self.service = Services(self.db)
        self.now = datetime(2026,12,18,8)

    @patch("gemini.api_key", side_effect=AssertionError)
    @patch("conexoes.Services.google", return_value="fake")
    @patch("conexoes.fetch", return_value={"items":[
        {"summary":"Projeto secreto","start":{"date":"2026-12-18"}}]})
    def test_calendar_conversation(self, fetch, google, key):
        for question in ("Quais são meus compromissos de hoje?", "Agenda de hoje",
                         "O que eu tenho pra hoje?", "Meus compromissos do dia"):
            h = self.store.load()
            answer = ask(question,h)
            self.assertIn("Projeto secreto",answer)
            self.assertNotIn("dia inteiro",answer.lower())
            self.assertNotIn("duração",answer)
            self.assertEqual(h.brief,(question,answer))
            self.assertFalse(hasattr(h,"private"))
            self.store.save(h)
            self.assertNotIn("Projeto secreto",str(self.store.load()))
        h = self.store.load()
        ask("Resuma meus compromissos de amanhã", h)
        tomorrow = fetch.call_args.kwargs["params"]["timeMin"]
        follow = h.copy()
        ask("Liste, por favor",follow)
        self.assertEqual(fetch.call_args.kwargs["params"]["timeMin"],tomorrow)
        self.assertIn("Dia inteiro — Projeto secreto",follow.private)
        for command in ("Jarbas, liste os meus compromissos do dia", "Mostre minha agenda de hoje"):
            h = self.store.load()
            ask(command,h)
            self.assertIn("Projeto secreto",h.private)

    @patch("conexoes.Services.google", return_value="fake")
    @patch("conexoes.fetch")
    def test_calendar_duration(self, fetch, google):
        fetch.return_value = {"items":[
            {"summary":"Aniversário","start":{"date":"2026-12-18"},"end":{"date":"2026-12-19"}},
            {"summary":"Aula","start":{"dateTime":"2026-12-18T09:00:00"},
             "end":{"dateTime":"2026-12-18T10:30:00"}},
            {"summary":"Visita","start":{"dateTime":"2026-12-18T11:00:00"},
             "end":{"dateTime":"2026-12-18T12:00:00"},"endTimeUnspecified":True},
            {"summary":"Café","start":{"dateTime":"2026-12-18T15:00:00"}}]}
        brief = self.service.calendar(self.now.date(), brief_at=self.now)
        self.assertIn("4 compromissos",brief)
        self.assertLess(brief.index("Aula"),brief.index("Aniversário"))
        self.assertNotIn("dia inteiro",brief.lower())
        self.assertIn("Aula, às nove, com duração de uma hora e 30 minutos",brief)
        self.assertIn("Visita, às onze",brief)
        self.assertEqual(brief.count("duração"),1)
        self.assertIn("Dia inteiro — Aniversário",self.service.calendar(self.now.date()))
        fetch.return_value["items"] = fetch.return_value["items"][1:]
        brief = self.service.calendar(self.now.date(), brief_at=self.now)
        self.assertIn("Café, às quinze",brief)
        self.assertEqual(brief.count("duração"),1)

    @patch("conexoes.Services.google", return_value="fake")
    @patch("conexoes.fetch")
    def test_calendar_highlights(self, fetch, google):
        def meeting(hour, name):
            dt = self.now.replace(hour=hour, minute=30)
            return dict(summary=name,start={"dateTime":dt.isoformat()},
                        end={"dateTime":(dt+timedelta(hours=1)).isoformat()})
        fetch.return_value = {"items":[meeting(6,"Passado"),meeting(7,"Atual"),
            meeting(9,"Planejamento"),meeting(12,"Almoço"),meeting(16,"Revisão")]}
        brief = self.service.calendar(self.now.date(), brief_at=self.now)
        self.assertIn("5 compromissos", brief)
        self.assertNotIn("Passado",brief)
        self.assertIn("Atual, em andamento",brief)
        self.assertIn("Planejamento, às nove e meia",brief)
        self.assertIn("Almoço, ao meio-dia e meia",brief)
        self.assertNotIn("Revisão",brief)
        self.assertIn("Revisão",execute(self.db,dict(acao="agenda"),None,self.now))
        fetch.return_value = {"items":[]}
        self.assertIn("nada marcado", self.service.calendar(self.now.date(), brief_at=self.now))
        fetch.side_effect = ServiceError("Sem rede")
        h = self.store.load()
        self.assertEqual(ask("Agenda de hoje",h),"Sem rede")
        self.assertFalse(hasattr(h,"private"))

    @patch("gemini.api_key", return_value="fake")
    @patch("gemini.client_for")
    @patch("comandos.short_pause", return_value=None)
    @patch("conexoes.Services.calendar", return_value="Agenda fictícia")
    def test_spoken_calendar_request(self, calendar, pause, client, key):
        generate = client.return_value.models.generate_content
        for request, display in [("Jarbas, quais são meus compromissos de hoje?",False),
                                 ("Liste meus compromissos de hoje.",True)]:
            generate.return_value.text = json.dumps(dict(pedido=request, resposta="...", acao="resumo"))
            h = self.store.load()
            self.assertEqual(ask(np.zeros(480),h), "Agenda fictícia")
            self.assertEqual(hasattr(h,"private"),display)
            self.assertEqual("brief_at" in calendar.call_args.kwargs,not display)
        self.assertEqual(generate.call_count,2)

    @patch("gemini.api_key",side_effect=AssertionError)
    @patch("conexoes.Services.google",return_value="fake")
    @patch("conexoes.fetch")
    def test_birthdays_do_not_hide_schedule(self,fetch,*_):
        tomorrow = datetime.now().replace(hour=8,minute=0,second=0)+timedelta(days=1)
        self.db.schedule("Tomar café",tomorrow)
        birthdays = [dict(summary="Aniversário de "+name,start={"date":str(tomorrow.date())})
                     for name in ("Ana","Bia","Caio")]
        meetings = [dict(summary="Reunião "+str(i),start={"dateTime":(tomorrow+timedelta(hours=i)).isoformat()})
                    for i in range(1,5)]
        fetch.return_value = {"items":birthdays+meetings[:1]}
        h = self.store.load()
        reply = ask("Quais são meus compromissos de amanhã?",h)
        self.assertIn("4 compromissos",reply)
        self.assertIn("Tomar café, às oito",reply)
        self.assertLess(reply.index("Reunião 1"),reply.index("Aniversário"))
        self.assertEqual(reply.count("Aniversário"),3)
        self.assertNotIn("dia inteiro",reply.lower())
        fetch.return_value = {"items":birthdays+meetings}
        h = h.copy()
        reply = ask("Jarbas, liste todos eles, por favor",h)
        self.assertIn("Tomar café",h.private)
        self.assertIn("Reunião 4",h.private)
        self.assertTrue(h.read_panel)
        self.assertEqual(reply.count("Reunião"),4)
        self.assertIn("Tomar café",reply)
        self.assertNotIn("Reunião",str(h))
        h = h.copy()
        ask("Que horas são?",h)
        h = h.copy()
        self.assertIn("Reunião 4",ask("Leia todos",h))
        self.assertFalse(hasattr(h,"private"))
        self.assertTrue(fetch.call_args.kwargs["params"]["timeMin"].startswith(str(tomorrow.date())))

    @patch("gemini.api_key",side_effect=AssertionError)
    @patch("conexoes.fetch")
    def test_spoken_clickup_and_context(self,fetch,_):
        self.service.save("ClickUp",dict(token="fake",team="5",user=2))
        now = datetime.now().replace(hour=11)
        def task(name,days,field="due_date"):
            item = dict(name=name,status=dict(status="Aberta"))
            if days is not None:
                item[field] = str(int((now+timedelta(days=days)).timestamp()*1000))
            return item
        fetch.return_value = {"tasks":[task("Atrasada",-1),task("Sem prazo",None),
            task("Hoje",0),task("Desenhar",1,"start_date"),task("Revisar",1),
            task("Enviar",1),task("Finalizar",1),task("Depois",2)]}
        h = self.store.load()
        reply = ask("Quais são minhas tarefas programadas para amanhã?",h)
        self.assertIn("4 tarefas",reply)
        self.assertIn("Desenhar",reply)
        self.assertNotIn("Finalizar",reply)
        self.assertFalse(hasattr(h,"private"))
        h = h.copy()
        reply = ask("Liste todas as tarefas",h)
        self.assertIn("Finalizar",reply)
        self.assertNotIn("Depois",reply)
        self.assertNotIn("Finalizar",str(h))
        self.assertFalse(hasattr(h,"private"))
        h = h.copy()
        self.assertIn("Hoje",ask("E hoje?",h))
        h = h.copy()
        ask("Mostre todas",h)
        self.assertIn("Hoje",h.private)
        self.assertNotIn("Finalizar",h.private)
        h = h.copy()
        self.assertIn("6 tarefas",ask("Tarefas programadas",h))
        self.assertIn("8 tarefas",ask("Minhas tarefas do ClickUp",h))

    @patch("gemini.api_key",return_value="fake")
    @patch("gemini.client_for")
    @patch("comandos.short_pause",return_value=None)
    @patch("conexoes.fetch")
    def test_clickup_voice_across_pages(self,fetch,pause,client,key):
        self.service.save("ClickUp",dict(token="fake",team="5",user=2))
        tomorrow = datetime.now().replace(hour=10)+timedelta(days=1)
        tasks = [dict(name=f"Privada {i}",due_date=str(int(tomorrow.timestamp()*1000)))
                 for i in range(5)]
        fetch.side_effect = [{"tasks":tasks[:3],"last_page":False},{"tasks":tasks[3:],"last_page":True}]*2
        generate = client.return_value.models.generate_content
        h = self.store.load()
        for question in ("Jarbas, quais são as tarefas programadas para amanhã?", "Leia todas elas"):
            generate.return_value.text = json.dumps(dict(pedido=question,resposta="...",acao="agenda",opcao="lista"))
            h = h.copy()
            answer = ask(np.zeros(480),h)
            self.assertFalse(hasattr(h,"private"))
            self.assertIn("5 tarefas",answer)
            self.assertIn("amanhã",answer)
        self.assertIn("Privada 4",answer)
        self.assertEqual([call.kwargs["params"]["page"] for call in fetch.call_args_list],[0,1,0,1])
        self.assertNotIn("Privada",str(generate.call_args.kwargs["contents"]))

    @patch("conexoes.Services.google",return_value="fake")
    @patch("conexoes.fetch")
    def test_spoken_day_combines_sources(self,fetch,_):
        tomorrow = datetime.now().replace(hour=8,minute=0)+timedelta(days=1)
        self.db.schedule("Café",tomorrow)
        self.service.save("Agenda",{})
        self.service.save("ClickUp",dict(token="fake",team="5",user=2))
        fetch.side_effect = [{"items":[dict(summary="Feriado",start={"date":str(tomorrow.date())})]},
                             {"tasks":[dict(name="Enviar orçamento",due_date=str(int(tomorrow.timestamp()*1000)))]}]
        h = self.store.load()
        answer = ask("Resumo de amanhã",h)
        self.assertEqual(answer.count("Café"),1)
        self.assertIn("Feriado",answer)
        self.assertIn("Enviar orçamento",answer)
        self.assertFalse(hasattr(h,"private"))

    def test_snooze_and_restart(self):
        row = self.db.schedule("Bom dia",self.now,"dias úteis",self.now-timedelta(minutes=1))
        db = Agenda(Memory(self.path))
        self.assertEqual(db.due(self.now),[row])
        db.finish(row,True,self.now)
        self.assertFalse(db.due(self.now))
        db.finish(row,False,self.now)
        snoozed = db.due(self.now+timedelta(minutes=5))[0]
        db.finish(snoozed,False,self.now+timedelta(minutes=5))
        self.assertEqual(db.alarms()[0][1],"2026-12-21 08:00:00")
        self.assertTrue(db.cancel(row[0]))
        self.assertFalse(db.alarms())

    def test_timer_offline(self):
        history = self.store.load()
        with patch("gemini.api_key",side_effect=AssertionError):
            ask("Me lembre de tomar água daqui a 10 minutos",history)
        self.assertEqual(self.db.alarms()[0][2],"tomar água")
        self.db.finish(self.db.alarms()[0])
        self.assertFalse(self.db.alarms())

    def test_daily(self):
        self.db.schedule("Revisar",self.now+timedelta(hours=3),now=self.now)
        self.service.save("ClickUp",{"token":"fake"})
        with patch.object(self.service,"tasks",side_effect=ServiceError("Sem rede")):
            summary = self.service.daily(self.now.date())
            self.assertIn("Revisar",summary)
            self.assertIn("Sem rede",summary)

    def test_proactive(self):
        self.db.remember("projeto","Jardim")
        self.assertFalse(self.db.suggestion(self.now))
        self.db.set("proactive",1)
        self.assertFalse(self.db.suggestion(self.now-timedelta(hours=1)))
        self.assertTrue(self.db.suggestion(self.now))
        self.assertFalse(self.db.suggestion(self.now))
        self.assertIn("Jardim",self.db.suggestion(self.now+timedelta(hours=1)))
        self.db.set("mode","trabalho")
        self.assertFalse(self.db.suggestion(self.now+timedelta(hours=2)))
        self.db.set("mode","normal")
        self.db.set("limit",2)
        self.assertFalse(self.db.suggestion(self.now+timedelta(hours=3)))
        self.assertTrue(self.db.suggestion(self.now+timedelta(days=1)))

    def test_windows_token(self):
        self.service.save("ClickUp",{"token":"example-secret"})
        self.assertNotIn("example-secret",self.db.get("auth_ClickUp"))
        self.assertEqual(self.service.read("ClickUp")["token"],"example-secret")
        self.service.disconnect("ClickUp")
        with self.assertRaises(ServiceError):
            self.service.read("ClickUp")

    @patch("conexoes.fetch")
    def test_clickup(self, fetch):
        fetch.side_effect = [{"user":{"id":41}},{"space":{"id":"3"},"name":"Equipe"},
                             {"spaces":[{"id":"3"}]}, {"tasks":[{"name":"Plano",
                              "status":{"status":"Aberto"}}]}, {"id":"a"}]
        self.service.configure_click("fake","1","2")
        self.assertIn("Plano",self.service.tasks())
        self.assertEqual(fetch.call_args.kwargs["params"]["assignees[]"],41)
        command = dict(acao="criar_tarefa",titulo="Teste")
        execute(self.db,command,lambda _:False)
        self.assertEqual(fetch.call_count,4)
        execute(self.db,command,lambda _:True)
        self.assertEqual(fetch.call_args.args[0],"POST")
        self.assertEqual(fetch.call_args.kwargs["json"]["assignees"],[41])

    @patch("conexoes.Services.google",return_value="fake")
    @patch("conexoes.fetch")
    def test_google(self, fetch, google):
        fetch.side_effect = [{"messages":[{"id":"1"}]},
            {"payload":{"headers":[{"name":"Subject","value":"Dado confidencial"}]}},
            {"items":[{"summary":"Reunião","start":{"date":"2026-12-18"}}]},{}]
        h = self.store.load()
        perform(h,dict(acao="gmail"),"Confidencial")
        self.assertIn("Dado confidencial",h.private)
        self.store.save(h)
        self.assertNotIn("confidencial",str(self.store.load()).lower())
        self.assertIn("Reunião",self.service.calendar(self.now.date()))
        cmd = dict(acao="evento",titulo="Teste",quando=stamp(self.now+timedelta(hours=1)))
        self.service.save("Agenda",{"test":True})
        execute(self.db,cmd,lambda _:False,self.now)
        self.assertEqual(fetch.call_count,3)
        execute(self.db,cmd,lambda _:True,self.now)
        self.assertEqual(fetch.call_args.args[0],"POST")

    @patch("avisos.winsound.MessageBeep")
    def test_panel(self,beep):
        root = tk.Tk()
        root.withdraw()
        ui = Studio(root,self.store)
        try:
            ui.organizer()
            ui.panel.withdraw()
            ui.panel.schedule(5)
            self.assertEqual(len(ui.panel.rows),1)
            ui.panel.fact.insert(0,"Ler")
            ui.panel.remember()
            self.assertEqual(ui.panel.items[0][2],"Ler")
            ui.ring(self.db.alarms()[0])
            beep.assert_called_once()
            next(w for w in ui.alert.winfo_children() if isinstance(w,tk.Button) and w["text"]=="Concluir").invoke()
            self.assertFalse(self.db.alarms())
        finally:
            ui.close()
