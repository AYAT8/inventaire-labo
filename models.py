"""Modèle ORM de la table existante dbo.equipements.

La table est déjà créée dans Azure SQL. Ce modèle la décrit seulement :
l'application n'appelle jamais create_all().
"""

from datetime import datetime

from sqlalchemy import Unicode, func, text
from sqlalchemy.dialects.mssql import DATETIME2
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Valeurs autorisées par la contrainte CHECK, associées à leur classe CSS.
STATUSES = {
    "Disponible": "disponible",
    "En prêt": "pret",
    "En panne": "panne",
    "En maintenance": "maintenance",
}


class Base(DeclarativeBase):
    pass


class Equipment(Base):
    __tablename__ = "equipements"
    __table_args__ = {"schema": "dbo"}

    # Généré par SQL Server (IDENTITY).
    id: Mapped[int] = mapped_column(primary_key=True)
    # Unicode correspond à NVARCHAR dans SQL Server.
    nom: Mapped[str] = mapped_column(Unicode(150))
    categorie: Mapped[str] = mapped_column(Unicode(100))
    localisation: Mapped[str] = mapped_column(Unicode(100))
    etat: Mapped[str] = mapped_column(
        Unicode(30), server_default=text("N'Disponible'")
    )
    # À l'insertion, la valeur par défaut de la table s'applique. À chaque
    # UPDATE, onupdate ajoute « date_maj = sysutcdatetime() » (heure UTC).
    date_maj: Mapped[datetime] = mapped_column(
        DATETIME2,
        server_default=text("SYSUTCDATETIME()"),
        onupdate=func.sysutcdatetime(),
    )
