"""Medições em memória por pedido. Não registra texto nem amostras de áudio."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from time import monotonic

current = ContextVar("latencia",default=None)


class Trace:
    def __init__(self, endpoint=None):
        self.start = monotonic()
        self.times = {}
        self.hits = 0
        self.calls = 0
        if endpoint:
            self.endpoint(*endpoint)

    def endpoint(self, end, quiet):
        self.start = end - quiet
        self.times["Silêncio final"] = quiet

    def mark(self, name, at=None):
        self.times.setdefault(name, (at if at is not None else monotonic())-self.start)

    def summary(self):
        lines = [f"{key}   {round(value*1000)} ms" for key,value in self.times.items()]
        lines.append(f"Consultas Gemini   {self.calls}     •     Leituras do cache   {self.hits}")
        return "\n".join(lines)


@contextmanager
def measure(name):
    trace = current.get()
    start = monotonic()
    try:
        yield
    finally:
        if trace:
            trace.times[name] = trace.times.get(name,0)+monotonic()-start


def measured(name):
    def decorate(fn):
        @wraps(fn)
        def wrapped(*args,**kwargs):
            with measure(name):
                return fn(*args,**kwargs)
        return wrapped
    return decorate
