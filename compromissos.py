"""Propostas de agenda efêmeras. Só uma resposta explícita autoriza a gravação."""
from dataclasses import dataclass
from datetime import datetime, timedelta
import re
from time import monotonic

from agenda import Agenda
from comandos import normalize
from conexoes import Services, ServiceError, spoken_time

WEEK = ("segunda-feira", "terça-feira", "quarta-feira", "quinta-feira",
        "sexta-feira", "sábado", "domingo")
MONTH = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro")
DAYS = [normalize(name.split("-")[0]) for name in WEEK]
WEEKDAY = re.compile(r"\b(" + "|".join(DAYS) + r")(?: feira)?\b")


class DateConflict(ValueError):
    pass


def resolve_day(request, today, fallback):
    text = normalize(request)
    matches = WEEKDAY.findall(text)
    if len(matches) > 1:
        raise DateConflict("Informe apenas um dia para o compromisso.")
    weekday = DAYS.index(matches[0]) if matches else None
    explicit = re.search(r"\b(?:dia )?(\d{1,2})\s*(?:/|-)\s*(\d{1,2})(?:[/-](\d{4}))?\b", request)
    named = re.search(r"\b(\d{1,2}) de ("+"|".join(map(normalize, MONTH))+r")(?: de (\d{4}))?\b",text)
    number = re.search(r"\bdia (\d{1,2})\b",text)
    if explicit or named:
        d, m, year = (explicit or named).groups()
        month = int(m) if explicit else list(map(normalize, MONTH)).index(m)+1
        year = int(year) if year else today.year + int((month,int(d)) < (today.month,today.day))
        result = today.replace(year=year,month=month,day=int(d))
    elif re.search(r"\b(hoje|amanha)\b",text):
        offset = 2 if "depois de amanha" in text else int("amanha" in text)
        result = today + timedelta(days=offset)
    elif weekday is not None:
        offset = (weekday-today.weekday()) % 7
        if re.search(r"\b(semana que vem|proxima semana|semana seguinte)\b",text):
            offset = 7-today.weekday()+weekday
        elif not offset and re.search(r"\b(proxim[oa] |que vem\b)",text):
            offset = 7
        result = today + timedelta(days=offset)
    elif number and fallback.day != int(number[1]):
        month = today.month + int(int(number[1]) < today.day)
        result = today.replace(year=today.year + int(month>12),month=(month-1)%12+1,day=int(number[1]))
    else:
        result = fallback
    if ((weekday is not None and result.weekday()!=weekday)
            or (number and int(number[1])!=result.day)):
        raise DateConflict("O dia da semana e a data não coincidem. Qual é a data correta?")
    return result


@dataclass
class Proposal:
    title: str
    start: datetime
    minutes: int
    expires: float
    used: bool = False

    def describe(self):
        dt = self.start
        day = f"{WEEK[dt.weekday()]}, {dt.day} de {MONTH[dt.month-1]} de {dt.year}"
        duration = "um minuto" if self.minutes == 1 else f"{self.minutes} minutos"
        return f"{self.title}, {day}, {spoken_time(dt)}, por {duration}"


def respond(history, request, reply, proposal=None):
    history.append(("[Consulta externa]", "Pedido de agendamento tratado em particular."))
    history.proposal = proposal
    history.brief = (request,reply)
    return reply


def propose(history, request, data, now):
    old = history.proposal if isinstance(history.proposal,Proposal) and data.get("opcao") in ("ajustar", "ajustar_hora", "ajustar_dia") else None
    title = old.title if old else (data.get("titulo") or "").strip()
    try:
        minutes = int(data.get("minutos",old.minutes if old else 30))
        if not title or len(title)>250 or not data.get("quando") or not 1 <= minutes <= 1440:
            return respond(history,request,"Preciso do título, da data e do horário. A duração máxima é de um dia.")
        start = datetime.fromisoformat(data["quando"])
        if start.tzinfo:
            start = start.astimezone().replace(tzinfo=None)
        day = resolve_day(request,now.date(),start.date())
        if old and data["opcao"]=="ajustar_hora":
            day = old.start.date()
        if old and data["opcao"]=="ajustar_dia":
            start = old.start
        start = datetime.combine(day,start.time()).replace(second=0,microsecond=0)
        if start <= now:
            return respond(history,request,"Esse horário já passou. Qual dia e horário devo usar? Repita também o título.")
        Services(Agenda(history.store)).read("Agenda")
    except ServiceError as exc:
        return respond(history,request,str(exc))
    except DateConflict as exc:
        return respond(history,request,str(exc))
    except (ValueError, TypeError, OverflowError):
        return respond(history,request,"Confira a data, o horário e a duração do compromisso.")
    proposal = Proposal(title,start,minutes,monotonic()+90)
    return respond(history,request,"Posso agendar "+proposal.describe()+"?",proposal)


def answer_proposal(history, request):
    proposal = getattr(history,"proposal",None)
    if not isinstance(proposal,Proposal) or not isinstance(request,str):
        return
    text = re.sub(r"^jarbas ", "", normalize(request))
    text = re.sub(r"(?: (?:jarbas|por favor|obrigado))+$", "", text)
    yes = re.fullmatch(r"(?:sim )?(?:sim|confirmo|confirmado|pode|pode sim|pode (?:marcar|agendar|criar|confirmar)|"
                       r"agende|marque|esta correto|esta certo|isso mesmo)",text)
    if proposal.used or monotonic() >= proposal.expires:
        history.proposal = None
        if yes:
            return respond(history,request,"A confirmação expirou. Faça um novo pedido de agendamento.")
        return
    if re.fullmatch(r"(?:nao )?(?:nao|cancele|cancelar|cancela|deixa pra la|nao marque|nao agende|obrigado)",text):
        return respond(history,request,"Tudo bem, não agendei.")
    if text in ("repita","repete","qual a data","que dia"):
        return respond(history,request,"Posso agendar "+proposal.describe()+"?",proposal)
    if not yes:
        return
    if getattr(history,"cancel",None) and history.cancel.is_set():
        raise InterruptedError()
    proposal.used = True
    if proposal.start <= datetime.now():
        return respond(history,request,"Esse horário já passou. Não agendei.")
    try:
        Services(Agenda(history.store)).event(proposal.title,proposal.start,proposal.minutes)
        reply = "Agendei "+proposal.describe()+"."
    except ServiceError as exc:
        reply = str(exc)
    return respond(history,request,reply)
