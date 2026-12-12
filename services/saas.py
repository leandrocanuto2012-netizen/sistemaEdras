"""Catálogo de planos e auxiliares legados do SaaS EDRAS.

A API SaaS EM PRODUÇÃO é ``routes/routes_saas.py`` (psycopg, mesmas
tabelas e mesma sessão do ``app.py``). Este módulo mantém apenas:

- ``CATALOGO_PLANOS`` — plano único vigente (importado por
  ``routes/routes_saas.py`` e por ``scripts/init_db.py``);
- (os decoradores legados dos módulos ERP/SAP/CRM e o blueprint
  ``routes/routes.py``, nunca registrado, foram removidos na limpeza
  de código morto de 2026-12-12.)

O blueprint antigo (SQLAlchemy) e o ``seed_inicial_edras`` foram
removidos em 2026-12-10: a camada SQLAlchemy estava morta (modelos com
``id`` inteiro, incompatíveis com os ``id`` texto/UUID do Supabase, sem
``db.init_app`` e sem tabelas ``planos``/``assinaturas``), o seed criava
empresa e usuários fictícios com senha conhecida ("123456") e o webhook
não verificava a assinatura do Mercado Pago. Não reative este arquivo
como blueprint.
"""
# Planos vigentes (decisão LEANDRO1, 2026-12-10):
# - EDRAS360: 6 meses grátis; depois R$ 9,90/mês por empresa, via Pix Automático.
# - ANTECIPADO: compra antecipada — R$ 30,00 uma única vez, 12 meses
#   isento de mensalidade (mais barato que 12 x R$ 9,90 = R$ 118,80).
#   Válido SOMENTE para os 100 primeiros assinantes.
# "valor" é mantido por compatibilidade com scripts/init_db.py.
CATALOGO_PLANOS = {
    "EDRAS360": {
        "nome": "EDRAS 360°",
        "descricao": (
            "Relatório 360° completo: crédito, BACEN/SCR, e-CAC fiscal, "
            "Open Finance, sucessão patrimonial e planejamento fiscal."
        ),
        "valor": 9.90,
        "valor_mensal": 9.90,
        "trial_dias": 180,
        "trial_meses": 6,
        "modulos": [
            "DASHBOARD",
            "CONSULTORIA_360",
            "SUCESSAO",
            "PLANEJAMENTO_FISCAL",
            "ERP",
        ],
        "pix_automatico": True,
    },
    "ANTECIPADO": {
        "nome": "Compra Antecipada — 12 meses",
        "descricao": (
            "Pague R$ 30,00 uma única vez, antecipado, e use o EDRAS 360° "
            "por 12 meses sem mensalidade. Válido somente para os 100 "
            "primeiros assinantes."
        ),
        "valor": 30.00,
        "valor_unico": 30.00,
        "valor_mensal": 0,
        "meses_isento": 12,
        "limite_vagas": 100,
        "modulos": [
            "DASHBOARD",
            "CONSULTORIA_360",
            "SUCESSAO",
            "PLANEJAMENTO_FISCAL",
            "ERP",
        ],
        "pix_automatico": False,
        "pagamento": "pix_unico",
    },
}

# Atalhos dos planos vigentes (evitam espalhar números mágicos no código).
PLANO_CODIGO = "EDRAS360"
PLANO_VALOR_MENSAL = 9.90
PLANO_TRIAL_DIAS = 180
PLANO_ANTECIPADO_CODIGO = "ANTECIPADO"
PLANO_ANTECIPADO_VALOR = 30.00
PLANO_ANTECIPADO_MESES = 12
PLANO_ANTECIPADO_VAGAS = 100
# Prazo de tolerância para pagar os R$ 30 após o cadastro antecipado.
PLANO_ANTECIPADO_GRACA_DIAS = 7

