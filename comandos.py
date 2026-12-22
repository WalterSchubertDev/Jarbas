"""Interpretação dos comandos locais e validação das intenções do Gemini."""
import re
import unicodedata
from voz import PRESETS


def normalize(text):
    folded = unicodedata.normalize("NFKD",text.casefold()).encode("ascii","ignore").decode()
    return " ".join(re.findall(r"[a-z0-9]+",folded))


VOICES = {normalize(name):name for name in (*PRESETS,"Clássica")}
PHRASES = {
    "exit": ("fechar o programa","feche o programa","fechar programa","fechar o jarbas",
             "feche o jarbas","fechar jarbas","feche o aplicativo","encerrar o programa",
             "encerre o programa","encerrar jarbas","encerrar o jarbas","fechar o aplicativo","feche o jarbas"),
    "hide": ("ficar em plano de fundo","fique em plano de fundo","segundo plano",
             "plano de fundo","ficar em segundo plano","fique em segundo plano","va para segundo plano",
             "minimizar","minimize","minimizar para a bandeja","ocultar janela","esconda a janela",
             "fique no plano de fundo","va para a bandeja","ficar em background","va para o segundo plano"),
    "show": ("voltar para a tela","abrir janela","mostrar janela","mostre a janela","volte para a tela",
             "apareca","voltar ao primeiro plano","mostrar jarbas","restaurar janela","volte para a janela"),
    "wake": ("modo espera","modo de espera","aguarde meu chamado","fique em espera","so quando eu chamar",
             "desligar microfone","desligar o microfone","desligue o microfone","desliga o microfone",
             "encerrar conversa","fim de conversa","encerre a conversa","desativar modo conversa",
             "modo wake word","pode descansar","descansar","desliga microfone",
             "desligue microfone","volte ao modo de espera","voltar ao modo espera","ative o modo espera"),
    "continuous": ("modo conversa","modo de conversa","ativar modo conversa","ative o modo conversa",
                   "vamos conversar","continue ouvindo","fique escutando","escuta continua","modo conversa continua",
                   "entre no modo conversa","ative o modo de conversa","ative a escuta continua"),
    "timed": ("conversa curta","modo conversa curta","modo 15 segundos","conversa de 15 segundos"),
    "privacy": ("modo privacidade","modo de privacidade","privacidade total",
                "desligar totalmente o microfone","desligue totalmente o microfone","cortar microfone"),
    "repeat": ("repita","repete","repetir","pode repetir","repita a ultima resposta","repita o que disse","fale de novo"),
    "history": ("abrir historico","abra o historico","mostrar historico","mostre o historico"),
    "organizer": ("abrir organizador","abra o organizador","abrir configuracoes","abra as configuracoes"),
    "online": ("abrir integracoes","abrir contas e tarefas","abrir conexoes"),
    "facts": ("abrir memorias","abra as memorias"),
    "alarms": ("abrir alarmes","abra os alarmes"),
    "routines": ("abrir rotinas","abra as rotinas"),
    "help": ("comandos","mostrar comandos","quais sao seus comandos","o que voce pode fazer","ajuda"),
    "focus": ("pomodoro","iniciar pomodoro","inicie um pomodoro","iniciar foco","comece um pomodoro"),
}
LOOKUP = {phrase:key for key, phrases in PHRASES.items() for phrase in phrases}
RESPONSES = {
    "exit":"Até a próxima. Encerrando o Jarbas.",
    "hide":"Vou para a bandeja. Você pode me chamar de volta dizendo Jarbas, apareça.",
    "show":"De volta à tela.",
    "wake":"Vou aguardar até você dizer Jarbas.",
    "pause":"Conversa pausada. É só chamar meu nome para continuar.",
    "continuous":"Modo conversa contínua. Vou ouvir sem precisar do meu nome. Para terminar, diga modo espera.",
    "timed":"Você pode continuar por quinze segundos após cada resposta.",
    "privacy":"Microfone desligado. Para voltar, ative a escuta na janela ou na bandeja.",
    "history":"Aqui está o histórico.",
    "organizer":"Organizador aberto.",
    "online":"Aqui estão suas integrações.",
    "alarms":"Aqui estão os alarmes.",
    "facts":"Aqui estão as memórias.",
    "routines":"Aqui estão as rotinas.",
    "help":"Experimente modo conversa, modo espera, fique em segundo plano, apareça, voz clássica ou repita. Abri a lista de comandos.",
}


def clean_request(text):
    cmd = normalize(text)
    cmd = re.sub(r"^(?:(?:oi |ei |ola |ok )?jarba[sr] |por favor |por gentileza |"
                 r"(?:voce )?(?:pode|poderia|consegue) |(?:eu )?(?:quero|preciso) que (?:voce )?)+", "", cmd)
    cmd = re.sub(r"(?: (?:por favor|por gentileza|agora|um pouco|por enquanto|pra mim))+$","",cmd)
    if cmd not in LOOKUP:
        cmd = re.sub(r" jarba[sr]$","",cmd)
    return cmd


def indirect(text):
    """Não tratar menções, exemplos, condições ou negações como ordens."""
    cmd = clean_request(text)
    return (not cmd or bool(re.search(
        r"\b(?:nao|nunca|jamais|caso|se eu|se voce|quando eu disser|exemplo|hipotese|"
        r"traduzir|traduza|explique|explicar|significa|escreva|anote|lembre|citacao|"
        r"disse|perguntei|frase|comando|quer dizer)\b",cmd))
        or bool(re.match(r"^(?:como|por que|porque|o que|e se|qual|quando|sera que)\b",cmd))
        or any(mark in text for mark in ('"', '“', '”', '`')))


def parse_command(text):
    if not isinstance(text,str):
        return
    cmd = clean_request(text)
    if any(mark in text for mark in ('"', '“', '”', '`')):
        return
    if cmd in LOOKUP:
        return LOOKUP[cmd]
    if indirect(text):
        return
    # Reconhece a relação entre falar/escutar e ser chamado, mesmo com
    # palavras de cortesia e advérbios entre os dois conceitos.
    if (re.search(r"\b(?:so|somente|apenas)\b",cmd)
            and re.search(r"\b(?:responda|atenda|ouca|escute|fale|responder|ouvir|escutar)\b",cmd)
            and re.search(r"\bquando (?:eu )?(?:te |lhe )?(?:chamar|disser (?:seu nome|jarbas))"
                          r"(?: (?:pelo )?(?:seu nome|nome))?$",cmd)
            and not re.search(r"\b(?:ele|ela|eles|elas|outra pessoa|depois|amanha)\b",cmd)):
        return "wake"
    if re.fullmatch(r"desligue|desliga|desligar|desligue se|se desligue"
                    r"|(?:desligue|desliga|desligar|desative|desativar|pausar|pause|pausa|pare|para|parar|"
                    r"interrompa|interromper|suspenda|suspender|encerre|encerrar|termine)"
                    r" (?:a |o )?(?:escuta(?: ativa| continua)?|(?:modo (?:de )?)?conversa(?:cao)?(?: continua)?)"
                    r"|(?:pare|para|parar|deixe|deixa|deixar) de (?:me )?(?:escutar|ouvir)(?: ativamente)?",cmd):
        return "pause"
    if re.fullmatch(r"(?:desligue|desliga|desligar|desative|pause|pausa|pare|para|parar)"
                    r"(?: (?:de )?(?:me )?(?:gravar|captar minha voz)| (?:a )?(?:gravacao|captacao))"
                    r"|(?:deixe|deixa|deixar) de (?:me )?gravar"
                    r"|(?:pausar|interrompa|interromper|suspenda|suspender|desativar) (?:a )?gravacao"
                    r"|(?:desligue|desliga|desligar|corte) (?:o )?microfone (?:por completo|totalmente|de vez)",cmd):
        return "privacy"
    if re.fullmatch(r"(?:me )?(?:ouca|escute|responda) (?:so|apenas|somente) quando (?:eu )?(?:te |lhe )?chamar"
                    r"|(?:aguarde|espere) (?:eu |ate eu )?(?:te )?chamar"
                    r"|(?:saia|sair) (?:da conversa|do modo (?:de )?conversa)",cmd):
        return "wake"
    if re.fullmatch(r"(?:continue|continua|continuar|fique|fica) (?:me )?(?:ouvindo|escutando)"
                    r"|(?:vamos|quero) (?:bater um papo|conversar)(?: sem interrupcoes)?",cmd):
        return "continuous"
    if re.fullmatch(r"(?:repita|repete|repetir|fale|fala|falar|diga|diz|dizer)(?: isso| a ultima resposta)?"
                    r" (?:outra vez|de novo|novamente|mais uma vez)",cmd):
        return "repeat"
    if re.fullmatch(r"(?:va|volte|minimize|minimiza|mande o jarbas) (?:para |pra |pro )?"
                    r"(?:a |o )?(?:bandeja|segundo plano|plano de fundo)",cmd):
        return "hide"
    if re.fullmatch(r"(?:mostre|restaure|abra|mostrar|restaurar|abrir) (?:a )?(?:janela|tela)(?: do jarbas)?",cmd):
        return "show"
    voice = re.fullmatch(r"(?:(?:mude|troque|mudar|trocar|use|usar|ative) (?:para )?(?:a )?)?voz (?:para )?(\w+)",cmd)
    if voice and voice[1] in VOICES:
        return "voice:"+VOICES[voice[1]]


QUICK = {
    "que horas sao":"que horas são", "meus alarmes":"meus alarmes",
    "listar alarmes":"listar alarmes", "quais sao meus alarmes":"meus alarmes",
    "agenda de hoje":"agenda de hoje", "meus compromissos de hoje":"meus compromissos de hoje",
    "minhas tarefas":"minhas tarefas", "como esta o tempo":"como está o tempo",
    "previsao do tempo":"previsão do tempo", "vai chover hoje":"vai chover hoje",
    "fique em segundo plano":"fique em segundo plano", "apareca":"apareça",
    "modo espera":"modo espera", "modo privacidade":"modo privacidade",
    "desligue a escuta ativa":"desligue a escuta ativa", "pause a conversa":"pause a conversa",
}
for amount in ("cinco","dez","quinze","vinte","trinta","quarenta","cinquenta"):
    phrase = f"me acorde daqui a {amount} minutos"
    QUICK[phrase] = phrase


def short_pause(audio):
    """Atalho local restrito a pedidos completos e de alta confiança."""
    import json
    import numpy as np
    from escuta import KaldiRecognizer, model, RATE
    if not isinstance(audio,np.ndarray) or not 0.25*RATE <= audio.size <= RATE*4:
        return
    samples = audio.reshape(-1)
    peak = float(np.max(np.abs(samples)))
    if peak < .002:
        return
    # Os demais termos competem com a ordem curta, inclusive alvos e negações.
    choices = ["desligue","desliga","ligue","liga","não desligue","não desliga",
               "me ligue","jarbas desligue","jarbas desliga","pare de escutar",
               "pare de ouvir","não pare","obrigado","bom dia","tudo bem","a luz",
               "o computador","a televisão","a música","o microfone","a tela","o som",
               "desligar","desligado","desiste","deixe","diga","me diga","[unk]"]
    choices.extend(QUICK.values())
    choices.extend(["não","nunca","se","amanhã","segundos","horas","ontem","uma","duas",
                    "meia","sessenta","quatro","seis","sete","oito","nove","doze","e"])
    rec = KaldiRecognizer(model(),RATE,json.dumps(choices,ensure_ascii=False))
    rec.SetWords(True)
    pcm = (samples * min(26000/peak, 240000)).astype("<i2")
    rec.AcceptWaveform(pcm.tobytes())
    result = json.loads(rec.FinalResult())
    text = result.get("text","")
    words = result.get("result",[])
    cmd = clean_request(text)
    pause = parse_command(text)=="pause"
    if not words or "[unk]" in text or (not pause and cmd not in QUICK):
        return
    threshold = .60 if pause else .98 if cmd.startswith("me acorde") else .90
    if any(w["conf"] < (.60 if w["word"]=="me" else threshold) for w in words):
        return
    # Rejeita voz adicional ignorada pelo vocabulário restrito.
    start = max(0,int((words[0]["start"]-.15)*RATE))
    end = int((words[-1]["end"]+.15)*RATE)
    if any(np.max(np.abs(part),initial=0)>peak*.12 for part in (samples[:start],samples[end:])):
        return
    return text if pause else QUICK[cmd]


def semantic_command(text, option):
    """Somente ações conhecidas, sem encaminhar texto livre para o sistema."""
    if not isinstance(option,str) or indirect(text):
        return
    cmd = clean_request(text)
    if option == "exit":
        # Encerrar o processo exige uma ordem direta com alvo explícito.
        if re.fullmatch(r"(?:fechar|feche|fecha|encerrar|encerre|sair d[oa]|finalize|finalizar) "
                        r"(?:o |a )?(?:app|aplicativo|programa|jarbas|assistente)",cmd):
            return "exit"
        return
    if option in ("privacy","wake","pause","continuous","timed"):
        if option in ("privacy","wake","pause") and parse_command(text)=="pause":
            return "pause"
        if re.search(r"\b(?:computador|pc|monitor|tela|luz|lampada|tv|musica|som|alarme|celular|bluetooth)\b",cmd):
            return
        if not re.search(r"\b(?:escut\w*|ouvi\w*|ouca|ouvir|cham\w*|microfone|mic|"
                         r"convers\w*|privacidade|espera|papo|capt\w*|grav\w*|fal\w*)\b",cmd):
            return
    if option in RESPONSES or option=="repeat":
        return option
    if normalize(option) in VOICES and re.search(r"\b(?:voz|timbre|preset)\b",cmd):
        return "voice:"+VOICES[normalize(option)]


def apply_command(history, action, request):
    if action == "repeat":
        reply = next((a for q,a in reversed(history) if q!="[Consulta externa]"),"Ainda não tenho uma resposta para repetir.")
    elif action.startswith("voice:"):
        reply = f"Voz {action.split(':')[1]} ativada."
    elif action == "exit":
        from agenda import Agenda
        alarms = Agenda(history.store).alarms()
        if alarms and not getattr(history,"confirm",lambda _:False)(
                "Há alarmes pendentes. Eles não tocarão com o Jarbas fechado. Encerrar mesmo assim?"):
            reply, action = "Continuarei por aqui.", None
        else:
            reply = RESPONSES["exit"]
    else:
        reply = RESPONSES[action]
    history.control = action
    history.append((request,reply))
    return reply
