import json
from datetime import datetime, timedelta
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from memoria import Memory
from gemini import ask
from detalhes import follow_up


class DetailsTests(TestCase):
    def setUp(self):
        self.store = Memory(Path(self.enterContext(TemporaryDirectory()))/"test.db")
        self.h = self.store.load()
        self.enterContext(patch("conexoes.Services.google",return_value="fake"))
        self.fetch = self.enterContext(patch("conexoes.fetch"))
        self.enterContext(patch("conexoes.Services.read",return_value=dict(team="abc",token="fake",user=1)))

    def say(self,question):
        self.h = self.h.copy()
        return ask(question,self.h)

    @patch("gemini.api_key",side_effect=AssertionError)
    def test_calendar_selection(self,key):
        day = (datetime.now().date()+timedelta(days=1)).isoformat()
        self.fetch.return_value = dict(items=[
            dict(summary="Aniversário",start={"date":day}),
            dict(summary="Evento privado",start={"dateTime":day+"T11:00"}),
            dict(summary="Consulta privada",start={"dateTime":day+"T15:30"},end={"dateTime":day+"T16:30"})])
        self.say("Agenda de amanhã")
        self.assertIn("posição",self.say("Que horas começa a reunião?"))
        self.assertIn("15:30",self.say("A que horas começa a segunda?"))
        self.assertIn("16:30",self.say("E quando termina?"))
        self.assertIn("uma hora",self.say("Quanto tempo dura?"))
        self.assertIn("não tem horário",self.say("E a terceira?"))
        self.fetch.assert_called_once()
        self.store.save(self.h)
        self.assertNotIn("Consulta privada",str(self.h))
        self.assertIsNone(self.store.load().result)
        self.assertIsNone(follow_up(self.h,"Marque a segunda reunião às quatro"))
        self.assertIsNone(follow_up(self.h,"Que horas são?"))

    @patch("gemini.api_key",return_value="test")
    @patch("gemini.client_for")
    def test_semantic_private_task(self,client,key):
        due = datetime.now()+timedelta(days=1)
        self.fetch.return_value = dict(tasks=[dict(name="Cliente privado",status=dict(status="Revisão"),
                                                   due_date=str(int(due.timestamp()*1000)))])
        self.say("Minhas tarefas")
        generate = client.return_value.models.generate_content
        generate.return_value.text = json.dumps(dict(pedido="",acao="detalhe",opcao="fim",resposta="..."))
        self.assertIn(due.strftime("%d/%m"),self.say("Pra qual dia ficou a entrega?"))
        self.assertIn("Revisão",self.say("E qual o status dela?"))
        self.assertNotIn("Cliente privado",str(generate.call_args))
        self.assertNotIn("Cliente privado",str(self.h))
        self.fetch.assert_called_once()

    @patch("gemini.api_key",side_effect=AssertionError)
    def test_gmail(self,key):
        self.fetch.side_effect = [dict(messages=[dict(id="1")]),
            dict(payload=dict(headers=[dict(name="From",value="Pessoa Teste <a@example.com>"),
                                       dict(name="Subject",value="Projeto confidencial")]))]
        self.say("E-mails não lidos")
        self.assertIn("Pessoa Teste",self.say("De quem é o primeiro?"))
        self.assertIn("Projeto confidencial",self.say("E o assunto?"))
        self.assertNotIn("confidencial",str(self.h))
        self.assertEqual(self.fetch.call_count,2)
