import json
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import numpy as np

from compromissos import resolve_day, answer_proposal
from conexoes import Services, ServiceError
from ferramentas import perform
from gemini import ask
from memoria import Memory


class EventTests(TestCase):
    def setUp(self):
        self.now = datetime(2026,12,18,9)
        for module in ("ferramentas","compromissos","gemini"):
            clock = self.enterContext(patch(module+".datetime",wraps=datetime))
            clock.now.return_value = self.now
        self.enterContext(patch.object(Services,"read",return_value={}))
        self.event = self.enterContext(patch.object(Services,"event"))
        self.history = Memory(Path(self.enterContext(TemporaryDirectory()))/"base.db").load()
        self.history.confirm = Mock(side_effect=AssertionError("Não deve abrir confirmação gráfica"))

    def propose(self, request="Marque o dentista sábado às 14h", when="2026-12-20T14:00"):
        return perform(self.history,dict(acao="evento",quando=when,titulo="Dentista"),request)

    def test_saturday_and_confirmation_once(self):
        self.assertIn("sábado, 19 de dezembro de 2026, às quatorze",self.propose())
        self.event.assert_not_called()
        copy = self.history.copy()
        self.assertIn("Agendei",ask("Sim, pode agendar!",copy))
        ask("Sim",self.history)
        self.event.assert_called_once_with("Dentista",datetime(2026,12,19,14),30)
        self.assertNotIn("Dentista",str(copy))
        self.assertFalse(hasattr(copy,"private"))
        self.assertIsNone(copy.proposal)

    def test_same_friday(self):
        prompt = self.propose("Agende nessa sexta-feira às dez","2026-12-25T10:00")
        self.assertIn("sexta-feira, 18 de dezembro",prompt)
        ask("Confirmo",self.history)
        self.event.assert_called_once_with("Dentista",datetime(2026,12,18,10),30)

    def test_past_and_conflict(self):
        self.assertIn("passou",self.propose("Nessa sexta às oito","2026-12-25T08:00"))
        self.assertIsNone(self.history.proposal)
        self.assertIn("não coincidem",self.propose("Sábado dia 20 às 14"))
        self.assertIsNone(self.history.proposal)
        self.event.assert_not_called()

    def test_relative_dates(self):
        day = self.now.date()
        for phrase, days in [("sexta",0),("esta sexta",0),("amanhã",1),("domingo",2),
                             ("segunda-feira",3),("próxima sexta",7),("sábado da semana que vem",8),
                             ("dia 19",1),("19/12/2026",1),("1 de janeiro",14)]:
            self.assertEqual(resolve_day(phrase,day,day),day+timedelta(days=days),phrase)

    def test_negative_ambiguous_or_expired(self):
        self.propose()
        for phrase in ("sim mas só amanhã","não confirme","se eu disser sim","acho que sim"):
            self.assertIsNone(answer_proposal(self.history,phrase))
        self.assertIn("não agendei",ask("Não, obrigado",self.history))
        self.assertIsNone(self.history.proposal)
        self.propose()
        self.history.proposal.expires = 0
        self.assertIn("expirou",ask("Sim",self.history))
        self.event.assert_not_called()

    def test_service_error_not_retried(self):
        self.propose()
        self.event.side_effect = ServiceError("Sem rede")
        self.assertEqual(ask("pode marcar",self.history),"Sem rede")
        self.assertIsNone(self.history.proposal)
        self.event.assert_called_once()

    @patch("gemini.api_key",return_value="fake")
    @patch("comandos.short_pause",return_value=None)
    @patch("gemini.client_for")
    def test_audio_and_correction(self,client,*_):
        generate = client.return_value.models.generate_content
        generate.side_effect = [Mock(text=json.dumps(dict(resposta="...",**data))) for data in (
            dict(pedido="Marque aula sábado às 11",acao="evento",quando="2026-12-20T11:00",titulo="Aula",minutos=60),
            dict(pedido="Não, nessa sexta",acao="evento",opcao="ajustar_dia",quando="2026-12-25T00:00"),
            dict(pedido="Melhor às 16h",acao="evento",opcao="ajustar_hora",quando="2026-12-20T16:00"),
            dict(pedido="Jarbas, pode marcar",acao="nenhuma"))]
        for word in ("sábado, 19","sexta-feira, 18","às dezesseis","Agendei"):
            self.event.assert_not_called()
            self.history = self.history.copy()
            self.assertIn(word,ask(np.zeros(480),self.history))
        self.event.assert_called_once_with("Aula",datetime(2026,12,18,16),60)
