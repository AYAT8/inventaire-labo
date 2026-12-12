"""Configuration de l'application, lue depuis les variables d'environnement."""

import logging
import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

# En local, les variables viennent de .env. Sur Azure App Service, elles sont
# déjà définies dans l'environnement et load_dotenv ne les écrase pas.
load_dotenv(Path(__file__).with_name(".env"))

logger = logging.getLogger(__name__)

REQUIRED_DB_VARIABLES = ("DB_SERVER", "DB_NAME", "DB_USERNAME", "DB_PASSWORD")

# Valeurs d'exemple de .env.example : elles équivalent à une variable absente.
PLACEHOLDERS = {
    "YOUR_DATABASE_APPLICATION_USERNAME",
    "YOUR_DATABASE_APPLICATION_PASSWORD",
    "CHANGE_ME",
}


class ConfigurationError(Exception):
    """Une variable d'environnement indispensable est absente."""


def read_variable(name, default=""):
    value = os.environ.get(name, "")
    if not value.strip() or value in PLACEHOLDERS:
        return default
    return value


def get_database_settings():
    """Retourne les paramètres de connexion, ou lève ConfigurationError."""
    missing = [name for name in REQUIRED_DB_VARIABLES if not read_variable(name)]
    if missing:
        raise ConfigurationError(
            "Variables d'environnement manquantes : " + ", ".join(missing)
        )
    return {
        "server": read_variable("DB_SERVER"),
        "database": read_variable("DB_NAME"),
        "username": read_variable("DB_USERNAME"),
        "password": read_variable("DB_PASSWORD"),
        "driver": read_variable("DB_DRIVER", "ODBC Driver 18 for SQL Server"),
    }


def get_secret_key():
    key = read_variable("APP_SECRET_KEY")
    if not key:
        logger.warning(
            "APP_SECRET_KEY n'est pas définie : une clé temporaire est utilisée. "
            "Définissez-la avant tout déploiement."
        )
        key = secrets.token_hex(32)
    return key


class Config:
    SECRET_KEY = get_secret_key()
    APP_VERSION = read_variable("APP_VERSION", "v1")
    SESSION_COOKIE_SAMESITE = "Lax"
    # WEBSITE_HOSTNAME est défini par Azure App Service, où le site est en HTTPS.
    SESSION_COOKIE_SECURE = "WEBSITE_HOSTNAME" in os.environ
