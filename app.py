# -*- coding: utf-8 -*-
"""Aplicação principal EDRAS Lcbanker Advisory - Flask / SaaS multiempresa."""
import os
import hmac
from pathlib import Path
from datetime import timedelta

from flask import Flask, jsonify, redirect, g, request, session
from dotenv import load_dotenv
from flask_cors import CORS
from sqlalchemy import text

from models import db, Empresa, SaasUsuario
from routes import erp_bp, wms_bp, crm_bp, vom_bp, pda_bp, sap_bp, int_bp
load_dotenv()

from saas import (
    saas_bp, PUBLIC_ENDPOINTS, enforce_module_subscription,
    migrate_legacy_tenant_data, migrate_saas_schema, seed_default_plans,
)


def _database_uri():
    database_url = os.getenv('DATABASE_URL', '').strip()
    if database_url:
        if database_url.startswith('postgres://'):
            database_url = database_url.replace('postgres://', 'postgresql+psycopg://', 1)
        elif database_url.startswith('postgresql://'):
            database_url = database_url.replace('postgresql://', 'postgresql+psycopg://', 1)
        return database_url

    base_dir = Path(__file__).resolve().parent
    instance_dir = base_dir / 'instance'
    instance_dir.mkdir(parents=True, exist_ok=True)
    return 'sqlite:///' + str(instance_dir / 'sistema_gestao.db')


def create_app(test_config=None):
    app = Flask(__name__, static_folder='static', static_url_path='/static')
    app.config.update(
        SECRET_KEY=os.getenv('SECRET_KEY', 'dev-only-change-this-secret-key'),
        SQLALCHEMY_DATABASE_URI=_database_uri(),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        SQLALCHEMY_ENGINE_OPTIONS={'pool_pre_ping': True},
        JSON_AS_ASCII=False,
        MAX_CONTENT_LENGTH=10 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE='Lax',
        SESSION_COOKIE_SECURE=os.getenv('SESSION_COOKIE_SECURE', 'false').lower() == 'true',
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    )
    if test_config:
        app.config.update(test_config)

    origins = [origin.strip() for origin in os.getenv('CORS_ORIGINS', '').split(',') if origin.strip()]
    if origins:
        CORS(app, origins=origins, supports_credentials=True, allow_headers=['Content-Type', 'X-CSRF-Token'])

    db.init_app(app)

    # APIs operacionais preexistentes.
    app.register_blueprint(erp_bp)
    app.register_blueprint(wms_bp)
    app.register_blueprint(crm_bp)
    app.register_blueprint(vom_bp)
    app.register_blueprint(pda_bp)
    app.register_blueprint(sap_bp)
    app.register_blueprint(int_bp)
    app.register_blueprint(saas_bp)

    @app.before_request
    def authenticate_and_scope_request():
        if request.method == 'OPTIONS':
            return None
        g.user = None
        g.empresa_id = None
        user_id = session.get('user_id')
        if user_id:
            user = db.session.get(SaasUsuario, user_id)
            if user is None or not user.ativo:
                session.clear()
            else:
                g.user = user
                if user.perfil == 'SUPERADMIN':
                    g.empresa_id = session.get('empresa_context_id')
                else:
                    g.empresa_id = user.empresa_id

        path = request.path
        if path.startswith('/api/saas/'):
            if path not in PUBLIC_ENDPOINTS and g.user is None:
                return jsonify({'erro': 'Autenticação necessária.'}), 401
        elif path.startswith('/api/'):
            if g.user is None:
                return jsonify({'erro': 'Autenticação necessária.'}), 401
            if g.empresa_id is None:
                return jsonify({'erro': 'Selecione uma empresa para acessar os módulos.'}), 403
            company = db.session.get(Empresa, g.empresa_id)
            if company is None or company.status != 'ATIVA':
                return jsonify({'erro': 'Empresa suspensa ou indisponível.'}), 403
            subscription_error = enforce_module_subscription(g.empresa_id, path)
            if subscription_error:
                return subscription_error

        if request.method in ('POST', 'PUT', 'PATCH', 'DELETE') and path.startswith('/api/') and path not in PUBLIC_ENDPOINTS:
            expected = session.get('csrf_token', '')
            received = request.headers.get('X-CSRF-Token', '')
            if not expected or not received or not hmac.compare_digest(expected, received):
                return jsonify({'erro': 'Token de segurança ausente ou inválido. Atualize a página e tente novamente.'}), 403

        # Evita cache de respostas privadas entre diferentes sessões/empresas.
        return None

    @app.after_request
    def security_headers(response):
        response.headers.setdefault('X-Content-Type-Options', 'nosniff')
        response.headers.setdefault('X-Frame-Options', 'DENY')
        response.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
        if request.path.startswith('/api/') or request.path in ('/app', '/admin'):
            response.headers['Cache-Control'] = 'no-store'
        return response

    @app.route('/')
    def portal():
        if g.user:
            return redirect('/admin' if g.user.perfil == 'SUPERADMIN' and not g.empresa_id else '/app')
        return app.send_static_file('portal.html')

    @app.route('/app')
    def client_app():
        if not g.user:
            return redirect('/')
        if g.user.perfil == 'SUPERADMIN' and not g.empresa_id:
            return redirect('/admin')
        return app.send_static_file('index.html')

    @app.route('/admin')
    def admin_app():
        if not g.user:
            return redirect('/')
        if g.user.perfil != 'SUPERADMIN':
            return redirect('/app')
        return app.send_static_file('admin.html')

    @app.route('/health')
    def health():
        try:
            db.session.execute(text('SELECT 1'))
            database_status = 'OK'
        except Exception:
            database_status = 'ERRO'
        return jsonify({
            'status': 'OK' if database_status == 'OK' else 'DEGRADADO',
            'banco': database_status,
            'sistema': 'EDRAS Lcbanker Advisory',
            'modulos': ['ERP', 'WMS', 'CRM', 'VOM', 'PDA', 'SAP'],
            'versao_saas': '0.1.0',
        })

    with app.app_context():
        db.create_all()
        migrate_saas_schema(app)
        migrate_legacy_tenant_data(app)
        seed_default_plans(app)

    return app


app = create_app()

if __name__ == '__main__':
    app.run(debug=os.getenv('FLASK_DEBUG', 'false').lower() == 'true',
            host='0.0.0.0', port=int(os.getenv('PORT', '5000')))
