"""Protocolo persistido do Relatorio Executivo 360.

O numero nasce do hash do conteudo real do relatorio (empresa,
indicadores/secoes, score, nivel e APIE): reimprimir o mesmo
relatorio reutiliza o mesmo numero; conteudo diferente gera outro.
O registro fica no banco para a pagina publica de verificacao
confirmar numero, empresa mascarada, data e nivel -- sem abrir o
relatorio de ninguem e sem dado do cliente na URL do QR (so o
numero).
"""
import hashlib
import json
import os
import re

DDL_RELATORIOS_EMITIDOS = """
CREATE TABLE IF NOT EXISTS public.relatorios_360_emitidos (
    numero TEXT PRIMARY KEY,
    chave_conteudo TEXT NOT NULL UNIQUE,
    escopo_tipo TEXT,
    escopo_id TEXT,
    empresa_id TEXT,
    erp_empresa_id INTEGER,
    empresa_nome TEXT,
    nivel_confianca TEXT,
    fonte TEXT,
    emitido_em TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""

_CHAVES_FORA_DO_HASH = {
    "conteudo_base64", "qr_code", "qr_conteudo", "numero_relatorio",
    "url_verificacao", "emitido_em", "gerado_em",
}


def _limpar(valor):
    if isinstance(valor, dict):
        return {k: _limpar(v) for k, v in valor.items()
                if k not in _CHAVES_FORA_DO_HASH}
    if isinstance(valor, (list, tuple)):
        return [_limpar(v) for v in valor]
    return valor


def hash_conteudo(payload):
    texto = json.dumps(_limpar(payload), sort_keys=True,
                       ensure_ascii=False, default=str)
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def numero_do_hash(chave):
    return "EDRAS-360-" + str(chave)[:10].upper()


def url_verificacao(numero, base=None):
    base = (base or os.getenv("EDRAS_PUBLIC_URL")
            or "https://sistemaedras.onrender.com").rstrip("/")
    return f"{base}/verificar-relatorio/{numero}"


def qr_data_uri(conteudo):
    """QR como SVG data URI (segno, sem servico externo)."""
    try:
        import base64
        import io

        import segno
        buffer = io.BytesIO()
        segno.make(conteudo, error="m").save(
            buffer, kind="svg", scale=4, border=2)
        return ("data:image/svg+xml;base64,"
                + base64.b64encode(buffer.getvalue()).decode("ascii"))
    except Exception:
        return None


def emitir_protocolo(cur, payload, escopo_tipo=None, escopo_id=None,
                     empresa_id=None, erp_empresa_id=None,
                     empresa_nome=None, nivel_confianca=None,
                     fonte=None):
    """Grava (ou reutiliza) o protocolo do relatorio emitido."""
    chave = hash_conteudo(payload)
    numero = numero_do_hash(chave)
    cur.execute("/*relatorio:ddl*/ " + DDL_RELATORIOS_EMITIDOS)
    cur.execute(
        "/*relatorio:emitir*/ INSERT INTO public.relatorios_360_emitidos "
        "(numero, chave_conteudo, escopo_tipo, escopo_id, empresa_id, "
        "erp_empresa_id, empresa_nome, nivel_confianca, fonte) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) "
        "ON CONFLICT (chave_conteudo) DO NOTHING",
        (numero, chave, escopo_tipo,
         str(escopo_id) if escopo_id is not None else None,
         str(empresa_id) if empresa_id is not None else None,
         int(erp_empresa_id) if erp_empresa_id else None,
         (str(empresa_nome)[:160] if empresa_nome else None),
         nivel_confianca
         if nivel_confianca in ("BRONZE", "PRATA", "OURO") else None,
         fonte))
    cur.execute(
        "/*relatorio:por-chave*/ SELECT numero, empresa_nome, "
        "nivel_confianca, fonte, emitido_em "
        "FROM public.relatorios_360_emitidos "
        "WHERE chave_conteudo = %s", (chave,))
    row = cur.fetchone()
    row = dict(row) if row else {}
    emitido = row.get("emitido_em")
    return {
        "numero_relatorio": row.get("numero") or numero,
        "emitido_em": (emitido.isoformat()
                       if hasattr(emitido, "isoformat")
                       else emitido),
        "nivel_confianca": row.get("nivel_confianca"),
    }


def mascarar_nome(nome):
    """Empresa mascarada para a verificacao publica: iniciais."""
    partes = [p for p in re.split(r"\s+", str(nome or "").strip()) if p]
    if not partes:
        return "Empresa não informada"
    return " ".join(p[0].upper() + "***" for p in partes[:4])


def buscar_verificacao(cur, numero):
    numero = str(numero or "").strip().upper()[:40]
    if not re.fullmatch(r"EDRAS-360-[0-9A-F]{10}", numero):
        return None
    cur.execute("/*relatorio:ddl*/ " + DDL_RELATORIOS_EMITIDOS)
    cur.execute(
        "/*relatorio:verificar*/ SELECT numero, empresa_nome, nivel_confianca, fonte, "
        "emitido_em FROM public.relatorios_360_emitidos "
        "WHERE numero = %s", (numero,))
    row = cur.fetchone()
    if not row:
        return None
    row = dict(row)
    emitido = row.get("emitido_em")
    nivel = row.get("nivel_confianca")
    return {
        "autentico": True,
        "numero_relatorio": row["numero"],
        "empresa_mascarada": mascarar_nome(row.get("empresa_nome")),
        "nivel_confianca": nivel,
        "nivel_rotulo": (nivel.capitalize() if nivel else None),
        "fonte": row.get("fonte"),
        "emitido_em": (emitido.isoformat()
                       if hasattr(emitido, "isoformat")
                       else emitido),
    }
