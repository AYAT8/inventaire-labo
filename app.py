"""Application Flask de gestion de l'inventaire du laboratoire."""

import logging

from flask import Flask, abort, flash, redirect, render_template, request, url_for
from flask_wtf.csrf import CSRFError, CSRFProtect
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from config import Config, ConfigurationError
from database import open_session
from models import STATUSES, Equipment

logging.basicConfig(level=logging.INFO)

app = Flask(__name__)
app.config.from_object(Config)
CSRFProtect(app)

# Champs texte du formulaire : libellé affiché et longueur maximale en base.
TEXT_FIELDS = {
    "nom": ("Nom", 150),
    "categorie": ("Catégorie", 100),
    "localisation": ("Localisation", 100),
}
MAX_SQL_INT = 2_147_483_647

DATABASE_ERRORS = (SQLAlchemyError, ConfigurationError)
DATABASE_ERROR_MESSAGE = (
    "La base de données est momentanément inaccessible. "
    "Réessayez dans une minute : elle est peut-être en train de sortir de veille."
)


@app.context_processor
def inject_globals():
    return {"app_version": app.config["APP_VERSION"], "statuses": STATUSES}


def log_database_error(error):
    # « orig » est l'erreur du pilote ODBC : elle ne contient pas le mot de passe.
    app.logger.error("Erreur base de données : %s", getattr(error, "orig", None) or error)


def validate_equipment(form):
    """Retourne les valeurs nettoyées et les erreurs, indexées par champ."""
    values, errors = {}, {}
    for field, (label, max_length) in TEXT_FIELDS.items():
        values[field] = form.get(field, "").strip()
        if not values[field]:
            errors[field] = f"Le champ « {label} » est obligatoire."
        elif len(values[field]) > max_length:
            errors[field] = (
                f"Le champ « {label} » est limité à {max_length} caractères."
            )

    values["etat"] = form.get("etat", "")
    if values["etat"] not in STATUSES:
        errors["etat"] = "L'état sélectionné n'est pas valide."
    return values, errors


@app.get("/")
def index():
    with open_session() as session:
        equipment_list = session.scalars(select(Equipment).order_by(Equipment.id)).all()

    counts = dict.fromkeys(STATUSES, 0)
    for equipment in equipment_list:
        counts[equipment.etat] = counts.get(equipment.etat, 0) + 1
    return render_template("index.html", equipment_list=equipment_list, counts=counts)


@app.route("/ajouter", methods=["GET", "POST"])
def add_equipment():
    if request.method == "GET":
        return render_template("ajouter.html", values={"etat": "Disponible"}, errors={})

    values, errors = validate_equipment(request.form)
    if errors:
        return render_template("ajouter.html", values=values, errors=errors), 400

    try:
        with open_session() as session:
            session.add(Equipment(**values))
            session.commit()
    except DATABASE_ERRORS as error:
        # On réaffiche le formulaire pour ne pas perdre la saisie.
        log_database_error(error)
        flash(DATABASE_ERROR_MESSAGE, "error")
        return render_template("ajouter.html", values=values, errors={}), 503

    flash(f"L'équipement « {values['nom']} » a été ajouté.", "success")
    return redirect(url_for("index"))


@app.post(f"/equipements/<int(max={MAX_SQL_INT}):equipment_id>/etat")
def change_status(equipment_id):
    new_status = request.form.get("etat", "")
    if new_status not in STATUSES:
        flash("L'état demandé n'est pas valide.", "error")
        return redirect(url_for("index"))

    with open_session() as session:
        equipment = session.get(Equipment, equipment_id)
        if equipment is None:
            abort(404, description=f"L'équipement n° {equipment_id} n'existe pas.")

        name = equipment.nom
        if equipment.etat == new_status:
            flash(f"« {name} » est déjà à l'état « {new_status} ».", "info")
        else:
            equipment.etat = new_status
            session.commit()
            flash(f"L'état de « {name} » est maintenant « {new_status} ».", "success")
    return redirect(url_for("index"))


@app.errorhandler(SQLAlchemyError)
@app.errorhandler(ConfigurationError)
def handle_database_error(error):
    log_database_error(error)
    if isinstance(error, ConfigurationError):
        message = (
            "La connexion à la base de données n'est pas configurée. "
            "Consultez les journaux de l'application."
        )
    else:
        message = DATABASE_ERROR_MESSAGE
    return render_template(
        "erreur.html", title="Base de données indisponible", message=message
    ), 503


@app.errorhandler(404)
def handle_not_found(error):
    message = "La page ou l'équipement demandé n'existe pas."
    if request.endpoint == "change_status":
        message = error.description
    return render_template("erreur.html", title="Introuvable", message=message), 404


@app.errorhandler(CSRFError)
def handle_csrf_error(error):
    message = "Le formulaire a expiré. Retournez à l'inventaire et recommencez."
    return render_template("erreur.html", title="Formulaire expiré", message=message), 400


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
