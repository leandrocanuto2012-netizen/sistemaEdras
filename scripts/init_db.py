import json
from decimal import Decimal
from app import app
from models.models import db, Plano
from services.saas import CATALOGO_PLANOS


def seed_planos():
    for codigo, cfg in CATALOGO_PLANOS.items():
        plano = Plano.query.filter_by(codigo=codigo).first()
        if not plano:
            plano = Plano(codigo=codigo)
            db.session.add(plano)
        plano.nome = cfg["nome"]
        plano.valor_mensal = Decimal(str(cfg["valor"]))
        plano.modulos_json = json.dumps(cfg["modulos"])
    db.session.commit()


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
        seed_planos()
        print("Banco inicializado e planos atualizados (SEM PDA e SEM VOM).")
