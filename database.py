"""Connexion à Azure SQL Database avec SQLAlchemy et pyodbc."""

import logging
import time
from functools import lru_cache

import pyodbc
from sqlalchemy import URL, create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from config import get_database_settings

logger = logging.getLogger(__name__)

LOGIN_TIMEOUT_SECONDS = 30
CONNECTION_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 5

# Erreurs temporaires d'Azure SQL. 40613 ("database is not currently available")
# est renvoyée quand la base serverless sort de sa mise en pause automatique.
TRANSIENT_ERROR_CODES = ("40613", "40197", "40501", "49918", "49919", "49920")

# Laisse SQLAlchemy seul responsable des connexions (pas de pool ODBC caché).
pyodbc.pooling = False


def build_url(settings):
    """Construit l'URL de connexion ; URL.create gère les caractères spéciaux."""
    return URL.create(
        "mssql+pyodbc",
        username=settings["username"],
        password=settings["password"],
        host=settings["server"],
        port=1433,
        database=settings["database"],
        query={
            "driver": settings["driver"],
            "Encrypt": "yes",
            "TrustServerCertificate": "no",
        },
    )


def is_transient(error):
    return any(code in str(error) for code in TRANSIENT_ERROR_CODES)


def connect_with_retry(dialect, connection_record, cargs, cparams):
    """Ouvre la connexion, en réessayant si l'erreur est temporaire."""
    for attempt in range(1, CONNECTION_ATTEMPTS + 1):
        try:
            return dialect.connect(*cargs, **cparams)
        except pyodbc.Error as error:
            if attempt == CONNECTION_ATTEMPTS or not is_transient(error):
                raise
            logger.warning(
                "Azure SQL temporairement indisponible (tentative %d/%d)",
                attempt,
                CONNECTION_ATTEMPTS,
            )
            time.sleep(RETRY_DELAY_SECONDS)


@lru_cache(maxsize=1)
def get_engine():
    """Crée le moteur SQLAlchemy au premier appel, puis le réutilise."""
    engine = create_engine(
        build_url(get_database_settings()),
        # NullPool ferme la connexion après chaque requête HTTP : une connexion
        # gardée ouverte empêcherait la mise en pause automatique de la base
        # serverless et consommerait le quota gratuit de vCore-secondes.
        poolclass=NullPool,
        connect_args={"timeout": LOGIN_TIMEOUT_SECONDS},
        hide_parameters=True,
    )
    event.listen(engine, "do_connect", connect_with_retry)
    return engine


def open_session():
    """Ouvre une session, à utiliser avec « with open_session() as session »."""
    return Session(get_engine())
