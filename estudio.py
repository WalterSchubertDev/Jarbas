"""Janela principal e histórico do assistente."""
import tkinter as tk
from tkinter import ttk
from PIL import ImageTk
from time import monotonic
import numpy as np

from visual import (BG, PANEL, FIELD, MINT, VIOLET, MUTED, INK, EDGE, Button, WaveMotion,
                    buttons, card, editor, font, frame, label, orb_image, row, style, window)
from escuta import inputs
from voz import PRESETS


def heading(parent,title,icon):
    line = row(parent)
    glyph = label(line,icon,16,MINT)
    glyph.configure(font=("Segoe MDL2 Assets",-16))
    glyph.pack(side="left",padx=(0,9))
    label(line,title,17,INK,True).pack(side="left")
    return line


def timeline(box,history):
    box.configure(state="normal")
    box.delete("1.0","end")
    box.tag_configure("you",foreground=VIOLET,font=font(12,True),spacing1=4,spacing3=3)
    box.tag_configure("jarbas",foreground=MINT,font=font(12,True),spacing1=4,spacing3=3)
    box.tag_configure("body",spacing3=6)
    if not history:
        box.insert("end","JARBAS\n","jarbas")
        box.insert("end","Diga “Jarbas” ou escreva uma mensagem abaixo.\n","body")
    for request,answer in history:
        box.insert("end","VOCÊ\n","you")
        box.insert("end",request+"\n","body")
        box.insert("end","JARBAS\n","jarbas")
        box.insert("end",answer+"\n","body")
    box.see("end")
    box.after_idle(lambda:box.see("end"))
    box.configure(state="disabled")


def build(app):
    root = app.root
    style(root)
    window(root,"Jarbas   •   Assistente pessoal",1030,716,910,650)
    header = row(root,padx=24,pady=(14,12))
    brand = tk.Canvas(header,width=37,height=36,bg=BG,highlightthickness=0)
    brand.pack(side="left")
    for i,h in enumerate((8,17,27,14,21,10)):
        brand.create_line(3+i*6,18-h/2,3+i*6,18+h/2,width=3,fill=MINT,capstyle="round")
    label(header,"JARBAS",21,INK,True).pack(side="left",padx=(8,10))
    label(header,"0.7",12,MUTED).pack(side="left")
    for text,cmd,icon,kind in [
        ("Organizador e contas",app.organizer,"\ue713","soft"),
        ("Bandeja",app.tray,"\ue74b","flat"),
        ("Comandos",lambda:command_window(app),"\ue897","flat"),
        ("Histórico",app.show_history,"\ue81c","flat")]:
        Button(header,text,cmd,kind,icon).pack(side="right",padx=(6,0))

    main = frame(root)
    main.pack(fill="both",expand=True,padx=22,pady=(0,16))
    main.columnconfigure(0,minsize=318,weight=1)
    main.columnconfigure(1,minsize=540,weight=4)
    main.rowconfigure(0,weight=1)
    main.rowconfigure(1,minsize=196)
    def section(y,x):
        box = card(main)
        box.grid(row=y,column=x,sticky="nsew",pady=(14 if y else 0,0),padx=(14 if x else 0,0))
        return box.body

    control = section(0,0)
    top = row(control)
    label(top,"ASSISTENTE",12,MUTED,True).pack(side="left")
    state = label(top,"●   Em espera",12,MINT,True)
    state.pack(side="right")
    art = tk.Canvas(control,width=180,height=110,bg=PANEL,highlightthickness=0)
    art.pack(fill="both",expand=True)
    orb = art.create_image(0,0)
    motion = WaveMotion()
    last_size = 0
    moving = False
    def paint_wave(playback, now):
        nonlocal last_size,moving
        size = min(252,art.winfo_width(),art.winfo_height())
        if size < 4:
            return
        art.coords(orb,art.winfo_width()/2,art.winfo_height()/2)
        motion.advance(playback, now)
        if size!=last_size:
            art.idle = ImageTk.PhotoImage(orb_image(size),master=root)
            last_size = size
            moving = True
        if motion.level:
            image = orb_image(size,motion.level,motion.bands,motion.phase)
            art.frame = ImageTk.PhotoImage(image,master=root)
            art.itemconfigure(orb,image=art.frame)
            moving = True
        elif moving:
            art.itemconfigure(orb,image=art.idle)
            moving = False
    app.status = label(control,"Microfone desligado",15,INK,True,wraplength=275)
    app.status.configure(anchor="center",justify="center",height=2)
    app.status.pack(fill="x",pady=(0,7))
    app.toggle,_ = buttons(control,("Ativar escuta",app.switch,"main"),("Interromper",app.stop,"soft"))
    modes = row(control,pady=(8,0))
    ttk.Checkbutton(modes,text="Conversa · 15 s",variable=app.active,
                    command=app.change_mode).pack(side="left")
    app.cont_button = Button(modes,"Contínua",lambda:app.apply_control(
        "wake" if app.continuous else "continuous"),"flat","\ue720",height=29)
    app.cont_button.pack(side="right")

    mic = section(1,0)
    mic_header = heading(mic,"Microfone","\ue720")
    mic_indicator = tk.Canvas(mic_header,width=112,height=21,bg=PANEL,highlightthickness=0)
    mic_indicator.pack(side="right")
    ring = mic_indicator.create_oval(0,0,0,0,outline=VIOLET,state="hidden")
    dot = mic_indicator.create_oval(8,8,14,14,fill=MUTED,outline="")
    caption = mic_indicator.create_text(24,11,text="Sem fala",fill=MUTED,font=font(12,True),anchor="w")
    def paint_input(active, speaking, now):
        color = VIOLET if speaking else MUTED
        mic_indicator.itemconfigure(caption,fill=color,text="Você falando" if speaking else
                            "Sem fala" if active else "Inativo")
        mic_indicator.itemconfigure(dot,fill=color if active else EDGE)
        mic_indicator.itemconfigure(ring,state="normal" if speaking else "hidden")
        if speaking:
            radius = 7 + 2*np.sin(now*12)
            mic_indicator.coords(ring,11-radius,11-radius,11+radius,11+radius)
    app.inputs = inputs()
    app.device = ttk.Combobox(mic,values=list(app.inputs),state="readonly",width=8,font=font(13))
    selected = app.agenda.get("microphone")
    app.device.set(selected if selected in app.inputs else next(iter(app.inputs)))
    app.device.pack(fill="x",pady=(12,10))
    app.device.bind("<<ComboboxSelected>>",app.select_input)
    app.level = ttk.Progressbar(mic,maximum=60)
    app.level.pack(fill="x")
    buttons(mic,("Testar microfone",lambda:app.manual("test")),("Calibrar Jarbas",app.calibration,"on"),pady=(15,0))
    def animate():
        started = monotonic()
        speaking = False
        if root.winfo_viewable():
            live = app.listener is not None and not app.listener.is_set()
            playback = app.playback
            text = ("Falando" if app.playing else "Gravando" if app.capturing else
                    "Conversa contínua" if app.continuous and live and not app.busy else
                    "Escutando" if live or app.manual_input else "Processando" if app.busy else "Em espera")
            state.configure(text="●   "+text,fg=MINT if live else VIOLET if app.busy else MUTED)
            active = (live or app.manual_input) and not app.playing
            speaking = active and started < app.voice_until
            paint_input(active,speaking,started)
            paint_wave(playback,started)
        interval = 17 if app.playback or moving else 33 if speaking else 65
        delay = max(2,interval-int(1000*(monotonic()-started)))
        root.after(delay if root.winfo_viewable() else 500,animate)
    animate()

    chat = section(0,1)
    top = heading(chat,"Conversa","\ue8f2")
    Button(top,"Nova conversa",app.clear,"flat","\ue710",height=28).pack(side="right")
    app.heard = label(chat,"Os pedidos por voz são enviados ao Gemini.",13,MUTED,wraplength=480)
    app.heard.pack(fill="x",pady=(4,10))
    if app.history:
        app.heard.configure(text=f"Conversa retomada   ·   {len(app.history)} interações")
    bottom = frame(chat)
    bottom.pack(side="bottom",fill="x",pady=(10,0))
    label(bottom,"Mensagem ou frase para testar",13,MUTED).pack(anchor="w",pady=(0,5))
    app.entry = editor(bottom,1)
    def resize_draft(event):
        editor_box = app.entry
        if editor_box.edit_modified():
            editor_box.edit_modified(False)
            lines = int(editor_box.index("end-1c").split(".")[0])
            editor_box.configure(height=min(3,lines))
    app.entry.bind("<<Modified>>",resize_draft)
    buttons(bottom,("Falar uma vez",lambda:app.manual("mic"),"soft","\ue720"),
            ("Enviar",lambda:app.run("text"),"main","\ue724"),pady=(9,0))
    def submit(event):
        app.run("text")
        return "break"
    app.entry.bind("<Return>",submit)
    app.entry.bind("<Shift-Return>",lambda e:None)
    app.chat = editor(chat,3,True)
    timeline(app.chat,app.history[-25:])

    voice = section(1,1)
    top = heading(voice,"Estúdio de voz","\ue9d9")
    Button(top,"Salvar WAV",lambda:app.run("save"),"flat","\ue74e",height=28).pack(side="right")
    Button(top,"Ouvir frase",lambda:app.run("local"),"on","\ue768",height=28).pack(side="right")
    names = (*PRESETS,"Clássica")
    app.buttons = dict(zip(names,buttons(voice,*[(name,lambda n=name:app.choose(n)) for name in names],
                                        height=32,pady=(11,10),gap=5)))
    controls = row(voice)
    def slider(title,lo,hi,unit):
        col = frame(controls)
        col.pack(side="left",fill="x",expand=True,padx=10)
        cap = row(col)
        label(cap,title,13,MUTED).pack(side="left")
        value = label(cap,"",13,VIOLET,True)
        value.pack(side="right")
        scale = tk.Scale(col,from_=lo,to=hi,orient="horizontal",length=60,width=9,
                         sliderlength=18,bg=VIOLET,bd=0,relief="flat",sliderrelief="flat",
                         highlightthickness=0,troughcolor=EDGE,activebackground=MINT,
                         showvalue=False,command=lambda v:value.configure(text="—" if app.name=="Clássica" else v+unit))
        scale.pack(fill="x",pady=(8,0))
        scale.readout = value
        scale.unit = unit
        return scale
    app.hz = slider("Portadora",60,240," Hz")
    app.mix = slider("Vocoder",0,100,"%")
    app.choose(app.name)


def history_window(app):
    win = tk.Toplevel(app.root)
    window(win,"Jarbas   •   Histórico",920,580,720,440)
    head = row(win,padx=24,pady=16)
    label(head,"Histórico",22,INK,True).pack(side="left")
    Button(head,"Retomar conversa",app.restore,"main").pack(side="right")
    Button(head,"Excluir conversa",app.remove,"danger").pack(side="right",padx=8)
    side = card(win,pad=14)
    side.pack(side="left",fill="y",padx=(20,12),pady=(0,20))
    label(side.body,"CONVERSAS SALVAS",12,MUTED,True).pack(anchor="w",pady=(0,9))
    app.sessions = tk.Listbox(side.body,width=35,font=font(14),bg=PANEL,fg=INK,bd=0,
                              highlightthickness=0,selectbackground=EDGE,selectforeground=MINT,
                              activestyle="none",exportselection=False)
    app.sessions.pack(fill="both",expand=True)
    scroll = ttk.Scrollbar(side.body,orient="horizontal",command=app.sessions.xview)
    scroll.pack(fill="x")
    app.sessions.configure(xscrollcommand=scroll.set)
    app.sessions.bind("<<ListboxSelect>>",lambda _:app.preview())
    content = frame(win)
    content.pack(side="left",fill="both",expand=True,pady=(0,20),padx=(0,20))
    app.transcript = editor(content,4,True)


def command_window(app):
    if app.guide is not None and app.guide.winfo_exists():
        app.guide.deiconify()
        app.guide.lift()
        return
    win = app.guide = tk.Toplevel(app.root)
    window(win,"Jarbas   •   Comandos",680,600,570,430)
    label(win,"Comandos",23,INK,True).pack(anchor="w",padx=22,pady=(18,4))
    label(win,"Diga “Jarbas” antes do pedido ou digite na conversa.",14,MUTED).pack(anchor="w",padx=22)
    holder = frame(win)
    holder.pack(fill="both",expand=True,padx=22,pady=18)
    box = editor(holder)
    box.tag_configure("title",foreground=MINT,font=font(16,True),spacing1=12,spacing3=5)
    for title,lines in [
        ("Escuta",[
            "Modo conversa  —  ouve sem o nome até você mudar de modo. A fala detectada é enviada ao Gemini, inclusive em segundo plano.",
            "Conversa curta  —  aguarda por 15 segundos após cada resposta.",
            "Modo espera ou desligar microfone  —  espera “Jarbas” localmente.",
            "Pare de escutar, desligue ou modo privacidade  —  corta a entrada. Reative pela janela ou bandeja."]),
        ("Janela e navegação",[
            "Fique em segundo plano  •  Apareça  •  Fechar o programa",
            "Abra o histórico  •  Abrir organizador  •  Abrir integrações",
            "Abrir alarmes  •  Abrir memórias  •  Abrir rotinas"]),
        ("Voz e produtividade",[
            "Repita  •  Voz clássica  •  Voz Neon  •  Voz Disco  •  Modo silêncio",
            "Iniciar Pomodoro  •  Timer de 5 minutos  •  Resumo do dia",
            "Status do computador  •  Minhas tarefas  •  Agenda de hoje"]),
        ("Teclas",["Esc  —  interromper     •     Ctrl+M  —  pausar ou reativar     •     F1  —  comandos"])]:
        box.insert("end",title+"\n","title")
        box.insert("end","\n".join(lines)+"\n")
    box.configure(state="disabled")
