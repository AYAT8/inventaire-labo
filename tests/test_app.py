"""Tests simulés : ils n'utilisent ni réseau ni base de données."""

import pyodbc
import pytest
from sqlalchemy import insert, update
from sqlalchemy.dialects import mssql
from sqlalchemy.exc import OperationalError

import app as app_module
import config
import database
from models import Equipment

VALID_FORM = {
    "nom": "Carte ESP32 #07",
    "categorie": "IoT",
    "localisation": "Salle B12",
    "etat": "Disponible",
}


def database_error():
    return OperationalError("SELECT", {}, Exception("détail technique"))


# --- Liste ---

def test_homepage_lists_equipment(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Oscilloscope" in response.text
    assert "01/01/2026 10:30" in response.text


def test_homepage_empty_state(client, fake_session):
    fake_session.records.clear()
    assert "Aucun équipement enregistré" in client.get("/").text


def test_version_in_footer(client, monkeypatch):
    monkeypatch.setitem(app_module.app.config, "APP_VERSION", "v2")
    assert "Version v2" in client.get("/").text


# --- Ajout ---

def test_add_form_is_displayed(client):
    response = client.get("/ajouter")
    assert response.status_code == 200
    assert 'name="nom"' in response.text


def test_add_valid_equipment(client, fake_session):
    response = client.post("/ajouter", data=VALID_FORM, follow_redirects=True)
    assert response.status_code == 200
    assert response.request.path == "/"
    assert "a été ajouté" in response.text
    assert fake_session.commits == 1
    assert fake_session.records[-1].nom == "Carte ESP32 #07"


def test_add_ignores_user_supplied_id(client, fake_session):
    client.post("/ajouter", data={**VALID_FORM, "id": "999"})
    assert fake_session.records[-1].id == 2


@pytest.mark.parametrize("field", ["nom", "categorie", "localisation"])
@pytest.mark.parametrize("value", ["", "   "])
def test_add_rejects_empty_fields(client, fake_session, field, value):
    response = client.post("/ajouter", data={**VALID_FORM, field: value})
    assert response.status_code == 400
    assert "est obligatoire" in response.text
    assert fake_session.commits == 0


def test_add_rejects_too_long_name(client, fake_session):
    response = client.post("/ajouter", data={**VALID_FORM, "nom": "x" * 151})
    assert response.status_code == 400
    assert fake_session.commits == 0


def test_add_rejects_invalid_status(client, fake_session):
    response = client.post("/ajouter", data={**VALID_FORM, "etat": "Perdu"})
    assert response.status_code == 400
    assert fake_session.commits == 0


def test_user_input_is_escaped(client):
    form = {**VALID_FORM, "nom": "<script>alert(1)</script>"}
    response = client.post("/ajouter", data=form, follow_redirects=True)
    assert "<script>alert(1)" not in response.text


# --- Changement d'état ---

def test_change_status(client, fake_session):
    response = client.post(
        "/equipements/1/etat", data={"etat": "En prêt"}, follow_redirects=True
    )
    assert "est maintenant" in response.text
    assert fake_session.records[0].etat == "En prêt"
    assert fake_session.commits == 1


def test_change_to_same_status_writes_nothing(client, fake_session):
    client.post("/equipements/1/etat", data={"etat": "Disponible"})
    assert fake_session.commits == 0


def test_change_rejects_invalid_status(client, fake_session):
    response = client.post(
        "/equipements/1/etat", data={"etat": "Perdu"}, follow_redirects=True
    )
    assert "pas valide" in response.text
    assert fake_session.commits == 0


@pytest.mark.parametrize("equipment_id", ["999", "99999999999999999999", "abc"])
def test_change_unknown_equipment(client, equipment_id):
    response = client.post(f"/equipements/{equipment_id}/etat", data={"etat": "En prêt"})
    assert response.status_code == 404


def test_change_status_refuses_get(client):
    assert client.get("/equipements/1/etat").status_code == 405


# --- Erreurs et sécurité ---

@pytest.mark.parametrize("method, path, data", [
    ("GET", "/", None),
    ("POST", "/ajouter", VALID_FORM),
    ("POST", "/equipements/1/etat", {"etat": "En prêt"}),
])
def test_database_error_is_handled(client, fake_session, method, path, data):
    fake_session.error = database_error()
    response = client.open(path, method=method, data=data)
    assert response.status_code == 503
    assert "momentanément inaccessible" in response.text
    assert "détail technique" not in response.text


def test_add_keeps_input_after_database_error(client, fake_session):
    fake_session.error = database_error()
    assert "Carte ESP32 #07" in client.post("/ajouter", data=VALID_FORM).text


def test_missing_configuration_is_handled(client, fake_session):
    fake_session.error = config.ConfigurationError("DB_PASSWORD")
    response = client.get("/")
    assert response.status_code == 503
    assert "pas configurée" in response.text


def test_post_without_csrf_token_is_rejected(client, fake_session, monkeypatch):
    monkeypatch.setitem(app_module.app.config, "WTF_CSRF_ENABLED", True)
    assert client.post("/ajouter", data=VALID_FORM).status_code == 400
    assert fake_session.commits == 0


def test_missing_variables_are_named(monkeypatch):
    monkeypatch.setenv("DB_PASSWORD", "YOUR_DATABASE_APPLICATION_PASSWORD")
    with pytest.raises(config.ConfigurationError, match="DB_PASSWORD"):
        config.get_database_settings()


# --- Connexion et SQL généré ---

def test_connection_is_encrypted_and_password_escaped():
    url = database.build_url({
        "server": "serveur.example", "database": "Base", "username": "u",
        "password": "p;w}d@/#é", "driver": "ODBC Driver 18 for SQL Server",
    })
    (connection_string,), _ = mssql.pyodbc.dialect().create_connect_args(url)
    assert "Encrypt=yes" in connection_string
    assert "TrustServerCertificate=no" in connection_string
    assert "PWD={p;w}}d@/#é}" in connection_string
    assert "***" in str(url)


class FakeDialect:
    def __init__(self, *errors):
        self.errors = list(errors)
        self.calls = 0

    def connect(self):
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return "connexion"


def test_transient_connection_error_is_retried(monkeypatch):
    monkeypatch.setattr(database.time, "sleep", lambda seconds: None)
    dialect = FakeDialect(pyodbc.Error("HY000", "not currently available (40613)"))
    assert database.connect_with_retry(dialect, None, [], {}) == "connexion"
    assert dialect.calls == 2


def test_login_failure_is_not_retried():
    dialect = FakeDialect(pyodbc.Error("28000", "Login failed (18456)"))
    with pytest.raises(pyodbc.Error):
        database.connect_with_retry(dialect, None, [], {})
    assert dialect.calls == 1


def test_update_sets_utc_date():
    sql = str(update(Equipment).values(etat="En prêt").compile(dialect=mssql.dialect()))
    assert "UPDATE dbo.equipements" in sql
    assert "date_maj=sysutcdatetime()" in sql


def test_insert_leaves_id_and_date_to_sql_server():
    statement = insert(Equipment).values(**VALID_FORM)
    sql = str(statement.compile(dialect=mssql.dialect()))
    assert "INSERT INTO dbo.equipements (nom, categorie, localisation, etat)" in sql
