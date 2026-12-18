"""Agendamento do Loreto Barber Club pelo formulário público do SalonSoft."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import re
from time import monotonic
from urllib.parse import urlsplit

from agenda import Agenda
from comandos import normalize
from compromissos import WEEK, WEEKDAY, resolve_day, respond
from conexoes import Services, ServiceError

URL = "https://agendeonline.salonsoft.com.br/loretobarberclub"
SERVICE = "Corte de cabelo"
SHOP = "Loreto Barber Club"


def contact(name, phone):
    digits = re.sub(r"\D","",phone)
    if len(digits)==13 and digits.startswith("55"):
        digits = digits[2:]
    name = " ".join(name.split())
    if not 2 <= len(name) <= 90 or not re.fullmatch(r"[1-9]\d9\d{8}",digits):
        raise ValueError("Informe o nome e o celular com DDD, incluindo o nono dígito.")
    return dict(name=name,phone=digits)


@dataclass
class Haircut:
    day: date | None
    slots: tuple = ()
    time: str = ""
    details: str = ""
    expires: float = 0
    used: bool = False

    def __post_init__(self):
        self.expires = monotonic()+150

    def date_label(self):
        return f"{WEEK[self.day.weekday()]}, {self.day:%d/%m/%Y}"


def open_salon(playwright, *, headless=True):
    from playwright.sync_api import Error
    for channel in ("msedge", "chrome"):
        try:
            browser = playwright.chromium.launch(channel=channel,headless=headless)
            break
        except Error:
            if channel == "chrome":
                raise
    page = browser.new_page(locale="pt-BR")
    page.set_default_timeout(15000)
    page.goto(URL,wait_until="domcontentloaded")
    return browser,page


def check_shop(page):
    location = urlsplit(page.url)
    if (location.scheme!="https" or location.netloc!=urlsplit(URL).netloc
            or not re.fullmatch(r"/loretobarberclub(?:/\d+)?/?",location.path)
            or SHOP.lower() not in page.locator("body").inner_text().lower()):
        raise ServiceError("Não consegui verificar a página do Loreto. Operação interrompida.")


def available(page,day):
    today = datetime.now().date()
    offset = (day-today).days
    if not 0 <= offset <= 90:
        raise ServiceError("Escolha uma data de hoje até os próximos 90 dias.")
    cut = page.get_by_text(SERVICE,exact=True).filter(visible=True)
    cut.wait_for()
    check_shop(page)
    cut.locator("xpath=ancestor::*[.//button][1]").get_by_role("button",name="Reservar").click()
    page.locator(".dayweek.active").wait_for()
    page.wait_for_load_state("networkidle")
    monday = today-timedelta(days=today.weekday())
    for _ in range((day-monday).days//7):
        arrow = page.locator(".calendar-list .right:not(.disabled)")
        if not arrow.is_visible():
            raise ServiceError("A agenda do Loreto ainda não mostra essa semana.")
        arrow.click()
        monday += timedelta(days=7)
        page.locator(".dayweek-day").first.filter(has_text=re.compile(rf"^\s*{monday.day}\s*$")).wait_for(timeout=3500)
        page.wait_for_load_state("networkidle")
    days = page.locator(".dayweek")
    numbers = page.locator(".dayweek-day").all_inner_texts()
    if [int(n) for n in numbers] != [(monday+timedelta(days=i)).day for i in range(7)]:
        raise ServiceError("Não consegui verificar a semana exibida pelo Loreto.")
    target = days.nth(day.weekday())
    classes = target.get_attribute("class").split()
    if "disabled" in classes:
        return ()
    if "active" not in classes:
        target.click()
        page.locator(".dayweek.active .dayweek-day").filter(has_text=re.compile(rf"^\s*{day.day}\s*$")).wait_for()
        page.wait_for_load_state("networkidle")
    page.locator(".slot:visible").or_(page.get_by_text(re.compile(
        r"sem horários|nenhum horário|não (?:há|temos|existem) horários|indisponível|fechado",re.I))).first.wait_for()
    check_shop(page)
    slots = page.locator(".slot:visible:not(.disabled)").all_inner_texts()
    return tuple(sorted({s.strip() for s in slots if re.fullmatch(r"\d\d:\d\d",s.strip())
                         and datetime.fromisoformat(f"{day}T{s.strip()}") > datetime.now()}))


def checkout(page,day,hour):
    page.locator(".slot:visible:not(.disabled)").filter(has_text=re.compile(rf"^{hour}$")).click()
    page.get_by_text("Serviço adicionado",exact=True).first.wait_for()
    page.get_by_role("button",name="Continuar",exact=True).last.click()
    page.locator("input[name=phone]:visible").wait_for()
    check_shop(page)
    body = " ".join(page.locator("body").inner_text().split())
    match = re.search(r"Corte de cabelo (\d{2}/\d{2}/\d{4}), (\d\d:\d\d) às (\d\d:\d\d) "
                      r"((?:a partir de )?R\$ ?[\d.,]+) Profissional: (.+?) Informações do usuário",body,re.I)
    if not match or match[1]!=day.strftime("%d/%m/%Y") or match[2]!=hour or body.count(SERVICE)!=1:
        raise ServiceError("O resumo da reserva não bate com o pedido. Não enviei os dados.")
    return f"com {match[5]}, das {hour} às {match[3]}, {match[4]}"


def submit(page,profile,cancel):
    check_shop(page)
    phone = page.locator("input[name=phone]:visible")
    name = page.locator("input[name=name]:visible")
    name.fill(profile["name"])
    phone.press_sequentially(profile["phone"],delay=45)
    phone.blur()
    page.wait_for_load_state("networkidle")
    check_shop(page)
    if re.sub(r"\D","",phone.input_value())!=profile["phone"] or name.input_value()!=profile["name"]:
        raise ServiceError("Não consegui conferir o cadastro. Não finalizei a reserva.")
    if cancel and cancel.is_set():
        raise InterruptedError()
    from playwright.sync_api import Error
    try:
        page.get_by_role("button",name="Finalizar",exact=True).click()
        page.get_by_text(re.compile(r"(?:agendamento|reserva) (?:realizad[oa] com sucesso|confirmad[oa]|efetuad[oa] com sucesso)",re.I)).first.wait_for()
    except Error:
        raise ServiceError("Não consegui confirmar o resultado. Confira Meus agendamentos no Loreto antes de tentar novamente.") from None


def visit(proposal,profile=None,cancel=None):
    from playwright.sync_api import sync_playwright, Error
    try:
        with sync_playwright() as pw:
            browser,page = open_salon(pw)
            try:
                slots = available(page,proposal.day)
                if not proposal.time or proposal.time not in slots:
                    return Haircut(proposal.day,slots)
                details = checkout(page,proposal.day,proposal.time)
                if profile is not None:
                    if details!=proposal.details or monotonic()>=proposal.expires:
                        raise ServiceError("A oferta mudou ou expirou. Peça os horários novamente.")
                    submit(page,profile,cancel)
                return Haircut(proposal.day,slots,proposal.time,details)
            finally:
                browser.close()
    except Error:
        raise ServiceError("Não consegui conferir a reserva no Loreto. Verifique o site antes de repetir.") from None


def requested_hour(request):
    request = re.sub(r"\b\d{1,2}[/\-]\d{1,2}(?:[/\-]\d{2,4})?\b","",request)
    text = re.sub(r"\b(?:dia )?\d{1,2} de (?!manha\b)[a-z]+\b|\bdia \d{1,2}\b","",normalize(request)).strip()
    text = re.sub(r"\b(?:um|uma) (?=corte|horario|reserva|vaga)\b","",text)
    words = "zero uma duas tres quatro cinco seis sete oito nove dez onze doze treze quatorze quinze dezesseis dezessete dezoito dezenove vinte".split()
    hours = {word:str(i) for i,word in enumerate(words)}
    hours.update({"um":"1","dois":"2","catorze":"14"})
    text = re.sub(r"\b("+"|".join(hours)+r")\b",lambda m:hours[m[0]],text)
    match = re.search(r"(?:^|\b(?:as|para|pra|das|quero|prefiro|pode ser) )(\d{1,2})(?:h)?(?: ?(\d\d)| e (meia|trinta))?(?: horas?)?(?: da (tarde|noite|manha))?\b",text)
    if not match:
        match = re.search(r"\b(\d{1,2})[h:](\d\d)?\b",request.lower())
    if not match:
        return ""
    hour,minute,half,period = (match.groups()+(None,None))[:4]
    hour = int(hour)
    if period in ("tarde","noite") and hour < 12:
        hour += 12
    return f"{hour:02d}:{30 if half else int(minute or 0):02d}"


def haircut_request(history,request,*,semantic=False):
    if not isinstance(request,str) or not hasattr(history,"store"):
        return
    cmd = re.sub(r"^(?:jarbas |por favor )+","",normalize(request))
    cmd = re.sub(r"(?: (?:jarbas|por favor|obrigado))+$","",cmd)
    pending = history.proposal if isinstance(history.proposal,Haircut) else None
    subject = re.search(r"\b(?:corte de cabelo|cortar (?:o |meu |o meu )?cabelo|barbearia|barbeiro|barbeto|loreto)\b",cmd)
    intent = re.search(r"\b(?:agend\w*|marc\w*|marque|reserv\w*|horarios?|vagas?|disponibilidade|"
                       r"disponive(?:l|is)|encaixe|livre|quero|preciso|da uma olhada|tem como|da pra|consigo)\b",cmd)
    if not semantic and not pending and not (subject and (intent or cmd in ("corte de cabelo","barbeiro","barbearia","cortar o cabelo"))):
        return
    def reply(message,proposal=None):
        return respond(history,request,message,proposal)

    if pending and (pending.used or monotonic() >= pending.expires):
        return reply("A proposta anterior não está mais ativa. Consulte os horários novamente.")
    if re.match(r"^(?:nao|cancel[ae]r?|desisti|desisto|deixa pra la)\b",cmd):
        return reply("Não fiz nenhuma nova reserva.") if pending or semantic else None
    if re.search(r"\b(?:cancelar|remarcar|desmarcar|nao|alarme|lembrete|google agenda|barba|sobrancelha)\b",cmd):
        return reply("No Loreto, consigo consultar horários e reservar apenas o corte de cabelo simples.")
    yes = re.fullmatch(r"(?:sim )?(?:sim|confirmo|pode (?:marcar|reservar|agendar|confirmar)|pode sim|pode|confirmado)",cmd)
    cancel = getattr(history,"cancel",None)
    if cancel and cancel.is_set():
        raise InterruptedError()
    try:
        if pending and yes and pending.details and not semantic:
            pending.used = True
            profile = Services(Agenda(history.store)).read("Loreto")
            result = visit(pending,profile,cancel)
            if result.time:
                return reply(f"Corte confirmado no Loreto para {result.date_label()}, às {result.time}.")
        else:
            has_date = WEEKDAY.search(cmd) or re.search(r"\b(?:hoje|amanha|dia \d+|\d+ de [a-z]+)\b",cmd) or re.search(r"\d+[/\-]\d+",request)
            day = pending.day if pending else None
            if has_date:
                today = datetime.now().date()
                day = resolve_day(request,today,today)
            hour = requested_hour(request)
            if not subject and not has_date and not hour and not yes and cmd not in ("repita","quais horarios","o primeiro","o ultimo"):
                if semantic:
                    if pending and pending.day:
                        return reply("Qual horário você prefere para o corte no Loreto?",pending)
                    return reply("Para qual dia consulto os horários no Loreto?",Haircut(None))
                return
            if not day:
                return reply("Para qual dia consulto o corte de cabelo no Loreto?",Haircut(None,time=hour))
            if pending and pending.slots and cmd in ("o primeiro","o ultimo"):
                hour = pending.slots[0 if cmd=="o primeiro" else -1]
            if pending and not pending.day and not hour:
                hour = pending.time
            if pending and pending.details and cmd=="repita":
                result = pending
            else:
                result = visit(Haircut(day,time=hour),cancel=cancel)
        if result.time:
            if not Agenda(history.store).get("auth_Loreto"):
                return reply("Horário disponível. Cadastre seu nome e celular em Organizador e contas, Contas e tarefas, Barbearia. Depois peça o corte novamente.")
            return reply(f"Corte de cabelo no Loreto, {result.date_label()}, {result.details}. Posso reservar?",result)
        if not result.slots:
            return reply(f"Não encontrei horários para {result.date_label()}. Quer tentar outro dia?",result)
        options = ", ".join(result.slots)
        return reply(f"No Loreto, para {result.date_label()}, encontrei {options}. Qual horário você prefere?",result)
    except ServiceError as error:
        return reply(str(error))
    except (ValueError,OverflowError):
        return reply("Não consegui validar a data. Informe o dia e o mês novamente.",Haircut(None))
