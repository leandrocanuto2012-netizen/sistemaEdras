"""APIE — Análise do Perfil do Investidor Empresário.

Questionário respondido pelo próprio cliente/ADM no EDRAS 360°
(todos os segmentos e PF quando aplicável). O perfil NUNCA é
inventado a partir de venda/estoque do espelho ERP: sem resposta,
o diagnóstico fica incompleto/aguardando APIE, sem recomendação de
investimento e sem rating. Validade de 2 anos; vencido pede
revisão sem apagar o histórico.
"""
import datetime
import json

NOME = "APIE — Análise do Perfil do Investidor Empresário"
VERSAO = "2026-12-24.1"
VALIDADE_MESES = 24

# Cada pergunta: id, texto, opções (valor, rótulo, pontos 0..3).
# Pontos medem apetite a risco/crescimento; perguntas de proteção
# (liquidez, endividamento, dependência) pontuam ao contrário de
# propósito: quem precisa do dinheiro já não pode ser arrojado.
PERGUNTAS = [
    {"id": "objetivo", "texto": "Qual é o objetivo principal do dinheiro da empresa/patrimônio?",
     "opcoes": [("preservar", "Preservar e ter segurança", 0),
                ("renda", "Gerar renda/reserva com estabilidade", 1),
                ("crescer", "Crescer patrimônio/negócio no médio prazo", 2),
                ("expandir", "Expandir forte, mesmo com risco maior", 3)]},
    {"id": "horizonte", "texto": "Por quanto tempo esse dinheiro pode ficar aplicado/investido no negócio?",
     "opcoes": [("ate_6m", "Até 6 meses", 0), ("6m_2a", "De 6 meses a 2 anos", 1),
                ("2a_5a", "De 2 a 5 anos", 2), ("mais_5a", "Mais de 5 anos", 3)]},
    {"id": "tolerancia_perda", "texto": "Se o valor caísse temporariamente, qual perda você suportaria sem mudar de plano?",
     "opcoes": [("nenhuma", "Nenhuma perda", 0), ("ate_5", "Até 5%", 1),
                ("ate_15", "Até 15%", 2), ("mais_15", "Mais de 15%, pensando no longo prazo", 3)]},
    {"id": "liquidez", "texto": "Quanto você pode precisar resgatar de repente (emergência, folha, fornecedor)?",
     "opcoes": [("quase_tudo", "Quase tudo, a qualquer momento", 0),
                ("metade", "Até metade", 1), ("pouco", "Pouco, tenho caixa separado", 2),
                ("nada", "Nada: reserva de emergência já está separada", 3)]},
    {"id": "conhecimento", "texto": "Seu conhecimento/experiência com investimentos e finanças do negócio:",
     "opcoes": [("iniciante", "Iniciante, prefiro o simples e seguro", 0),
                ("basico", "Básico: poupança, CDB, fundos simples", 1),
                ("intermediario", "Intermediário: já investi e acompanho", 2),
                ("avancado", "Avançado: renda variável, crédito e alavancagem", 3)]},
    {"id": "renda_patrimonio", "texto": "Que parte da sua renda/patrimônio está comprometida com despesas fixas?",
     "opcoes": [("quase_tudo", "Quase tudo", 0), ("mais_metade", "Mais da metade", 1),
                ("menos_metade", "Menos da metade", 2), ("pouco", "Pouco, sobra todo mês", 3)]},
    {"id": "endividamento", "texto": "Como está o endividamento hoje (empresa e pessoal)?",
     "opcoes": [("alto", "Alto, com atraso/negociação", 0),
                ("moderado", "Moderado, pagando em dia", 1),
                ("baixo", "Baixo e controlado", 2),
                ("sem_divida", "Sem dívida relevante", 3)]},
    {"id": "dependencia_negocio", "texto": "Quanto sua renda depende só deste negócio?",
     "opcoes": [("total", "Totalmente: é minha única renda", 0),
                ("maior_parte", "Maior parte", 1),
                ("parcial", "Parcial: tenho outras fontes", 2),
                ("diversificada", "Diversificada: negócio é uma das fontes", 3)]},
    {"id": "apetite_crescimento", "texto": "Apetite a crescimento/alavancagem (crédito, sócios, expansão):",
     "opcoes": [("nenhum", "Nenhum: crescer só com caixa próprio", 0),
                ("cauteloso", "Cauteloso: crédito só com folga comprovada", 1),
                ("moderado", "Moderado: alavancar com plano e margem", 2),
                ("alto", "Alto: expandir rápido mesmo assumindo risco", 3)]},
    {"id": "sucessao_planejamento", "texto": "Sucessão e planejamento (herdeiros, sócios, aposentadoria, proteção):",
     "opcoes": [("nao_pensei", "Ainda não pensei nisso", 0),
                ("preocupado", "Preocupa, mas sem plano", 1),
                ("em_andamento", "Plano em andamento", 2),
                ("organizado", "Organizado e revisado", 3)]},
]
_IDS = {p["id"]: {o[0]: o for o in p["opcoes"]} for p in PERGUNTAS}

DDL = """
CREATE TABLE IF NOT EXISTS public.apie_perfis (
    id BIGSERIAL PRIMARY KEY,
    escopo_tipo TEXT NOT NULL,
    escopo_id TEXT NOT NULL,
    empresa_id TEXT,
    cliente_id BIGINT,
    respondido_por TEXT,
    respostas JSONB NOT NULL,
    pontuacao NUMERIC(5,2) NOT NULL,
    perfil TEXT NOT NULL,
    leitura_empresario TEXT NOT NULL,
    versao TEXT NOT NULL,
    respondido_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    valido_ate TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_apie_perfis_escopo
    ON public.apie_perfis (escopo_tipo, escopo_id, respondido_em DESC);
"""


def questionario_publico():
    return {
        "nome": NOME, "versao": VERSAO,
        "validade_meses": VALIDADE_MESES,
        "perguntas": [
            {"id": p["id"], "texto": p["texto"],
             "opcoes": [{"valor": v, "rotulo": r}
                        for v, r, _ in p["opcoes"]]}
            for p in PERGUNTAS],
    }


def validar_respostas(respostas):
    """(respostas_limpas, erro) — todas as perguntas, só valores do
    questionário; campo extra é descartado, nada é chutado."""
    if not isinstance(respostas, dict) or not respostas:
        return None, "Responda o questionário da APIE."
    limpas = {}
    for pergunta in PERGUNTAS:
        valor = respostas.get(pergunta["id"])
        if valor not in _IDS[pergunta["id"]]:
            return None, ("Resposta faltando ou inválida na pergunta: "
                          + pergunta["texto"])
        limpas[pergunta["id"]] = valor
    return limpas, None


def classificar(respostas):
    """Pontuação 0..100, perfil e leitura empresário, transparentes."""
    pontos = sum(_IDS[pid][valor][2] for pid, valor in respostas.items())
    maximo = 3 * len(PERGUNTAS)
    pontuacao = round(pontos / maximo * 100, 2)
    if pontuacao < 40:
        perfil = "CONSERVADOR"
    elif pontuacao < 70:
        perfil = "MODERADO"
    else:
        perfil = "ARROJADO"
    # Trava de proteção: liquidez imediata, dívida alta ou perda
    # zero derrubam para conservador mesmo com apetite alto —
    # diagnóstico não recomenda risco que o caixa não aguenta.
    travas = []
    if respostas.get("tolerancia_perda") == "nenhuma":
        travas.append("tolerância a perda zero")
    if respostas.get("liquidez") == "quase_tudo":
        travas.append("necessidade de liquidez imediata")
    if respostas.get("endividamento") == "alto":
        travas.append("endividamento alto")
    if travas and perfil != "CONSERVADOR":
        perfil = "CONSERVADOR"
    rotulos = {"CONSERVADOR": "Conservador", "MODERADO": "Moderado",
               "ARROJADO": "Arrojado"}
    leitura = (
        f"Perfil {rotulos[perfil].lower()} ({pontuacao:.0f}/100): "
        + {
            "CONSERVADOR": "prioridade é preservar caixa, liquidez e "
                           "pagar em dia; crescimento só com folga "
                           "comprovada e sem alavancagem pesada.",
            "MODERADO": "equilíbrio entre segurança e crescimento; "
                        "alavancagem e investimento com plano, "
                        "margem e reserva separados.",
            "ARROJADO": "apetite a crescimento e risco maior, com "
                        "horizonte longo; ainda assim com reserva e "
                        "limites de perda definidos.",
        }[perfil])
    if travas:
        leitura += (" Trava de proteção aplicada: "
                    + ", ".join(travas) + ".")
    if respostas.get("sucessao_planejamento") in ("nao_pensei",
                                                  "preocupado"):
        leitura += (" Sucessão/planejamento ainda sem plano: entra "
                    "como pendência no diagnóstico.")
    return {"pontuacao": pontuacao, "perfil": perfil,
            "rotulo": rotulos[perfil], "leitura_empresario": leitura,
            "travas_protecao": travas}


def _iso(valor):
    if valor is None:
        return None
    if isinstance(valor, (datetime.datetime, datetime.date)):
        return valor.isoformat()
    return str(valor)


def _publico(row, agora=None):
    if not row:
        return {
            "nome": NOME, "respondido": False, "vigente": False,
            "status": "aguardando_apie",
            "mensagem": ("APIE — Análise do Perfil do Investidor "
                         "Empresário ainda não respondida. Sem o "
                         "perfil, o diagnóstico fica incompleto: "
                         "sem recomendação de investimento e sem "
                         "rating. Responda na Minha visão 360°."),
            "caminho": "Minha visão 360° → APIE → Responder",
        }
    agora = agora or datetime.datetime.now(datetime.timezone.utc)
    valido_ate = row.get("valido_ate")
    if isinstance(valido_ate, str):
        try:
            valido_ate = datetime.datetime.fromisoformat(
                valido_ate.replace("Z", "+00:00"))
        except ValueError:
            valido_ate = None
    if valido_ate is not None and valido_ate.tzinfo is None:
        valido_ate = valido_ate.replace(tzinfo=datetime.timezone.utc)
    vigente = bool(valido_ate and valido_ate >= agora)
    respostas = row.get("respostas") or {}
    if isinstance(respostas, str):
        try:
            respostas = json.loads(respostas)
        except ValueError:
            respostas = {}
    return {
        "nome": NOME, "respondido": True, "vigente": vigente,
        "status": "vigente" if vigente else "vencido",
        "perfil": row.get("perfil"),
        "rotulo": (row.get("perfil") or "").capitalize() or None,
        "pontuacao": float(row["pontuacao"])
        if row.get("pontuacao") is not None else None,
        "leitura_empresario": row.get("leitura_empresario"),
        "respostas": respostas,
        "versao": row.get("versao"),
        "respondido_em": _iso(row.get("respondido_em")),
        "valido_ate": _iso(row.get("valido_ate")),
        "mensagem": (None if vigente else
                     "APIE vencida: revise o perfil para o "
                     "diagnóstico voltar a ficar completo. O "
                     "histórico anterior foi mantido."),
        "caminho": "Minha visão 360° → APIE → Revisar",
    }


def garantir_tabela(cur):
    cur.execute("/*apie:ddl*/ " + DDL)


def perfil_atual(cur, escopo_tipo, escopo_id):
    garantir_tabela(cur)
    cur.execute(
        "/*apie:atual*/ SELECT * FROM public.apie_perfis "
        "WHERE escopo_tipo=%s AND escopo_id=%s "
        "ORDER BY respondido_em DESC, id DESC LIMIT 1",
        (escopo_tipo, str(escopo_id)))
    row = cur.fetchone()
    return _publico(dict(row) if row else None)


def historico(cur, escopo_tipo, escopo_id, limite=20):
    garantir_tabela(cur)
    cur.execute(
        "/*apie:historico*/ SELECT * FROM public.apie_perfis "
        "WHERE escopo_tipo=%s AND escopo_id=%s "
        "ORDER BY respondido_em DESC, id DESC LIMIT %s",
        (escopo_tipo, str(escopo_id), int(limite)))
    return [_publico(dict(r)) for r in cur.fetchall()]


def salvar_perfil(cur, escopo_tipo, escopo_id, empresa_id, cliente_id,
                  respondido_por, respostas):
    """Nova resposta entra como novo registro; histórico nunca apaga."""
    resultado = classificar(respostas)
    agora = datetime.datetime.now(datetime.timezone.utc)
    # Validade de 2 anos corridos (mesmo dia, dois anos depois).
    try:
        valido_ate = agora.replace(year=agora.year + 2)
    except ValueError:  # 29/02
        valido_ate = agora.replace(year=agora.year + 2, day=28)
    garantir_tabela(cur)
    cur.execute(
        "/*apie:salvar*/ INSERT INTO public.apie_perfis "
        "(escopo_tipo, escopo_id, empresa_id, cliente_id, "
        "respondido_por, respostas, pontuacao, perfil, "
        "leitura_empresario, versao, respondido_em, valido_ate) "
        "VALUES (%s,%s,%s,%s,%s,%s::jsonb,%s,%s,%s,%s,%s,%s) "
        "RETURNING *",
        (escopo_tipo, str(escopo_id),
         str(empresa_id) if empresa_id else None, cliente_id,
         respondido_por, json.dumps(respostas, ensure_ascii=False),
         resultado["pontuacao"], resultado["perfil"],
         resultado["leitura_empresario"], VERSAO, agora, valido_ate))
    row = cur.fetchone()
    return _publico(dict(row) if row else None)


def item_considerado(apie):
    """Item para 'itens levados em consideração' do diagnóstico."""
    if apie and apie.get("vigente"):
        return {
            "item": NOME, "considerado": True,
            "fonte": "Questionário respondido pelo cliente no EDRAS",
            "valor": apie.get("rotulo"),
            "efeito": ("Perfil "
                       + str(apie.get("rotulo") or "").lower()
                       + " considerado no diagnóstico, no rating e "
                         "nas recomendações. Respondido em "
                       + str(apie.get("respondido_em") or "—")[:10]
                       + ", válido até "
                       + str(apie.get("valido_ate") or "—")[:10] + "."),
        }
    vencido = bool(apie and apie.get("respondido"))
    return {
        "item": NOME, "considerado": False, "fonte": None,
        "valor": None,
        "efeito": ("APIE vencida: diagnóstico incompleto até a "
                   "revisão do perfil." if vencido else
                   "Não tem: APIE ainda não respondida — diagnóstico "
                   "incompleto, sem recomendação de investimento e "
                   "sem rating."),
    }
