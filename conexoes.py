"""Acesso pessoal. Nenhum conteúdo das APIs é encaminhado ao modelo."""
from datetime import datetime, timedelta
from pathlib import Path
import json
import re
from textwrap import shorten
from threading import RLock
from concurrent.futures import ThreadPoolExecutor

import requests
import win32crypt
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = {"Gmail": "gmail.readonly", "Agenda": "calendar.events.owned"}
CAL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
MAIL = "https://gmail.googleapis.com/gmail/v1/users/me/messages"
CLICK = "https://api.clickup.com/api/v2"
LOCK = RLock()


class ServiceError(Exception):
    pass


def fetch(method, url, token, **kw):
    try:
        response = requests.request(method, url, headers={"Authorization": token},
                                    allow_redirects=False, timeout=(5,12), **kw)
        if not 200 <= response.status_code < 300:
            raise ServiceError(f"Serviço retornou {response.status_code}. Confira acesso, permissões e limites.")
        return response.json()
    except (requests.RequestException, ValueError):
        raise ServiceError("Não foi possível confirmar o resultado. Confira o serviço antes de repetir.") from None


def spoken_time(start):
    hour = start.hour
    if hour == 12:
        phrase = "ao meio-dia"
    elif hour == 0:
        phrase = "à meia-noite"
    else:
        names = ("", "uma", "duas", "três", "quatro", "cinco", "seis", "sete",
                 "oito", "nove", "dez", "onze", "doze", "treze", "quatorze",
                 "quinze", "dezesseis", "dezessete", "dezoito", "dezenove",
                 "vinte", "vinte e uma", "vinte e duas", "vinte e três")
        phrase = ("à " if hour == 1 else "às ") + names[hour]
    if start.minute == 30:
        return phrase + " e meia"
    return phrase + (f" e {start.minute}" if start.minute else "")


def spoken_duration(start, end):
    if not end or end <= start:
        return ""
    minutes, seconds = divmod((end-start).total_seconds(), 60)
    if seconds:
        return ""
    hours, minutes = divmod(int(minutes), 60)
    parts = []
    if hours:
        parts.append("uma hora" if hours == 1 else f"{hours} horas")
    if minutes:
        parts.append("um minuto" if minutes == 1 else f"{minutes} minutos")
    return ", com duração de " + " e ".join(parts)


def calendar_order(events,day,now,complete):
    remaining = [item for item in events if complete or day!=now.date() or not item[1] or item[1]>now]
    timed = [item for item in remaining if item[0] is not None]
    untimed = [item for item in remaining if item[0] is None]
    if complete:
        return timed + untimed, []
    return timed[:3]+untimed[:3], timed[3:]+untimed[3:]


def calendar_brief(events, day, now, more, complete=False):
    offset = (day - now.date()).days
    label = {0:"Hoje", 1:"Amanhã", -1:"Ontem"}.get(offset, day.strftime("Em %d/%m"))
    if not events:
        return "Não consegui ler a agenda completa." if more else f"{label}, nada marcado na agenda."
    count = len(events)
    amount = ("pelo menos " if more else "") + ("um compromisso" if count == 1 else f"{count} compromissos")
    intro = f"{label}, você {'teve' if offset < 0 else 'tem'} {amount}"
    selected, extra = calendar_order(events,day,now,complete)
    if not selected:
        if more:
            return intro + ". Os primeiros já terminaram."
        return f"Por hoje, {'seu compromisso já terminou' if count == 1 else 'todos os seus compromissos já terminaram'}."
    details = []
    for start, end, title in selected:
        name = title if complete else shorten(title, width=55, placeholder="…")
        if name == "…":
            name = "Evento"
        if start is None:
            details.append(name)
            continue
        if offset == 0 and end and start <= now < end:
            when = "em andamento"
        elif start.date() < day:
            when = "desde o dia anterior"
        else:
            when = spoken_time(start)
        details.append(f"{name}, {when}{spoken_duration(start,end)}")
    if count == 1 and not more:
        return f"{label}, você {'teve' if offset < 0 else 'tem'} {details[0]}."
    if len(selected)+len(extra) < count:
        intro += ". Para o resto do dia"
    elif extra or more:
        intro += ". Em destaque"
    listing = " e ".join(filter(None, [", ".join(details[:-1]), details[-1]]))
    return f"{intro}: {listing}."


class Services:
    def __init__(self, agenda, results=None):
        self.db = agenda
        self.results = results

    def cached(self, service, key, ttl, load):
        if self.results is None:
            return load()
        return self.db.store.read_cache.read(service,key,ttl,load)

    def alarm_brief(self, day):
        records = [dict(title=title,start=datetime.fromisoformat(due))
                   for _,due,title,_ in self.db.alarms() if due[:10] == str(day)]
        if self.results is not None and records:
            self.results["alarmes"] = records
        alarms = [f"{r['title']}, {spoken_time(r['start'])}" for r in records]
        if not alarms:
            return ""
        return ("Alarme: " if len(alarms)==1 else "Alarmes: ") + ". ".join(alarms) + "."

    def daily(self, day, *, brief_at=None, complete=False):
        alarms = [r[1][11:16]+" — "+r[2] for r in self.db.alarms() if r[1][:10] == str(day)]
        lines = [day.strftime("%d/%m/%Y"), "ALARMES", *(alarms or ["Sem avisos locais."])]
        if brief_at:
            lines = [self.alarm_brief(day)]
        for name,fn in (("Agenda",self.calendar), ("ClickUp",self.tasks)):
            if self.db.get("auth_"+name):
                if not brief_at:
                    lines.append("\n"+name.upper())
                try:
                    lines.append(fn(day,brief_at=brief_at,complete=complete) if brief_at else fn(day))
                except ServiceError as exc:
                    lines.append(str(exc))
        return "\n".join(filter(None,lines)) or "Sem avisos locais."

    def save(self, name, info):
        encrypted = win32crypt.CryptProtectData(json.dumps(info).encode(), "Jarbas", None,None,None,1)
        self.db.set("auth_"+name, encrypted.hex())
        self.db.store.read_cache.clear(name)

    def read(self, name):
        raw = self.db.get("auth_"+name)
        if not raw:
            raise ServiceError(f"Conecte {name} no painel do Jarbas.")
        try:
            data = win32crypt.CryptUnprotectData(bytes.fromhex(raw),None,None,None,1)[1]
            return json.loads(data)
        except Exception:
            raise ServiceError("Reconecte a conta no usuário atual do Windows.") from None

    def disconnect(self, name):
        with LOCK:
            self.db.set("auth_"+name, "")
            self.db.store.read_cache.clear(name)

    def login(self, name, filename):
        client = json.loads(Path(filename).read_text(encoding="utf-8-sig"))["installed"]
        config = {"installed":dict(client_id=client["client_id"],client_secret=client["client_secret"],
                  auth_uri="https://accounts.google.com/o/oauth2/auth",
                  token_uri="https://oauth2.googleapis.com/token", redirect_uris=["http://localhost"])}
        scope = "https://www.googleapis.com/auth/" + SCOPES[name]
        flow = InstalledAppFlow.from_client_config(config,[scope],autogenerate_code_verifier=True)
        creds = flow.run_local_server(host="127.0.0.1", port=0, timeout_seconds=150,
                   authorization_prompt_message=None, prompt="consent",
                   success_message="Autorizacao recebida. Volte ao Jarbas.")
        if not creds.refresh_token or (creds.granted_scopes and scope not in creds.granted_scopes):
            raise ServiceError("Permissão incompleta. Autorize novamente.")
        self.save(name, json.loads(creds.to_json()))
        return name + " conectado."

    def google(self, name):
        with LOCK:
            creds = Credentials.from_authorized_user_info(self.read(name))
            if not creds.valid:
                try:
                    creds.refresh(Request())
                except Exception:
                    raise ServiceError("Falha ao renovar acesso ao Google. Confira a conexão ou reconecte.") from None
                self.save(name,json.loads(creds.to_json()))
            return "Bearer " + creds.token

    def mail(self, query=""):
        items = self.cached("Gmail",query,60,lambda:self._mail(query))
        if self.results is not None:
            self.results["gmail"] = items
        return "\n".join(f"{m['sender']} — {m['title']}" for m in items) or "Nenhuma mensagem encontrada."

    def _mail(self,query):
        token = self.google("Gmail")
        result = fetch("GET", MAIL, token, params={"maxResults":5,"q":query or "in:inbox is:unread"})
        def metadata(msg):
            meta = fetch("GET", MAIL+"/"+msg["id"], token,
                         params={"format":"metadata","metadataHeaders":["Subject","From"]})
            headers = {h["name"].lower():h["value"] for h in meta["payload"]["headers"]}
            sender = headers.get("from","").split("<")[0].strip()
            return dict(sender=sender,title=headers.get("subject","Sem assunto"))
        with ThreadPoolExecutor(max_workers=3) as pool:
            return list(pool.map(metadata,result.get("messages",[])))

    def calendar_range(self, start, stop, complete=True):
        token = self.google("Agenda")
        params = {
            "timeMin":start.astimezone().isoformat(),
            "timeMax":stop.astimezone().isoformat(),
            "orderBy":"startTime","singleEvents":"true","maxResults":250 if complete else 30}
        items = []
        pages = set()
        while True:
            data = fetch("GET",CAL,token,params=params.copy())
            items.extend(data.get("items",[]))
            page = data.get("nextPageToken")
            if not page or not complete or page in pages:
                break
            pages.add(page)
            params["pageToken"] = page
        return items, bool(page)

    def calendar_items(self, day, complete):
        start = datetime.combine(day,datetime.min.time())
        items, more = self.calendar_range(start,start+timedelta(days=1),complete)
        events = []
        def local_time(value):
            if value:
                return datetime.fromisoformat(value).astimezone().replace(tzinfo=None)

        for event in items:
            if event.get("status") == "cancelled":
                continue
            dt = local_time(event["start"].get("dateTime"))
            end = None if event.get("endTimeUnspecified") else local_time(event.get("end",{}).get("dateTime"))
            if dt and end and end <= dt:
                end = None
            events.append((dt, end, (event.get("summary") or "").strip() or "Ocupado"))
        return events, more

    @staticmethod
    def calendar_list(events,more):
        lines = [(dt.strftime("%H:%M") if dt else "Dia inteiro")+" — "+title
                 for dt, _, title in events]
        if more:
            lines.append("Há mais eventos no Google Agenda.")
        return "\n".join(lines) or "Nenhum evento nesse dia."

    def calendar(self, day, *, brief_at=None, complete=False):
        full = complete or brief_at is not None
        events, more = self.cached("Agenda",(day,full),120,lambda:self.calendar_items(day,full))
        if self.results is not None:
            selected,extra = calendar_order(events,day,brief_at,complete) if brief_at else (events,[])
            self.results["agenda"] = [dict(start=s,end=e,title=t) for s,e,t in selected+extra]
        if brief_at is not None:
            return calendar_brief(events, day, brief_at, more, complete)
        return self.calendar_list(events,more)

    def event(self, title, when, minutes):
        fetch("POST", CAL, self.google("Agenda"),json={
            "summary":title,"start":{"dateTime":when.astimezone().isoformat()},
            "end":{"dateTime":(when+timedelta(minutes=minutes)).astimezone().isoformat()}})
        self.db.store.read_cache.clear("Agenda")
        return "Evento criado no Google Agenda."

    def workspaces(self, token):
        return fetch("GET",CLICK+"/team",token)["teams"]

    def configure_click(self, token, team, list_id=""):
        if not re.fullmatch("[0-9]+",team):
            raise ServiceError("Workspace inválido.")
        user = fetch("GET",CLICK+"/user",token)["user"]
        info = dict(token=token, team=team, user=user["id"], list_id=list_id)
        if list_id:
            if not re.fullmatch("[0-9]+",list_id):
                raise ServiceError("Informe o ID numérico da lista.")
            item = fetch("GET",CLICK+"/list/"+list_id,token)
            space = fetch("GET",CLICK+"/team/"+team+"/space",token)
            if not any(str(x["id"]) == str(item["space"]["id"]) for x in space["spaces"]):
                raise ServiceError("A lista não pertence aos espaços acessíveis deste Workspace.")
            info["list_name"] = item["name"]
        self.save("ClickUp",info)
        return "ClickUp conectado. " + info.get("list_name","Somente consulta.")

    def _tasks(self, day, today, full, scheduled):
        cfg = self.read("ClickUp")
        params = {"assignees[]":cfg["user"],"include_closed":"false","subtasks":"true",
                  "order_by":"due_date","page":0}
        if day and not scheduled:
            start = datetime.combine(day,datetime.min.time())
            params.update(due_date_gt=int(start.timestamp()*1000)-1,
                          due_date_lt=int((start+timedelta(days=1)).timestamp()*1000))
        def task_date(value):
            return datetime.fromtimestamp(int(value)/1000).date() if value else None

        rows = []
        previous_page = None
        while True:
            data = fetch("GET",CLICK+"/team/"+cfg["team"]+"/task",cfg["token"],params=params.copy())
            if data["tasks"] and data["tasks"] == previous_page:
                raise ServiceError("O ClickUp repetiu uma página. Não consegui conferir todas as tarefas.")
            previous_page = data["tasks"]
            for task in data["tasks"]:
                due = task_date(task.get("due_date"))
                start = task_date(task.get("start_date"))
                date, kind = due, "prazo"
                if scheduled:
                    dates = [(d,k) for d,k in ((start,"início"),(due,"prazo"))
                             if d and (d == day if day else d >= today)]
                    if not dates:
                        continue
                    date,kind = min(dates)
                rows.append((date,kind,task))
            if data.get("last_page",len(data["tasks"]) < 100) or not data["tasks"]:
                break
            if not full:
                break
            params["page"] += 1
        return rows

    def tasks(self, day=None, *, brief_at=None, complete=False, scheduled=False):
        today = (brief_at or datetime.now()).date()
        full = bool(scheduled or complete or brief_at)
        key = (day,today,full,scheduled)
        rows = self.cached("ClickUp",key,180,lambda:self._tasks(*key))
        def task_date(value):
            return datetime.fromtimestamp(int(value)/1000).date() if value else None
        if self.results is not None:
            self.results["clickup"] = []
        if not rows:
            return "Nenhuma tarefa programada para esse período." if scheduled else "Nenhuma tarefa aberta atribuída a você nesse período."
        if scheduled:
            rows = sorted(rows,key=lambda row:row[0])
        if self.results is not None:
            self.results["clickup"] = [
                dict(title=task["name"],start=task_date(task.get("start_date")),
                     end=task_date(task.get("due_date")),status=(task.get("status") or {}).get("status"))
                for _,_,task in rows]
        if not brief_at:
            lines = []
            for date,kind,task in rows if complete else rows[:15]:
                label = date.strftime("%d/%m") if date else "Sem prazo"
                if scheduled:
                    label = kind.capitalize()+" "+label
                lines.append(f"{label} • {task['status']['status']} • {task['name']}")
            return "\n".join(lines)
        amount = "uma tarefa" if len(rows)==1 else f"{len(rows)} tarefas"
        intro = f"No ClickUp, você tem {amount}"
        if day:
            intro += (" para " if scheduled else " com prazo para ") + {
                0:"hoje",1:"amanhã"}.get((day-today).days,day.strftime("%d/%m"))
        if not complete and len(rows)>3:
            intro += ". As três primeiras são"
        details = []
        for date,kind,task in rows if complete else rows[:3]:
            title = task["name"]
            if date and not day:
                when = {0:"hoje",1:"amanhã"}.get((date-today).days,date.strftime("em %d/%m"))
                title += f", {kind} {when}"
            elif scheduled:
                title += ", para começar" if kind=="início" else ", para entregar"
            details.append(title)
        return intro + ": " + ". ".join(details) + "."

    def create_task(self, cfg, title, when):
        body = dict(name=title,assignees=[cfg["user"]])
        if when:
            body.update(due_date=int(when.timestamp()*1000),due_date_time=True)
        fetch("POST",CLICK+"/list/"+cfg["list_id"]+"/task",cfg["token"],json=body)
        self.db.store.read_cache.clear("ClickUp")
        return "Tarefa criada no ClickUp e atribuída a você."
