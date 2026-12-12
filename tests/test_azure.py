"""Tests sur la vraie base Azure SQL. Lancer avec : pytest -m azure

Les écritures sont faites dans une transaction toujours annulée : aucune ligne
n'est ajoutée ni modifiée. SQL Server ne réutilise toutefois pas l'ID consommé
par l'insertion annulée, ce qui laisse un trou dans la numérotation.
"""

import unicodedata

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

import app as app_module
from app import app, build_inventory_query, get_statistics
from database import get_engine, open_session
from models import STATUSES, Equipment
from verifier_connexion import EXPECTED_SCHEMA, read_schema

pytestmark = pytest.mark.azure


@pytest.fixture(scope="module")
def records():
    with open_session() as session:
        return session.scalars(select(Equipment).order_by(Equipment.id)).all()


def normalize(value):
    """Retire les accents et les majuscules, comme la recherche SQL."""
    decomposed = unicodedata.normalize("NFD", value.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def matches(record, term):
    values = (record.nom, record.categorie, record.localisation)
    return any(term in normalize(value) for value in values)


def search_ids(search, status):
    with open_session() as session:
        return [e.id for e in session.scalars(build_inventory_query(search, status))]


def test_model_matches_real_schema():
    with open_session() as session:
        assert read_schema(session) == EXPECTED_SCHEMA
    assert set(Equipment.__table__.columns.keys()) == set(EXPECTED_SCHEMA)


def test_homepage_with_real_database():
    assert app.test_client().get("/").status_code == 200


def test_statistics_match_records(records):
    with open_session() as session:
        statistics = get_statistics(session)
    states = [record.etat for record in records]
    assert statistics == {
        "total": len(states),
        "disponibles": states.count("Disponible"),
        "en_pret": states.count("En prêt"),
        "a_surveiller": states.count("En panne") + states.count("En maintenance"),
    }


@pytest.mark.parametrize("column", ["nom", "categorie", "localisation"])
def test_search_by_column(records, column):
    # On cherche la valeur du premier équipement, sans accents ni majuscules.
    term = normalize(getattr(records[0], column))
    expected = [r.id for r in records if matches(r, term)]
    assert records[0].id in expected
    assert search_ids(term, "") == expected


def test_search_ignores_accents(records):
    expected = [r.id for r in records if matches(r, "electronique")]
    assert expected
    assert search_ids("electronique", "") == expected


@pytest.mark.parametrize("status", STATUSES)
def test_status_filter(records, status):
    assert search_ids("", status) == [r.id for r in records if r.etat == status]


@pytest.mark.parametrize("status", STATUSES)
def test_search_combined_with_status(records, status):
    expected = [r.id for r in records if r.etat == status and matches(r, "salle")]
    assert search_ids("salle", status) == expected


@pytest.mark.parametrize("search", ["%", "_", "[a-z]", "' or 1=1 --"])
def test_special_characters_are_literal(records, search):
    assert search_ids(search, "") == [r.id for r in records if matches(r, search)]


def test_add_edit_and_delete_through_the_pages(records, monkeypatch):
    monkeypatch.setitem(app.config, "WTF_CSRF_ENABLED", False)
    client = app.test_client()
    with get_engine().connect() as connection:
        transaction = connection.begin()
        # Les commit() de l'application ne valident qu'un point de sauvegarde.
        monkeypatch.setattr(
            app_module,
            "open_session",
            lambda: Session(connection, join_transaction_mode="create_savepoint"),
        )

        def read_new_record():
            with app_module.open_session() as session:
                return session.scalars(
                    select(Equipment).where(Equipment.id > records[-1].id)
                ).one()

        try:
            client.post("/equipements/ajouter", data={
                "nom": "Test automatique é", "categorie": "Test",
                "localisation": "Test", "etat": "Disponible",
            })
            before = read_new_record()
            assert before.nom == "Test automatique é"

            for status in ("En prêt", "En panne", "En maintenance", "Disponible"):
                response = client.post(
                    f"/equipements/{before.id}/modifier",
                    data={"localisation": f"Salle {status}", "etat": status},
                )
                assert response.status_code == 302
                after = read_new_record()
                assert (after.etat, after.localisation) == (status, f"Salle {status}")
                assert after.date_maj > before.date_maj
                assert (after.nom, after.categorie) == (before.nom, before.categorie)

            client.post(f"/equipements/{before.id}/supprimer")
            with app_module.open_session() as session:
                ids = session.scalars(select(Equipment.id).order_by(Equipment.id)).all()
            assert ids == [record.id for record in records]
        finally:
            transaction.rollback()

    with open_session() as session:
        remaining = session.scalars(select(Equipment.id).order_by(Equipment.id)).all()
    assert remaining == [record.id for record in records]
