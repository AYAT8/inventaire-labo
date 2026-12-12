"""Outils communs aux tests simulés : une fausse session remplace Azure SQL."""

from collections import Counter
from datetime import datetime

import pytest

import app as app_module
from models import Equipment


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows


class FakeSession:
    """Imite les méthodes de Session utilisées par l'application."""

    def __init__(self):
        self.records = []
        self.commits = 0
        self.error = None

    def __enter__(self):
        if self.error:
            raise self.error
        return self

    def __exit__(self, *args):
        return False

    def execute(self, statement):
        # Seule requête concernée : le nombre d'équipements par état.
        return FakeResult(list(Counter(r.etat for r in self.records).items()))

    def scalars(self, statement):
        return FakeResult(self.records)

    def get(self, model, record_id):
        return next((r for r in self.records if r.id == record_id), None)

    def add(self, record):
        # La vraie base génère l'ID et la date ; on reproduit ce comportement.
        assert record.id is None and record.date_maj is None
        record.id = len(self.records) + 1
        record.date_maj = datetime(2026, 1, 1)
        self.records.append(record)

    def delete(self, record):
        self.records.remove(record)

    def commit(self):
        self.commits += 1


@pytest.fixture
def fake_session(monkeypatch):
    session = FakeSession()
    session.records.append(
        Equipment(
            id=1,
            nom="Oscilloscope",
            categorie="Mesure",
            localisation="Salle A1",
            etat="Disponible",
            date_maj=datetime(2026, 1, 1, 10, 30),
        )
    )
    monkeypatch.setattr(app_module, "open_session", lambda: session)
    return session


@pytest.fixture
def client(fake_session, monkeypatch):
    monkeypatch.setitem(app_module.app.config, "WTF_CSRF_ENABLED", False)
    return app_module.app.test_client()
