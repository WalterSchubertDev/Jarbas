"""Perguntas sobre a última consulta. Os dados privados ficam só na sessão."""
from dataclasses import dataclass, field, replace
from datetime import datetime
import re
from time import monotonic

import clima
from comandos import normalize
from conexoes import spoken_duration

ORDINALS = ("primeir", "segund", "terceir", "quart", "quint", "sext", "setim", "oitav", "non", "decim")
TOPICS = {
    "agenda": r"compromissos?|eventos?|reunioes|reuniao",
    "clickup": r"tarefas?|click ?up",
    "gmail": r"mensagens?|mensagem|e ?mails?|gmail|remetente",
    "alarmes": r"alarmes?|despertador|lembretes?",
    "clima": r"alertas?|avisos?|tempestade|chuva|chover|inmet|temperatura|sensacao termica|temporal",
}


@dataclass(frozen=True)
class Result:
    groups: dict
    source: str
    index: int | None = None
    expires: float = field(default_factory=lambda: monotonic()+600)


def ordinal(cmd):
    for pos,word in enumerate(ORDINALS):
        if re.search(rf"\b{word}[ao]\b",cmd):
            return pos
    if re.search(r"\bultim[oa]\b",cmd):
        return -1


def field_requested(cmd):
    for key,pattern in (
        ("nivel",r"nivel|severidade|gravidade"),
        ("duracao",r"duracao|quanto tempo dura|quanto dura|quanto tempo vai durar|por quanto tempo"),
        ("fim",r"ate (?:as )?que horas?|ate quando|termin\w*|acab[oa]\w*|expira\w*|fim|vence\w*|prazo|vencimento"),
        ("inicio",r"comec\w*|inici\w*|desde quando|a partir de quando"),
        ("horario",r"que horas?|horario|quando|a que hora|vigencia|validade|periodo|esta valendo|em vigor"),
        ("quantidade",r"quant[oa]s(?! graus)|quantidade"),
        ("remetente",r"de quem|quem (?:me )?(?:enviou|mandou|escreveu)|remetente"),
        ("assunto",r"assunto|titulo"),
        ("status",r"status|situacao|em que estado|andamento"),
        ("sensacao",r"sensacao(?: termica)?"),
        ("maxima",r"maxima"),
        ("minima",r"minima"),
        ("temperatura",r"temperatura|graus"),
        ("chuva",r"chance|probabilidade|chover|chuva"),
    ):
        if re.search(rf"\b(?:{pattern})\b",cmd):
            return key


def weather_detail(snapshot,cmd,key,index):
    now = clima.local_now()
    notices,day,data = snapshot["notices"],snapshot["day"],snapshot["data"]
    alert = re.search(r"\b(?:alertas?|avisos?|inmet|tempestade|temporal)\b",cmd)
    if key in ("sensacao","temperatura","maxima","minima"):
        try:
            if key in ("minima","maxima"):
                daily = data["daily"]
                col = "temperature_2m_min" if key=="minima" else "temperature_2m_max"
                value = daily[col][daily["time"].index(day.isoformat())]
                label = "A mínima" if key=="minima" else "A máxima"
            else:
                if day!=now.date():
                    return "Para esse dia, tenho a mínima e a máxima previstas.",index
                value = data["current"]["apparent_temperature" if key=="sensacao" else "temperature_2m"]
                label = "A sensação térmica" if key=="sensacao" else "A temperatura"
            return f"{label} é de {round(value)} graus.",index
        except (KeyError,ValueError,TypeError,IndexError):
            return "A consulta não trouxe essa temperatura.",index
    if not alert and (key=="chuva" or re.search(r"\b(?:chover|chuva|garoa)\b",cmd)):
        try:
            peak = clima.rain_peak(data,now,day)
        except (KeyError,ValueError,TypeError):
            peak = None
        if not peak:
            return "Não tenho probabilidade de chuva para esse período.",index
        chance,hour = peak
        if not chance:
            return "O Open-Meteo indicou zero por cento de chuva nesse período. Isso não anula um aviso do INMET.",index
        return f"A maior chance de chuva é de {chance} por cento às {hour:%H:%M}.",index
    if key not in ("horario","inicio","fim","duracao","nivel","quantidade","item"):
        return None,index
    if notices is None:
        return "Não consegui verificar os avisos do INMET nessa consulta.",index
    if not notices:
        return "Não encontrei avisos do INMET para esse período.",index
    if key=="quantidade":
        return ("Encontrei um aviso do INMET." if len(notices)==1 else f"Encontrei {len(notices)} avisos do INMET."),index
    matches = [i for i,w in enumerate(notices) if normalize(w.description.split(",")[0]) in cmd]
    if len(matches)==1:
        index = matches[0]
    elif alert and not matches and "tempestade" in cmd and not any("tempestade" in w.description for w in notices):
        return "Não encontrei um aviso específico de tempestade nessa consulta.",index
    if index is None and len(notices)>1:
        choices = " e ".join(w.description.split(",")[0] for w in notices)
        return f"Há avisos de {choices}. De qual deles você quer saber?",None
    index = index or 0
    if index>=len(notices):
        return "Não encontrei esse aviso na última consulta.",None
    w = notices[index]
    name = "O aviso de "+w.description.split(",")[0]
    def clock(dt):
        return dt.strftime("%H:%M") + (dt.strftime(" de %d/%m") if dt.date()!=now.date() else "")
    if key=="nivel":
        return "O INMET indicou "+w.description+".",index
    if key=="duracao":
        duration = spoken_duration(w.start,w.end)
        if duration:
            return name+" tem duração de "+duration.split(" de ",1)[1]+".",index
    start = "começou" if now>=w.start else "começa"
    end = "terminou" if now>=w.end else "termina"
    if key=="inicio":
        return f"{name} {start} às {clock(w.start)}.",index
    if key=="fim":
        return f"{name} {end} às {clock(w.end)}.",index
    answer = f"{name} {start} às {clock(w.start)} e {end} às {clock(w.end)}."
    if "tempestade" in name:
        answer += " Esse intervalo indica a vigência do aviso, sem hora exata para a tempestade."
    return answer,index


def private_detail(rows,source,cmd,key,index,reference):
    if not rows:
        return "Não havia itens nessa consulta.",None
    if key=="quantidade":
        return f"A consulta trouxe {len(rows)} {'item' if len(rows)==1 else 'itens'}.",index
    matches = [i for i,row in enumerate(rows)
               if normalize(row["title"]) and normalize(row["title"]) in cmd]
    if reference:
        matches = [i for i,row in enumerate(rows) if reference in normalize(row["title"])]
        if not matches:
            return "Não encontrei esse nome na consulta anterior.",None
    if len(matches)==1:
        index = matches[0]
    elif len(matches)>1:
        return "Encontrei mais de um item com esse nome. Qual é a posição na lista?",None
    if index is None and len(rows)>1:
        return "Qual deles? Pode dizer o nome ou a posição na lista.",None
    index = index or 0
    if index>=len(rows):
        return "Não havia esse item na lista.",None
    row = rows[index]
    title,start,end = row["title"],row.get("start"),row.get("end")
    def date_label(value):
        return value.strftime("%d/%m às %H:%M" if isinstance(value,datetime) else "%d/%m")
    if key=="assunto":
        return title+".",index
    if source=="gmail":
        if key not in ("remetente","item"):
            return "Tenho apenas o remetente e o assunto dessa mensagem.",index
        return "De "+(row["sender"] or "remetente desconhecido") + (f". Assunto: {title}." if key=="item" else "."),index
    if key in ("status","remetente") and source!="clickup":
        return None,index
    if source=="clickup":
        if key=="status":
            return title+": "+(row["status"] or "sem status informado")+".",index
        if key=="inicio":
            return (f"{title} começa em {date_label(start)}." if start else "Não há data de início."),index
        if key=="item":
            return title + (f", com prazo em {date_label(end)}." if end else ", sem prazo."),index
        if key in ("fim","horario"):
            return (f"{title} vence em {date_label(end)}." if end else f"{title} está sem prazo."),index
        return None,index
    if not start:
        return f"{title} não tem horário marcado.",index
    if key=="duracao":
        duration = spoken_duration(start,end)
        return (title+duration+"." if duration else "Não há duração definida."),index
    if key=="fim":
        return (f"{title} termina em {date_label(end)}." if end else "Não há horário de término informado."),index
    return f"{title}, em {date_label(start)}.",index


def active_result(history):
    result = getattr(history,"result",None)
    if result and monotonic()<result.expires and not history.proposal:
        return result


def explaining_weather(history,request):
    result = active_result(history)
    if not result or result.source!="clima" or not isinstance(request,str):
        return False
    cmd = normalize(request)
    return bool(re.search(r"\b(?:por que|porque|como assim|explique|explica|significa|como pode|faz sentido|contradicao|como interpretar)\b",cmd)
                and not re.search(r"\b(?:amanha|ontem|atualize|consulte)\b",cmd))


def follow_up(history,request,model=None):
    result = active_result(history)
    if not result or not isinstance(request,str):
        return
    cmd = normalize(request)
    if explaining_weather(history,request):
        return
    if re.search(r"\b(?:amanha|ontem|atualiz\w*|consult\w*|marque|crie|cancel\w*|agendar|agende|lembre|listar|liste|mostre|leia|todos|todas|explique|por que|significa|computador|barbeiro|barbearia|cabelo|abra|abrir|desligue|defina|programar|programe|pesquise)\b",cmd):
        return
    if re.search(r"\b(?:que horas sao|semana que vem|segunda feira|terca feira|quarta feira|quinta feira|sexta feira|sabado|domingo|dia \d+)\b",cmd) or cmd in ("quanto tempo","hora"):
        return
    model = model or {}
    source = next((s for s,pattern in TOPICS.items() if re.search(rf"\b(?:{pattern})\b",cmd)),result.source)
    if source not in result.groups:
        return
    if "hoje" in cmd.split() and (source!="clima" or result.groups[source]["day"]!=clima.local_now().date()):
        return
    pos = ordinal(cmd)
    group = result.groups[source]
    if source=="clima":
        names = [normalize(w.description.split(",")[0]) for w in group["notices"] or []]
    else:
        names = [normalize(row["title"]) for row in group]
    named = re.sub(r"^(?:(?:o|a|de|da|do|sobre|aviso|alerta) )+","",cmd) in names
    if not model and not named and pos is None and not re.search(
            r"\b(?:qual|quais|e|quando|que|quanto\w*|quem|esse|essa|dessa|desse|isso|ele|ela|aquela|aquele|ate|desde|como|me|prazo|status|duracao|horario|nivel|temperatura|minima|maxima|sensacao|chance|vai|aviso|alerta)\b",cmd):
        return
    if pos is None and isinstance(model.get("id"),int) and model["id"]>0:
        pos = model["id"]-1
    key = model.get("opcao") or field_requested(cmd)
    if not key and (pos is not None or named):
        key = "item"
    if not key:
        return
    index = pos if pos is not None else result.index if source==result.source else None
    if source=="clima":
        reply,index = weather_detail(group,cmd,key,index)
    else:
        if key not in ("horario","inicio","fim","duracao","quantidade","item","status","remetente","assunto"):
            return
        reply,index = private_detail(group,source,cmd,key,index,normalize(model.get("titulo") or ""))
    if not reply:
        return
    filters = history.last_query
    if source=="clima":
        history.append((request,reply))
    else:
        history.append(("[Consulta externa]","Detalhe respondido em particular."))
        history.brief = (request,reply)
    history.result = replace(result,source=source,index=index)
    history.last_query = filters
    history.query_turn = len(history)
    return reply
