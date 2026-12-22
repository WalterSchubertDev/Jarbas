"""Cache em RAM, isolado por instância de Memory. Só para leituras."""
from threading import Lock, Thread
from time import monotonic
from desempenho import current


class ReadCache:
    def __init__(self):
        self.entries = {}
        self.lock = Lock()
        self.refreshing = set()
        self.version = {}

    def clear(self, service):
        with self.lock:
            self.version[service] = self.version.get(service,0)+1
            self.entries = {k:v for k,v in self.entries.items() if k[0]!=service}

    def read(self, service, key, ttl, load):
        ident = (service,key)
        with self.lock:
            now = monotonic()
            generation = self.version.get(service,0)
            entry = self.entries.get(ident)
            if entry and entry[0]>now:
                if trace := current.get():
                    trace.hits += 1
                # Uma consulta frequente pode renovar em segundo plano, sem polling.
                if entry[0]-now < ttl*.2 and ident not in self.refreshing:
                    self.refreshing.add(ident)
                    Thread(target=self._refresh,args=(ident,generation,ttl,load),daemon=True).start()
                return entry[1]
        return self._load(ident,generation,ttl,load)

    def _load(self, ident, generation, ttl, load):
        result = load()
        with self.lock:
            if generation==self.version.get(ident[0],0):
                now = monotonic()
                self.entries = {k:v for k,v in self.entries.items() if v[0]>now}
                if len(self.entries)>=24:
                    del self.entries[next(iter(self.entries))]
                self.entries[ident] = (now+ttl,result)
        return result

    def _refresh(self, ident, generation, ttl, load):
        try:
            self._load(ident,generation,ttl,load)
        except Exception:
            # A próxima consulta após a expiração tentará de novo em primeiro plano.
            pass
        finally:
            with self.lock:
                self.refreshing.discard(ident)
