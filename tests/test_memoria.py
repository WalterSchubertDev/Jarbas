import json
import os
import tkinter as tk
from main import Studio
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from gemini import ask
from memoria import Memory


class HistoryTests(TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "teste.db"
        self.db = Memory(self.path)
        self.first = self.db.load()
        self.first.append(("Minha bicicleta se chama Pérola.", "Anotado."))
        self.db.save(self.first)

    def test_restart_select_delete(self):
        self.assertEqual(Memory(self.path).load(), self.first)
        second = self.db.select()
        self.assertFalse(Memory(self.path).load())
        second.append(("Pão ou café?", "Café."))
        self.db.save(second)
        self.assertEqual(len(self.db.sessions()), 2)
        self.assertTrue(self.db.recall("perola", second.session))
        self.assertEqual(self.db.select(self.first.session), self.first)
        self.db.delete(self.first.session)
        self.assertFalse(Memory(self.path).load())
        self.assertFalse(self.db.recall("pérola", second.session))
        self.assertEqual(self.db.load(second.session), second)

    @patch("main.messagebox.askyesno", return_value=True)
    def test_browser(self, confirm):
        root = tk.Tk()
        root.withdraw()
        ui = Studio(root, self.db)
        try:
            ui.clear()
            ui.show_history()
            self.assertIn("Pérola", ui.transcript.get("1.0", "end"))
            ui.restore()
            self.assertEqual(ui.history, self.first)
            ui.show_history()
            ui.remove()
            self.assertEqual(self.db.sessions(), [])
            self.assertFalse(ui.history)
        finally:
            ui.close()

    @patch.dict(os.environ, GEMINI_API_KEY="test", JARBAS_NOME="Lu")
    @patch("gemini.client_for")
    def test_lookup(self, client):
        current = self.db.select()
        generate = client.return_value.models.generate_content
        generate.side_effect = [Mock(text=json.dumps(dict(pedido="teste", buscar="bicicleta",
                                                         resposta="Buscando."))),
                                Mock(text="Pérola.")]
        self.assertEqual(ask("Qual o nome da bicicleta?", current), "Pérola.")
        self.assertIn("Pérola", generate.call_args.kwargs["contents"][-1].parts[0].text)
        self.assertIn("Lu", generate.call_args.kwargs["config"].system_instruction)
        self.assertEqual(current, [("Qual o nome da bicicleta?", "Pérola.")])
