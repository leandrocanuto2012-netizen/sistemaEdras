import os
from flask import Flask, send_from_directory
from models import db
import models_consultoria  # noqa: F401 - registra tabelas 360 e contabeis
from routes import api_bp
from routes_consultoria import consultoria_bp
from saas import saas_bp, carregar_contexto_sessao, login_required, superadmin_required, seed_inicial_edras


def create_app():
    app = Flask(__name__, static_folder="static", static_url_path="/static")
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-alterar-em-producao")

    db_url = os.environ.get("DATABASE_URL", "sqlite:///sistema_gestao.db")
    if db_url.startswith("postgres://"):
        db_url = db_url.replace("postgres://", "postgresql+psycopg://", 1)
    elif db_url.startswith("postgresql://") and "+psycopg" not in db_url:
        db_url = db_url.replace("postgresql://", "postgresql+psycopg://", 1)

    app.config["SQLALCHEMY_DATABASE_URI"] = db_url
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    db.init_app(app)

    @app.before_request
    def before_request_context():
        carregar_contexto_sessao()

    # Blueprints ativos (ERP, CRM, WMS, SAP, SaaS e Consultoria 360 - SEM PDA e SEM VOM)
    app.register_blueprint(saas_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(consultoria_bp)

    @app.route("/health")
    def health():
        return {
            "status": "OK",
            "versao": "0.2.0-360",
            "modulos": ["ERP", "CRM", "WMS", "SAP", "CONSULTORIA_360"],
        }

    @app.route("/")
    def index():
        return send_from_directory(app.static_folder, "index.html")

    @app.route("/app")
    @login_required
    def portal_cliente():
        return send_from_directory(app.static_folder, "index.html")

    @app.route("/admin")
    @login_required
    @superadmin_required
    def console_admin():
        return send_from_directory(app.static_folder, "admin.html")

    with app.app_context():
        db.create_all()
        seed_inicial_edras()

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
