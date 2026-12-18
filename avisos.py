import tkinter as tk
from datetime import datetime
import sqlite3
import winsound
import ctypes

from agenda import Agenda, describe
from painel import Panel
from visual import BG, MINT, INK, SOFT, font, label, Button


def available():
    state = ctypes.c_int()
    result = ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state))
    return result == 0 and state.value == 5


class Notifications:
    def init_notices(self):
        self.agenda = Agenda(self.store)
        self.panel = None
        self.alert = None
        self.icon = None
        self.ticks = 0
        self.root.after(800,self.tick)

    def organizer(self):
        if self.panel is None:
            self.panel = Panel(self)
        else:
            self.panel.refresh()
            self.panel.deiconify()
        self.panel.lift()

    def approve(self, msg, cancel=None):
        from concurrent.futures import Future
        reply = Future()
        self.events.put(("approve",(msg,cancel,reply)))
        while not reply.done():
            if (cancel and cancel.is_set()) or self.closed.is_set():
                return False
            self.closed.wait(.05)
        return reply.result() and not (cancel and cancel.is_set())

    def show_result(self,text):
        self.restore_window()
        self.organizer()
        self.panel.tabs.select(self.panel.online)
        self.panel.result.delete("1.0","end")
        self.panel.result.insert("end",text)
        self.panel.say("Consulta por voz ou texto • conteúdo externo fora do histórico")

    def tick(self):
        try:
            now = datetime.now()
            due = self.agenda.due(now)
            if due and self.alert is None:
                self.ring(due[0])
            elif (self.alert is None and self.ticks % 60 == 0 and
                  not self.busy and not self.capturing and available()):
                text = self.agenda.suggestion(now)
                if text:
                    self.toast(text)
            self.ticks += 1
        except sqlite3.Error:
            self.status.configure(text="Não foi possível verificar os alarmes. Confira o banco local.")
        finally:
            self.root.after(1000,self.tick)

    def toast(self,text):
        win = tk.Toplevel(self.root)
        win.title("Jarbas • Sugestão")
        win.configure(bg=BG,padx=20,pady=18)
        win.attributes("-topmost",True)
        label(win,"JARBAS   /   SUGESTÃO",12,MINT,True).pack(anchor="w")
        label(win,text,16,wraplength=380).pack(pady=16)
        Button(win,"Dispensar",win.destroy).pack(anchor="e")
        win.after(25000,win.destroy)

    def ring(self,row):
        self.alert = win = tk.Toplevel(self.root)
        self.stop()
        win.title("Jarbas • Alarme")
        win.configure(bg=BG,padx=22,pady=20)
        win.attributes("-topmost",True)
        label(win,"ALARME   /   "+describe(row).split(" • ")[1],13,MINT,True).pack(anchor="w")
        label(win,row[2],22,INK,True,wraplength=440).pack(anchor="w",pady=18)
        def finish(snooze=False):
            self.agenda.finish(row,snooze)
            self.alert = None
            win.destroy()
            if self.panel:
                self.panel.refresh()
            self.root.after(500,self.resume)
        win.protocol("WM_DELETE_WINDOW",finish)
        for name,cmd,color,fg in (("Adiar 5 min",lambda:finish(True),SOFT,INK),("Concluir",finish,MINT,BG)):
            tk.Button(win,text=name,command=cmd,font=font(14,True),bg=color,fg=fg,
                      activebackground=INK,activeforeground=BG,relief="flat",width=16,
                      cursor="hand2",pady=6).pack(side="left",padx=4)
        def beep():
            if self.alert is not win:
                return
            if row not in self.agenda.alarms():
                finish()
                return
            winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
            self.root.after(3000,beep)
        beep()

    def restore_window(self):
        self.root.deiconify()
        self.root.lift()

    def tray(self):
        if not self.icon:
            import pystray
            from PIL import Image, ImageDraw
            image = Image.new("RGB",(64,64),"#101319")
            draw = ImageDraw.Draw(image)
            draw.arc((13,12,51,51),0,180,fill="#74edc5",width=8)
            draw.line((48,10,48,33),fill="#74edc5",width=8)
            menu = pystray.Menu(
                pystray.MenuItem("Abrir Jarbas",lambda:self.events.put(("show",None)),default=True),
                pystray.MenuItem("Aguardar Jarbas",lambda:self.events.put(("tray_mode","wake"))),
                pystray.MenuItem("Conversa contínua",lambda:self.events.put(("tray_mode","continuous"))),
                pystray.MenuItem("Pausar microfone",lambda:self.events.put(("tray_mode","privacy"))),
                pystray.MenuItem("Sair",lambda:self.events.put(("exit",None))))
            self.icon = pystray.Icon("Jarbas",image,"Jarbas 0.7",menu)
            def ready(icon):
                icon.visible = True
                self.events.put(("hide",None))
            self.icon.run_detached(setup=ready)
        else:
            self.hide()

    def hide(self):
        if self.guide and self.guide.winfo_exists():
            self.guide.withdraw()
        if self.panel:
            self.panel.hide_panel()
        if self.transcript and self.transcript.winfo_exists():
            self.transcript.winfo_toplevel().withdraw()
        self.root.withdraw()
