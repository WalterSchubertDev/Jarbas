"""Previsão do Open-Meteo e avisos municipais do INMET para Porto Alegre."""
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from desempenho import current
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import re
from threading import Lock
from time import monotonic

import requests

from comandos import normalize
from conexoes import spoken_time

FORECAST = "https://api.open-meteo.com/v1/forecast"
ALERTS = "https://apiprevmet3.inmet.gov.br/avisos/ativos"
IBGE = "4314902"
PARAMS = dict(latitude=-30.0346,longitude=-51.2177,timezone="America/Sao_Paulo",
              current="temperature_2m,apparent_temperature,weather_code",
              hourly="precipitation_probability",forecast_days=7,
              daily="temperature_2m_min,temperature_2m_max,weather_code")
_cache = {}
_lock = Lock()


def local_now():
    return datetime.now(timezone(timedelta(hours=-3))).replace(tzinfo=None)


def refresh_weather():
    with _lock:
        _cache.clear()


def download(url):
    with _lock:
        expires, data = _cache.get(url,(0,None))
        if expires > monotonic():
            if trace := current.get():
                trace.hits += 1
            return data
    try:
        response = requests.get(url,params=PARAMS if url==FORECAST else None,timeout=(3,6))
        response.raise_for_status()
        data = response.json()
    except (requests.RequestException,ValueError):
        return None
    with _lock:
        _cache[url] = (monotonic()+(120 if url==ALERTS else 300),data)
    return data


@dataclass(frozen=True)
class Warning:
    key: str
    start: datetime
    end: datetime
    description: str

    def message(self,now):
        def when(dt):
            date = "" if dt.date()==now.date() else dt.strftime(" de %d/%m")
            return spoken_time(dt)+date
        start = "" if self.start <= now else f" Começa {when(self.start)}."
        return f"Aviso do INMET de {self.description}.{start} Termina {when(self.end)}"


def warnings(data,now,day):
    if not isinstance(data,dict) or not isinstance(data.get("hoje"),list):
        return None
    found = {}
    try:
        for item in data["hoje"]+data.get("futuro",[]):
            if item.get("encerrado") or IBGE not in re.split(r"\s*,\s*",item["geocodes"]):
                continue
            start = datetime.fromisoformat(item["inicio"])
            end = datetime.fromisoformat(item["fim"])
            if end <= now or not start.date() <= day <= end.date():
                continue
            key = str(item["id_aviso"])
            description = item["descricao"].lower()+", nível "+item["severidade"].lower()
            found[key] = Warning(key,start,end,description)
    except (TypeError,KeyError,ValueError,AttributeError):
        return None
    return sorted(found.values(),key=lambda w:w.start)


def sky(code):
    if code in (0,1):
        return "céu aberto"
    if code in (2,3):
        return "céu parcialmente nublado" if code==2 else "céu nublado"
    if code in (45,48):
        return "nevoeiro"
    if code in (51,53,55,56,57):
        return "garoa"
    if code in (61,63,65,66,67,80,81,82):
        return "chuva forte" if code in (65,82) else "chuva"
    if code in (95,96,99):
        return "trovoadas"
    return ""


def rain_peak(data,now,day=None):
    hourly = data["hourly"]
    first = now.replace(minute=0,second=0,microsecond=0)
    slots = []
    for timestamp,chance in zip(hourly["time"],hourly["precipitation_probability"]):
        hour = datetime.fromisoformat(timestamp)
        if hour < first or chance is None:
            continue
        if (day and hour.date()==day) or (not day and hour < first+timedelta(hours=3)):
            slots.append((round(chance),hour))
    return max(slots,key=lambda s:s[0],default=None)


def forecast(data,now,day):
    daily = data["daily"]
    index = daily["time"].index(day.isoformat())
    low = round(daily["temperature_2m_min"][index])
    high = round(daily["temperature_2m_max"][index])
    if day==now.date():
        current = data["current"]
        temp = round(current["temperature_2m"])
        feels = round(current["apparent_temperature"])
        condition = sky(current["weather_code"])
        intro = f"Agora em Porto Alegre, {temp} graus"
        if condition:
            intro += ", com "+condition
        if abs(temp-feels)>=2:
            intro += f" e sensação de {feels}"
    else:
        label = "Amanhã" if day==now.date()+timedelta(days=1) else day.strftime("Em %d/%m")
        condition = sky(daily["weather_code"][index])
        intro = f"{label} em Porto Alegre" + (", previsão de "+condition if condition else "")
    message = f"{intro}. Mínima de {low} e máxima de {high} graus."
    peak = rain_peak(data,now,day)
    if not peak:
        return message+" Sem dados de probabilidade de chuva."
    chance,hour = peak
    if not chance:
        return message+" O Open-Meteo indica zero por cento de chance de chuva no período."
    when = "nesta hora" if hour<=now else spoken_time(hour)
    return message+f" A chance de chuva chega a {chance} por cento {when}."


def weather(day=None, *, automatic=False, now=None, results=None):
    now = now or local_now()
    day = day or now.date()
    if not 0 <= (day-now.date()).days < 7:
        return "Posso consultar Porto Alegre para hoje e os próximos seis dias."
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(copy_context().run,download,url) for url in (FORECAST,ALERTS)]
        data,alerts = (job.result() for job in jobs)
    notices = warnings(alerts,now,day)
    if results is not None:
        results["clima"] = dict(day=day,data=data,notices=notices)
    if automatic:
        messages = {f"inmet-{w.key}":w.message(now)+"." for w in notices or []
                    if w.start<=now+timedelta(hours=3)}
        try:
            peak = rain_peak(data,now)
            if peak and peak[0]>=60:
                messages["rain"] = f"Em Porto Alegre, a chance de chuva chega a {peak[0]} por cento nas próximas três horas."
        except (TypeError,KeyError,ValueError,IndexError):
            pass
        return messages
    try:
        result = forecast(data,now,day)
    except (TypeError,KeyError,ValueError,IndexError):
        result = "Não consegui consultar a previsão de Porto Alegre agora."
    if notices is None:
        return result+" Não consegui verificar os avisos do INMET."
    if not notices:
        return result+" Não encontrei avisos do INMET para esse período."
    return " ".join(w.message(now)+"." for w in notices)+" "+result


def weather_query(text,history):
    if not isinstance(text,str):
        return
    cmd = normalize(text)
    if (getattr(history,"last_query",None) or {}).get("acao")=="clima" and cmd in ("e hoje","e amanha","e depois de amanha"):
        cmd += " previsao do tempo"
    if re.search(r"\b(?:lembr\w*|alarme|agendar|marcar|pesquise|explique|por que|porque|significa|como funciona|pc|cpu|gpu|processador|computador|corpo|receita|musica)\b",cmd):
        return
    if re.search(r"\b(?:previsao do tempo|previsao de chuva|vai chover|chove|chovendo|chance de chuva|"
                 r"probabilidade de chuva|chuva|guarda chuva|quantos graus|temperatura|clima|"
                 r"(?:alertas?|avisos?) (?:meteorologicos?|de temporal|do inmet|de tempestade|de chuva)|"
                 r"como (?:esta|ta|fica|vai ficar|vai estar|sera) o tempo|tempo em porto alegre|tempo hoje|tempo amanha)\b",cmd):
        if re.search(r"\bem (?!porto alegre\b|poa\b|casa\b)",cmd):
            return
        if not re.search(r"\b(?:segunda|terca|quarta|quinta|sexta|sabado|domingo|semana|dia \d+)\b",cmd):
            return dict(acao="clima",quando=(local_now().date()+timedelta(
                days=2 if "depois de amanha" in cmd else int("amanha" in cmd))).isoformat())
