import tkinter as tk
import sys
from tkinter import filedialog, messagebox
from math import log10
from time import monotonic
import sqlite3
from memoria import Memory
from estudio import build, history_window, timeline, command_window
from reproducao import Playback
from concurrent.futures import Future
from queue import SimpleQueue
from threading import Event, Thread

import sounddevice as sd
from voz import PRESETS, render, save, speech
from gemini import ask, api_key
from escuta import listen
from chamado import PROFILE
from avisos import Notifications


def request_reply(question, history, cancel):
    # A chamada em trânsito pode terminar, mas nunca retoma a sessão cancelada.
    result = Future()
    if hasattr(history, "store"):
        history.cancel = cancel

    def query():
        try:
            result.set_result(ask(question, history))
        except Exception as error:
            result.set_exception(error)

    Thread(target=query, daemon=True).start()
    while not result.done():
        if cancel.wait(.05):
            return None
    return result.result()


class Studio(Notifications):
    def __init__(self, root, store=None):
        self.root = root

        self.events = SimpleQueue()
        self.cancel = Event()
        self.store = store or Memory()
        self.closed = Event()
        self.waiting = False
        self.init_notices()
        self.history = self.store.load()
        self.active = tk.BooleanVar(value=False)
        self.continuous = False
        self.playback = None
        self.voice_until = 0.
        self.exiting = False
        self.guide = None
        self.follow = False
        self.confirm_listening = False
        self.transcript = None
        self.automatic = False
        self.busy = False
        self.pending_input = None
        self.listener = None
        self.listen_after = 0
        self.capturing = False
        self.queued_audio = None
        self.playing = False
        self.manual_input = False
        self.play_ready = None
        self.name = "Subsolo"
        self.buttons = {}

        build(self)
        root.bind("<Escape>",lambda _:self.stop())
        root.bind("<F1>",lambda _:command_window(self))
        root.bind("<Control-m>",lambda _:self.apply_control("privacy" if self.automatic else "wake"))
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(50, self.poll)
        if "--conversa" in sys.argv or "--escutar" in sys.argv:
            self.active.set("--conversa" in sys.argv)
            self.switch()

    def calibration(self):
        if self.alert is not None:
            self.alert.lift()
            return
        choice = messagebox.askyesnocancel(
            "Personalizar a ativação",
            "Sim • diga Jarbas três vezes, uma por etapa. Espere o aviso na tela antes de cada fala. "
            "Só as características acústicas ficam salvas neste PC.\n\n"
            "Não • remover a calibração e usar só o Vosk.\n\nCancelar • manter como está.",
            default="cancel",parent=self.root)
        if choice:
            self.manual("train")
        elif choice is False:
            PROFILE.unlink(missing_ok=True)
            self.stop()
            self.heard.configure(text="Calibração removida. Usando apenas o Vosk.")

    def select_input(self, event):
        self.agenda.set("microphone",self.device.get())
        self.stop_listener()
        self.listen_after = 0
        if self.manual_input:
            self.stop()

    def manual(self, mode):
        if self.alert is not None:
            self.alert.lift()
            return
        if self.busy or self.listener:
            self.stop()
            self.pending_input = mode
        else:
            self.run(mode)

    def choose(self, name):
        self.name = name
        for slider in (self.mix, self.hz):
            slider.configure(state="normal")
        hz, _, mix, _ = PRESETS.get(name, PRESETS["Original"])
        self.hz.set(hz)
        self.mix.set(mix)
        if name == "Clássica":
            for slider in (self.mix, self.hz):
                slider.configure(state="disabled")
        for key, btn in self.buttons.items():
            btn.update_style("preset" if name == key else "soft")
        for slider in (self.mix,self.hz):
            slider.readout.configure(text="—" if name=="Clássica" else str(slider.get())+slider.unit)

    def show_history(self):
        if self.transcript is None or not self.transcript.winfo_exists():
            history_window(self)
        self.transcript.winfo_toplevel().deiconify()
        self.transcript.winfo_toplevel().lift()
        self.refresh_history(self.history.session)

    def selected(self):
        index = self.sessions.curselection()
        return self.ids[index[0]] if index else None

    def refresh_history(self, session=None):
        box = self.transcript
        if box is not None and box.winfo_exists():
            session = session or self.selected() or self.history.session
            self.ids = []
            self.sessions.delete(0, "end")
            for sid, stamp, title in self.store.sessions():
                self.ids.append(sid)
                marker = "● " if sid == self.history.session else "   "
                self.sessions.insert("end", marker + stamp[8:10]+"/"+stamp[5:7] + "  " + stamp[11:16] + "   " + " ".join(title.split())[:60])
            if self.ids:
                pos = self.ids.index(session) if session in self.ids else 0
                self.sessions.selection_set(pos)
                self.sessions.see(pos)
            self.preview()

    def preview(self):
        timeline(self.transcript,self.store.load(self.selected()) if self.selected() else [])

    def restore(self):
        if self.selected():
            self.clear(self.selected())
            self.transcript.winfo_toplevel().destroy()

    def remove(self):
        sid = self.selected()
        if sid and messagebox.askyesno("Excluir conversa", "Apagar esta conversa e removê-la da busca local? Esta ação é permanente.",
                                       parent=self.transcript.winfo_toplevel()):
            self.stop()
            self.store.delete(sid)
            if sid == self.history.session:
                self.clear()
            else:
                self.refresh_history()

    def change_mode(self):
        if self.continuous:
            self.stop_listener()
            self.follow = self.active.get()
        self.continuous = False
        self.cont_button.update_style("flat")
        if not self.active.get() and self.follow:
            self.follow = False
            self.stop_listener()
        elif self.active.get() and not self.automatic:
            self.switch()

    def apply_control(self, action, from_reply=False):
        if not action or action=="repeat":
            return
        if action in ("wake","continuous","timed","privacy"):
            self.confirm_listening = False
            self.history.proposal = None
            self.stop_listener()
            self.queued_audio = None
            self.pending_input = None
            self.continuous = action=="continuous"
            self.active.set(action=="timed")
            self.follow = action=="timed"
            self.automatic = action!="privacy"
            self.cont_button.update_style("on" if self.continuous else "flat")
            self.toggle.update_style(text="Pausar escuta" if self.automatic else "Ativar escuta")
            if action=="privacy":
                if self.manual_input and not from_reply:
                    self.cancel.set()
                self.status.configure(text="Privacidade • microfone desligado")
            return
        if action.startswith("voice:"):
            self.choose(action.split(":")[1])
        elif action=="exit":
            self.exiting = True
            self.automatic = False
            self.queued_audio = None
            self.stop_listener()
        elif action=="hide":
            self.tray()
        else:
            self.restore_window()
            if action=="help":
                command_window(self)
            elif action=="history":
                self.show_history()
            elif action in ("organizer","online","facts","alarms","routines"):
                self.organizer()
                if action!="organizer":
                    self.panel.tabs.select(self.panel.tabs.pages[action])

    def switch(self):
        self.automatic = not self.automatic
        self.toggle.update_style(text="Pausar escuta" if self.automatic else "Ativar escuta")
        if not self.automatic:
            self.continuous = False
            self.cont_button.update_style("flat")
            self.stop()
        else:
            self.listen_after = 0
            self.resume()

    def stop_listener(self):
        if self.listener:
            self.listener.set()
        self.capturing = self.waiting = False

    def stop(self):
        self.confirm_listening = False
        self.history.proposal = None
        self.stop_listener()
        self.queued_audio = None
        self.pending_input = None
        self.follow = False
        self.cancel.set()
        self.status.configure(text="Interrompendo…" if self.busy else "Microfone desligado.")

    def close(self):
        self.closed.set()
        self.stop_listener()
        if self.icon:
            self.icon.stop()
        self.automatic = False
        self.cancel.set()
        for callback in self.root.tk.splitlist(self.root.tk.call("after","info")):
            # Cada widget libera seus próprios comandos Tcl durante destroy().
            self.root.tk.call("after","cancel",callback)
        self.root.destroy()

    def clear(self, session=None):
        self.stop()
        self.history = self.store.select(session)
        self.refresh_history(self.history.session)
        self.heard.configure(text="Conversa retomada." if session else "Nova conversa • histórico anterior preservado.")
        self.entry.delete("1.0", "end")
        timeline(self.chat,self.history[-25:])

    def run(self, mode, audio=None):
        if self.alert is not None:
            self.alert.lift()
            return
        if self.busy:
            self.heard.configure(text="Aguarde a tarefa atual ou clique em Interromper.")
            return
        text = self.entry.get("1.0", "end").strip()
        if not text and mode in ("local","save"):
            text = self.history[-1][1] if self.history else "Às suas ordens. Já passei o café. Metaforicamente, claro."
        if mode not in ("mic", "voice", "test", "train") and not 0 < len(text) <= 5000:
            self.status.configure(text="Digite de 1 a 5000 caracteres.")
            return
        path = None
        if mode == "save":
            path = filedialog.asksaveasfilename(defaultextension=".wav",
                filetypes=[("Áudio WAV", "*.wav")], initialfile=self.name + ".wav")
            if not path:
                return
        self.params = self.name, self.mix.get(), self.hz.get()
        self.submitted = text if mode == "text" else None
        if mode in ("mic","voice","text"):
            self.confirm_listening = False
        self.busy = True
        self.manual_input = mode in ("mic","test","train")
        self.listen_after = monotonic() + .6
        self.input_id = self.inputs[self.device.get()]
        self.cancel = Event()
        self.status.configure(text="Preparando…")
        Thread(target=self.work, args=(mode, text, path, self.cancel, self.history.copy(), audio),
               daemon=True).start()

    def work(self, mode, text, path, cancel, history, audio):
        def status(msg):
            self.events.put(("status", msg))

        answered = False
        try:
            def meter(sample):
                self.events.put(("meter",sample))
            if mode in ("test","train"):
                result = listen(cancel,status,device=self.input_id,meter=meter,
                                test=mode=="test",train=mode=="train")
                self.events.put(("notice",result))
                return
            if mode in ("voice", "mic", "text"):
                if mode == "voice":
                    question = audio
                elif mode == "mic":
                    api_key()
                    status("Abrindo microfone…")
                    question = listen(cancel,status,automatic=False,
                                      device=self.input_id,meter=meter)
                    meter(None)
                    if cancel.is_set() or question is None:
                        status("Nenhuma fala detectada.")
                        return
                else:
                    question = text
                if cancel.is_set():
                    return
                status("Processando pedido…")
                history.confirm = lambda msg: self.approve(msg,cancel)
                text = request_reply(question, history, cancel)
                if cancel.is_set():
                    return
                action = getattr(history,"control",None)
                if action:
                    self.events.put(("control",action))
                self.events.put(("reply", history))
                if hasattr(history,"private"):
                    self.events.put(("private",history.private))
                    del history.private
                    if not getattr(history,"read_panel",False):
                        text = "Confira o resultado no organizador."
                if self.agenda.get("mode") == "silêncio":
                    status("Modo silêncio • resposta na tela")
                    answered = mode == "voice" or (mode == "mic" and bool(history.proposal))
                    return
            status("Preparando a voz…")
            params = self.params
            if getattr(history,"control","") and history.control.startswith("voice:"):
                name = history.control.split(":")[1]
                params = (name,None,None)
            if params[0] == "Clássica":
                from classica import classic
                rate, audio = classic(text)
            else:
                rate, raw = speech(text)
                if cancel.is_set():
                    return
                audio = render(raw, rate, *params)
            if cancel.is_set():
                return
            if path:
                save(path, rate, audio)
                status("WAV salvo.")
            else:
                # Só reproduzir depois de liberar a entrada, evitando captar a própria voz.
                ready = Future()
                self.events.put(("play", ready))
                while not ready.done():
                    if cancel.wait(.025):
                        return
                if cancel.is_set() or not ready.result():
                    return
                status("Falando • microfone desligado")
                self.playback = Playback(audio,rate)
                if not self.playback.play(cancel):
                    return
                status("À disposição.")
                answered = mode == "voice" or (mode == "mic" and bool(history.proposal))
        except Exception as exc:
            code = getattr(exc, "code", None)
            if code == 429:
                msg = "Cota do Gemini atingida. Verifique o limite no Google AI Studio."
            elif code == 503:
                msg = "Gemini temporariamente ocupado. Tente novamente em instantes."
            elif code in (400, 401, 403, 404) or isinstance(exc, FileNotFoundError):
                msg = f"Confira a chave e o modelo do Gemini ({code})." if code else str(exc)
            elif isinstance(exc, ValueError) and "GEMINI_API_KEY" in str(exc):
                msg = str(exc)
            elif isinstance(exc, sd.PortAudioError):
                msg = f"Verifique o dispositivo de áudio. {exc}"
            else:
                msg = f"Falha na operação ({type(exc).__name__}). Verifique a conexão e os modelos."
            self.events.put(("notice",msg))
        finally:
            self.playback = None
            self.events.put(("done", answered))

    def poll(self):
        try:
            self.process_events()
        finally:
            if not self.closed.is_set():
                self.root.after(40, self.poll)
                self.resume()

    def process_events(self):
        # Só esta thread acessa widgets, inclusive durante a escuta contínua.
        self.params = self.name, self.mix.get(), self.hz.get()
        while not self.events.empty():
            kind, data = self.events.get()
            if kind == "listener":
                self.listener_event(*data)
            elif kind == "play":
                if self.cancel.is_set() or self.capturing or self.queued_audio is not None:
                    data.set_result(False)
                else:
                    self.playing = True
                    self.play_ready = data
                    self.stop_listener()
            elif kind == "approve":
                msg,cancel,future = data
                if cancel and cancel.is_set():
                    future.set_result(False)
                else:
                    self.restore_window()
                    future.set_result(messagebox.askyesno("Jarbas • Confirmar",msg,parent=self.root,default="no"))
            elif kind == "show":
                self.restore_window()
            elif kind == "hide":
                self.hide()
            elif kind == "tray_mode":
                self.apply_control(data)
            elif kind == "exit":
                self.close()
                return
            elif kind == "done":
                if self.exiting:
                    self.close()
                    return
                if not self.listener:
                    self.update_meter(None)
                answered = data
                self.busy = False
                self.manual_input = False
                if self.playing or self.cancel.is_set():
                    self.listen_after = monotonic() + (.3 if self.playing else 0)
                else:
                    self.listen_after = 0
                self.play_ready = None
                self.playing = False
                if self.cancel.is_set():
                    self.status.configure(text="Retomando escuta…" if self.automatic else "Microfone desligado.")
                self.follow = ((answered or (self.follow and self.submitted is not None))
                               and not self.cancel.is_set() and self.automatic and self.active.get())
                self.confirm_listening = bool(answered and self.history.proposal and not self.cancel.is_set())
                if (self.follow or self.continuous) and self.listener and not self.capturing:
                    self.stop_listener()
                if self.waiting:
                    self.status.configure(text="À escuta • diga “Jarbas” e faça seu pedido")
            elif not self.cancel.is_set():
                if kind == "control":
                    self.apply_control(data,from_reply=True)
                elif kind == "meter":
                    self.update_meter(data)
                elif kind == "status":
                    self.status.configure(text=data)
                elif kind == "notice":
                    self.heard.configure(text=data)
                    if not self.listener:
                        self.status.configure(text=data)
                elif kind == "private":
                    self.show_result(data)
                elif kind == "reply":
                    self.history = data
                    if data.proposal:
                        # Uma fala capturada antes da pergunta não pode confirmar o evento.
                        self.queued_audio = None
                        self.stop_listener()
                    try:
                        self.store.save(data)
                        self.refresh_history()
                        if self.panel:
                            self.panel.refresh()
                    except sqlite3.Error:
                        messagebox.showerror("Memória local", "Falha ao gravar ou ler o histórico. Verifique o espaço e as permissões da pasta dados.")
                    self.heard.configure(text="Os pedidos por voz são enviados ao Gemini.")
                    turns = data[-25:]
                    if hasattr(data, "brief"):
                        turns[-1] = data.brief
                        del data.brief
                    timeline(self.chat,turns)
                    if self.entry.get("1.0","end").strip() == self.submitted:
                        self.entry.delete("1.0","end")

    def update_meter(self, sample):
        peak, talking = sample or (0, False)
        self.level["value"] = max(0,60+20*log10(max(1,peak)/32768))
        if talking:
            self.voice_until = monotonic() + .17
        elif sample is None:
            self.voice_until = 0.

    def listen_loop(self, token, device, follow):
        def post(kind, value):
            self.events.put(("listener", (token,kind,value)))
        try:
            audio = listen(token,lambda msg:post("status",msg),automatic=not follow,
                           follow=follow,device=device,meter=lambda sample:post("meter",sample))
        except Exception as exc:
            post("error",str(exc) if isinstance(exc,sd.PortAudioError) else type(exc).__name__)
        else:
            if audio is not None:
                post("audio",audio)
        finally:
            post("closed",None)

    def listener_event(self, token, kind, data):
        if token is not self.listener:
            return
        if kind == "closed":
            self.listener = None
            if self.confirm_listening and self.queued_audio is None and not token.is_set():
                self.confirm_listening = False
            self.capturing = self.waiting = False
            self.update_meter(None)
            if not token.is_set():
                self.follow = False
            elif not self.automatic and not self.busy:
                self.status.configure(text="Microfone desligado.")
        elif token.is_set():
            return
        elif kind == "meter":
            self.update_meter(data)
        elif kind == "status":
            self.waiting = data.startswith("À escuta")
            self.capturing = self.capturing or data.startswith("Estou ouvindo")
            self.status.configure(text=data)
        elif kind == "audio":
            self.queued_audio = data
            if self.busy:
                self.status.configure(text="Pedido ouvido • aguardando a operação anterior")
        elif kind == "error":
            self.status.configure(text=f"Reconectando microfone… {data}")
            self.listen_after = monotonic()+1.5

    def resume(self):
        if self.closed.is_set() or self.listener or self.alert is not None:
            return
        if self.play_ready is not None and not self.play_ready.done():
            self.play_ready.set_result(not self.cancel.is_set())
        if self.playing or self.manual_input:
            return
        if self.pending_input:
            if not self.busy:
                mode, self.pending_input = self.pending_input, None
                self.run(mode)
            return
        if not self.automatic and not self.confirm_listening:
            return
        if self.queued_audio is not None:
            if not self.busy:
                audio, self.queued_audio = self.queued_audio, None
                self.run("voice",audio)
            return
        if monotonic() < self.listen_after:
            return
        self.listener = Event()
        device = self.inputs[self.device.get()]
        follow = ("continuous" if self.continuous and not self.busy else self.follow or self.confirm_listening)
        Thread(target=self.listen_loop,args=(self.listener,device,follow),daemon=True).start()


if __name__ == "__main__":
    window = tk.Tk()
    Studio(window)
    window.mainloop()
