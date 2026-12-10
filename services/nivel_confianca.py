"""Nível de Confiança EDRAS 360° — Bronze / Prata / Ouro.

Decisão LEANDRO1 (2026-12-10): os nomes são Bronze / Prata / Ouro — nunca
Baixo / Médio / Alto — para ninguém se sentir "menos" por estar no nível
mais baixo.

Regras (especificação em
``goals/edras-client-registration-and-planning-areas/files/nivel-confianca-bronze-prata-ouro.md``):

- **Bronze:** cliente cadastrou pouco ou nada — nenhum dado conectado
  (sem Open Finance, sem Imposto de Renda, sem corretoras).
- **Prata:** Open Finance conectado em alguns bancos.
- **Ouro:** Open Finance + Imposto de Renda + corretoras + relatórios da
  empresa — visão completa do cliente.

O nível é **calculado a partir dos dados conectados, nunca escolhido
manualmente**. Sem dados, é Bronze. Nada aqui inventa dados: cada fonte
só conta quando existe registro real no Supabase.

Sinais usados (todos defensivos — a tabela pode não existir):
- Open Finance: linhas em ``public.open_finance_contas`` (uma por conta
  conectada); ``bancos`` = nº de instituições distintas.
- Imposto de Renda: documento do tipo ``IRPF`` em
  ``public.cliente_documentos`` (o cadastro do cliente permite anexar a
  declaração; não há tabela própria de IRPF).
- Corretoras: investimentos com instituição informada em
  ``public.cliente_investimentos`` (a instituição é a corretora/banco
  onde o investimento está; ``instituicao`` é o campo do cadastro).
- Relatórios da empresa: lançamentos em ``public.lancamentos_contabeis``
  no período do relatório.

Escada (ancorada no Open Finance, que é a base da visão conectada):
- OURO = Open Finance + IR + corretoras + relatórios (os 4).
- PRATA = Open Finance conectado (ainda que faltem as outras fontes).
- BRONZE = sem Open Finance conectado.

O ``numero_conta`` do cliente (usado pelo banco parceiro na consulta) é
o identificador da conta dele no EDRAS — o ``empresa_id`` — nunca um
número inventado. Ver ``GET /api/parceiro/cliente/<numero>`` em
``routes/routes_consultoria.py``.
"""

NIVEIS = ("BRONZE", "PRATA", "OURO")

# Rótulo de exibição (sem "baixo/médio/alto").
ROTULOS = {
    "BRONZE": "Bronze",
    "PRATA": "Prata",
    "OURO": "Ouro",
}

# Cores do selo (Bronze / Prata / Ouro) — usadas pelo front.
CORES = {
    "BRONZE": "#cd7f32",
    "PRATA": "#8a94a6",
    "OURO": "#d4af37",
}


def _tabela_existe(cur, nome):
    cur.execute("SELECT to_regclass(%s) AS reg", (f"public.{nome}",))
    return bool(cur.fetchone()["reg"])


def _fontes_conectadas(cur, empresa_id, data_inicio=None, data_fim=None):
    """Sinais reais de dados conectados de uma empresa.

    Retorna {"open_finance": {"conectado", "bancos", "instituicoes"},
    "imposto_renda": {"conectado"}, "corretoras": {"conectado",
    "instituicoes"}, "relatorios_empresa": {"conectado"}}. Sem a tabela,
    a fonte volta desconectada — nunca inventada.
    """
    fontes = {
        "open_finance": {"conectado": False, "bancos": 0, "instituicoes": []},
        "imposto_renda": {"conectado": False},
        "corretoras": {"conectado": False, "instituicoes": []},
        "relatorios_empresa": {"conectado": False},
    }

    if _tabela_existe(cur, "open_finance_contas"):
        cur.execute(
            """
            SELECT DISTINCT instituicao FROM public.open_finance_contas
            WHERE empresa_id::text = %s
              AND instituicao IS NOT NULL AND instituicao <> ''
            """,
            (str(empresa_id),),
        )
        insts = sorted({(r["instituicao"] or "").strip() for r in cur.fetchall()} - {""})
        # Conta também o caso de linhas sem instituição nomeada.
        cur.execute(
            "SELECT COUNT(*) AS n FROM public.open_finance_contas "
            "WHERE empresa_id::text = %s",
            (str(empresa_id),),
        )
        total = int(cur.fetchone()["n"] or 0)
        fontes["open_finance"] = {
            "conectado": total > 0,
            "bancos": len(insts) if insts else (1 if total > 0 else 0),
            "instituicoes": insts,
        }

    if _tabela_existe(cur, "cliente_documentos"):
        cur.execute(
            """
            SELECT 1 FROM public.cliente_documentos
            WHERE empresa_id::text = %s AND tipo_documento = 'IRPF'
            LIMIT 1
            """,
            (str(empresa_id),),
        )
        fontes["imposto_renda"]["conectado"] = cur.fetchone() is not None

    if _tabela_existe(cur, "cliente_investimentos"):
        cur.execute(
            """
            SELECT DISTINCT instituicao FROM public.cliente_investimentos
            WHERE empresa_id::text = %s
              AND instituicao IS NOT NULL AND instituicao <> ''
            """,
            (str(empresa_id),),
        )
        insts = sorted({(r["instituicao"] or "").strip() for r in cur.fetchall()} - {""})
        fontes["corretoras"] = {
            "conectado": len(insts) > 0,
            "instituicoes": insts,
        }

    if _tabela_existe(cur, "lancamentos_contabeis"):
        if data_inicio and data_fim:
            cur.execute(
                """
                SELECT 1 FROM public.lancamentos_contabeis
                WHERE empresa_id::text = %s
                  AND data_lancamento >= %s::date
                  AND data_lancamento <= %s::date
                LIMIT 1
                """,
                (str(empresa_id), data_inicio, data_fim),
            )
        else:
            cur.execute(
                "SELECT 1 FROM public.lancamentos_contabeis "
                "WHERE empresa_id::text = %s LIMIT 1",
                (str(empresa_id),),
            )
        fontes["relatorios_empresa"]["conectado"] = cur.fetchone() is not None

    return fontes


def calcular_nivel_confianca(cur, empresa_id, data_inicio=None, data_fim=None):
    """Calcula o Nível de Confiança de uma empresa a partir dos dados.

    Retorna {"nivel", "rotulo", "cor", "fontes", "o_que_falta"}.
    "o_que_falta" lista o que falta para subir de nível (nomes das fontes),
    para o front mostrar o próximo passo — sem inventar dados.
    """
    fontes = _fontes_conectadas(cur, empresa_id, data_inicio, data_fim)
    tem_of = fontes["open_finance"]["conectado"]
    tem_ir = fontes["imposto_renda"]["conectado"]
    tem_corr = fontes["corretoras"]["conectado"]
    tem_rel = fontes["relatorios_empresa"]["conectado"]

    if tem_of and tem_ir and tem_corr and tem_rel:
        nivel = "OURO"
        falta = []
    elif tem_of:
        nivel = "PRATA"
        falta = [
            nome
            for nome, tem in (
                ("Imposto de Renda", tem_ir),
                ("Corretoras", tem_corr),
                ("Relatórios da empresa", tem_rel),
            )
            if not tem
        ]
    else:
        nivel = "BRONZE"
        falta = ["Open Finance"]
        if not tem_ir:
            falta.append("Imposto de Renda")
        if not tem_corr:
            falta.append("Corretoras")
        if not tem_rel:
            falta.append("Relatórios da empresa")

    return {
        "nivel": nivel,
        "rotulo": ROTULOS[nivel],
        "cor": CORES[nivel],
        "fontes": fontes,
        "o_que_falta": falta,
    }
