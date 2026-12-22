"""Histórico local. Só a interface confirma gravações e mudanças de conversa."""
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from voz import ROOT
from consultas import ReadCache


class History(list):
    def __init__(self, store, session, rows):
        super().__init__(rows)
        self.store = store
        self.session = session
        self.proposal = None
        self.last_query = None
        self.result = None
        self.query_turn = 0

    def copy(self):
        result = History(self.store, self.session, self)
        result.last_query = self.last_query
        result.result = self.result
        result.query_turn = self.query_turn
        result.proposal = self.proposal
        return result

    def append(self, turn):
        if len(self) - self.query_turn >= 2:
            self.last_query = None
            self.result = None
        self.proposal = None
        super().append(turn)


class Memory:
    def __init__(self, path=ROOT / "dados/jarbas.sqlite3"):
        self.read_cache = ReadCache()
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS current(id INTEGER PRIMARY KEY, session TEXT);
                CREATE TABLE IF NOT EXISTS turns(
                    id INTEGER PRIMARY KEY, session TEXT NOT NULL,
                    stamp TEXT DEFAULT (datetime('now','localtime')),
                    question TEXT NOT NULL, reply TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS by_session ON turns(session,id);
                CREATE VIRTUAL TABLE IF NOT EXISTS words USING fts5(question, reply,
                    tokenize='unicode61 remove_diacritics 2');
                CREATE TRIGGER IF NOT EXISTS add_turn AFTER INSERT ON turns BEGIN
                    INSERT INTO words(rowid,question,reply) VALUES(new.id,new.question,new.reply);
                END;
                CREATE TRIGGER IF NOT EXISTS drop_turn AFTER DELETE ON turns BEGIN
                    DELETE FROM words WHERE rowid=old.id;
                END;
            """)
            db.execute("INSERT OR IGNORE INTO current VALUES(1,?)", (uuid4().hex,))

    def connect(self):
        return sqlite3.connect(self.path, timeout=2)

    def load(self, session=None):
        with closing(self.connect()) as db:
            if session is None:
                session = db.execute("SELECT session FROM current WHERE id=1").fetchone()[0]
            rows = db.execute("SELECT question,reply FROM turns WHERE session=? ORDER BY id",
                              (session,)).fetchall()
            return History(self, session, rows)

    def select(self, session=None):
        session = session or uuid4().hex
        with closing(self.connect()) as db, db:
            db.execute("UPDATE current SET session=? WHERE id=1", (session,))
        return self.load(session)

    def save(self, history):
        with closing(self.connect()) as db, db:
            db.execute("INSERT INTO turns(session,question,reply) VALUES(?,?,?)",
                       (history.session, *history[-1]))

    def delete(self, session):
        with closing(self.connect()) as db, db:
            db.execute("DELETE FROM turns WHERE session=?", (session,))
            db.execute("UPDATE current SET session=? WHERE session=?", (uuid4().hex, session))

    def sessions(self):
        with closing(self.connect()) as db:
            return db.execute("""
                SELECT session,stamp,question FROM turns WHERE id IN
                (SELECT min(id) FROM turns GROUP BY session) ORDER BY id DESC
            """).fetchall()

    def recall(self, query, session, omitted=False):
        # Palavras isoladas impedem que a transcrição seja interpretada como sintaxe FTS.
        skip = set("que qual quais como quando onde por para meu minha meus minhas uma "
                   "você voce jarbas lembra lembrar disse sobre era nosso nossa mesmo "
                   "conversa conversamos falamos falei tinha nome foi aquele aquela".split())
        terms = [w for w in re.findall(r"[^\W_]{3,}", query.lower()) if w not in skip]
        match = " OR ".join(dict.fromkeys(terms[:24]))
        with closing(self.connect()) as db:
            if not match:
                return db.execute("""SELECT stamp,question,reply FROM turns WHERE session!=?
                                     ORDER BY id DESC LIMIT 3""", (session,)).fetchall()
            return db.execute("""
                SELECT stamp,t.question,t.reply FROM words JOIN turns t ON t.id=words.rowid
                WHERE words MATCH ? AND (session!=? OR ?)
                ORDER BY bm25(words, 3, 1), t.id DESC LIMIT 5
            """, (match, session, omitted)).fetchall()
