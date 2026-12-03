# -*- coding: utf-8 -*-
"""Cria o primeiro usuário SUPERADMIN do EDRAS sem senha padrão embutida."""
from getpass import getpass

from werkzeug.security import generate_password_hash
from app import create_app
from models import db, SaasUsuario


def main():
    email = input('E-mail do SUPERADMIN: ').strip().lower()
    nome = input('Nome do responsável: ').strip()
    senha = getpass('Senha (mínimo 12 caracteres): ')
    confirmacao = getpass('Confirme a senha: ')

    if not email or not nome:
        raise SystemExit('Nome e e-mail são obrigatórios.')
    if len(senha) < 12:
        raise SystemExit('Use uma senha com pelo menos 12 caracteres.')
    if senha != confirmacao:
        raise SystemExit('As senhas não conferem.')

    app = create_app()
    with app.app_context():
        if SaasUsuario.query.filter_by(email=email).first():
            raise SystemExit('Já existe um usuário com este e-mail.')
        admin = SaasUsuario(
            empresa_id=None,
            nome=nome,
            email=email,
            senha_hash=generate_password_hash(senha),
            perfil='SUPERADMIN',
            ativo=True,
        )
        db.session.add(admin)
        db.session.commit()
        print('SUPERADMIN criado com sucesso. Acesse / para entrar no EDRAS Admin.')


if __name__ == '__main__':
    main()
