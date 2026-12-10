import getpass
from werkzeug.security import generate_password_hash
from app import app
from models.models import db, Usuario

if __name__ == "__main__":
    with app.app_context():
        db.create_all()
        nome = input("Nome do SUPERADMIN EDRAS: ").strip()
        email = input("E-mail do SUPERADMIN: ").strip().lower()
        senha = getpass.getpass("Senha: ")

        usr = Usuario.query.filter_by(email=email).first()
        if not usr:
            usr = Usuario(nome=nome, email=email, perfil="SUPERADMIN", ativo=True)
            db.session.add(usr)
        usr.senha_hash = generate_password_hash(senha)
        usr.perfil = "SUPERADMIN"
        db.session.commit()
        print(f"SUPERADMIN {email} configurado com sucesso.")
