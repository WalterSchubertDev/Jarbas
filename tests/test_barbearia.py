import json
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

import numpy as np

from agenda import Agenda
from barbearia import Haircut, contact, requested_hour, visit, submit
from conexoes import Services, ServiceError
from gemini import ask, context
from memoria import Memory


class BarberTests(TestCase):
    def setUp(self):
        self.store = Memory(Path(self.enterContext(TemporaryDirectory()))/"temp.db")
        self.history = self.store.load()
        self.svc = Services(Agenda(self.store))
        self.profile = contact("Pessoa Teste","+55 (11) 90000-0000")
        self.svc.save("Loreto",self.profile)
        self.day = date.today()+timedelta(days=1)
        self.slots = ("15:00","15:30")
        self.details = "com Caio, das 15:30 às 16:00, a partir de R$ 35,00"
        self.offer = Haircut(self.day,self.slots,"15:30",self.details)

    def say(self,text):
        self.history = self.history.copy()
        return ask(text,self.history)

    @patch("gemini.api_key",side_effect=AssertionError)
    @patch("barbearia.visit")
    def test_conversation(self,site,_):
        site.side_effect = [Haircut(self.day,self.slots), self.offer, self.offer]
        self.assertIn("qual dia",self.say("Jarbas, quero marcar um corte de cabelo"))
        site.assert_not_called()
        self.assertIn("15:30",self.say("amanhã"))
        self.assertIn("Posso reservar",self.say("às três e meia da tarde"))
        self.assertTrue(all(len(c.args)==1 for c in site.call_args_list))
        self.assertIn("confirmado",self.say("Sim, pode marcar"))
        self.assertEqual(site.call_args.args[1],self.profile)
        self.assertIsNone(self.history.proposal)
        self.assertNotIn(self.profile["phone"],str(self.history))
        self.assertNotIn(self.profile["phone"],self.svc.db.get("auth_Loreto"))

    @patch("barbearia.visit")
    def test_cancel_and_expiration(self,site):
        site.return_value = self.offer
        self.say("Marque meu barbeiro amanhã às 15:30")
        self.assertIn("Não fiz",self.say("Não, obrigado"))
        self.assertIsNone(self.history.proposal)
        self.say("Quero cortar o cabelo amanhã às 15:30")
        self.history.proposal.expires = 0
        self.assertIn("não está mais ativa",self.say("Confirmo"))
        self.assertEqual(site.call_count,2)

    @patch("barbearia.visit")
    def test_lost_slot(self,site):
        site.side_effect = [self.offer,Haircut(self.day,("16:00",))]
        self.say("Quero marcar o barbeiro amanhã às 15:30")
        answer = self.say("Confirmo")
        self.assertIn("16:00",answer)
        self.assertNotIn("confirmado",answer)
        self.assertFalse(self.history.proposal.details)

    @patch("barbearia.submit")
    @patch("barbearia.checkout",return_value="Preço mudou")
    @patch("barbearia.available",return_value=("15:30",))
    @patch("barbearia.open_salon",return_value=(Mock(),Mock()))
    @patch("playwright.sync_api.sync_playwright")
    def test_price_change(self,pw,launch,available,checkout,send):
        with self.assertRaises(ServiceError):
            visit(self.offer,self.profile)
        send.assert_not_called()

    @patch("barbearia.check_shop")
    def test_submit_form(self,check):
        page = Mock()
        phone,name = Mock(),Mock()
        page.locator.side_effect = [phone,name]
        phone.input_value.return_value = "(11) 90000-0000"
        name.input_value.return_value = self.profile["name"]
        submit(page,self.profile,Event())
        page.get_by_role.assert_called_once_with("button",name="Finalizar",exact=True)
        page.get_by_role.return_value.click.assert_called_once()
        page.get_by_text.return_value.first.wait_for.assert_called_once()

    @patch("gemini.client_for")
    @patch("gemini.api_key",return_value="fake")
    @patch("barbearia.visit")
    @patch("comandos.short_pause",return_value=None)
    def test_voice_overrides_event(self,pause,site,key,client):
        site.return_value = self.offer
        generate = client.return_value.models.generate_content
        generate.return_value.text = json.dumps(dict(pedido="Marque um corte de cabelo amanhã às quinze e meia",
                                                    resposta="...",acao="evento"))
        self.assertIn("Loreto",self.say(np.zeros(480)))
        self.assertEqual(site.call_args.args[0].time,"15:30")
        self.assertNotIn(self.profile["phone"],str(generate.call_args))

    @patch("gemini.client_for")
    @patch("gemini.api_key",return_value="fake")
    @patch("barbearia.visit")
    @patch("comandos.short_pause",return_value=None)
    def test_informal_request_and_html(self,pause,site,key,client):
        today = date.today()
        site.return_value = Haircut(today,self.slots)
        question = r"Jarbas, d\&aacute; uma olhada pra mim que hor\&aacute;rios que tem pra cortar cabelo hoje l\&aacute; no barbeto"
        leaked = "Para reservar um corte no barbeiro, use acao=nenhuma. O aplicativo trata a transcrição."
        generate = client.return_value.models.generate_content
        generate.return_value.text = json.dumps(dict(pedido=question,resposta=leaked,acao="nenhuma"))
        for message in (question,np.zeros(480)):
            self.history = self.store.load()
            answer = self.say(message)
            self.assertIn("15:30",answer)
            self.assertIn("que horários",self.history.brief[0])
            self.assertNotIn("acao=",answer)
            self.assertEqual(site.call_args.args[0].day,today)
            self.assertFalse(site.call_args.args[0].time)
            self.assertEqual(len(site.call_args.args),1)
        self.assertEqual(generate.call_count,1)
        self.assertEqual(context([("pedido",leaked)]),[])

    @patch("gemini.client_for")
    @patch("gemini.api_key",return_value="fake")
    @patch("barbearia.visit")
    def test_semantic_query_and_internal_reply(self,site,key,client):
        site.return_value = Haircut(self.day,self.slots)
        generate = client.return_value.models.generate_content
        generate.return_value.text = json.dumps(dict(pedido="",resposta="",acao="barbearia"))
        self.assertIn("15:30",self.say("Dá pra aparar as madeixas amanhã?"))
        self.assertEqual(site.call_args.args[0].day,self.day)
        self.history = self.store.load()
        generate.return_value.text = json.dumps(dict(pedido="",resposta="Use acao=nenhuma.",acao="nenhuma"))
        self.assertIn("reformular",self.say("E aí?"))
        self.assertNotIn("acao=",str(self.history))
        site.assert_called_once()

    def test_time_and_contact(self):
        for text,expected in [("19/12 às 15h","15:00"),("Quero um corte de cabelo",""),
                              ("às 15h30","15:30"),("às três da tarde","15:00"),("15:30","15:30")]:
            self.assertEqual(requested_hour(text),expected)
        with self.assertRaises(ValueError):
            contact("Teste","123")
