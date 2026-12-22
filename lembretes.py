"""Lembretes locais e avisos do calendário, sem enviar títulos ao modelo."""
from concurrent.futures import Future
from dataclasses import dataclass
from datetime import datetime, timedelta
from os import getenv
import re
from threading import Thread
from time import monotonic

from dotenv import load_dotenv

from agenda import CALENDAR_ALERTS, stamp
from comandos import normalize
from conexoes import Services, ServiceError, spoken_time
from voz import ROOT

WAKE = "Hora de acordar"
NUMBERS = dict(um=1,uma=1,dois=2,duas=2,tres=3,quatro=4,cinco=5,seis=6,sete=7,
               oito=8,nove=9,dez=10,quinze=15,vinte=20,trinta=30,quarenta=40,
               cinquenta=50,sessenta=60)


def reminder_request(text, now=None):
    if not isinstance(text,str):
        return
    text = re.sub(r"^(?:(?:jarbas|por favor|você pode|pode)[,\s]+)+","",text.strip(),flags=re.I)
    text = re.sub(r"[, ]+(?:por favor|jarbas)$","",text.rstrip(" .!?"),flags=re.I)
    cmd = normalize(text)
    wake = re.fullmatch(r"(?:me (?:acord[ae]|acordar|despert[ae]|cham[ae])|acord[ae] me|despert[ae] me) (.+)",cmd)
    note = re.fullmatch(r"(?:me lembr[ae] de|lembrar|lembre-me de|me avis[ae] (?:de|para)) (.+?) "
                        r"((?:daqui a|em|amanhã [àa]s|hoje [àa]s|[àa]s) .+)",text,re.I)
    if not wake and not note:
        return
    label = WAKE if wake else note[1]
    time = wake[1] if wake else normalize(note[2])
    time = time.replace("meia hora","30 minutos")
    relative = re.fullmatch(r"(?:daqui a|em) (\d+|[a-z]+) (segundos?|minutos?|horas?)",time)
    if relative:
        amount = relative[1]
        count = int(amount) if amount.isdigit() else NUMBERS.get(amount)
        if count:
            return dict(acao="alarme",titulo=label,segundos=count*dict(s=1,m=60,h=3600)[relative[2][0]])
    absolute = re.fullmatch(r"(?:(hoje|amanha) )?as (\d{1,2})(?:h| horas?)?(?: ?(\d\d))?(?: (hoje|amanha))?",time)
    if absolute:
        day = absolute[1] or absolute[4]
        hour, minute = int(absolute[2]), int(absolute[3] or 0)
        if hour < 24 and minute < 60:
            now = now or datetime.now()
            when = now.replace(hour=hour,minute=minute,second=0,microsecond=0)
            if day=="amanha" or (not day and when<=now):
                when += timedelta(days=1)
            return dict(acao="alarme",titulo=label,quando=when.isoformat())


def announcement(title):
    load_dotenv(ROOT / ".env")
    name = getenv("JARBAS_NOME","").strip()
    call = f"{name}, " if name else ""
    if normalize(title) in ("acordar","despertar","despertador","hora de acordar"):
        return f"{call}hora de acordar! Vamos lá, o tempo que você pediu acabou."
    return f"{call}lembrete: {title}"


@dataclass(frozen=True)
class CalendarNotice:
    key: str
    start: datetime
    title: str

    def message(self,now):
        if self.start > now:
            return f"{self.title} começa {spoken_time(self.start)}."
        if now-self.start < timedelta(minutes=1):
            return f"{self.title} começa agora."
        return f"{self.title} estava marcado para {self.start:%H:%M}."


def upcoming(db,now):
    items,more = Services(db).calendar_range(now-timedelta(hours=1),now+timedelta(hours=3))
    if more:
        raise ServiceError("Consulta de agenda incompleta.")
    notices = []
    for item in items:
        start = item.get("start",{}).get("dateTime")
        if not start or item.get("status")=="cancelled" or not item.get("id"):
            continue
        if any(a.get("self") and a.get("responseStatus")=="declined" for a in item.get("attendees",[])):
            continue
        start = datetime.fromisoformat(start).astimezone().replace(tzinfo=None)
        title = " ".join((item.get("summary") or "Compromisso").split())[:250]
        notices.append(CalendarNotice(item["id"],start,title))
    return notices


class CalendarWatch:
    """Apenas o identificador, o início e o adiamento persistem no SQLite."""
    def __init__(self,db):
        self.db = db
        self.events = []
        self.pending = None
        self.refresh_at = 0
        self.error = False

    def refresh(self,now):
        if self.pending:
            if not self.pending.done():
                return
            try:
                self.events = self.pending.result()
                self.error = False
            except Exception:
                self.error = True  # Mantém o último calendário se a rede cair.
            self.pending = None
            self.refresh_at = monotonic()+60
            self.db.sql("DELETE FROM calendar_alerts WHERE start<?",stamp(now-timedelta(days=2)))
        if monotonic() >= self.refresh_at:
            future = self.pending = Future()
            def fetch():
                try:
                    future.set_result(upcoming(self.db,now))
                except Exception as exc:
                    future.set_exception(exc)
            Thread(target=fetch,daemon=True).start()

    def due(self,now):
        lead = CALENDAR_ALERTS.get(self.db.get("calendar_alert","No início"),0)
        if lead < 0 or not self.db.get("auth_Agenda"):
            self.events = []
            self.pending = None
            self.refresh_at = 0
            self.error = False
            return
        self.refresh(now)
        for item in self.events:
            if item.start > now+timedelta(minutes=lead):
                continue
            state = self.db.sql("SELECT snooze FROM calendar_alerts WHERE event=? AND start=?",
                                item.key,stamp(item.start))
            if state:
                snooze = state[0][0]
                if snooze and snooze <= stamp(now):
                    return item
            elif item.start >= now-timedelta(minutes=5):
                return item

    def finish(self,item,snooze,now):
        self.db.sql("INSERT OR REPLACE INTO calendar_alerts(event,start,snooze) VALUES(?,?,?)",
                    item.key,stamp(item.start),stamp(now+timedelta(minutes=5)) if snooze else None)
