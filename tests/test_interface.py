import tkinter as tk
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from main import Studio
from memoria import Memory


class InterfaceTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.root = tk.Tk()
        self.app = Studio(self.root, Memory(Path(folder)/"test.db"))
        self.addCleanup(self.app.close)
        self.root.geometry("910x650+0+0")
        self.root.update()

    def test_diagnostics(self):
        ui = self.app
        ui.diagnostics()
        ui.events.put(("performance","Primeiro áudio   530 ms"))
        ui.process_events()
        self.root.update()
        self.assertEqual(ui.performance_text.get(),"Primeiro áudio   530 ms")
        self.assertTrue(ui.performance_win.winfo_viewable())
        self.assertFalse(ui.entry.winfo_viewable())

    def test_draft(self):
        ui = self.app
        self.assertFalse(ui.entry.winfo_viewable())
        self.assertFalse(ui.device.winfo_viewable())
        ui.chat_button.invoke()
        self.root.update()
        self.assertTrue(ui.entry.winfo_viewable())
        ui.entry.focus_force()
        ui.entry.insert("end","Minha mensagem")
        with patch.object(ui,"run") as run:
            ui.entry.event_generate("<Shift-Return>")
            self.root.update()
            run.assert_not_called()
            self.assertIn("\n",ui.entry.get("1.0","end-1c"))
            ui.entry.event_generate("<Return>")
            self.root.update()
            run.assert_called_once_with("text")
        ui.submitted = "Texto anterior"
        ui.history.append(("Texto anterior","Resposta"))
        ui.events.put(("reply",ui.history))
        ui.process_events()
        self.assertIn("Resposta",ui.chat.get("1.0","end"))
        self.assertIn("Minha mensagem",ui.entry.get("1.0","end"))
        ui.audio_button.invoke()
        self.root.update()
        self.assertFalse(ui.entry.winfo_viewable())
        self.assertTrue(ui.device.winfo_viewable())
        self.assertLessEqual(ui.device.master.winfo_reqheight(),ui.device.master.winfo_height())
        ui.audio_button.invoke()
        self.root.update()
        self.assertFalse(ui.device.winfo_viewable())
        ui.chat_button.invoke()
        self.assertIn("Minha mensagem",ui.entry.get("1.0","end"))

    def test_compact(self):
        ui = self.app
        ui.buttons["Clássica"].invoke()
        self.assertEqual(ui.mix.cget("state"),"disabled")
        ui.buttons["Neon"].invoke()
        self.assertEqual(ui.hz.get(),147)
        ui.organizer()
        panel = ui.panel
        panel.geometry("895x630+0+0")
        for page in panel.tabs.options:
            panel.tabs.select(page)
            self.root.update()
            self.assertTrue(page.winfo_viewable())
            self.assertLessEqual(panel.winfo_reqheight(),630)
            self.assertLessEqual(panel.winfo_reqwidth(),895)
            for other in panel.tabs.options:
                if other is not page:
                    self.assertFalse(other.winfo_viewable())
