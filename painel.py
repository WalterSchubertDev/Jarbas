"""Controles manuais independentes do reconhecimento de voz."""
from datetime import datetime, timedelta
from queue import SimpleQueue
import tkinter as tk
from tkinter import filedialog, simpledialog, messagebox
from threading import Thread

from agenda import REPEAT, describe
from conexoes import Services, ServiceError
from ferramentas import execute


from organizador_ui import build_panel


def parse(value):
    return datetime.strptime(value.strip(),"%d/%m/%Y %H:%M")


class Panel(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.db = app.agenda
        self.svc = Services(self.db)
        self.jobs = SimpleQueue()
        self.pending = False
        self.protocol("WM_DELETE_WINDOW",self.hide_panel)
        build_panel(self)
        self.refresh()
        self.after(100,self.poll)

    def hide_panel(self):
        self.result.delete("1.0","end")
        self.withdraw()

    def refresh(self):
        self.rows = self.db.alarms()
        self.alarms.update([(i,datetime.fromisoformat(due).strftime("%d/%m/%Y  %H:%M:%S"),title,repeat)
                            for i,due,title,repeat in self.rows])
        self.items = self.db.facts()
        self.facts.update([(i,kind.title(),label,datetime.fromisoformat(updated).strftime("%d/%m/%Y"))
                           for i,kind,label,updated in self.items])
        names = [n for n in ("Gmail","Agenda","ClickUp","Loreto") if self.db.get("auth_"+n)]
        self.connected.configure(text="Conectados: " + (", ".join(names) or "nenhum"))
        self.mode.set(self.db.get("mode","normal"))

    def say(self,text):
        self.notice.configure(text=text)

    def schedule(self,minutes=0):
        try:
            when = datetime.now()+timedelta(minutes=minutes) if minutes else parse(self.when.get())
            row = self.db.schedule(self.title_box.get(),when,REPEAT[0] if minutes else self.repeat.get())
            self.refresh()
            self.say("Programado: "+describe(row))
        except ValueError:
            self.say("Use um título e uma data futura no formato DD/MM/AAAA HH:MM.")

    def cancel_alarm(self):
        if self.alarms.curselection():
            row = self.rows[self.alarms.curselection()[0]]
            if self.confirm("Cancelar todas as ocorrências?\n"+describe(row)):
                self.db.cancel(row[0])
                self.refresh()

    def remember(self):
        try:
            self.db.remember(self.kind.get(),self.fact.get())
            self.fact.delete(0,"end")
            self.refresh()
            self.say("Memória salva.")
        except ValueError as exc:
            self.say(str(exc))

    def forget(self):
        if self.facts.curselection() and self.confirm("Excluir da memória estruturada? O histórico permanece separado."):
            self.db.forget(self.items[self.facts.curselection()[0]][0])
            self.refresh()

    def settings(self):
        try:
            nums = {k:int(v.get()) for k,v in self.options.items()}
            if not (0<=nums["start"]<nums["end"]<=24 and 1<=nums["gap"]<=1440 and 1<=nums["limit"]<=30):
                raise ValueError
        except ValueError:
            self.say("Horas de 0 a 24 em ordem crescente, intervalo de 1 a 1440 min, limite de 1 a 30.")
            return
        for key,value in nums.items():
            self.db.set(key,value)
        self.db.set("proactive",int(self.proactive.get()))
        self.db.set("weather_alerts",int(self.weather_alerts.get()))
        self.db.set("listen_sounds",int(self.listen_sounds.get()))
        self.app.listen_sounds = self.listen_sounds.get()
        if not self.app.listen_sounds:
            self.app.cues.close()
        self.db.set("mode",self.mode.get())
        self.say("Rotinas atualizadas.")

    def routine(self):
        self.say(execute(self.db,{"acao":"rotina"},self.confirm))
        self.refresh()

    def confirm(self,msg):
        return messagebox.askyesno("Confirmar ação",msg,parent=self)

    def job(self,fn,callback=None):
        if self.pending:
            self.say("Aguarde a operação atual.")
            return
        self.pending = True
        self.say("Aguarde… Se o navegador abrir, conclua o login.")
        self.result.delete("1.0","end")
        def work():
            try:
                self.jobs.put((True,fn(),callback))
            except ServiceError as exc:
                self.jobs.put((False,str(exc),None))
            except Exception:
                self.jobs.put((False,"Falha na conexão. Confira credenciais, permissões e rede.",None))
        Thread(target=work,daemon=True).start()

    def poll(self):
        if not self.jobs.empty():
            ok,data,callback = self.jobs.get()
            self.pending = False
            self.say("Concluído." if ok else data)
            self.refresh()
            if ok and callback:
                callback(data)
            elif ok and self.state() != "withdrawn":
                self.result.insert("end",data)
        self.after(100,self.poll)

    def google(self,name):
        path = filedialog.askopenfilename(parent=self,title="Selecione o JSON OAuth do aplicativo para computador",filetypes=[("OAuth","*.json")])
        if path:
            self.job(lambda:self.svc.login(name,path))

    def disconnect(self):
        if self.pending:
            return
        for name in ("Gmail","Agenda","ClickUp","Loreto"):
            if self.db.get("auth_"+name) and self.confirm(f"Remover acesso local a {name}?"):
                self.svc.disconnect(name)
        self.result.delete("1.0","end")
        self.refresh()

    def barber(self):
        from barbearia import contact, SHOP
        name = simpledialog.askstring(SHOP,"Nome para a reserva no Loreto",parent=self)
        if not name:
            return
        phone = simpledialog.askstring(SHOP,"Celular com DDD. O Jarbas enviará esses dados ao Loreto\n"
                                       "somente após você confirmar um corte.",show="*",parent=self)
        if not phone:
            return
        try:
            self.svc.save("Loreto",contact(name,phone))
        except ValueError as error:
            self.say(str(error))
            return
        self.refresh()
        self.say("Dados salvos. Experimente “Marque um corte de cabelo para sábado”.")

    def clickup(self):
        token = simpledialog.askstring("ClickUp","Token pessoal do ClickUp",show="*",parent=self)
        if not token:
            return
        token = token.strip()
        def choose(teams):
            if not teams:
                self.say("Nenhum Workspace acessível.")
                return
            choices = "\n".join(f"{i+1}. {x['name']}" for i,x in enumerate(teams))
            pos = simpledialog.askinteger("Workspace",choices+"\nNúmero do Workspace:",minvalue=1,maxvalue=len(teams),parent=self)
            if not pos:
                return
            team = str(teams[pos-1]["id"])
            lid = simpledialog.askstring("Lista","ID numérico da lista de destino. Deixe vazio para somente consulta.",parent=self)
            if lid is not None:
                self.job(lambda:self.svc.configure_click(token,team,lid.strip()))
        self.job(lambda:self.svc.workspaces(token),choose)

    def command(self,action,filter_date=False):
        data = dict(acao=action,titulo=self.filter.get() if action=="gmail" else self.subject.get())
        try:
            if action in ("agenda","evento","criar_tarefa","resumo") or filter_date:
                data["quando"] = parse(self.date.get()).isoformat()
            if action=="evento":
                data["minutos"] = int(self.duration.get())
        except ValueError:
            self.say("Confira DD/MM/AAAA HH:MM e duração em minutos.")
            return
        self.job(lambda:execute(self.db,data,self.app.approve))
