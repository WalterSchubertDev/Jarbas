import tkinter as tk
from tkinter import ttk
from datetime import datetime,timedelta

from agenda import CALENDAR_ALERTS, KINDS, MODES, REPEAT
from visual import (BG, PANEL, MUTED, INK, MINT, VIOLET, Button, buttons, card, editor,
                    font, frame, label, row, window)


def field(parent, title, initial="", values=None):
    label(parent,title,13,MUTED,True).pack(anchor="w",pady=(0,5))
    if values:
        widget = ttk.Combobox(parent,values=values,state="readonly",width=8,font=font())
        widget.set(initial)
    else:
        widget = ttk.Entry(parent,width=8,font=font())
        widget.insert(0,initial)
    widget.pack(fill="x")
    return widget


def columns(parent,count,pady=(0,12)):
    bar = row(parent,pady=pady)
    fields = []
    for i in range(count):
        col = frame(bar)
        col.pack(side="left",expand=True,fill="x",padx=(12 if i else 0,0))
        fields.append(col)
    return fields


def block(parent,expand=False,pady=(0,12)):
    box = card(parent,pad=16)
    box.pack(fill="both" if expand else "x",expand=expand,pady=pady)
    return box.body


class List:
    def __init__(self,parent,title,columns,empty,cmd):
        body = block(parent,True,(0,0))
        top = row(body,pady=(0,12))
        self.title = title
        self.caption = label(top,title,17,INK,True)
        self.caption.pack(side="left")
        self.remove = Button(top,"Excluir",cmd,"danger","\ue74d",height=30)
        self.remove.pack(side="right")
        titles = [s for s,_ in columns]
        holder = frame(body)
        holder.pack(fill="both",expand=True)
        self.tree = tree = ttk.Treeview(holder,columns=titles,show="headings",
                                        selectmode="browse",height=3)
        for name,width in columns:
            tree.heading(name,text=name,anchor="w")
            tree.column(name,width=width,minwidth=65,stretch=width>180)
        scroll = ttk.Scrollbar(holder,command=tree.yview)
        scroll.pack(side="right",fill="y")
        tree.configure(yscrollcommand=scroll.set)
        tree.pack(fill="both",expand=True)
        self.empty = label(tree.master,empty,14,MUTED)
        self.empty.configure(bg="#0e1520")
        self.detail = label(body,"",13,MUTED,wraplength=570)
        self.detail.configure(height=2)
        self.detail.pack(fill="x",pady=(6,0))
        tree.bind("<<TreeviewSelect>>",self.describe)

    def describe(self,event=None):
        self.detail.configure(text="   •   ".join(map(str,self.tree.item(self.tree.selection()[0],"values"))) if self.tree.selection() else "")

    def update(self,items):
        saved = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for key,*values in items:
            self.tree.insert("","end",iid=str(key),values=values)
        if saved and self.tree.exists(saved[0]):
            self.tree.selection_set(saved[0])
        self.describe()
        self.caption.configure(text=f"{self.title}   ·   {len(items)}")
        if items:
            self.empty.place_forget()
        else:
            self.empty.place(relx=.5,rely=.59,anchor="center")

    def curselection(self):
        sel = self.tree.selection()
        return [self.tree.index(sel[0])] if sel else []


class Pages:
    def __init__(self, panel):
        self.panel = panel
        self.nav = frame(panel,PANEL,width=200)
        self.nav.pack(side="left",fill="y")
        self.nav.pack_propagate(False)
        label(self.nav,"JARBAS",21,MINT,True).pack(anchor="w",padx=21,pady=(24,2))
        label(self.nav,"Organizador",15,MUTED).pack(anchor="w",padx=21,pady=(0,28))
        Button(self.nav,"Voltar ao assistente",panel.hide_panel,"soft","\ue72b").pack(
            side="bottom",fill="x",padx=12,pady=18)
        self.area = frame(panel)
        self.area.pack(fill="both",expand=True,padx=22,pady=(16,12))
        self.title = label(self.area,"",24,INK,True)
        self.title.pack(fill="x")
        self.subtitle = label(self.area,"",13,MUTED)
        self.subtitle.pack(fill="x",pady=(2,14))
        panel.notice = label(self.area,"Horário local do Windows",13,MINT,wraplength=625)
        panel.notice.pack(side="bottom",fill="x",pady=(10,0))
        self.options = {}

    def add(self,name,icon,desc):
        page = frame(self.area)
        btn = Button(self.nav,name,lambda:self.select(page),"flat",icon,height=43)
        btn.pack(fill="x",padx=11,pady=3)
        self.options[page] = (btn,name,desc)
        return page

    def select(self,page):
        for p,(button,name,desc) in self.options.items():
            p.pack_forget()
            button.update_style("on" if p is page else "flat")
        page.pack(fill="both",expand=True)
        _,name,desc = self.options[page]
        self.title.configure(text=name)
        self.subtitle.configure(text=desc)


def build_panel(panel):
    window(panel,"Jarbas   •   Organizador e contas",972,690,895,630)
    tabs = panel.tabs = Pages(panel)
    alarm = tabs.add("Alarmes","\ue823","Mantenha o Jarbas aberto e o computador acordado para receber os avisos.")
    facts = tabs.add("Memórias","\ue8f1","As 20 memórias mais recentes, exceto notas, personalizam as respostas do Gemini.")
    online = panel.online = tabs.add("Contas e tarefas","\ue8fa","Os resultados ficam nesta janela. Confirme cada criação antes de enviá-la.")
    prefs = tabs.add("Rotinas","\ue713","Defina quando o Jarbas pode tomar a iniciativa.")
    tabs.pages = dict(alarms=alarm,facts=facts,online=online,routines=prefs)
    default = (datetime.now()+timedelta(hours=1)).strftime("%d/%m/%Y %H:%M")

    form = block(alarm)
    panel.title_box = field(form,"Lembrete","Alarme")
    date,recur,calendar = columns(form,3,(12,14))
    panel.when = field(date,"Data e hora   ·   DD/MM/AAAA HH:MM",default)
    panel.repeat = field(recur,"Repetição",REPEAT[0],REPEAT)
    panel.calendar_alert = field(calendar,"Avisar • Google Agenda",panel.db.get("calendar_alert","No início"),tuple(CALENDAR_ALERTS))
    panel.calendar_alert.bind("<<ComboboxSelected>>",lambda _:panel.db.set("calendar_alert",panel.calendar_alert.get()))
    buttons(form,("Programar",panel.schedule,"main","\ue710"),
            ("Timer de 5 min",lambda:panel.schedule(5)),
            ("Timer de 25 min",lambda:panel.schedule(25)))
    panel.alarms = List(alarm,"Próximos avisos",[("Data e hora",165),("Lembrete",235),("Repetição",110)],
                        "Nenhum alarme programado",panel.cancel_alarm)

    form = block(facts)
    panel.kind = field(form,"Categoria",KINDS[0],KINDS)
    panel.fact = field(row(form,pady=12),"Conteúdo")
    panel.fact.bind("<Return>",lambda e:panel.remember())
    Button(form,"Guardar memória",panel.remember,"main","\ue710").pack(anchor="w")
    panel.facts = List(facts,"Memórias salvas",[("Categoria",115),("Conteúdo",280),("Atualizada",118)],
                       "Nenhuma memória cadastrada",panel.forget)

    form = block(online)
    panel.connected = label(form,"",13,MINT,True)
    panel.connected.pack(anchor="w",pady=(0,8))
    buttons(form,("Conectar Gmail",lambda:panel.google("Gmail")),
            ("Conectar Agenda",lambda:panel.google("Agenda")),
            ("ClickUp",panel.clickup),("Barbearia",panel.barber),("Desconectar",panel.disconnect,"danger"),height=32)
    form = block(online)
    search,date = columns(form,2,(0,8))
    panel.filter = field(search,"Busca no Gmail")
    panel.date = field(date,"Data e hora   ·   DD/MM/AAAA HH:MM",default)
    buttons(form,("Ler Gmail",lambda:panel.command("gmail")),("Ver dia",lambda:panel.command("agenda")),
            ("Minhas tarefas",lambda:panel.command("clickup")),("Prazos do dia",lambda:panel.command("clickup",True)),height=32)
    title,minutes = columns(form,2,(10,9))
    panel.subject = field(title,"Título do evento ou tarefa")
    panel.duration = field(minutes,"Duração do evento em minutos","30")
    buttons(form,("Resumo do dia",lambda:panel.command("resumo"),"main"),
            ("Criar evento",lambda:panel.command("evento")),
            ("Criar tarefa com prazo",lambda:panel.command("criar_tarefa")),height=34)
    results = block(online,True,(0,0))
    label(results,"Resultados",15,INK,True).pack(anchor="w",pady=(0,6))
    panel.result = editor(results,2)

    form = block(prefs)
    panel.mode = field(form,"Modo do assistente",panel.db.get("mode","normal"),MODES)
    label(form,"Trabalho e silêncio pausam sugestões. Os alarmes continuam sonoros.",13,MUTED,wraplength=568).pack(fill="x",pady=(6,0))
    form = block(prefs)
    panel.proactive = tk.BooleanVar(value=panel.db.get("proactive")=="1")
    ttk.Checkbutton(form,text="Sugerir pausas, projetos e resumo do dia",variable=panel.proactive).pack(anchor="w")
    panel.weather_alerts = tk.BooleanVar(value=panel.db.get("weather_alerts","1")=="1")
    panel.listen_sounds = tk.BooleanVar(value=panel.db.get("listen_sounds","1")=="1")
    switches = row(form)
    ttk.Checkbutton(switches,text="Chuva e INMET • Porto Alegre",variable=panel.weather_alerts).pack(side="left")
    ttk.Checkbutton(switches,text="Sons de escuta",variable=panel.listen_sounds).pack(side="right")
    fields = columns(form,2,(9,0))+columns(form,2,(8,10))
    panel.options = {k:field(box,title,panel.db.get(k,default)) for box,(k,title,default) in zip(fields,[
        ("start","A partir da hora","8"),("end","Até a hora","23"),
        ("gap","Intervalo em minutos","45"),("limit","Limite por dia","5")])}
    Button(form,"Salvar preferências",panel.settings,"main","\ue74e").pack(anchor="w")
    form = block(prefs,pady=(0,0))
    label(form,"A rotina de trabalho abre Gmail, Google Agenda e ClickUp no navegador.",13,MUTED,wraplength=565).pack(anchor="w",pady=(0,10))
    buttons(form,("Iniciar trabalho",panel.routine,"on"),("Ocultar na bandeja",panel.app.tray))
    tabs.select(alarm)
