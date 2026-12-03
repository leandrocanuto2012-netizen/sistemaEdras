# -*- coding: utf-8 -*-
"""Núcleo SaaS do EDRAS: autenticação, tenants, planos e assinaturas."""
import json
import re
import secrets
import os
import hmac
import hashlib
import requests
from datetime import datetime, timedelta
from decimal import Decimal

from flask import Blueprint, g, jsonify, request, session
from sqlalchemy import event, inspect, text, select
from sqlalchemy.orm import Session, with_loader_criteria
from werkzeug.security import check_password_hash, generate_password_hash

from models import (
    db, BaseModel, Empresa, SaasUsuario, SaasPlano, SaasAssinatura, SaasPagamento
)

saas_bp = Blueprint('saas', __name__, url_prefix='/api/saas')

PUBLIC_ENDPOINTS = {
    '/api/saas/plans',
    '/api/saas/register',
    '/api/saas/login',
    '/api/saas/me',
    '/api/saas/mercadopago/webhook',
}

MODULE_PREFIXES = {
    '/api/erp/': 'ERP',
    '/api/wms/': 'WMS',
    '/api/crm/': 'CRM',
    '/api/vom/': 'VOM',
    '/api/pda/': 'PDA',
    '/api/sap/': 'SAP',
    '/api/integracao/': 'DASHBOARD',
}




def _mp_headers():
    token = os.getenv('MERCADOPAGO_ACCESS_TOKEN', '').strip()
    if not token:
        raise RuntimeError('MERCADOPAGO_ACCESS_TOKEN não configurado.')
    return {'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'}


def _verify_mp_signature(data_id):
    """Valida x-signature conforme o manifesto HMAC-SHA256 do Mercado Pago."""
    secret = os.getenv('MERCADOPAGO_WEBHOOK_SECRET', '').strip()
    signature = request.headers.get('x-signature', '')
    request_id = request.headers.get('x-request-id', '')
    if not secret or not signature or not request_id or not data_id:
        return False
    parts = {}
    for item in signature.split(','):
        if '=' in item:
            key, value = item.strip().split('=', 1)
            parts[key] = value
    ts, received = parts.get('ts'), parts.get('v1')
    if not ts or not received:
        return False
    manifest = f'id:{str(data_id).lower()};request-id:{request_id};ts:{ts};'
    expected = hmac.new(secret.encode(), manifest.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, received)


def _mp_get(path):
    response = requests.get('https://api.mercadopago.com' + path, headers=_mp_headers(), timeout=20)
    response.raise_for_status()
    return response.json()

def current_tenant_id():
    try:
        return getattr(g, 'empresa_id', None)
    except RuntimeError:
        return None


@event.listens_for(Session, 'do_orm_execute')
def apply_tenant_filter(execute_state):
    """Aplica filtro automático a todas as consultas dos modelos operacionais."""
    tenant_id = current_tenant_id()
    if not execute_state.is_select or tenant_id is None:
        return
    execute_state.statement = execute_state.statement.options(
        with_loader_criteria(
            BaseModel,
            lambda model: model.empresa_id == tenant_id,
            include_aliases=True,
        )
    )


@event.listens_for(Session, 'before_flush')
def assign_and_validate_tenant(session_db, flush_context, instances):
    """Preenche empresa_id e valida referências entre registros de empresas."""
    tenant_id = current_tenant_id()
    tenant_models = {model.__tablename__: model for model in BaseModel.__subclasses__()
                     if getattr(model, '__tablename__', None)}
    tracked = [obj for obj in list(session_db.new) + list(session_db.dirty)
               if isinstance(obj, BaseModel)]
    if not tracked:
        return
    if tenant_id is None:
        raise RuntimeError('Contexto de empresa ausente ao gravar registro operacional.')

    for obj in tracked:
        if obj.empresa_id is None:
            obj.empresa_id = tenant_id
        elif obj.empresa_id != tenant_id:
            raise PermissionError('Tentativa de gravar ou alterar registro de outra empresa.')

        # Um FK não pode apontar para um fornecedor, produto, cliente etc. de outro tenant.
        for column in obj.__table__.columns:
            target_id = getattr(obj, column.key, None)
            if target_id is None:
                continue
            for foreign_key in column.foreign_keys:
                target_table = foreign_key.column.table
                if target_table.name not in tenant_models:
                    continue
                target_model = tenant_models[target_table.name]
                pending_target = next((item for item in session_db.new
                                       if isinstance(item, target_model)
                                       and getattr(item, 'id', None) == target_id), None)
                if pending_target is not None:
                    if pending_target.empresa_id not in (None, tenant_id):
                        raise PermissionError('Referência a registro de outra empresa.')
                    continue
                statement = select(target_table.c.id).where(
                    target_table.c.id == target_id,
                    target_table.c.empresa_id == tenant_id,
                )
                if session_db.connection().execute(statement).first() is None:
                    raise PermissionError('Referência a registro de outra empresa ou inexistente.')


def migrate_saas_schema(app):
    """Migra incrementalmente colunas SaaS adicionadas após a primeira versão."""
    with app.app_context():
        inspector = inspect(db.engine)
        tables = set(inspector.get_table_names())
        if 'saas_assinaturas' not in tables:
            return
        columns = {col['name'] for col in inspector.get_columns('saas_assinaturas')}
        with db.engine.begin() as connection:
            if 'mp_preapproval_id' not in columns:
                connection.execute(text('ALTER TABLE saas_assinaturas ADD COLUMN mp_preapproval_id VARCHAR(100)'))
            if 'checkout_url' not in columns:
                connection.execute(text('ALTER TABLE saas_assinaturas ADD COLUMN checkout_url TEXT'))
            connection.execute(text('CREATE UNIQUE INDEX IF NOT EXISTS ux_saas_assinaturas_mp_preapproval_id ON saas_assinaturas (mp_preapproval_id)'))


def migrate_legacy_tenant_data(app):
    """Adiciona empresa_id às tabelas antigas e associa os registros ao tenant legado.

    A alteração é incremental: não apaga nem recria as tabelas operacionais.
    Para produção, faça backup do PostgreSQL antes da primeira implantação.
    """
    with app.app_context():
        inspector = inspect(db.engine)
        tables = set(inspector.get_table_names())
        if 'saas_empresas' not in tables:
            raise RuntimeError('Tabela saas_empresas não foi criada.')
        company_columns = {col['name'] for col in inspector.get_columns('saas_empresas')}
        if 'eh_interna' not in company_columns:
            with db.engine.begin() as connection:
                connection.execute(text(
                    'ALTER TABLE saas_empresas ADD COLUMN eh_interna BOOLEAN NOT NULL DEFAULT FALSE'
                ))

        legacy = Empresa.query.filter_by(nome='EDRAS - Dados existentes').first()
        if legacy is None:
            legacy = Empresa(
                nome='EDRAS - Dados existentes',
                email='admin@edras.local',
                status='ATIVA',
                eh_interna=True,
            )
            db.session.add(legacy)
            db.session.commit()
        elif not legacy.eh_interna:
            legacy.eh_interna = True
            db.session.commit()

        tenant_tables = [
            model.__tablename__ for model in BaseModel.__subclasses__()
            if getattr(model, '__tablename__', None) in tables
        ]
        with db.engine.begin() as connection:
            connection_inspector = inspect(connection)
            for table in tenant_tables:
                columns = {col['name'] for col in connection_inspector.get_columns(table)}
                if 'empresa_id' not in columns:
                    connection.execute(text(
                        f'ALTER TABLE "{table}" ADD COLUMN empresa_id INTEGER '
                        'REFERENCES saas_empresas(id)'
                    ))
                connection.execute(
                    text(f'UPDATE "{table}" SET empresa_id = :tenant WHERE empresa_id IS NULL'),
                    {'tenant': legacy.id},
                )
                index_name = f'ix_{table}_empresa_id'
                connection.execute(text(
                    f'CREATE INDEX IF NOT EXISTS "{index_name}" ON "{table}" (empresa_id)'
                ))


def seed_default_plans(app):
    plans = [
        {
            'codigo': 'START', 'nome': 'EDRAS Start',
            'descricao': 'Entrada para profissionais e microempresas.',
            'valor': Decimal('149.00'), 'users': 2,
            'modules': ['DASHBOARD', 'ERP'],
            'features': {'dashboard': True, 'erp_basico': True, 'relatorios_basicos': True, 'suporte': 'padrao'},
        },
        {
            'codigo': 'BUSINESS', 'nome': 'EDRAS Business',
            'descricao': 'Gestão integrada para pequenas e médias empresas.',
            'valor': Decimal('349.00'), 'users': 5,
            'modules': ['DASHBOARD', 'ERP', 'CRM', 'WMS', 'VOM'],
            'features': {'relatorios': True, 'integracoes': True, 'suporte': 'prioritario'},
        },
        {
            'codigo': 'PROFESSIONAL', 'nome': 'EDRAS Professional',
            'descricao': 'Gestão avançada, produção e inteligência empresarial.',
            'valor': Decimal('699.00'), 'users': 15,
            'modules': ['DASHBOARD', 'ERP', 'CRM', 'WMS', 'VOM', 'PDA', 'SAP', 'BI', 'IA'],
            'features': {'pda': True, 'sap': True, 'bi_ia': 'previsto_em_etapa_posterior', 'suporte': 'prioritario'},
        },
        {
            'codigo': 'ENTERPRISE', 'nome': 'EDRAS Enterprise',
            'descricao': 'Contrato personalizado para grupos empresariais.',
            'valor': Decimal('0.00'), 'users': 40,
            'modules': ['DASHBOARD', 'ERP', 'CRM', 'WMS', 'VOM', 'PDA', 'SAP', 'BI', 'IA'],
            'features': {'contrato_personalizado': True, 'multiempresa_avancado': 'previsto_em_etapa_posterior', 'suporte': 'a_configurar'},
        },
    ]
    with app.app_context():
        for item in plans:
            plan = SaasPlano.query.filter_by(codigo=item['codigo']).first()
            if plan is None:
                plan = SaasPlano(codigo=item['codigo'])
                db.session.add(plan)
            plan.nome = item['nome']
            plan.descricao = item['descricao']
            plan.valor_mensal = item['valor']
            plan.limite_usuarios = item['users']
            plan.modulos_json = json.dumps(item['modules'], ensure_ascii=False)
            plan.recursos_json = json.dumps(item['features'], ensure_ascii=False)
            plan.ativo = True
        db.session.commit()

        # Tenant interno preserva e permite ao SUPERADMIN acessar os dados antigos
        # em modo de administração, sem contar como cliente pagante.
        legacy = Empresa.query.filter_by(nome='EDRAS - Dados existentes').first()
        enterprise = SaasPlano.query.filter_by(codigo='ENTERPRISE').first()
        if legacy and enterprise and _latest_subscription(legacy.id) is None:
            db.session.add(SaasAssinatura(
                empresa_id=legacy.id,
                plano_id=enterprise.id,
                status='ATIVA',
                inicio_em=datetime.utcnow(),
            ))
            db.session.commit()


def _json_plan(plan):
    return {
        'id': plan.id,
        'codigo': plan.codigo,
        'nome': plan.nome,
        'descricao': plan.descricao,
        'valor_mensal': float(plan.valor_mensal or 0),
        'limite_usuarios': plan.limite_usuarios,
        'modulos': json.loads(plan.modulos_json or '[]'),
        'recursos': json.loads(plan.recursos_json or '{}'),
    }


def _csrf_token():
    if not session.get('csrf_token'):
        session['csrf_token'] = secrets.token_urlsafe(32)
    return session['csrf_token']


def _latest_subscription(company_id):
    return (SaasAssinatura.query
            .filter_by(empresa_id=company_id)
            .order_by(SaasAssinatura.id.desc())
            .first())


def _user_payload(user):
    company_id = user.empresa_id
    if user.perfil == 'SUPERADMIN' and session.get('empresa_context_id'):
        company_id = session.get('empresa_context_id')
    company = Empresa.query.get(company_id) if company_id else None
    subscription = _latest_subscription(company_id) if company_id else None
    plan = SaasPlano.query.get(subscription.plano_id) if subscription else None
    return {
        'id': user.id,
        'nome': user.nome,
        'email': user.email,
        'perfil': user.perfil,
        'empresa': ({'id': company.id, 'nome': company.nome, 'status': company.status} if company else None),
        'assinatura': ({
            'status': subscription.status,
            'trial_ate': subscription.trial_ate.isoformat() if subscription.trial_ate else None,
            'plano': _json_plan(plan) if plan else None,
        } if subscription else None),
        'modulos': json.loads(plan.modulos_json or '[]') if plan else [],
        'csrf_token': _csrf_token(),
    }


def require_superadmin():
    user = getattr(g, 'user', None)
    if user is None or user.perfil != 'SUPERADMIN':
        return jsonify({'erro': 'Acesso exclusivo ao EDRAS Admin.'}), 403
    return None


def module_for_path(path):
    for prefix, module in MODULE_PREFIXES.items():
        if path.startswith(prefix):
            return module
    return None


def enforce_module_subscription(company_id, path):
    module = module_for_path(path)
    if not module:
        return None
    subscription = _latest_subscription(company_id)
    if subscription is None:
        return jsonify({'erro': 'Empresa sem assinatura cadastrada.'}), 402
    if subscription.status not in ('TRIAL', 'ATIVA'):
        return jsonify({'erro': 'Assinatura não está ativa. Regularize a cobrança para continuar.'}), 402
    if subscription.status == 'TRIAL' and subscription.trial_ate and subscription.trial_ate < datetime.utcnow():
        return jsonify({'erro': 'Período de avaliação encerrado. Escolha um plano para continuar.'}), 402
    plan = SaasPlano.query.get(subscription.plano_id)
    modules = json.loads(plan.modulos_json or '[]') if plan else []
    if module not in modules:
        return jsonify({'erro': f'O módulo {module} não está incluído no plano contratado.'}), 403
    return None


@saas_bp.get('/plans')
def list_plans():
    plans = SaasPlano.query.filter_by(ativo=True).order_by(SaasPlano.valor_mensal.asc()).all()
    return jsonify([_json_plan(plan) for plan in plans])


@saas_bp.post('/register')
def register_company():
    data = request.get_json(silent=True) or {}
    owner_name = str(data.get('nome') or '').strip()
    company_name = str(data.get('empresa') or '').strip()
    email = str(data.get('email') or '').strip().lower()
    password = str(data.get('senha') or '')
    cnpj = re.sub(r'\D', '', str(data.get('cnpj') or '')) or None

    if not owner_name or not company_name or not email or not password:
        return jsonify({'erro': 'Preencha nome, empresa, e-mail e senha.'}), 400
    if len(password) < 10:
        return jsonify({'erro': 'A senha deve ter pelo menos 10 caracteres.'}), 400
    if len(email) > 180 or not re.match(r'^[^\s@]+@[^\s@]+\.[^\s@]+$', email):
        return jsonify({'erro': 'Informe um e-mail válido.'}), 400
    if cnpj and len(cnpj) != 14:
        return jsonify({'erro': 'O CNPJ deve conter 14 dígitos.'}), 400
    if SaasUsuario.query.filter_by(email=email).first():
        return jsonify({'erro': 'Este e-mail já possui cadastro.'}), 409
    if cnpj and Empresa.query.filter_by(cnpj=cnpj).first():
        return jsonify({'erro': 'Este CNPJ já está cadastrado.'}), 409

    start_plan = SaasPlano.query.filter_by(codigo='START', ativo=True).first()
    if start_plan is None:
        return jsonify({'erro': 'Planos ainda não foram inicializados.'}), 503

    company = Empresa(nome=company_name, cnpj=cnpj, email=email, status='ATIVA')
    db.session.add(company)
    db.session.flush()
    user = SaasUsuario(
        empresa_id=company.id,
        nome=owner_name,
        email=email,
        senha_hash=generate_password_hash(password),
        perfil='ADMIN',
        ativo=True,
    )
    subscription = SaasAssinatura(
        empresa_id=company.id,
        plano_id=start_plan.id,
        status='TRIAL',
        inicio_em=datetime.utcnow(),
        trial_ate=datetime.utcnow() + timedelta(days=14),
    )
    db.session.add_all([user, subscription])
    db.session.commit()

    session.clear()
    session['user_id'] = user.id
    session['csrf_token'] = secrets.token_urlsafe(32)
    return jsonify({'mensagem': 'Conta criada. Período de avaliação iniciado.', 'usuario': _user_payload(user)}), 201


@saas_bp.post('/login')
def login():
    data = request.get_json(silent=True) or {}
    email = str(data.get('email') or '').strip().lower()
    password = str(data.get('senha') or '')
    user = SaasUsuario.query.filter_by(email=email).first()
    if user is None or not user.ativo or not check_password_hash(user.senha_hash, password):
        return jsonify({'erro': 'E-mail ou senha inválidos.'}), 401
    if user.empresa_id:
        company = Empresa.query.get(user.empresa_id)
        if company is None or company.status != 'ATIVA':
            return jsonify({'erro': 'A empresa está suspensa ou indisponível.'}), 403
    user.ultimo_login_em = datetime.utcnow()
    db.session.commit()
    session.clear()
    session['user_id'] = user.id
    session['csrf_token'] = secrets.token_urlsafe(32)
    return jsonify({'mensagem': 'Login realizado.', 'usuario': _user_payload(user)})


@saas_bp.post('/logout')
def logout():
    session.clear()
    return jsonify({'mensagem': 'Sessão encerrada.'})


@saas_bp.get('/me')
def me():
    user = getattr(g, 'user', None)
    if user is None:
        return jsonify({'autenticado': False})
    return jsonify({'autenticado': True, 'usuario': _user_payload(user)})


@saas_bp.get('/subscription')
def subscription_info():
    user = getattr(g, 'user', None)
    if user is None or user.empresa_id is None:
        return jsonify({'erro': 'Usuário sem empresa vinculada.'}), 403
    subscription = _latest_subscription(user.empresa_id)
    if subscription is None:
        return jsonify({'erro': 'Assinatura não encontrada.'}), 404
    plan = SaasPlano.query.get(subscription.plano_id)
    payments = (SaasPagamento.query.filter_by(empresa_id=user.empresa_id)
                .order_by(SaasPagamento.id.desc()).limit(20).all())
    return jsonify({
        'assinatura': {
            'id': subscription.id,
            'status': subscription.status,
            'inicio_em': subscription.inicio_em.isoformat() if subscription.inicio_em else None,
            'trial_ate': subscription.trial_ate.isoformat() if subscription.trial_ate else None,
            'periodo_ate': subscription.periodo_ate.isoformat() if subscription.periodo_ate else None,
            'checkout_url': subscription.checkout_url,
            'mp_preapproval_id': subscription.mp_preapproval_id,
            'plano': _json_plan(plan) if plan else None,
        },
        'pagamentos': [{
            'id': payment.id, 'valor': float(payment.valor), 'status': payment.status,
            'provedor': payment.provedor,
            'vencimento_em': payment.vencimento_em.isoformat() if payment.vencimento_em else None,
            'pago_em': payment.pago_em.isoformat() if payment.pago_em else None,
        } for payment in payments],
    })


@saas_bp.post('/billing/checkout')
def create_billing_checkout():
    user = getattr(g, 'user', None)
    if user is None or user.empresa_id is None or user.perfil not in ('ADMIN', 'SUPERADMIN'):
        return jsonify({'erro': 'Somente o administrador da empresa pode contratar um plano.'}), 403
    data = request.get_json(silent=True) or {}
    plan_code = str(data.get('plano') or '').strip().upper()
    plan = SaasPlano.query.filter_by(codigo=plan_code, ativo=True).first()
    if plan is None or Decimal(str(plan.valor_mensal or 0)) <= 0:
        return jsonify({'erro': 'Plano inválido ou disponível apenas sob consulta.'}), 400
    company = db.session.get(Empresa, user.empresa_id)
    subscription = _latest_subscription(company.id)
    if subscription is None:
        subscription = SaasAssinatura(empresa_id=company.id, plano_id=plan.id, status='PENDENTE', inicio_em=datetime.utcnow())
        db.session.add(subscription)
        db.session.flush()
    external_reference = f'edras-company-{company.id}-subscription-{subscription.id}'
    payload = {
        'reason': f'EDRAS {plan.nome} - {company.nome}',
        'external_reference': external_reference,
        'payer_email': user.email,
        'back_url': os.getenv('MERCADOPAGO_BACK_URL', request.host_url.rstrip('/') + '/app'),
        'notification_url': os.getenv('MERCADOPAGO_NOTIFICATION_URL', request.host_url.rstrip('/') + '/api/saas/mercadopago/webhook'),
        'auto_recurring': {
            'frequency': 1, 'frequency_type': 'months',
            'transaction_amount': float(plan.valor_mensal), 'currency_id': 'BRL'
        },
        'status': 'pending',
    }
    try:
        response = requests.post('https://api.mercadopago.com/preapproval', json=payload, headers=_mp_headers(), timeout=25)
        response.raise_for_status()
        result = response.json()
    except requests.RequestException as exc:
        db.session.rollback()
        return jsonify({'erro': 'Não foi possível iniciar a assinatura no Mercado Pago.', 'detalhe': str(exc)}), 502
    subscription.plano_id = plan.id
    subscription.mp_preapproval_id = result.get('id')
    subscription.checkout_url = result.get('init_point')
    subscription.status = 'PENDENTE'
    payment = SaasPagamento(
        empresa_id=company.id, assinatura_id=subscription.id, provedor='MERCADO_PAGO',
        referencia_externa=result.get('id'), valor=plan.valor_mensal, status='PENDENTE',
        payload_json=json.dumps({'external_reference': external_reference}, ensure_ascii=False)
    )
    db.session.add(payment)
    db.session.commit()
    return jsonify({'mensagem': 'Assinatura criada no Mercado Pago.', 'checkout_url': result.get('init_point'), 'assinatura_id': subscription.id}), 201


@saas_bp.post('/mercadopago/webhook')
def mercadopago_webhook():
    body = request.get_json(silent=True) or {}
    data_id = (body.get('data') or {}).get('id') or request.args.get('data.id')
    topic = body.get('type') or request.args.get('type') or request.args.get('topic')
    if not _verify_mp_signature(data_id):
        return jsonify({'erro': 'Assinatura de webhook inválida.'}), 401
    try:
        if topic in ('subscription_preapproval', 'preapproval'):
            resource = _mp_get(f'/preapproval/{data_id}')
            external = str(resource.get('external_reference') or '')
            match = re.match(r'edras-company-(\d+)-subscription-(\d+)$', external)
            if not match:
                return jsonify({'recebido': True, 'ignorado': 'referência externa não reconhecida'})
            company_id, subscription_id = map(int, match.groups())
            sub = SaasAssinatura.query.filter_by(id=subscription_id, empresa_id=company_id).first()
            if sub is None:
                return jsonify({'recebido': True, 'ignorado': 'assinatura não localizada'})
            status_map = {'authorized': 'ATIVA', 'pending': 'PENDENTE', 'paused': 'SUSPENSA', 'cancelled': 'CANCELADA'}
            sub.status = status_map.get(str(resource.get('status', '')).lower(), 'PENDENTE')
            sub.mp_preapproval_id = str(resource.get('id') or data_id)
            sub.checkout_url = resource.get('init_point') or sub.checkout_url
            if sub.status == 'ATIVA':
                sub.periodo_ate = datetime.utcnow() + timedelta(days=30)
            db.session.commit()
        elif topic == 'subscription_authorized_payment':
            invoice = _mp_get(f'/authorized_payments/{data_id}')
            sub = SaasAssinatura.query.filter_by(mp_preapproval_id=str(invoice.get('preapproval_id') or '')).first()
            if sub:
                payment_data = invoice.get('payment') or {}
                payment_id = str(payment_data.get('id') or invoice.get('id'))
                payment = SaasPagamento.query.filter_by(empresa_id=sub.empresa_id, referencia_externa=payment_id).first()
                if payment is None:
                    payment = SaasPagamento(empresa_id=sub.empresa_id, assinatura_id=sub.id, provedor='MERCADO_PAGO', referencia_externa=payment_id, valor=Decimal(str(invoice.get('transaction_amount') or 0)))
                    db.session.add(payment)
                payment_status = str(payment_data.get('status') or invoice.get('summarized') or invoice.get('status') or '').lower()
                payment.status = 'PAGO' if payment_status == 'approved' else ('RECUSADO' if payment_status in ('rejected', 'cancelled') else 'PENDENTE')
                payment.pago_em = datetime.utcnow() if payment.status == 'PAGO' else None
                if payment.status == 'PAGO':
                    sub.status = 'ATIVA'
                    sub.periodo_ate = datetime.utcnow() + timedelta(days=30)
                db.session.commit()
        elif topic in ('payment', 'payments'):
            resource = _mp_get(f'/v1/payments/{data_id}')
            external = str(resource.get('external_reference') or '')
            match = re.match(r'edras-company-(\d+)-subscription-(\d+)$', external)
            sub = None
            if match:
                company_id, subscription_id = map(int, match.groups())
                sub = SaasAssinatura.query.filter_by(id=subscription_id, empresa_id=company_id).first()
            elif resource.get('preapproval_id'):
                sub = SaasAssinatura.query.filter_by(mp_preapproval_id=str(resource.get('preapproval_id'))).first()
                if sub:
                    company_id, subscription_id = sub.empresa_id, sub.id
            if sub:
                payment = SaasPagamento.query.filter_by(empresa_id=company_id, referencia_externa=str(resource.get('id'))).first()
                if payment is None:
                    payment = SaasPagamento(empresa_id=company_id, assinatura_id=sub.id, provedor='MERCADO_PAGO', referencia_externa=str(resource.get('id')), valor=Decimal(str(resource.get('transaction_amount') or 0)))
                    db.session.add(payment)
                payment.status = 'PAGO' if resource.get('status') == 'approved' else ('RECUSADO' if resource.get('status') == 'rejected' else 'PENDENTE')
                payment.pago_em = datetime.utcnow() if payment.status == 'PAGO' else None
                if payment.status == 'PAGO':
                    sub.status = 'ATIVA'
                    sub.periodo_ate = datetime.utcnow() + timedelta(days=30)
                db.session.commit()
        return jsonify({'recebido': True}), 200
    except (requests.RequestException, ValueError, KeyError) as exc:
        db.session.rollback()
        return jsonify({'erro': 'Falha ao processar evento do Mercado Pago.', 'detalhe': str(exc)}), 502


@saas_bp.get('/admin/dashboard')
def admin_dashboard():
    error = require_superadmin()
    if error:
        return error
    return jsonify({
        'empresas_total': Empresa.query.filter_by(eh_interna=False).count(),
        'empresas_ativas': Empresa.query.filter_by(status='ATIVA', eh_interna=False).count(),
        'assinaturas_ativas': (SaasAssinatura.query.join(Empresa, SaasAssinatura.empresa_id == Empresa.id)
                               .filter(SaasAssinatura.status == 'ATIVA', Empresa.eh_interna.is_(False)).count()),
        'avaliacoes': (SaasAssinatura.query.join(Empresa, SaasAssinatura.empresa_id == Empresa.id)
                       .filter(SaasAssinatura.status == 'TRIAL', Empresa.eh_interna.is_(False)).count()),
        'pagamentos_pendentes': (SaasPagamento.query.join(Empresa, SaasPagamento.empresa_id == Empresa.id)
                                 .filter(SaasPagamento.status == 'PENDENTE', Empresa.eh_interna.is_(False)).count()),
    })


@saas_bp.get('/admin/companies')
def admin_companies():
    error = require_superadmin()
    if error:
        return error
    result = []
    for company in Empresa.query.order_by(Empresa.eh_interna.asc(), Empresa.criada_em.desc()).all():
        sub = _latest_subscription(company.id)
        plan = SaasPlano.query.get(sub.plano_id) if sub else None
        result.append({
            'id': company.id,
            'nome': company.nome,
            'email': company.email,
            'cnpj': company.cnpj,
            'status': company.status,
            'eh_interna': company.eh_interna,
            'tipo': 'Ambiente interno' if company.eh_interna else 'Cliente',
            'criada_em': company.criada_em.isoformat() if company.criada_em else None,
            'assinatura': sub.status if sub else 'SEM_ASSINATURA',
            'plano': plan.nome if plan else '-',
        })
    return jsonify(result)


@saas_bp.post('/admin/companies/<int:company_id>/context')
def admin_company_context(company_id):
    error = require_superadmin()
    if error:
        return error
    company = db.session.get(Empresa, company_id)
    if company is None:
        return jsonify({'erro': 'Empresa não encontrada.'}), 404
    if company.status != 'ATIVA':
        return jsonify({'erro': 'Empresa suspensa não pode ser acessada.'}), 403
    session['empresa_context_id'] = company.id
    return jsonify({'mensagem': 'Contexto da empresa ativado.', 'empresa': company.nome})


@saas_bp.post('/admin/context/clear')
def admin_clear_context():
    error = require_superadmin()
    if error:
        return error
    session.pop('empresa_context_id', None)
    return jsonify({'mensagem': 'Contexto de empresa encerrado.'})


@saas_bp.patch('/admin/companies/<int:company_id>/status')
def admin_company_status(company_id):
    error = require_superadmin()
    if error:
        return error
    data = request.get_json(silent=True) or {}
    status = str(data.get('status') or '').upper()
    if status not in ('ATIVA', 'SUSPENSA'):
        return jsonify({'erro': 'Status deve ser ATIVA ou SUSPENSA.'}), 400
    company = db.session.get(Empresa, company_id)
    if company is None:
        return jsonify({'erro': 'Empresa não encontrada.'}), 404
    company.status = status
    db.session.commit()
    return jsonify({'mensagem': 'Status atualizado.', 'status': company.status})
