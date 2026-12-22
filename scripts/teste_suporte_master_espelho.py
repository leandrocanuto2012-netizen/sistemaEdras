"""Suporte master espelhado do ERP: sanitizador + seção no admin."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from routes.routes_ponte_erp import sanitizar_suporte_master

assert sanitizar_suporte_master(None) is None
assert sanitizar_suporte_master("x") is None

sm = sanitizar_suporte_master({
    "liberado": True,
    "solicitacao": {"tipo": "adm_solicitou", "status": "aguardando_master",
                    "mensagem": "Caixa nao fecha", "por_nome": "ADM", "em": "2026-12-22T01:00:00Z",
                    "senha": "nunca"},
    "ultimo_log": {"em": "2026-12-22T02:00:00Z", "mensagem": "log",
                   "acoes": [{"em": "2026-12-22T01:30:00Z", "acao": "troca_empresa", "por": "Master"},
                             {"acao": 123}, "lixo"]},
    "ultimo_log_grupo": {"em": "2026-12-22T02:00:00Z", "mensagem": "log grupo", "acoes": []},
    "token": "nunca",
})
assert sm["liberado"] is True
assert sm["solicitacao"]["mensagem"] == "Caixa nao fecha"
assert "senha" not in sm["solicitacao"] and "token" not in sm
assert sm["ultimo_log"]["acoes"] == [
    {"em": "2026-12-22T01:30:00Z", "acao": "troca_empresa", "por": "Master"}]
assert sm["ultimo_log_grupo"]["mensagem"] == "log grupo"
assert sanitizar_suporte_master({"liberado": "sim"})["liberado"] is False

admin = open(os.path.join(os.path.dirname(__file__), "..", "static", "admin.html"),
             encoding="utf-8").read()
assert "secaoSuporteMaster(d.indicadores && d.indicadores.suporte_master)" in admin
assert "Suporte master (espelho do ERP)" in admin

print("OK suporte master espelho")
