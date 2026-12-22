"""Janela principal e histórico do assistente."""
import tkinter as tk
from tkinter import ttk
from PIL import ImageTk
from time import monotonic
import numpy as np

from visual import (BG, PANEL, FIELD, MINT, VIOLET, MUTED, INK, EDGE, Button, WaveMotion,
                    buttons, card, editor, font, frame, label, orb_image, row, style, window)
from escuta import inputs
from sinais import outputs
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
    header = row(root,padx=24,pady=(18,8))
    label(header,"J A R B A S",17,INK,True).pack(side="left")
    main = frame(root)
    main.pack(fill="both",expand=True,padx=24,pady=(0,22))
    main.columnconfigure(0,weight=1)
    main.rowconfigure(0,weight=1)
    control = frame(main)
    control.grid(row=0,column=0,sticky="nsew")
    panels = {}
    for name in ("chat","audio"):
        panel = card(main)
        panel.configure(width=416,height=1)
        panel.pack_propagate(False)
        panels[name] = panel

    app.drawer = None
    def toggle_drawer(name):
        if app.drawer:
            panels[app.drawer].grid_remove()
            tabs[app.drawer].update_style("flat")
        app.drawer = None if app.drawer == name else name
        if app.drawer:
            panels[name].grid(row=0,column=1,sticky="ns",padx=(16,0))
            tabs[name].update_style("on")
            (app.entry if name=="chat" else app.device).focus_set()
        else:
            tabs[name].focus_set()
    tabs = {
        "chat": Button(header,"Conversa",lambda:toggle_drawer("chat"),"flat","\ue8f2"),
        "audio": Button(header,"Áudio",lambda:toggle_drawer("audio"),"flat","\ue767")
    }
    app.chat_button = tabs["chat"]
    app.audio_button = tabs["audio"]
    root.bind("<Control-t>",lambda _:toggle_drawer("chat"))
    for button in (
        Button(header,"Bandeja",app.tray,"flat","\ue74b"),
        Button(header,"Comandos",lambda:command_window(app),"flat","\ue897"),
        Button(header,"Organizador",app.organizer,"flat","\ue713"),
        tabs["audio"],tabs["chat"]
    ):
        button.pack(side="right",padx=(4,0))

    state = label(control,"●   Em espera",13,MINT,True)
    state.pack(pady=(22,5))
    mic_indicator = tk.Canvas(control,width=114,height=21,bg=BG,highlightthickness=0)
    mic_indicator.pack(pady=(0,10))
    art = tk.Canvas(control,width=180,height=110,bg=BG,highlightthickness=0)
    art.pack(fill="both",expand=True)
    orb = art.create_image(0,0)
    motion = WaveMotion()
    last_size = 0
    moving = False
    def paint_wave(playback, now):
        nonlocal last_size,moving
        size = min(392,art.winfo_width(),art.winfo_height())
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
    app.status = label(control,"Microfone desligado",15,INK,True,wraplength=390)
    app.status.configure(anchor="center",justify="center",height=2)
    app.status.pack(fill="x",pady=(0,12))
    actions = frame(control)
    actions.pack(pady=(0,6))
    app.toggle = Button(actions,"Ativar escuta",app.toggle_conversation,"main","\ue720",width=158,height=40)
    app.toggle.pack(side="left")
    Button(actions,"Falar uma vez",lambda:app.manual("mic"),height=40).pack(side="left",padx=8)
    Button(actions,"Interromper",app.stop,"flat","\ue71a",height=40).pack(side="left")

    mic = panels["audio"].body
    mic_header = heading(mic,"Microfone","\ue720")
    ring = mic_indicator.create_oval(0,0,0,0,outline=VIOLET,state="hidden")
    dot = mic_indicator.create_oval(8,8,14,14,fill=VIOLET,outline="",state="hidden")
    caption = mic_indicator.create_text(24,11,text="Você falando",fill=VIOLET,font=font(12,True),anchor="w",state="hidden")
    def paint_input(speaking, now):
        for item in (ring,dot,caption):
            mic_indicator.itemconfigure(item,state="normal" if speaking else "hidden")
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
    modes = row(mic,pady=(16,0))
    ttk.Checkbutton(modes,text="Conversa · 15 s",variable=app.active,
                    command=app.change_mode).pack(side="left")
    app.cont_button = Button(modes,"Contínua",lambda:app.apply_control(
        "pause" if app.continuous else "continuous"),"flat","\ue720",height=30)
    app.cont_button.pack(side="right")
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
            paint_input(speaking,started)
            paint_wave(playback,started)
        interval = 17 if app.playback or moving else 33 if speaking else 65
        delay = max(2,interval-int(1000*(monotonic()-started)))
        root.after(delay if root.winfo_viewable() else 500,animate)
    animate()

    chat = panels["chat"].body
    top = heading(chat,"Conversa","\ue8f2")
    Button(top,"Nova",app.clear,"flat","\ue710",height=28).pack(side="right")
    Button(top,"Histórico",app.show_history,"flat","\ue81c",height=28).pack(side="right")
    app.heard = label(chat,"Pedidos por voz podem ser enviados ao Gemini.",13,MUTED,wraplength=365)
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
    buttons(bottom,("Enviar",lambda:app.run("text"),"main","\ue724"),pady=(9,0))
    def submit(event):
        app.run("text")
        return "break"
    app.entry.bind("<Return>",submit)
    app.entry.bind("<Shift-Return>",lambda e:None)
    app.chat = editor(chat,3,True)
    timeline(app.chat,app.history[-25:])

    cue_row = row(mic,pady=(9,3))
    label(cue_row,"Saída do toque",13,MUTED).pack(side="left")
    Button(cue_row,"Testar toque",lambda:app.cues.play(True),"on","\ue767",height=30).pack(side="right")
    devices = outputs()
    app.cue_device = ttk.Combobox(mic,values=list(devices),state="readonly",width=8,font=font(13))
    selected = app.agenda.get("cue_output")
    app.cue_device.set(selected if selected in devices else next(iter(devices)))
    app.cues.device = devices[app.cue_device.get()]
    def select_cue(event):
        app.agenda.set("cue_output",app.cue_device.get())
        app.cues.close()
        app.cues.device = devices[app.cue_device.get()]
        app.cues.play(True)
    app.cue_device.bind("<<ComboboxSelected>>",select_cue)
    app.cue_device.pack(fill="x")
    frame(mic,EDGE,height=1).pack(fill="x",pady=10)
    voice = mic
    heading(voice,"Estúdio de voz","\ue9d9")
    names = (*PRESETS,"Clássica")
    for group in (names[:3],names[3:]):
        presets = buttons(voice,*[(name,lambda n=name:app.choose(n)) for name in group],
                          height=32,pady=(10,0),gap=6)
        app.buttons.update(zip(group,presets))
    controls = row(voice,pady=12)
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
    label(voice,"Prévia com o rascunho da conversa ou a última resposta.",13,MUTED).pack(anchor="w")
    buttons(voice,("Ouvir frase",lambda:app.run("local"),"on","\ue768"),
            ("Salvar WAV",lambda:app.run("save"),"soft","\ue74e"),pady=(10,0))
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


def performance_window(app):
    existing = getattr(app,"performance_win",None)
    if existing and existing.winfo_exists():
        existing.deiconify()
        existing.lift()
        return
    win = app.performance_win = tk.Toplevel(app.root)
    window(win,"Jarbas   •   Desempenho",460,465,435,420)
    label(win,"Último pedido",22,INK,True).pack(anchor="w",padx=22,pady=(18,8))
    box = card(win)
    box.pack(fill="both",expand=True,padx=20,pady=8)
    app.performance_text = tk.StringVar(win,value=app.performance)
    label(box.body,"",15,MINT,True,textvariable=app.performance_text,wraplength=360).pack(anchor="w")
    label(win,"O primeiro trecho, a resposta pronta e o primeiro áudio são medidos desde o fim da fala ou o envio do texto. As etapas podem ocorrer ao mesmo tempo.",
          13,MUTED,wraplength=380).pack(anchor="w",padx=22,pady=(4,18))


def command_window(app):
    if app.guide is not None and app.guide.winfo_exists():
        app.guide.deiconify()
        app.guide.lift()
        return
    win = app.guide = tk.Toplevel(app.root)
    window(win,"Jarbas   •   Comandos",680,600,570,430)
    Button(win,"Desempenho · F2",app.diagnostics,"on").pack(side="bottom",pady=(0,14))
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
            "Pare de escutar ou desligue  —  pausa a conversa até você chamar Jarbas ou Jarbar.",
            "Modo privacidade ou Ctrl+M  —  corta o microfone. Reative pela janela ou bandeja."]),
        ("Janela e navegação",[
            "Fique em segundo plano  •  Apareça  •  Fechar o programa",
            "Abra o histórico  •  Abrir organizador  •  Abrir integrações",
            "Abrir alarmes  •  Abrir memórias  •  Abrir rotinas"]),
        ("Voz e produtividade",[
            "Repita  •  Voz clássica  •  Voz Neon  •  Voz Disco  •  Modo silêncio",
            "Iniciar Pomodoro  •  Timer de 5 minutos  •  Resumo do dia",
            "Status do computador  •  Minhas tarefas  •  Agenda de hoje"]),
        ("Teclas",["Esc  —  interromper     •     Ctrl+M  —  pausar ou reativar     •     F1  —  comandos",
                   "Ctrl+T  —  mostrar ou ocultar a conversa"])]:
        box.insert("end",title+"\n","title")
        box.insert("end","\n".join(lines)+"\n")
    box.configure(state="disabled")
