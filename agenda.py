"""Agenda local em horário civil do Windows. A interface confirma cada alarme."""
from contextlib import closing
from datetime import datetime, timedelta

REPEAT = ("uma vez", "diário", "dias úteis", "semanal")
KINDS = ("nota", "preferência", "projeto", "objetivo", "hábito", "pessoa", "tarefa")
MODES = ("normal", "trabalho", "companhia", "silêncio")
CALENDAR_ALERTS = {"No início":0, "5 min antes":5, "10 min antes":10,
                   "15 min antes":15, "30 min antes":30, "1 hora antes":60, "Desativado":-1}


def stamp(dt):
    return dt.isoformat(" ", timespec="seconds")


def describe(row):
    ident, due, label, repeat = row
    return f"{ident} • {datetime.fromisoformat(due):%d/%m/%Y %H:%M:%S} • {label} • {repeat}"


class Agenda:
    def __init__(self, store):
        self.store = store
        with closing(store.connect()) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS alarms(
                    id INTEGER PRIMARY KEY AUTOINCREMENT, base TEXT NOT NULL,
                    due TEXT NOT NULL, label TEXT NOT NULL, repeat TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS facts(
                    id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, label TEXT,
                    updated TEXT, UNIQUE(kind,label));
                CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
                CREATE TABLE IF NOT EXISTS calendar_alerts(
                    event TEXT, start TEXT, snooze TEXT, PRIMARY KEY(event,start));
            """)

    def sql(self, query, *args):
        with closing(self.store.connect()) as db, db:
            return db.execute(query, args).fetchall()

    def get(self, key, default=""):
        rows = self.sql("SELECT value FROM settings WHERE key=?", key)
        return rows[0][0] if rows else default

    def set(self, key, value):
        self.sql("INSERT OR REPLACE INTO settings VALUES(?,?)", key, str(value))

    def schedule(self, label, when, repeat="uma vez", now=None):
        if not label.strip() or len(label) > 250 or repeat not in REPEAT:
            raise ValueError("Informe um título de até 250 caracteres e uma repetição válida.")
        if when.tzinfo or when <= (now or datetime.now()):
            raise ValueError("Escolha uma data futura no horário local.")
        if repeat == "dias úteis":
            while when.weekday() >= 5:
                when += timedelta(days=1)
        due = stamp(when)
        return self.sql("""INSERT INTO alarms(base,due,label,repeat) VALUES(?,?,?,?)
                           RETURNING id,due,label,repeat""", due, due, label.strip(), repeat)[0]

    def alarms(self):
        return self.sql("SELECT id,due,label,repeat FROM alarms ORDER BY due,id")

    def due(self, now):
        return self.sql("SELECT id,due,label,repeat FROM alarms WHERE due<=? ORDER BY due,id LIMIT 1",
                        stamp(now))

    def cancel(self, ident):
        return bool(self.sql("DELETE FROM alarms WHERE id=? RETURNING id", ident))

    def finish(self, row, snooze=False, now=None):
        ident, due, _, repeat = row
        now = now or datetime.now()
        with closing(self.store.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            item = db.execute("SELECT base FROM alarms WHERE id=? AND due=?", (ident, due)).fetchone()
            if not item:
                return
            if snooze:
                db.execute("UPDATE alarms SET due=? WHERE id=?", (stamp(now+timedelta(minutes=5)), ident))
            elif repeat == "uma vez":
                db.execute("DELETE FROM alarms WHERE id=?", (ident,))
            else:
                nxt = datetime.fromisoformat(item[0])
                while nxt <= now or (repeat == "dias úteis" and nxt.weekday() >= 5):
                    nxt += timedelta(days=7 if repeat == "semanal" else 1)
                db.execute("UPDATE alarms SET base=?,due=? WHERE id=?", (stamp(nxt),stamp(nxt),ident))

    def remember(self, kind, label):
        if kind not in KINDS or not label.strip() or len(label) > 500:
            raise ValueError("Escolha a categoria e escreva até 500 caracteres.")
        self.sql("""INSERT INTO facts(kind,label,updated) VALUES(?,?,?)
                    ON CONFLICT(kind,label) DO UPDATE SET updated=excluded.updated""",
                 kind, label.strip(), stamp(datetime.now()))

    def facts(self):
        return self.sql("SELECT id,kind,label,updated FROM facts ORDER BY updated DESC,id DESC")

    def forget(self, ident):
        return bool(self.sql("DELETE FROM facts WHERE id=? RETURNING id", ident))

    def suggestion(self, now):
        mode = self.get("mode", "normal")
        if mode in ("trabalho", "silêncio") or self.get("proactive") != "1":
            return
        start, end = int(self.get("start",8)), int(self.get("end",23))
        if not start <= now.hour < end:
            return
        last = datetime.fromisoformat(self.get("last", "2000-01-01"))
        count = int(self.get("count",0)) if last.date() == now.date() else 0
        if count >= int(self.get("limit",5)) or now-last < timedelta(minutes=int(self.get("gap",45))):
            return
        pending = [r for r in self.facts() if r[1] in ("projeto","objetivo","tarefa","hábito")]
        if count == 0:
            today = [a for a in self.alarms() if a[1][:10] == str(now.date())]
            greeting = "Bom dia" if now.hour < 12 else "Boa tarde" if now.hour < 18 else "Boa noite"
            msg = f"{greeting}! Hoje há {len(today)} avisos locais e {len(pending)} itens em andamento."
            if today:
                msg += f" Próximo às {today[0][1][11:16]}: {today[0][2]}."
        elif pending and (mode == "companhia" or count % 2):
            item = pending[(count-1) % len(pending)]
            msg = f"Como está o andamento de “{item[2]}”? Quer definir o próximo passo?"
        else:
            msg = "Que tal uma pausa breve para se alongar e tomar água?"
        self.set("last",stamp(now))
        self.set("count",count+1)
        return msg
