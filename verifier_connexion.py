"""Vérifie la connexion à Azure SQL et le schéma de la table (lecture seule).

Utilisation : python verifier_connexion.py
"""

import sys

import pyodbc
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError

from config import ConfigurationError, get_database_settings
from database import open_session
from models import Equipment

# Colonne : (type SQL, longueur maximale)
EXPECTED_SCHEMA = {
    "id": ("int", None),
    "nom": ("nvarchar", 150),
    "categorie": ("nvarchar", 100),
    "localisation": ("nvarchar", 100),
    "etat": ("nvarchar", 30),
    "date_maj": ("datetime2", None),
}

SCHEMA_QUERY = text(
    "SELECT COLUMN_NAME, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH "
    "FROM INFORMATION_SCHEMA.COLUMNS "
    "WHERE TABLE_SCHEMA = 'dbo' AND TABLE_NAME = 'equipements'"
)


def read_schema(session):
    return {name: (kind, length) for name, kind, length in session.execute(SCHEMA_QUERY)}


def main():
    try:
        driver = get_database_settings()["driver"]
        if driver not in pyodbc.drivers():
            print(f"ÉCHEC : le pilote « {driver} » n'est pas installé.")
            print("Pilotes détectés :", ", ".join(pyodbc.drivers()))
            return 1

        with open_session() as session:
            schema = read_schema(session)
            print("Connexion réussie.")
            if schema != EXPECTED_SCHEMA:
                print("ÉCHEC : le schéma réel diffère du modèle :", schema)
                return 1
            print("Le schéma de dbo.equipements correspond au modèle.")
            total = session.scalar(select(func.count()).select_from(Equipment))
            print(f"Nombre d'équipements : {total}")
    except ConfigurationError as error:
        print(f"ÉCHEC : {error}")
        return 1
    except SQLAlchemyError as error:
        print(f"ÉCHEC : {getattr(error, 'orig', None) or error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
