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
from escuta import listen, WAKE_STATUS, TIMEOUT_STATUS
from sinais import CuePlayer
from chamado import PROFILE
from avisos import Notifications
from desempenho import Trace, current
from fala import Narration, warm_voice


def warm_up(closed):
    from escuta import model
    from fala_detectada import vad_model
    from gemini import client_for
    # Nenhuma chamada externa ou reprodução. Falhas são tratadas no uso real.
    for prepare in (vad_model,model,lambda:warm_voice(closed),lambda:client_for(api_key())):
        if closed.is_set():
            return
        try:
            prepare()
        except Exception:
            continue


def request_reply(question, history, cancel):
    # A chamada em trânsito pode terminar, mas nunca retoma a sessão cancelada.
    result = Future()
    finished = Event()
    if hasattr(history, "store"):
        history.cancel = cancel

    def query():
        current.set(getattr(history,"trace",None))
        try:
            result.set_result(ask(question, history))
        except Exception as error:
            result.set_exception(error)
        finally:
            finished.set()

    Thread(target=query, daemon=True).start()
    while not finished.wait(.025):
        if cancel.is_set():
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
        self.listen_sounds = self.agenda.get("listen_sounds","1")=="1"
        self.cues = CuePlayer(lambda:self.events.put(("cue_error",None)))
        self.history = self.store.load()
        self.active = tk.BooleanVar(value=False)
        self.continuous = False
        self.paused_mode = None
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
        self.queued_endpoint = None
        self.performance = "Faça um pedido por voz ou texto para ver os tempos."
        self.playing = False
        self.manual_input = False
        self.play_ready = None
        self.name = "Subsolo"
        self.buttons = {}

        build(self)
        root.bind("<Escape>",lambda _:self.stop())
        root.bind("<F1>",lambda _:command_window(self))
        root.bind("<F2>",lambda _:self.diagnostics())
        root.bind("<Control-m>",lambda _:self.apply_control("privacy" if self.automatic else "wake"))
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(50, self.poll)
        if "--conversa" in sys.argv or "--escutar" in sys.argv:
            self.active.set("--conversa" in sys.argv)
            self.switch()

    def diagnostics(self):
        from estudio import performance_window
        performance_window(self)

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
        if not self.active.get() and self.automatic:
            self.apply_control("pause")
            return
        self.paused_mode = None
        if self.continuous:
            self.stop_listener()
            self.follow = self.active.get()
        self.continuous = False
        self.cont_button.update_style("flat")
        if self.active.get() and not self.automatic:
            self.switch()
        self.update_toggle()

    def update_toggle(self):
        text = ("Ativar escuta" if not self.automatic else
                "Pausar conversa" if self.active.get() or self.continuous else "Conversar")
        self.toggle.update_style(text=text)

    def toggle_conversation(self):
        if not self.automatic:
            self.switch()
        elif self.continuous or self.active.get():
            self.apply_control("pause")
        else:
            self.apply_control(self.paused_mode or "timed")

    def apply_control(self, action, from_reply=False):
        if not action or action=="repeat":
            return
        if action in ("wake","pause","continuous","timed","privacy"):
            if action=="pause":
                self.paused_mode = self.paused_mode or ("continuous" if self.continuous else "timed")
            else:
                self.paused_mode = None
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
            self.update_toggle()
            if action=="privacy":
                self.cues.close()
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
        self.paused_mode = None
        self.update_toggle()
        if not self.automatic:
            self.continuous = False
            self.cues.close()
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
        self.cues.close()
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

    def run(self, mode, audio=None, *, alert_text=None):
        if self.alert is not None and mode != "alert":
            self.alert.lift()
            return
        if self.busy:
            self.heard.configure(text="Aguarde a tarefa atual ou clique em Interromper.")
            return
        text = alert_text if mode in ("alert","weather") else self.entry.get("1.0", "end").strip()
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
        self.trace = Trace(self.queued_endpoint if mode=="voice" else None)
        if mode=="voice":
            self.queued_endpoint = None
        self.status.configure(text="Preparando…")
        Thread(target=self.work, args=(mode, text, path, self.cancel, self.history.copy(), audio),
               daemon=True).start()

    def work(self, mode, text, path, cancel, history, audio):
        trace = self.trace
        interactive = mode in ("voice","mic","text")
        narration = Narration(self.params,cancel,trace)
        def status(msg):
            if msg==WAKE_STATUS and self.listen_sounds and not cancel.is_set():
                self.cues.play(True)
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
                    status("Abrindo microfone…")
                    question = listen(cancel,status,automatic=False,
                                      device=self.input_id,meter=meter,endpoint=trace.endpoint)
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
                history.trace = trace
                if self.agenda.get("mode")!="silêncio" and not history.proposal:
                    history.anticipate = narration.anticipate
                text = request_reply(question, history, cancel)
                trace.mark("Resposta pronta")
                if hasattr(history,"anticipate"):
                    del history.anticipate
                del history.trace
                if cancel.is_set():
                    return
                if text is None:
                    # Nenhum turno, comando ou voz para uma captura sem pedido.
                    interactive = False
                    answered = getattr(history,"only_name",False)
                    status("Retomando escuta…" if self.automatic else "Microfone desligado.")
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
                    status("Modo silêncio • resposta em Conversa")
                    answered = mode == "voice" or (mode == "mic" and bool(history.proposal))
                    return
            status("Preparando a voz…")
            params = self.params
            if getattr(history,"control","") and history.control.startswith("voice:"):
                name = history.control.split(":")[1]
                params = (name,None,None)
            if interactive:
                if params!=narration.params:
                    narration = Narration(params,cancel,trace)
                rate,audio,parts = narration.first(text)
            elif params[0] == "Clássica":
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
                released = Event()
                ready.add_done_callback(lambda _:released.set())
                self.events.put(("play", ready))
                while not released.wait(.025):
                    if cancel.is_set():
                        return
                if cancel.is_set() or not ready.result():
                    return
                status("Falando • microfone desligado")
                self.playback = Playback(audio,rate)
                if interactive:
                    narration.feed(self.playback,parts)
                if not self.playback.play(cancel):
                    return
                if interactive and self.playback.first_audio is not None:
                    trace.mark("Primeiro áudio",self.playback.first_audio)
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
            narration.stopped.set()
            if interactive and not cancel.is_set():
                self.events.put(("performance",trace.summary()))
            self.playback = None
            self.events.put(("done", answered))

    def poll(self):
        try:
            self.process_events()
        finally:
            if not self.closed.is_set():
                self.root.after(15 if self.busy else 40, self.poll)
                self.resume()

    def process_events(self):
        # Só esta thread acessa widgets, inclusive durante a escuta contínua.
        self.params = self.name, self.mix.get(), self.hz.get()
        while not self.events.empty():
            kind, data = self.events.get()
            if kind == "listener":
                self.listener_event(*data)
            elif kind == "performance":
                self.performance = data
                if hasattr(self,"performance_text"):
                    self.performance_text.set(data)
            elif kind == "cue_error":
                self.status.configure(text="Falha no toque • escolha outra saída em Áudio")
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
                    self.heard.configure(text="Pedidos por voz podem ser enviados ao Gemini.")
                    turns = data[-25:]
                    if hasattr(data, "brief"):
                        turns[-1] = data.brief
                        del data.brief
                    timeline(self.chat,turns)
                    if self.drawer!="chat":
                        self.chat_button.update_style("preset")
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
        endpoint = None
        def detected(end,quiet):
            nonlocal endpoint
            endpoint = (end,quiet)
        def post(kind, value):
            if (kind=="status" and value==WAKE_STATUS and self.listen_sounds
                    and token is self.listener and not token.is_set()):
                self.cues.play(True)
            self.events.put(("listener", (token,kind,value)))
        try:
            if self.listen_sounds and not token.is_set():
                self.cues.prepare()
            audio = listen(token,lambda msg:post("status",msg),automatic=not follow,
                           follow=follow,device=device,meter=lambda sample:post("meter",sample),endpoint=detected)
        except Exception as exc:
            post("error",str(exc) if isinstance(exc,sd.PortAudioError) else type(exc).__name__)
        else:
            if audio is not None:
                post("endpoint",endpoint)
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
            if data==WAKE_STATUS and self.paused_mode:
                # Preserve a captura em andamento, inclusive o pedido após o nome.
                self.continuous = self.paused_mode=="continuous"
                self.active.set(not self.continuous)
                self.paused_mode = None
                self.cont_button.update_style("on" if self.continuous else "flat")
                self.update_toggle()
            if data==TIMEOUT_STATUS and self.listen_sounds:
                self.cues.play(False)
                self.listen_after = monotonic()+.3
            self.waiting = data.startswith("À escuta")
            self.capturing = self.capturing or data.startswith("Estou ouvindo")
            self.status.configure(text=data)
        elif kind == "endpoint":
            self.queued_endpoint = data
        elif kind == "audio":
            self.queued_audio = data
            if self.busy:
                self.status.configure(text="Pedido ouvido • aguardando a operação anterior")
        elif kind == "error":
            self.status.configure(text=f"Reconectando microfone… {data}")
            self.listen_after = monotonic()+1.5

    def resume(self):
        if self.closed.is_set() or self.listener:
            return
        if self.play_ready is not None and not self.play_ready.done():
            self.play_ready.set_result(not self.cancel.is_set())
        if self.playing or self.manual_input or self.alert is not None:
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
    studio = Studio(window)
    Thread(target=warm_up,args=(studio.closed,),daemon=True).start()
    window.mainloop()
