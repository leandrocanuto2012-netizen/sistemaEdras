import hashlib
import hmac
import os
import re
from functools import wraps
from datetime import datetime, timezone
from flask import Blueprint, request, jsonify, current_app
import psycopg
from psycopg.rows import dict_row

from services.nivel_confianca import calcular_nivel_confianca
from services.reforma_tributaria import resolver_setor

consultoria_bp = Blueprint("consultoria", __name__)


def get_db():
    db_url = os.getenv("DATABASE_URL", "")
    if db_url.startswith("postgres://"):
        db_url = db_url.replace("postgres://", "postgresql://", 1)
    if not db_url:
        raise RuntimeError("DATABASE_URL não configurada.")
    return psycopg.connect(db_url, row_factory=dict_row)


def login_required_api(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        auth_fn = current_app.config.get("LOGIN_REQUIRED_API")
        if auth_fn:
            return auth_fn(fn)(*args, **kwargs)
        return fn(*args, **kwargs)
    return wrapper


def admin_required_api(fn):
    """Só ADM (papel real do banco). Sem ele, cai para login comum."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        auth_fn = current_app.config.get("ADMIN_REQUIRED_API")
        if auth_fn:
            return auth_fn(fn)(*args, **kwargs)
        return login_required_api(fn)(*args, **kwargs)
    return wrapper


def _num(v, padrao=0.0):
    """float() seguro: aceita "8,5", "R$ 1.234,56", None e "" sem 500."""
    try:
        if v is None or v == "":
            return padrao
        if isinstance(v, str):
            v = v.replace("R$", "").replace("%", "").strip()
            # Milhar com ponto + decimal com vírgula ("1.234,56").
            if "," in v and "." in v:
                v = v.replace(".", "").replace(",", ".")
            elif "," in v:
                v = v.replace(",", ".")
        return float(v)
    except (TypeError, ValueError):
        return padrao


def _coluna_existe(cur, tabela, coluna):
    cur.execute(
        "SELECT 1 FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = %s AND column_name = %s",
        (tabela, coluna),
    )
    return cur.fetchone() is not None


def _iso_cadastro_empresa(emp):
    """Data/hora real do cadastro da empresa (ISO), sem inventar.

    A coluna varia conforme a migração aplicada: ``created_at``
    (sql/03, timestamptz), ``criado_em`` ou ``criada_em`` (modelo).
    Valor sem fuso é tratado como UTC (default ``datetime.utcnow``);
    a tela converte para America/Sao_Paulo. Sem valor: None -> "—".
    """
    valor = None
    for chave in ("created_at", "criado_em", "criada_em"):
        if emp.get(chave):
            valor = emp[chave]
            break
    if not valor:
        return None
    if hasattr(valor, "isoformat"):
        if getattr(valor, "tzinfo", None) is None:
            valor = valor.replace(tzinfo=timezone.utc)
        return valor.isoformat()
    return str(valor)


def _data_valida(texto):
    try:
        datetime.strptime(texto, "%Y-%m-%d")
        return True
    except (TypeError, ValueError):
        return False


def _resolver_empresa_id(cur):
    """Empresa SEMPRE da sessão do usuário logado.

    ADM (SUPERADMIN/CONSULTOR) pode pedir outra empresa explicitamente
    (query/body) para atender um cliente; cliente nunca vê outra empresa.
    Sessões antigas sem empresa_id caem no legado (primeira empresa).
    """
    ctx = getattr(request, "usuario_ctx", None) or {}
    role = (ctx.get("role") or "").upper()
    emp_id = request.args.get("empresa_id")
    if not emp_id and request.is_json:
        body = request.get_json(silent=True) or {}
        emp_id = body.get("empresa_id")

    if emp_id and role in ("ADMIN", "SUPERADMIN", "CONSULTOR"):
        return str(emp_id)

    if ctx.get("empresa_id"):
        return str(ctx["empresa_id"])

    cur.execute("SELECT to_regclass('public.empresas') AS exists")
    if cur.fetchone()["exists"]:
        cur.execute("SELECT id FROM public.empresas ORDER BY created_at ASC LIMIT 1")
        row = cur.fetchone()
        if row:
            return str(row["id"])

    return os.getenv("DEFAULT_EMPRESA_ID", "00000000-0000-0000-0000-000000000001")


# ============================================================================
# MOTOR DE INTELIGÊNCIA EMPRESARIAL 360° (EDRAS BRAIN + ERP + e-CAC + OF)
# ============================================================================
class DiagnosticoEngine:
    def __init__(self, conn, empresa_id: str, data_inicio: str, data_fim: str):
        self.conn = conn
        self.empresa_id = empresa_id
        self.data_inicio = data_inicio
        self.data_fim = data_fim

    def _tabela_existe(self, cur, nome_tabela: str) -> bool:
        cur.execute("SELECT to_regclass(%s) AS reg", (f"public.{nome_tabela}",))
        return bool(cur.fetchone()["reg"])

    def coletar_metricas_reais(self, cur) -> dict:
        # Valores iniciais são DEMONSTRAÇÃO (empresa sem dados lançados).
        # self.fontes_dados diz quais fontes tinham dados reais; o front
        # mostra o aviso "dados de demonstração" quando nenhuma tem.
        self.fontes_dados = {
            "lancamentos_contabeis": False,
            "ecac": False,
            "open_finance": False,
        }
        self.empresa_info = {
            "id": self.empresa_id,
            "nome": None,
            "cnpj": None,
            "setor": None,
            "cadastrada_em": None,
        }
        metricas = {
            "receita_bruta": 85000.00,
            "custos_variaveis": 44200.00,
            "despesas_fixas": 21250.00,
            "estoque_valor": 38000.00,
            "leads_totais": 120,
            "vendas_fechadas": 28,
            "aliquota_ecac": 8.5,
            "parcelamento_ecac": 1250.0,
            "status_cnd": "REGULAR",
            "debitos_ecac": 0.0,
            "saldo_open_finance": 42800.0,
            "limite_open_finance": 150000.0,
            "cet_medio_of": 1.89,
            "setor_codigo": "SEM_SETOR",  # neutro: sem setor nunca vira açougue
            "porte": "ME",
        }

        # Setor: segmento ERP/setor gravado é resolvido pelo mapa
        # 17->20; sem setor, desconhecido ou sem equivalente = SEM_SETOR
        # neutro com aviso (benchmark ausente), nunca ALIM_ASSADOS.
        self.setor_resolvido = resolver_setor(None)
        if self._tabela_existe(cur, "empresas"):
            cur.execute("SELECT * FROM public.empresas WHERE id::text = %s LIMIT 1", (self.empresa_id,))
            emp = cur.fetchone()
            if emp:
                self.setor_resolvido = resolver_setor(emp.get("setor_codigo"))
                metricas["setor_codigo"] = self.setor_resolvido["setor_codigo"]
                metricas["porte"] = emp.get("porte") or metricas["porte"]
                self.empresa_info = {
                    "id": self.empresa_id,
                    "nome": emp.get("nome") or emp.get("razao_social"),
                    "cnpj": emp.get("cnpj"),
                    "setor": self.setor_resolvido["setor_codigo"],
                    "setor_definido": self.setor_resolvido["setor_definido"],
                    "benchmark_disponivel": self.setor_resolvido["benchmark_disponivel"],
                    "aviso_setor": self.setor_resolvido["aviso"],
                    "cadastrada_em": _iso_cadastro_empresa(emp),
                }

        if (self._tabela_existe(cur, "lancamentos_contabeis")
                and _coluna_existe(cur, "lancamentos_contabeis", "tipo")
                and _coluna_existe(cur, "lancamentos_contabeis", "valor")
                and _coluna_existe(cur, "lancamentos_contabeis",
                                   "data_lancamento")):
            # Tabela sem as colunas tipo/valor (schema antigo do modelo)
            # nao derruba o resumo com 500: a fonte fica como sem dados
            # e o aviso de demonstracao aparece, como nas outras fontes.
            cur.execute("""
                SELECT
                    COALESCE(SUM(CASE WHEN tipo IN ('RECEITA', 'CREDITO') THEN valor ELSE 0 END), 0) AS receitas,
                    COALESCE(SUM(CASE WHEN tipo IN ('DESPESA', 'DEBITO', 'CUSTO') THEN valor ELSE 0 END), 0) AS despesas
                FROM public.lancamentos_contabeis
                WHERE empresa_id::text = %s
                  AND data_lancamento >= %s::date
                  AND data_lancamento <= %s::date
            """, (self.empresa_id, self.data_inicio, self.data_fim))
            row = cur.fetchone()
            if row and _num(row["receitas"]) > 0:
                self.fontes_dados["lancamentos_contabeis"] = True
                metricas["receita_bruta"] = _num(row["receitas"])
                desp = _num(row["despesas"])
                metricas["custos_variaveis"] = round(desp * 0.65, 2)
                metricas["despesas_fixas"] = round(desp * 0.35, 2)

        if self._tabela_existe(cur, "ecac_situacao_fiscal"):
            ordem = ("ORDER BY importado_em DESC"
                     if _coluna_existe(cur, "ecac_situacao_fiscal",
                                       "importado_em") else "")
            cur.execute(f"""
                SELECT * FROM public.ecac_situacao_fiscal
                WHERE empresa_id::text = %s
                {ordem} LIMIT 1
            """, (self.empresa_id,))
            ecac = cur.fetchone()
            if ecac:
                self.fontes_dados["ecac"] = True
                metricas["aliquota_ecac"] = _num(ecac.get("aliquota_efetiva_pct"), 8.5)
                metricas["parcelamento_ecac"] = _num(ecac.get("parcela_mensal_tributos"))
                metricas["status_cnd"] = ecac.get("status_cnd") or "REGULAR"
                metricas["debitos_ecac"] = _num(ecac.get("total_debitos_abertos"))

        if (self._tabela_existe(cur, "open_finance_contas")
                and _coluna_existe(cur, "open_finance_contas",
                                   "saldo_disponivel")
                and _coluna_existe(cur, "open_finance_contas",
                                   "limite_credito_total")
                and _coluna_existe(cur, "open_finance_contas",
                                   "taxa_juros_media_am")):
            cur.execute("""
                SELECT
                    COALESCE(SUM(saldo_disponivel), 0) AS saldo,
                    COALESCE(SUM(limite_credito_total), 0) AS limite,
                    COALESCE(AVG(NULLIF(taxa_juros_media_am, 0)), 1.89) AS cet
                FROM public.open_finance_contas
                WHERE empresa_id::text = %s
            """, (self.empresa_id,))
            of = cur.fetchone()
            if of and _num(of["saldo"]) > 0:
                self.fontes_dados["open_finance"] = True
                metricas["saldo_open_finance"] = _num(of["saldo"])
                metricas["limite_open_finance"] = _num(of["limite"])
                metricas["cet_medio_of"] = round(_num(of["cet"], 1.89), 2)

        rec = metricas["receita_bruta"]
        cmv = metricas["custos_variaveis"]
        fixo = metricas["despesas_fixas"]
        impostos = rec * (metricas["aliquota_ecac"] / 100.0)
        lucro_liq = rec - cmv - fixo - impostos - metricas["parcelamento_ecac"]

        metricas["margem_bruta"] = round(((rec - cmv) / rec) * 100, 2) if rec > 0 else 0
        metricas["margem_operacional"] = round(((rec - cmv - fixo) / rec) * 100, 2) if rec > 0 else 0
        metricas["margem_liquida"] = round((lucro_liq / rec) * 100, 2) if rec > 0 else 0
        metricas["lucro_liquido"] = round(lucro_liq, 2)
        metricas["taxa_conversao"] = round((metricas["vendas_fechadas"] / metricas["leads_totais"]) * 100, 2)
        metricas["cobertura_dias"] = round((metricas["estoque_valor"] / (cmv / 30.0)), 1) if cmv > 0 else 30.0
        return metricas

    def executar_diagnostico_360(self) -> dict:
        with self.conn.cursor() as cur:
            m = self.coletar_metricas_reais(cur)
            # Nível de Confiança (Bronze / Prata / Ouro), calculado dos
            # dados conectados — nunca manual; sem dados, é Bronze. Uma
            # falha aqui não derruba o relatório: cai para Bronze.
            try:
                nivel_confianca = calcular_nivel_confianca(
                    cur, self.empresa_id, self.data_inicio, self.data_fim
                )
            except Exception:
                nivel_confianca = {
                    "nivel": "BRONZE",
                    "rotulo": "Bronze",
                    "cor": "#cd7f32",
                    "fontes": {
                        "open_finance": {"conectado": False, "bancos": 0, "instituicoes": []},
                        "imposto_renda": {"conectado": False},
                        "corretoras": {"conectado": False, "instituicoes": []},
                        "relatorios_empresa": {"conectado": False},
                    },
                    "o_que_falta": [
                        "Open Finance", "Imposto de Renda",
                        "Corretoras", "Relatórios da empresa",
                    ],
                }
            problemas = []
            penalidade_total = 0.0

            if self._tabela_existe(cur, "regras_diagnostico"):
                # A tabela frameworks_estrategicos pode não existir (nunca
                # houve migração dela): sem a proteção to_regclass, o
                # LEFT JOIN derrubava o resumo-360 com 500. Sem ela, o
                # nome do framework fica vazio e usa-se o código da regra.
                tem_frameworks = self._tabela_existe(cur, "frameworks_estrategicos")
                tem_ativa = _coluna_existe(cur, "regras_diagnostico", "ativa")
                if tem_frameworks:
                    sql_regras = """
                        SELECT r.*, f.nome AS framework_nome
                        FROM public.regras_diagnostico r
                        LEFT JOIN public.frameworks_estrategicos f ON f.codigo = r.framework_codigo
                    """
                else:
                    sql_regras = """
                        SELECT r.*, NULL AS framework_nome
                        FROM public.regras_diagnostico r
                    """
                if tem_ativa:
                    sql_regras += " WHERE r.ativa = TRUE"
                sql_regras += " ORDER BY r.peso_penalidade DESC LIMIT 30"
                cur.execute(sql_regras)
                regras = cur.fetchall()

                for r in regras:
                    cod = r["codigo"]
                    disparou = False
                    if cod == "REG-FIN-01" and m["margem_bruta"] < 35.0:
                        disparou = True
                    elif cod == "REG-FIN-03" and m["margem_liquida"] < 12.0:
                        disparou = True
                    elif cod == "REG-EST-01" and m["cobertura_dias"] > 32.0:
                        disparou = True
                    elif cod == "REG-COM-02" and m["taxa_conversao"] < 20.0:
                        disparou = True

                    if disparou:
                        penalidade_total += _num(r["peso_penalidade"], 8.0) * 0.45
                        problemas.append({
                            "codigo": cod,
                            "pilar": r["pilar"],
                            "severidade": r["severidade"],
                            "titulo": r["titulo_alerta"],
                            "descricao": r["diagnostico_tecnico"],
                            "acao": r["acao_imediata_sugerida"],
                            "framework": r.get("framework_nome") or r.get("framework_codigo"),
                            "prazo": "15 a 30 dias",
                        })

            if m["status_cnd"] != "REGULAR" or m["debitos_ecac"] > 0:
                penalidade_total += 12.0
                problemas.append({
                    "codigo": "REG-ECAC-01",
                    "pilar": "FISCAL / e-CAC",
                    "severidade": "CRITICA",
                    "titulo": f"Pendência Fiscal Detectada no e-CAC (CND: {m['status_cnd']})",
                    "descricao": f"Débitos abertos de R$ {m['debitos_ecac']:,.2f} bloqueiam certidão negativa e linhas bancárias baratas.",
                    "acao": "Emitir guia de regularização ou aderir a transação/parcelamento simplificado no portal e-CAC.",
                    "prazo": "Imediato (48h)",
                })

            if m["cet_medio_of"] > 1.65:
                penalidade_total += 6.0
                problemas.append({
                    "codigo": "REG-OF-01",
                    "pilar": "OPEN FINANCE",
                    "severidade": "ALTA",
                    "titulo": f"Custo Médio de Crédito ({m['cet_medio_of']}% a.m.) Acima do Benchmark",
                    "descricao": "Linhas de giro de curto prazo identificadas via Open Finance estão comprimindo o lucro líquido.",
                    "acao": "Consolidar passivos caros em linha estruturada com garantia real ou antecipação seletiva.",
                    "prazo": "15 dias",
                })

            problemas.append({
                "codigo": "REG-MP-MACRO",
                "pilar": "GOVERNANÇA",
                "severidade": "OPORTUNIDADE",
                "titulo": "Otimização de Checkout + Alocação Real × Dólar × Ouro",
                "descricao": "Migração de 25% do crédito para Pix (0,49%) e remuneração do saldo consolidado em 105% CDI.",
                "acao": "Ativar desconto dinâmico no Pix e segregar reserva trimestral conforme Objetivo Estratégico.",
                "prazo": "Imediato",
            })

            score_geral = round(max(35.0, min(98.0, 92.0 - penalidade_total)), 1)
            scores_pilares = [
                round(min(98, max(40, 65 + m["margem_liquida"] * 1.1)), 1),
                round(min(98, max(45, 55 + m["taxa_conversao"] * 1.2)), 1),
                round(min(98, max(45, 95 - max(0, m["cobertura_dias"] - 20))), 1),
                79.0,
                88.0 if m["status_cnd"] == "REGULAR" else 52.0,
            ]

            return {
                "ok": True,
                "empresa_id": self.empresa_id,
                "empresa": getattr(self, "empresa_info", None),
                "setor_codigo": m["setor_codigo"],
                "setor_definido": getattr(self, "setor_resolvido", {}).get("setor_definido", False),
                "benchmark_disponivel": getattr(self, "setor_resolvido", {}).get("benchmark_disponivel", False),
                "aviso_setor": getattr(self, "setor_resolvido", {}).get("aviso"),
                # Sem dados reais em nenhuma fonte, os valores são de
                # demonstração — o front exibe o aviso correspondente.
                "dados_demonstracao": not any(
                    getattr(self, "fontes_dados", {}).values()
                ),
                "fontes_dados": getattr(self, "fontes_dados", {}),
                # Nível de Confiança (Bronze / Prata / Ouro) + número da
                # conta do cliente (o empresa_id) — o banco parceiro
                # consulta a posição por esse número (ver
                # GET /api/parceiro/cliente/<numero>).
                "nivel_confianca": nivel_confianca,
                "numero_conta": self.empresa_id,
                "data_inicio": self.data_inicio,
                "data_fim": self.data_fim,
                "score_geral": score_geral,
                "scores_pilares": scores_pilares,
                "receita_bruta": m["receita_bruta"],
                "faturamento": m["receita_bruta"],
                "margem_bruta": m["margem_bruta"],
                "margem_operacional": m["margem_operacional"],
                "margem_liquida": m["margem_liquida"],
                "lucro_liquido": m["lucro_liquido"],
                "ecac": {
                    "aliquota_efetiva_pct": m["aliquota_ecac"],
                    "status_cnd": m["status_cnd"],
                    "total_debitos_abertos": m["debitos_ecac"],
                    "parcela_mensal_tributos": m["parcelamento_ecac"],
                },
                "open_finance": {
                    "saldo_consolidado": m["saldo_open_finance"],
                    "limite_credito_total": m["limite_open_finance"],
                    "cet_medio_am": m["cet_medio_of"],
                },
                "historico_meses": ["Jul", "Ago", "Set", "Out", "Nov", "Dez"],
                "historico_receitas": [71000, 74500, 73200, 79800, 82400, m["receita_bruta"]],
                "historico_custos": [58000, 60200, 59800, 64100, 66000, round(m["receita_bruta"] - m["lucro_liquido"], 2)],
                "problemas": problemas,
            }


# ============================================================================
# ENDPOINTS API CONSULTORIA 360°
# ============================================================================
@consultoria_bp.route("/api/consultoria/resumo-360", methods=["GET", "OPTIONS"])
@login_required_api
def resumo_360():
    data_inicio = request.args.get("data_inicio") or "2026-09-01"
    data_fim = request.args.get("data_fim") or datetime.now().strftime("%Y-%m-%d")
    if not _data_valida(data_inicio) or not _data_valida(data_fim):
        return jsonify({"erro": "Datas inválidas. Use o formato AAAA-MM-DD."}), 400
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                empresa_id = _resolver_empresa_id(cur)
            engine = DiagnosticoEngine(conn, empresa_id, data_inicio, data_fim)
            resultado = engine.executar_diagnostico_360()
            return jsonify(resultado), 200
    except Exception as e:
        return jsonify({"erro": str(e)}), 500


@consultoria_bp.route("/api/consultoria/recalcular", methods=["POST", "OPTIONS"])
@login_required_api
def recalcular_360():
    data = request.get_json(silent=True) or {}
    data_inicio = data.get("data_inicio") or "2026-09-01"
    data_fim = data.get("data_fim") or datetime.now().strftime("%Y-%m-%d")
    if not _data_valida(data_inicio) or not _data_valida(data_fim):
        return jsonify({"erro": "Datas inválidas. Use o formato AAAA-MM-DD."}), 400
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                empresa_id = _resolver_empresa_id(cur)
            engine = DiagnosticoEngine(conn, empresa_id, data_inicio, data_fim)
            resultado = engine.executar_diagnostico_360()
        # Registro mínimo do Administrador Geral (data/empresa/score,
        # sem o relatório), best-effort: nunca derruba o recálculo.
        # Dado de demonstração não entra como diagnóstico real.
        try:
            if not resultado.get("dados_demonstracao"):
                from routes.routes_admin_geral import (
                    montar_registro_diagnostico, registrar_diagnostico)
                registrar_diagnostico(get_db, montar_registro_diagnostico(
                    "edras_360", resultado.get("score_geral"),
                    empresa_id=empresa_id))
        except Exception:
            pass
        # Aviso de diagnóstico pronto só para quem optou (best-effort,
        # no máximo um por dia e empresa — anti-spam no servidor).
        try:
            from datetime import date as _date
            from services.notificacoes import notificar_empresa
            notificar_empresa(
                empresa_id, "diagnostico_pronto",
                "EDRAS 360° — diagnóstico pronto",
                "O diagnóstico da sua empresa foi atualizado e já está "
                "disponível no EDRAS 360°.",
                f"diagnostico_pronto:{empresa_id}:{_date.today().isoformat()}")
        except Exception:
            pass
        # Webhook de saída do conector de IA (best-effort, payload
        # mínimo sem dado pessoal): enfileira diagnostico.gerado nos
        # webhooks ativos da empresa; a entrega é assíncrona e nunca
        # trava nem derruba o recálculo.
        try:
            from routes.routes_conector_ia import emitir_evento_webhook
            emitir_evento_webhook(
                empresa_id, "diagnostico.gerado",
                dados={"periodo_inicio": data_inicio,
                       "periodo_fim": data_fim,
                       "dados_demonstracao": bool(
                           resultado.get("dados_demonstracao"))})
        except Exception:
            pass
        return jsonify(resultado), 200
    except Exception as e:
        return jsonify({"erro": str(e)}), 500


# ============================================================================
# ENDPOINTS API INTEGRAÇÕES: e-CAC & OPEN FINANCE
# ============================================================================
@consultoria_bp.route("/api/integracoes/ecac", methods=["POST", "OPTIONS"])
@login_required_api
def salvar_ecac():
    data = request.get_json(silent=True) or {}
    data_fim = data.get("data_fim") or datetime.now().strftime("%Y-%m-%d")
    competencia = data.get("competencia") or data_fim[:7]
    regime = data.get("regime_tributario", "SIMPLES_NACIONAL")
    aliquota = _num(data.get("aliquota_efetiva_pct"), 8.5)
    status_cnd = data.get("status_cnd", "REGULAR")
    debitos = _num(data.get("total_debitos_abertos"))
    parcelamento = _num(data.get("parcela_mensal_tributos"))

    try:
        with get_db() as conn, conn.cursor() as cur:
            empresa_id = _resolver_empresa_id(cur)
            cur.execute("""
                INSERT INTO public.ecac_situacao_fiscal (
                    empresa_id, competencia, regime_tributario, aliquota_efetiva_pct,
                    status_cnd, total_debitos_abertos, parcela_mensal_tributos
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (empresa_id, competencia, regime, aliquota, status_cnd, debitos, parcelamento))
            conn.commit()
        return jsonify({"ok": True, "mensagem": "Posição fiscal e-CAC gravada com sucesso."}), 200
    except Exception as e:
        return jsonify({"erro": str(e)}), 500


@consultoria_bp.route("/api/integracoes/ecac/upload", methods=["POST", "OPTIONS"])
@login_required_api
def upload_arquivo_ecac():
    arquivo = request.files.get("arquivo")
    if not arquivo:
        return jsonify({"erro": "Nenhum arquivo enviado."}), 400

    conteudo_raw = arquivo.read().decode("utf-8", errors="ignore")
    status_cnd = "IRREGULAR" if "DEVEDOR" in conteudo_raw.upper() or "PENDÊNCIA" in conteudo_raw.upper() else "REGULAR"
    match_aliq = re.search(r"(?:al[íi]quota\s*efetiva|simples)[:\s]*(\d+[.,]\d+)", conteudo_raw, re.IGNORECASE)
    aliquota = float(match_aliq.group(1).replace(",", ".")) if match_aliq else 8.5

    return jsonify({
        "ok": True,
        "arquivo": arquivo.filename,
        "status_cnd": status_cnd,
        "aliquota_efetiva_pct": aliquota,
        "total_debitos_abertos": 0.0,
    }), 200


@consultoria_bp.route("/api/integracoes/open-finance/ofx", methods=["POST", "OPTIONS"])
@login_required_api
def upload_ofx_open_finance():
    extrato = request.files.get("extrato")
    if not extrato:
        return jsonify({"erro": "Nenhum arquivo OFX/CSV enviado."}), 400

    texto = extrato.read().decode("utf-8", errors="ignore")
    match_saldo = re.search(r"<BALAMT>([-+]?\d+[.,]?\d*)", texto)
    # Sem saldo detectado no arquivo, o valor é 0 — nunca um número fixo
    # de demonstração apresentado como se tivesse sido encontrado.
    saldo_detectado = _num(match_saldo.group(1)) if match_saldo else 0.0

    try:
        with get_db() as conn, conn.cursor() as cur:
            empresa_id = _resolver_empresa_id(cur)
            cur.execute("""
                INSERT INTO public.open_finance_contas (
                    empresa_id, instituicao, tipo_conta, saldo_disponivel
                ) VALUES (%s, %s, 'CONTA_CORRENTE', %s)
            """, (empresa_id, f"Importação OFX ({extrato.filename})", saldo_detectado))
            conn.commit()
    except Exception:
        pass

    return jsonify({
        "ok": True,
        "arquivo": extrato.filename,
        "saldo_detectado": saldo_detectado,
    }), 200


# ============================================================================
# ENDPOINT ADMINISTRADOR: CARTEIRA 360° & RADAR DE OPORTUNIDADES GRANDES
# ============================================================================
@consultoria_bp.route("/api/admin/carteira-360", methods=["GET", "OPTIONS"])
@admin_required_api
def admin_carteira_360():
    data_inicio = request.args.get("data_inicio") or "2026-09-01"
    data_fim = request.args.get("data_fim") or datetime.now().strftime("%Y-%m-%d")
    if not _data_valida(data_inicio) or not _data_valida(data_fim):
        return jsonify({"erro": "Datas inválidas. Use o formato AAAA-MM-DD."}), 400
    empresas_resultado = []
    total_empresas = 0
    try:
        limite = max(1, min(int(request.args.get("limite") or 100), 500))
    except (TypeError, ValueError):
        limite = 100
    try:
        offset = max(0, int(request.args.get("offset") or 0))
    except (TypeError, ValueError):
        offset = 0

    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute("SELECT to_regclass('public.empresas') AS exists")
            if cur.fetchone()["exists"]:
                cur.execute("SELECT COUNT(*) AS total "
                            "FROM public.empresas")
                total_empresas = int(cur.fetchone()["total"])
                # created_at existe desde sql/03; sem ela, ordena por id.
                ordem = (
                    "created_at DESC"
                    if _coluna_existe(cur, "empresas", "created_at")
                    else "id DESC"
                )
                cur.execute(
                    f"SELECT * FROM public.empresas ORDER BY {ordem} "
                    "LIMIT %s OFFSET %s", (limite, offset))
                lista_emp = cur.fetchall()
            else:
                lista_emp = []

            for emp in lista_emp:
                emp_id = str(emp["id"])
                engine = DiagnosticoEngine(conn, emp_id, data_inicio, data_fim)
                diag = engine.executar_diagnostico_360()

                fat = diag["receita_bruta"]
                cet = diag["open_finance"]["cet_medio_am"]
                debitos = diag["ecac"]["total_debitos_abertos"]
                cnd = diag["ecac"]["status_cnd"]
                saldo_of = diag["open_finance"]["saldo_consolidado"]

                oportunidades = []
                potencial_ticket_brl = 0.0

                if cet > 1.65 or fat >= 60000:
                    credito_sugerido = round(fat * 2.5, 2)
                    oportunidades.append(f"Reestruturação Crédito / Home Equity (~R$ {credito_sugerido:,.0f})")
                    potencial_ticket_brl += credito_sugerido * 0.03

                if debitos > 5000 or cnd != "REGULAR":
                    oportunidades.append("Regularização Fiscal e-CAC / Transação PGFN")
                    potencial_ticket_brl += 4500.0

                if fat >= 50000:
                    oportunidades.append("Otimização de Checkout + Hedge Dólar/Ouro")
                    potencial_ticket_brl += 3500.0

                empresas_resultado.append({
                    "id": emp_id,
                    "nome": emp.get("nome") or emp.get("razao_social") or f"Empresa {emp_id[:6]}",
                    "cnpj": emp.get("cnpj") or "Não informado",
                    "setor": resolver_setor(emp.get("setor_codigo"))["setor_codigo"],
                    "setor_definido": resolver_setor(emp.get("setor_codigo"))["setor_definido"],
                    "benchmark_disponivel": resolver_setor(emp.get("setor_codigo"))["benchmark_disponivel"],
                    "aviso_setor": resolver_setor(emp.get("setor_codigo"))["aviso"],
                    "numero_conta": emp_id,
                    "cadastrada_em": _iso_cadastro_empresa(emp),
                    "criado_em": _iso_cadastro_empresa(emp),
                    "nivel_confianca": (diag.get("nivel_confianca") or {}).get("nivel", "BRONZE"),
                    "score_360": diag["score_geral"],
                    "faturamento_mensal": fat,
                    "margem_liquida": diag["margem_liquida"],
                    "saldo_caixa": saldo_of,
                    "cet_medio": cet,
                    "status_cnd": cnd,
                    "oportunidade_grande": len(oportunidades) >= 2 or fat >= 70000,
                    "oportunidades_lista": oportunidades,
                    "potencial_receita_edras": round(potencial_ticket_brl, 2),
                })
    except Exception as e:
        return jsonify({"erro": str(e)}), 500

    return jsonify({
        "ok": True,
        "total_empresas": total_empresas,
        "exibidas": len(empresas_resultado),
        "limite": limite,
        "offset": offset,
        "tem_mais": offset + len(empresas_resultado) < total_empresas,
        "empresas": empresas_resultado,
    }), 200


# ============================================================================
# CONSULTA DE PARCEIRO (BANCO) — POSIÇÃO DO CLIENTE PELO NÚMERO DA CONTA
# ============================================================================
# Autenticação obrigatória por chave de integração: o parceiro envia
# "X-API-Key: <chave>" (ou "Authorization: Bearer <chave>"). As chaves
# válidas ficam SÓ no ambiente do servidor, em EDRAS_PARCEIRO_API_KEYS
# (uma ou mais, separadas por vírgula, cada uma com 32+ caracteres —
# várias permitem rotação sem parar o parceiro). Sem a variável, o
# endpoint responde 503 (integração desligada, falha fechado); sem
# chave ou com chave inválida, 401 limpo, sem revelar se a conta
# existe. Comparação em tempo constante; a chave nunca é registrada.
# TODA consulta (aceita, negada, não encontrada ou com erro) é gravada
# em public.parceiro_consultas_auditoria (DDL espelhado em
# sql/14-parceiro-consultas-auditoria.sql): quando, número consultado,
# resultado, IP e impressão digital da chave (SHA-256 truncado, não a
# chave). Se a auditoria falhar, nenhum dado é entregue (503).
# Tentativas com chave inválida também têm teto por IP (429).

_MENSAGENS_PARCEIRO = {
    "sem_chave": {
        "pt": "Chave de integração ausente ou inválida.",
        "en": "Missing or invalid integration key.",
        "es": "Clave de integración ausente o no válida.",
    },
    "nao_configurado": {
        "pt": "Integração de parceiro não configurada.",
        "en": "Partner integration is not configured.",
        "es": "Integración de socio no configurada.",
    },
    "nao_encontrado": {
        "pt": "Cliente não encontrado.",
        "en": "Client not found.",
        "es": "Cliente no encontrado.",
    },
    "erro": {
        "pt": "Não foi possível concluir a consulta. Tente novamente mais tarde.",
        "en": "The query could not be completed. Try again later.",
        "es": "No fue posible completar la consulta. Inténtelo de nuevo más tarde.",
    },
    "muitas_tentativas": {
        "pt": "Muitas tentativas. Aguarde alguns minutos e tente novamente.",
        "en": "Too many attempts. Wait a few minutes and try again.",
        "es": "Demasiados intentos. Espere unos minutos e inténtelo de nuevo.",
    },
}


def _resposta_parceiro(chave_msg, status):
    mensagens = _MENSAGENS_PARCEIRO[chave_msg]
    return jsonify({"erro": mensagens["pt"], "mensagens": mensagens}), status


def _chaves_parceiro_configuradas():
    bruto = os.getenv("EDRAS_PARCEIRO_API_KEYS", "")
    return [c.strip() for c in bruto.split(",") if len(c.strip()) >= 32]


def _chave_parceiro_apresentada():
    chave = (request.headers.get("X-API-Key") or "").strip()
    if chave:
        return chave
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return auth.split(" ", 1)[1].strip()
    return ""


def _impressao_chave(chave):
    if not chave:
        return None
    return hashlib.sha256(chave.encode("utf-8")).hexdigest()[:12]


def _auditar_consulta_parceiro(numero, resultado, impressao):
    """Grava a auditoria; levanta exceção se não conseguir gravar."""
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS public.parceiro_consultas_auditoria (
                    id BIGSERIAL PRIMARY KEY,
                    consultado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
                    numero_conta TEXT,
                    resultado TEXT NOT NULL,
                    ip TEXT,
                    chave_impressao TEXT
                )""")
            cur.execute(
                "INSERT INTO public.parceiro_consultas_auditoria "
                "(numero_conta, resultado, ip, chave_impressao) "
                "VALUES (%s, %s, %s, %s)",
                ((numero or "")[:128] or None, resultado,
                 request.remote_addr, impressao),
            )
        conn.commit()


def _auditar_melhor_esforco(numero, resultado, impressao):
    try:
        _auditar_consulta_parceiro(numero, resultado, impressao)
    except Exception as e:
        current_app.logger.warning(
            "parceiro: auditoria não gravada (%s): %s", resultado, e)


@consultoria_bp.route("/api/parceiro/cliente/<numero>", methods=["GET"])
def parceiro_consultar_cliente(numero):
    """Consulta de parceiro (banco) pela posição do cliente — por número.

    O número é o identificador da conta do cliente no EDRAS (o
    ``empresa_id``) — nunca um número inventado. O cliente baixa o
    relatório 360 e o encaminha ao banco com esse número; o banco
    parceiro, com a chave de integração, consulta aqui a posição
    (nível de confiança + score) sem receber valores financeiros,
    documentos ou dados sensíveis. Cada consulta é auditada.
    """
    from services.login_seguranca import (
        parceiro_registrar_falha, parceiro_segundos_bloqueio)
    numero = (numero or "").strip()
    ip_cliente = request.remote_addr or "sem-ip"
    espera = parceiro_segundos_bloqueio(ip_cliente)
    if espera:
        resp, status = _resposta_parceiro("muitas_tentativas", 429)
        resp.headers["Retry-After"] = str(espera)
        return resp, status
    configuradas = _chaves_parceiro_configuradas()
    apresentada = _chave_parceiro_apresentada()
    impressao = _impressao_chave(apresentada)
    if not configuradas:
        _auditar_melhor_esforco(numero, "NAO_CONFIGURADO", impressao)
        return _resposta_parceiro("nao_configurado", 503)
    valida = bool(apresentada) and any(
        hmac.compare_digest(apresentada, chave) for chave in configuradas)
    if not valida:
        parceiro_registrar_falha(ip_cliente)
        _auditar_melhor_esforco(numero, "NEGADO_CHAVE_INVALIDA", impressao)
        resp, status = _resposta_parceiro("sem_chave", 401)
        resp.headers["WWW-Authenticate"] = 'ApiKey realm="EDRAS 360 parceiro"'
        return resp, status
    if not numero or len(numero) > 128:
        _auditar_melhor_esforco(numero, "NUMERO_INVALIDO", impressao)
        return _resposta_parceiro("nao_encontrado", 404)
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT to_regclass('public.empresas') AS reg")
                if not cur.fetchone()["reg"]:
                    _auditar_consulta_parceiro(
                        numero, "NAO_ENCONTRADO", impressao)
                    return _resposta_parceiro("nao_encontrado", 404)
                cur.execute(
                    "SELECT * FROM public.empresas WHERE id::text = %s LIMIT 1",
                    (numero,),
                )
                emp = cur.fetchone()
                if not emp:
                    _auditar_consulta_parceiro(
                        numero, "NAO_ENCONTRADO", impressao)
                    return _resposta_parceiro("nao_encontrado", 404)
            engine = DiagnosticoEngine(
                conn, str(emp["id"]), "2026-09-01",
                datetime.now().strftime("%Y-%m-%d"),
            )
            resultado = engine.executar_diagnostico_360()
            nivel = resultado.get("nivel_confianca") or {}
            fontes = nivel.get("fontes") or {}
            corpo = {
                "numero": str(emp["id"]),
                "empresa": emp.get("nome") or emp.get("razao_social"),
                "nivel_confianca": nivel.get("nivel", "BRONZE"),
                "nivel_confianca_rotulo": nivel.get("rotulo", "Bronze"),
                "score_geral": resultado.get("score_geral"),
                "dados_demonstracao": resultado.get("dados_demonstracao"),
                "fontes_conectadas": {
                    chave: bool((valor or {}).get("conectado", False))
                    for chave, valor in fontes.items()
                },
                "atualizado_em": datetime.now(timezone.utc).isoformat(),
            }
        # Auditoria ANTES de entregar: se não gravar, não entrega.
        _auditar_consulta_parceiro(numero, "OK", impressao)
        return jsonify(corpo), 200
    except Exception as e:
        current_app.logger.exception(
            "parceiro: consulta falhou para o número informado")
        _auditar_melhor_esforco(numero, "ERRO", impressao)
        return _resposta_parceiro("erro", 503)
