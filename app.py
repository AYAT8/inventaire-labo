"""Application Flask de gestion de l'inventaire du laboratoire."""

import logging

from flask import Flask, abort, flash, redirect, render_template, request, url_for
from flask_wtf.csrf import CSRFError, CSRFProtect
from sqlalchemy import func, or_, select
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
ALL_FIELDS = (*TEXT_FIELDS, "etat")
# Champs modifiables après la création de l'équipement.
EDITABLE_FIELDS = ("localisation", "etat")
MAX_SQL_INT = 2_147_483_647
MAX_SEARCH_LENGTH = 150

# Comparaison sans tenir compte des majuscules ni des accents :
# « electronique » trouve « Électronique ».
SEARCH_COLLATION = "Latin1_General_100_CI_AI"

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


def validate_equipment(form, fields=ALL_FIELDS):
    """Retourne les valeurs nettoyées et les erreurs des champs demandés."""
    values, errors = {}, {}
    for field, (label, max_length) in TEXT_FIELDS.items():
        if field not in fields:
            continue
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


def build_inventory_query(search, status):
    """Construit la requête de l'inventaire selon la recherche et l'état choisis."""
    query = select(Equipment).order_by(Equipment.id)
    if status:
        query = query.where(Equipment.etat == status)
    if search:
        # Dans un LIKE, ces caractères sont des jokers : on les échappe pour
        # les chercher tels quels. La valeur est ensuite envoyée en paramètre.
        escaped = search
        for character in "/%_[":
            escaped = escaped.replace(character, "/" + character)
        query = query.where(
            or_(
                *(
                    column.collate(SEARCH_COLLATION).like(f"%{escaped}%", escape="/")
                    for column in (
                        Equipment.nom,
                        Equipment.categorie,
                        Equipment.localisation,
                    )
                )
            )
        )
    return query


def get_statistics(session):
    """Calcule les quatre indicateurs avec une seule requête GROUP BY."""
    rows = session.execute(
        select(Equipment.etat, func.count()).group_by(Equipment.etat)
    ).all()
    counts = {status: count for status, count in rows}
    return {
        "total": sum(counts.values()),
        "disponibles": counts.get("Disponible", 0),
        "en_pret": counts.get("En prêt", 0),
        "a_surveiller": counts.get("En panne", 0) + counts.get("En maintenance", 0),
    }


@app.get("/")
def index():
    search = request.args.get("q", "").strip()[:MAX_SEARCH_LENGTH]
    status = request.args.get("etat", "")
    if status not in STATUSES:
        status = ""

    with open_session() as session:
        statistics = get_statistics(session)
        equipment_list = session.scalars(build_inventory_query(search, status)).all()

    return render_template(
        "index.html",
        equipment_list=equipment_list,
        statistics=statistics,
        search=search,
        selected_status=status,
    )


@app.route("/equipements/ajouter", methods=["GET", "POST"])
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


def get_equipment_or_404(session, equipment_id):
    equipment = session.get(Equipment, equipment_id)
    if equipment is None:
        abort(404, description=f"L'équipement n° {equipment_id} n'existe pas.")
    return equipment


@app.route(
    f"/equipements/<int(max={MAX_SQL_INT}):equipment_id>/modifier",
    methods=["GET", "POST"],
)
def edit_equipment(equipment_id):
    with open_session() as session:
        equipment = get_equipment_or_404(session, equipment_id)
        current = {field: getattr(equipment, field) for field in EDITABLE_FIELDS}
        values, errors = current, {}

        if request.method == "POST":
            values, errors = validate_equipment(request.form, EDITABLE_FIELDS)
            if not errors:
                name = equipment.nom
                if values == current:
                    flash(f"Aucun changement pour « {name} ».", "info")
                else:
                    # Le modèle met aussi date_maj à jour (UTC).
                    for field, value in values.items():
                        setattr(equipment, field, value)
                    session.commit()
                    flash(f"L'équipement « {name} » a été mis à jour.", "success")
                return redirect(url_for("index"))

        page = render_template(
            "modifier.html", equipment=equipment, values=values, errors=errors
        )
    return page, 400 if errors else 200


@app.post(f"/equipements/<int(max={MAX_SQL_INT}):equipment_id>/supprimer")
def delete_equipment(equipment_id):
    with open_session() as session:
        equipment = get_equipment_or_404(session, equipment_id)
        name = equipment.nom
        session.delete(equipment)
        session.commit()
    flash(f"L'équipement « {name} » a été supprimé.", "success")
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
    if request.endpoint in ("edit_equipment", "delete_equipment"):
        message = error.description
    return render_template("erreur.html", title="Introuvable", message=message), 404


@app.errorhandler(CSRFError)
def handle_csrf_error(error):
    message = "Le formulaire a expiré. Retournez à l'inventaire et recommencez."
    return render_template("erreur.html", title="Formulaire expiré", message=message), 400


if __name__ == "__main__":
    # Développement local : le serveur redémarre quand un fichier Python change et
    # relit les templates modifiés. Sans cela, il servirait d'anciennes pages.
    app.jinja_env.auto_reload = True
    app.run(host="127.0.0.1", port=5000, use_reloader=True)
