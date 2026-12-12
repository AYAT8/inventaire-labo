"""Tests sur la vraie base Azure SQL. Lancer avec : pytest -m azure

Les écritures sont annulées par un rollback : aucune ligne n'est ajoutée ni
modifiée. SQL Server ne réutilise toutefois pas l'ID consommé par l'insertion
annulée, ce qui laisse un trou dans la numérotation.
"""

import pytest
from sqlalchemy import select

from app import app
from database import open_session
from models import STATUSES, Equipment
from verifier_connexion import EXPECTED_SCHEMA, read_schema

pytestmark = pytest.mark.azure


def test_model_matches_real_schema():
    with open_session() as session:
        assert read_schema(session) == EXPECTED_SCHEMA
    assert set(Equipment.__table__.columns.keys()) == set(EXPECTED_SCHEMA)


def test_inventory_is_readable():
    with open_session() as session:
        records = session.scalars(select(Equipment)).all()
    assert all(record.etat in STATUSES for record in records)


def test_homepage_with_real_database():
    assert app.test_client().get("/").status_code == 200


def test_insert_and_update_then_rollback():
    with open_session() as session:
        equipment = Equipment(
            nom="Test automatique", categorie="Test", localisation="Test", etat="Disponible"
        )
        session.add(equipment)
        session.flush()
        session.refresh(equipment)
        created_at = equipment.date_maj
        assert equipment.id and created_at

        for status in STATUSES:
            equipment.etat = status
            session.flush()
            session.refresh(equipment)
            assert equipment.etat == status
        assert equipment.date_maj >= created_at
        session.rollback()
