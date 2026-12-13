"""Testes locais das notificações (funções puras, sem banco e sem
envio real): validação de e-mail/celular brasileiro, opt-in,
eventos por papel, canais a enviar e avaliação de assinatura.

Rodar: python3 scripts/teste_notificacoes.py
"""

import os
import sys
import types
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# psycopg só é usado para conectar; as funções puras não precisam dele.
try:
    import psycopg  # noqa: F401
except ImportError:
    fake = types.ModuleType("psycopg")
    fake.connect = lambda *a, **k: (_ for _ in ()).throw(
        RuntimeError("sem banco no teste"))
    rows = types.ModuleType("psycopg.rows")
    rows.dict_row = object()
    fake.rows = rows
    sys.modules["psycopg"] = fake
    sys.modules["psycopg.rows"] = rows

from services import notificacoes as svc  # noqa: E402

FALHAS = []


def check(nome, condicao):
    print(("OK  " if condicao else "FALHA ") + nome)
    if not condicao:
        FALHAS.append(nome)


def recusa(nome, fn):
    try:
        fn()
    except ValueError:
        check(nome, True)
    except Exception as e:  # tipo errado de erro também é falha
        check(f"{nome} (erro inesperado: {e})", False)
    else:
        check(nome, False)


# --- e-mail ---
check("email válido normaliza",
      svc.validar_email("  Nome@Empresa.com.BR ") == "nome@empresa.com.br")
recusa("email sem @ recusado", lambda: svc.validar_email("nomeempresa.com"))
recusa("email sem domínio recusado", lambda: svc.validar_email("nome@"))
recusa("email vazio recusado", lambda: svc.validar_email(""))

# --- celular brasileiro ---
check("celular formatado", svc.validar_celular_br("(41) 98486-5913")
      == "5541984865913")
check("celular com DDI", svc.validar_celular_br("+55 41 98486-5913")
      == "5541984865913")
check("celular só dígitos", svc.validar_celular_br("41984865913")
      == "5541984865913")
recusa("fixo recusado", lambda: svc.validar_celular_br("(41) 3222-1234"))
recusa("sem DDD recusado", lambda: svc.validar_celular_br("98486-5913"))
recusa("DDD inválido recusado", lambda: svc.validar_celular_br("(10) 98486-5913"))
recusa("número repetido recusado",
       lambda: svc.validar_celular_br("(41) 99999-9999"))
check("formata celular", svc.formatar_celular("5541984865913")
      == "(41) 98486-5913")

# --- preferências / opt-in ---
base = {"canal_email": True, "canal_whatsapp": True,
        "email_destino": "a@b.com.br", "celular_destino": "(41) 98486-5913",
        "eventos": ["diagnostico_pronto"], "aceite": True}
p = svc.validar_preferencias(base, "CLIENTE")
check("preferência válida", p["celular_destino"] == "5541984865913"
      and p["eventos"] == ["diagnostico_pronto"])
recusa("sem opt-in não ativa",
       lambda: svc.validar_preferencias({**base, "aceite": False}, "CLIENTE"))
recusa("aceite string não é opt-in",
       lambda: svc.validar_preferencias({**base, "aceite": "true"}, "CLIENTE"))
recusa("canal string recusado",
       lambda: svc.validar_preferencias({**base, "canal_email": "sim"},
                                        "CLIENTE"))
recusa("cliente não escolhe novo_lead",
       lambda: svc.validar_preferencias(
           {**base, "eventos": ["novo_lead"]}, "CLIENTE"))
check("admin escolhe novo_lead",
      svc.validar_preferencias({**base, "eventos": ["novo_lead"]},
                               "ADMIN")["eventos"] == ["novo_lead"])
recusa("canal ligado sem destino recusado",
       lambda: svc.validar_preferencias({**base, "email_destino": ""},
                                        "CLIENTE"))
recusa("canal ligado sem evento recusado",
       lambda: svc.validar_preferencias({**base, "eventos": []}, "CLIENTE"))
check("tudo desligado não exige opt-in",
      svc.validar_preferencias(
          {"canal_email": False, "canal_whatsapp": False, "eventos": []},
          "CLIENTE")["eventos"] == [])

# --- canais a enviar: só evento escolhido, só canal ligado ---
pref = {"canal_email": True, "canal_whatsapp": False,
        "email_destino": "a@b.com.br", "celular_destino": "5541984865913",
        "eventos": ["diagnostico_pronto"]}
check("evento escolhido vai só no canal ligado",
      svc.canais_a_enviar(pref, "diagnostico_pronto") == ["email"])
check("evento não escolhido não envia",
      svc.canais_a_enviar(pref, "assinatura_vencida") == [])

# --- canal sem configuração: nunca finge enviado ---
for var in ("SMTP_HOST", "SMTP_FROM", "SMTP_USER",
            "WHATSAPP_ACCESS_TOKEN", "WHATSAPP_PHONE_NUMBER_ID",
            "WHATSAPP_NOTIFICACAO_TEMPLATE"):
    os.environ.pop(var, None)
status, motivo = svc._enviar_email("a@b.com.br", "t", "m")
check("email sem SMTP = NAO_ENVIADO com motivo",
      status == "NAO_ENVIADO" and "SMTP" in motivo)
status, motivo = svc._enviar_whatsapp("5541984865913", "t", "m")
check("whatsapp sem credencial = NAO_ENVIADO com motivo",
      status == "NAO_ENVIADO" and "WhatsApp" in motivo)
os.environ["WHATSAPP_ACCESS_TOKEN"] = "x"
os.environ["WHATSAPP_PHONE_NUMBER_ID"] = "1"
status, motivo = svc._enviar_whatsapp("5541984865913", "t", "m")
check("whatsapp sem template = NAO_ENVIADO com motivo",
      status == "NAO_ENVIADO" and "template" in motivo)
os.environ.pop("WHATSAPP_ACCESS_TOKEN")
os.environ.pop("WHATSAPP_PHONE_NUMBER_ID")

# --- máscara de destino na auditoria ---
check("mascara email", svc.mascarar_destino("email", "leandro@edras.com.br")
      == "le***@edras.com.br")
check("mascara celular",
      svc.mascarar_destino("whatsapp", "5541984865913") == "***5913")

# --- avaliação de assinatura ---
hoje = date(2026, 12, 13)
check("vencendo em 5 dias",
      svc.avaliar_assinatura(
          {"status": "TRIAL", "trial_ate": hoje + timedelta(days=5)},
          hoje)[0] == "assinatura_vencendo")
check("vencida ontem",
      svc.avaliar_assinatura(
          {"status": "TRIAL", "trial_ate": hoje - timedelta(days=1)},
          hoje)[0] == "assinatura_vencida")
check("longe do vencimento não avisa",
      svc.avaliar_assinatura(
          {"status": "ATIVA", "pago_ate": hoje + timedelta(days=60)},
          hoje) is None)
check("cancelada não avisa vencida",
      svc.avaliar_assinatura(
          {"status": "CANCELADA", "pago_ate": hoje - timedelta(days=1)},
          hoje) is None)
check("sem assinatura não avisa", svc.avaliar_assinatura(None, hoje) is None)
check("dedup por data de vencimento",
      svc.avaliar_assinatura(
          {"status": "TRIAL", "trial_ate": "2026-12-18"}, hoje)[3]
      == "assinatura_vencendo:2026-12-18")

print()
if FALHAS:
    print(f"{len(FALHAS)} falha(s): {FALHAS}")
    sys.exit(1)
print("Todos os testes de notificações passaram.")
