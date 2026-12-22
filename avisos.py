import tkinter as tk
from datetime import datetime
import sqlite3
import winsound
import ctypes
from concurrent.futures import Future
from threading import Thread
from time import monotonic

from agenda import Agenda, describe
from clima import weather, local_now
from detalhes import Result
from lembretes import CalendarNotice, CalendarWatch, announcement
from painel import Panel
from visual import BG, MINT, INK, SOFT, font, label, Button


def available():
    state = ctypes.c_int()
    result = ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state))
    return result == 0 and state.value == 5


class Notifications:
    def init_notices(self):
        self.agenda = Agenda(self.store)
        self.calendar_watch = CalendarWatch(self.agenda)
        self.panel = None
        self.alert = None
        self.icon = None
        self.ticks = 0
        self.weather_pending = None
        self.weather_after = monotonic()+45
        self.root.after(800,self.tick)

    def organizer(self):
        if self.panel is None:
            self.panel = Panel(self)
        else:
            self.panel.refresh()
            self.panel.deiconify()
        self.panel.lift()

    def approve(self, msg, cancel=None):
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
            failed = self.calendar_watch.error
            notice = self.calendar_watch.due(now)
            if self.calendar_watch.error and not failed:
                self.heard.configure(text="Não consegui atualizar os lembretes do Google Agenda. Tentarei novamente.")
            if due and self.alert is None:
                self.ring(due[0])
            elif notice and self.alert is None:
                self.ring(notice)
            elif self.alert is None and self.ticks % 5 == 0:
                announced = self.weather_tick()
                if (not announced and self.ticks % 60 == 0 and
                        not self.busy and not self.capturing and available()):
                    text = self.agenda.suggestion(now)
                    if text:
                        self.toast(text)
            self.ticks += 1
        except sqlite3.Error:
            self.status.configure(text="Não foi possível verificar os alarmes. Confira o banco local.")
        finally:
            self.root.after(1000,self.tick)

    def weather_tick(self):
        if monotonic()<self.weather_after:
            return False
        now = local_now()
        if (self.agenda.get("weather_alerts","1")!="1" or
                not int(self.agenda.get("start",8)) <= now.hour < int(self.agenda.get("end",23)) or
                self.agenda.get("mode","normal") in ("trabalho","silêncio")):
            self.weather_pending = None
            self.weather_after = monotonic()+60
            return False
        if self.weather_pending is None:
            future = self.weather_pending = Future()
            results = self.weather_results = {}
            def check():
                try:
                    future.set_result(weather(automatic=True,results=results))
                except Exception:
                    future.set_result({})
            Thread(target=check,daemon=True).start()
            return False
        if not self.weather_pending.done() or self.busy or self.capturing or self.follow or self.confirm_listening or self.queued_audio is not None:
            return False
        updates = self.weather_pending.result()
        self.weather_pending = None
        self.weather_after = monotonic()+1200
        if not updates:
            return False
        date = now.date().isoformat()
        seen = set(self.agenda.get("weather_seen").split())
        seen = {key for key in seen if key.startswith(date+"/")}
        fresh = [msg for key,msg in updates.items() if date+"/"+key not in seen]
        if not fresh:
            return False
        self.agenda.set("weather_seen"," ".join(seen | {date+"/"+key for key in updates}))
        message = " ".join(fresh)
        if getattr(self,"weather_results",None) and not self.history.proposal:
            self.history.result = Result(self.weather_results,"clima")
            self.history.last_query = dict(acao="clima",quando=date)
            self.history.query_turn = len(self.history)
        self.toast(message,"TEMPO EM PORTO ALEGRE")
        self.run("weather",alert_text=message)
        return True

    def toast(self,text,heading="SUGESTÃO"):
        win = tk.Toplevel(self.root)
        win.title("Jarbas • Sugestão")
        win.configure(bg=BG,padx=20,pady=18)
        win.attributes("-topmost",True)
        label(win,"JARBAS   /   "+heading,12,MINT,True).pack(anchor="w")
        label(win,text,16,wraplength=380).pack(pady=16)
        Button(win,"Dispensar",win.destroy).pack(anchor="e")
        win.after(25000,win.destroy)

    def ring(self,row):
        self.alert = win = tk.Toplevel(self.root)
        self.stop()
        event = isinstance(row,CalendarNotice)
        heading = "AGENDA   /   "+row.start.strftime("%d/%m/%Y %H:%M") if event else "ALARME   /   "+describe(row).split(" • ")[1]
        win.title("Jarbas • Lembrete")
        win.configure(bg=BG,padx=22,pady=20)
        win.attributes("-topmost",True)
        label(win,heading,13,MINT,True).pack(anchor="w")
        label(win,row.title if event else row[2],22,INK,True,wraplength=440).pack(anchor="w",pady=18)
        def finish(snooze=False,*,dismiss=True):
            if self.alert is not win:
                return
            self.cancel.set()
            if dismiss:
                if event:
                    self.calendar_watch.finish(row,snooze,datetime.now())
                else:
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
        def announce():
            if self.alert is not win:
                return
            if event:
                if row not in self.calendar_watch.events or self.agenda.due(datetime.now()):
                    finish(dismiss=False)
                    return
            elif row not in self.agenda.alarms():
                finish(dismiss=False)
                return
            if self.busy or self.listener:
                self.root.after(150,announce)
                return
            if not event or self.agenda.get("mode")!="silêncio":
                title = row.message(datetime.now()) if event else row[2]
                self.run("alert",alert_text=announcement(title))
            self.root.after(12000,repeat)

        def repeat():
            if self.alert is win:
                if not self.busy:
                    winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
                announce()
        winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
        self.root.after(450,announce)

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
            self.icon = pystray.Icon("Jarbas",image,"Jarbas 0.8",menu)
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
