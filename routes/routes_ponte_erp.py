"""Blueprint EDRAS 360° — Ponte autorizada LcA-ERP → EDRAS 360°.

O consultor (admin) informa o código/id da empresa no LcA-ERP e o
EDRAS busca, servidor a servidor, o resumo autorizado daquela empresa:

    GET {ERP_BASE_URL}/api/ponte-edras/diagnostico?empresa_id=<id>
    Header: X-Ponte-Secret: <PONTE_EDRAS_SECRET>

Contrato do ERP: 503 = ponte não configurada lá, 401 = segredo
inválido, 403 = a empresa ainda não autorizou o EDRAS no painel do
LcA-ERP, 200 = JSON com {empresa, autorizado_em, gerado_em, periodo,
faturamento, resultado, contas, estoque, vendas, clientes} — resumo
financeiro/estoque, sem dados pessoais.

Indicador de ecossistema (selo "LcA Dash AI" verde / "LcA EDRAS 360"
vermelho), rotas GET /api/ponte-erp/ecossistema e
GET/POST /api/ponte-erp/vinculo:

  - O vínculo empresa EDRAS (UUID) <-> empresa LcA-ERP (código
    numérico) fica em public.ponte_erp_vinculos (criada sozinha na
    primeira utilização, como pagamentos_antecipado; DDL espelhado em
    sql/10-ponte-erp-vinculos.sql). Só o admin vincula/desvincula, e
    um código do ERP só pode estar vinculado a UMA empresa do EDRAS.
  - O cliente logado só consulta o estado da PRÓPRIA empresa (a da
    sessão); o parâmetro erp_empresa_id só é aceito para admin (o
    console confere o código que o consultor digitou). Nenhuma
    resposta traz dado de outra empresa: só ligado sim/não + motivo.
  - A consulta ao ERP é servidor a servidor, com o mesmo segredo da
    ponte e finalidade só de estado (nunca o resumo financeiro):
        GET {ERP_BASE_URL}/api/ponte-edras/estado?empresa_id=<id>
        Header: X-Ponte-Secret: <PONTE_EDRAS_SECRET>
    Contrato esperado do ERP: 200 {"autorizado": true|false,
    "autorizado_em": ...} (só isso), 403 = não autorizado/revogado,
    404 = empresa não encontrada, 401 = segredo inválido, 503 =
    ponte não configurada lá. Enquanto o ERP não expuser essa rota,
    a resposta é 404 e o selo fica VERMELHO (estado não confirmado)
    — verde nunca é inventado.
  - Fail-closed em tudo: sem vínculo, assinatura CANCELADA, sem
    segredo, ERP fora do ar/timeout, resposta malformada ou estado
    desconhecido = vermelho, com motivo claro. Verde só com
    autorizado=true confirmado pelo ERP.
  - Cache de 30s por empresa do ERP (só o sim/não) para não chamar
    o ERP a cada carregamento de tela; revogação aparece no selo em
    até 30s. Vincular/desvincular limpa o cache da empresa.

Regras da rota de diagnóstico (GET /api/ponte-erp/diagnostico):
  - Só consultor/admin (admin_required_api) — nunca pública.
  - O segredo vive só em variável de ambiente e nunca vai ao navegador.
  - Sem PONTE_EDRAS_SECRET, a ponte fica desligada com mensagem clara.
  - Retenção: o payload do ERP é usado na hora para montar o
    diagnóstico e descartado; nenhum relatório/resumo é persistido.
    Só o metadado mínimo {data, código, nome, score} vai ao registro
    do Administrador Geral (routes_admin_geral), e o score só volta a
    ser exibido enquanto o opt-in estiver ativo.
  - Score/achados simples e transparentes, calculados só do resumo
    recebido (margem, contas vencidas, estoque abaixo do mínimo e
    tendência de faturamento). Sem dados, score nulo e achado próprio
    — nunca um número inventado.
  - Indicadores de pessoas (dados.pessoas, quando o ERP manda):
    vagas, candidatos, banco de talentos, contratações, o índice
    "melhor empresa para se trabalhar" (clima/eNPS), a avaliação de
    pessoas (AGP: média 1-5, distribuição, avaliados e período) e a
    avaliação de liderança de supervisores/líderes (média 1-5,
    avaliados, respostas e período — só o agregado, sem autor nem
    dado pessoal). Entram como achados com desconto 0 — nunca
    distorcem o score financeiro nem contam como sinal financeiro.
    Sem fonte (pessoas null/ausente), sem pesquisa de clima, sem AGP
    ou sem liderança (ausente em ERP antigo, sem dados ou bloco
    inválido), o achado diz "sem dados" e nenhum índice é inventado.
    O espelho é exato (sem arredondar média/eNPS) e só de agregado:
    campo extra com autor/dado pessoal é descartado. O EDRAS não
    envia avaliação/pesquisa a avaliado nenhum — comunicação com o
    avaliado é do ERP; aqui nada é enviado nem fingido. Sem opt-in
    ou após revogação, o ERP responde 403 e nenhum número (nem
    velho: diagnóstico não tem cache) é devolvido.

Relatório detalhado de movimentações (GET /api/ponte-erp/movimentacoes,
só admin): espelho na hora, por dia, das movimentações da empresa
vinculada no LcA-ERP — GET {ERP_BASE_URL}/api/ponte-edras/movimentacoes
?empresa_id=<código ERP>&data=YYYY-MM-DD com X-Ponte-Secret. Aceita
empresa_id do EDRAS (resolve pelo vínculo ponte_erp_vinculos; sem
vínculo = erro claro, sem chamar o ERP) ou o código numérico do ERP.
403 = sem autorização no ERP, 401/503 = ponte desligada/não
configurada. Nada é gravado no banco do EDRAS: a lista é sanitizada
(só quando/hora/pessoa/módulo/ação/descrição/valor), devolvida ao
console e descartada, como o diagnóstico.
"""

import datetime
import math
import os
import re
import secrets
import time
from decimal import Decimal
from functools import wraps

import requests
from flask import Blueprint, current_app, has_app_context, jsonify, request, session
from services.etl import executar_pipeline
from services.reforma_tributaria import (
    resolver_setor, sanitizar_tributos_espelho, tributos_tem_valor)

ponte_erp_bp = Blueprint("ponte_erp", __name__)

ERP_BASE_URL_PADRAO = "https://assados.onrender.com"
TIMEOUT_SEGUNDOS = 20
TIMEOUT_ESTADO_SEGUNDOS = 5
CACHE_ESTADO_SEGUNDOS = 30
ROLES_ADM = {"ADMIN", "SUPERADMIN", "CONSULTOR"}

DDL_VINCULOS = """
CREATE TABLE IF NOT EXISTS public.ponte_erp_vinculos (
    empresa_id TEXT PRIMARY KEY,
    erp_empresa_id BIGINT NOT NULL,
    vinculado_por TEXT,
    vinculado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_ponte_erp_vinculos_erp
    ON public.ponte_erp_vinculos (erp_empresa_id);
"""

# Usuario espelhado do ADM do ERP (regra Leandro 23/12/2026): ligou
# o verde no ERP, cria/habilita o usuario dele no EDRAS com a MESMA
# matricula e a MESMA senha do ERP; desligou, desabilita na hora.
# A senha NUNCA e guardada aqui (nem texto puro, nem hash copiado):
# o login por matricula valida servidor-a-servidor contra o ERP
# (scrypt la), entao troca de senha no ERP reflete na hora. O
# senha_hash local e aleatorio inutilizavel, so para a coluna.
DDL_USUARIOS_ESPELHADOS = """
CREATE TABLE IF NOT EXISTS public.ponte_erp_usuarios (
    erp_empresa_id BIGINT NOT NULL,
    matricula TEXT NOT NULL,
    usuario_id TEXT NOT NULL,
    empresa_id TEXT NOT NULL,
    ativo BOOLEAN NOT NULL DEFAULT TRUE,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (erp_empresa_id, matricula)
);
"""


def admin_required_api(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        auth_fn = current_app.config.get("ADMIN_REQUIRED_API")
        if auth_fn:
            return auth_fn(fn)(*args, **kwargs)
        # Sem o padrão de auth do app, não libera (fail-closed).
        return jsonify({"erro": "Não autenticado", "status": 401}), 401
    return wrapper


def login_required_api(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        auth_fn = current_app.config.get("LOGIN_REQUIRED_API")
        if auth_fn:
            return auth_fn(fn)(*args, **kwargs)
        # Sem o padrão de auth do app, não libera (fail-closed).
        return jsonify({"erro": "Não autenticado", "status": 401}), 401
    return wrapper


def _ctx_usuario():
    ctx = getattr(request, "usuario_ctx", None) or {}
    if not ctx.get("usuario_id") and session.get("usuario_id"):
        ctx = {
            "usuario_id": session.get("usuario_id"),
            "empresa_id": session.get("empresa_id"),
            "email": session.get("email"),
            "role": session.get("role") or "CLIENTE",
        }
    return ctx


def _eh_admin(ctx):
    return (ctx.get("role") or "").upper() in ROLES_ADM


def _num(valor):
    """Número tolerante: aceita int/float e string numérica; resto = None."""
    if isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        numero = float(valor)
        return numero if math.isfinite(numero) else None
    if isinstance(valor, str):
        try:
            numero = float(valor.replace(".", "").replace(",", ".")
                           if valor.count(",") == 1 and valor.count(".") >= 1
                           else valor.replace(",", "."))
        except ValueError:
            return None
        return numero if math.isfinite(numero) else None
    return None


def _buscar(secao, *fragmentos):
    """Primeiro número da seção cuja chave contém todos os fragmentos.

    O resumo do ERP é um contrato de seções (faturamento, resultado,
    contas, estoque...), mas os nomes internos dos campos podem variar;
    buscar por fragmentos (ex.: "vencid"+"valor") mantém o diagnóstico
    funcionando sem forçar um formato que o ERP não prometeu.
    """
    if not isinstance(secao, dict):
        return None
    for chave, valor in secao.items():
        nome = str(chave).lower()
        if all(f in nome for f in fragmentos):
            numero = _num(valor)
            if numero is not None:
                return numero
    return None


def _primeiro(*valores):
    for valor in valores:
        if valor is not None:
            return valor
    return None


CAMPOS_PESSOAS_QTD = (
    "vagas_publicadas_qtd", "vagas_abertas_qtd",
    "vagas_nao_preenchidas_qtd", "candidatos_em_processo_qtd",
    "banco_talentos_qtd", "contratacoes_qtd",
)


MAX_QTD_PESSOAS = 1_000_000_000


def _qtd(valor):
    """Quantidade válida de pessoas: inteiro JSON de verdade.

    String numérica, fracionário (2,9 não vira 2), bool, negativo
    ou absurdo (> 1 bilhão) = None — tipo errado nunca é convertido
    nem truncado em silêncio no espelho.
    """
    numero = _inteiro_estrito(valor)
    if numero is None or numero < 0 or numero > MAX_QTD_PESSOAS:
        return None
    return numero


AGP_SEM_DADOS = {
    "sem_dados": True,
    "media_geral": None,
    "distribuicao": {"1": 0, "2": 0, "3": 0, "4": 0, "5": 0},
    "avaliados": 0,
    "periodo_inicio": None,
    "periodo_fim": None,
}


def _inteiro_estrito(valor):
    """Inteiro de verdade (JSON): int ou float integral; resto = None.

    Diferente de _num/_qtd, string numérica NÃO passa: no bloco AGP
    tipo errado significa bloco inválido (sem dados), nunca conversão
    silenciosa.
    """
    if isinstance(valor, bool):
        return None
    if isinstance(valor, int):
        numero = valor
    elif isinstance(valor, float) and math.isfinite(valor) \
            and valor.is_integer():
        numero = int(valor)
    else:
        return None
    # Contagem absurda (ex.: 10**18 avaliados) é bloco inválido,
    # não número para espelhar.
    return numero if abs(numero) <= MAX_QTD_PESSOAS else None


def _data_iso(valor):
    """'AAAA-MM-DD' válida de calendário, ou None se inválida.

    Retorna (ok, valor): None de entrada é (True, None) — período
    pode vir null no contrato; tipo/formato errado é (False, None).
    """
    if valor is None:
        return True, None
    if not isinstance(valor, str) \
            or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", valor):
        return False, None
    ano, mes, dia = (int(parte) for parte in valor.split("-"))
    try:
        # Valida dia/mês reais (ex.: 2026-02-30 não existe).
        datetime.date(ano, mes, dia)
    except ValueError:
        return False, None
    return True, valor


def sanitizar_agp(bruto):
    """Avaliação de pessoas (AGP) validada, ou o bloco "sem dados".

    Contrato do ERP: pessoas.agp = {sem_dados, media_geral (1-5 ou
    null), distribuicao {"1".."5": n}, avaliados, periodo_inicio,
    periodo_fim ("AAAA-MM-DD" ou null)}. Ausente (ERP antigo),
    sem_dados=true ou qualquer tipo/faixa fora do contrato (média
    fora de 1-5, distribuição incompleta/negativa, avaliados < 1 com
    média, período inválido/invertido) vira sem dados — média nunca
    inventada e a ponte nunca quebra por causa do bloco. Só números
    agregados: nenhum dado pessoal atravessa.
    """
    sem = dict(AGP_SEM_DADOS,
               distribuicao=dict(AGP_SEM_DADOS["distribuicao"]))
    if not isinstance(bruto, dict):
        return sem
    if bruto.get("sem_dados") is True:
        return sem
    if bruto.get("sem_dados") is not False:
        return sem
    media = bruto.get("media_geral")
    if isinstance(media, bool) \
            or not isinstance(media, (int, float)) \
            or not math.isfinite(media) or not 1 <= media <= 5:
        return sem
    distribuicao_bruta = bruto.get("distribuicao")
    if not isinstance(distribuicao_bruta, dict):
        return sem
    distribuicao = {}
    for nota in ("1", "2", "3", "4", "5"):
        qtd = _inteiro_estrito(distribuicao_bruta.get(nota))
        if qtd is None or qtd < 0:
            return sem
        distribuicao[nota] = qtd
    avaliados = _inteiro_estrito(bruto.get("avaliados"))
    if avaliados is None or avaliados < 1:
        return sem
    ok_inicio, periodo_inicio = _data_iso(bruto.get("periodo_inicio"))
    ok_fim, periodo_fim = _data_iso(bruto.get("periodo_fim"))
    if not ok_inicio or not ok_fim:
        return sem
    if periodo_inicio and periodo_fim and periodo_inicio > periodo_fim:
        return sem
    return {
        "sem_dados": False,
        "media_geral": float(media),
        "distribuicao": distribuicao,
        "avaliados": avaliados,
        "periodo_inicio": periodo_inicio,
        "periodo_fim": periodo_fim,
    }


LIDERANCA_SEM_DADOS = {
    "sem_dados": True,
    "media": None,
    "avaliados": 0,
    "respostas": 0,
    "periodo": None,
}


def sanitizar_lideranca(bruto):
    """Avaliação de liderança (supervisores/líderes) validada, ou
    o bloco "sem dados".

    Contrato do ERP: pessoas.lideranca = {media (1-5 ou null),
    avaliados (int), respostas (int), periodo {inicio, fim}
    ("AAAA-MM-DD" ou null) ou null}. Ausente (ERP antigo), media
    null ou qualquer tipo/faixa fora do contrato (média fora de
    1-5, avaliados/respostas < 1 com média, período inválido/
    invertido) vira sem dados — média nunca inventada e a ponte
    nunca quebra por causa do bloco. Só o agregado: nenhum dado
    pessoal nem autor atravessa (campo extra é descartado).
    """
    sem = dict(LIDERANCA_SEM_DADOS)
    if not isinstance(bruto, dict):
        return sem
    media = bruto.get("media")
    if media is None:
        return sem
    if isinstance(media, bool) \
            or not isinstance(media, (int, float)) \
            or not math.isfinite(media) or not 1 <= media <= 5:
        return sem
    avaliados = _inteiro_estrito(bruto.get("avaliados"))
    respostas = _inteiro_estrito(bruto.get("respostas"))
    if avaliados is None or avaliados < 1 \
            or respostas is None or respostas < 1 \
            or respostas < avaliados:
        # Cada avaliado exige ao menos 1 resposta: respostas <
        # avaliados é bloco inconsistente, não média para espelhar.
        return sem
    periodo_bruto = bruto.get("periodo")
    if periodo_bruto is None:
        periodo = None
    elif isinstance(periodo_bruto, dict):
        ok_inicio, inicio = _data_iso(periodo_bruto.get("inicio"))
        ok_fim, fim = _data_iso(periodo_bruto.get("fim"))
        if not ok_inicio or not ok_fim \
                or (inicio and fim and inicio > fim):
            return sem
        periodo = {"inicio": inicio, "fim": fim} \
            if inicio or fim else None
    else:
        return sem
    return {
        "sem_dados": False,
        "media": float(media),
        "avaliados": avaliados,
        "respostas": respostas,
        "periodo": periodo,
    }


_ROTULO_SEGURO_RE = re.compile(
    r"^[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ /\-]{1,39}$")
_ROTULO_PROIBIDO = ("autor", "responsavel", "responsável", "nome",
                    "cpf", "cnpj", "email", "e-mail", "telefone",
                    "celular", "whatsapp", "candidato")


def _rotulo_seguro(valor):
    """Rótulo de sistema (etapa/fonte) ou None.

    Texto livre é canal de vazamento: rótulo com dígito, @, ponto
    ou palavra de dado pessoal (autor, cpf, e-mail...) é descartado
    — nunca exibido no relatório. Só sobra rótulo curto de letras.
    """
    if not isinstance(valor, str):
        return None
    texto = " ".join(valor.split())
    if not _ROTULO_SEGURO_RE.fullmatch(texto):
        return None
    if any(palavra in texto.lower() for palavra in _ROTULO_PROIBIDO):
        return None
    return texto


CLIMA_SEM_DADOS = {"enps": None, "respostas_qtd": None,
                   "fonte": None, "sem_dados": True}


def sanitizar_clima(bruto):
    """Clima/eNPS validado, ou o bloco "sem dados".

    Tipo errado (enps string/bool, sem_dados não-booleano,
    respostas string/fracionária/negativa) ou índice sem base
    (respostas_qtd = 0 com enps) vira sem dados — índice nunca
    inventado nem convertido. Campo extra (autor, comentário) é
    descartado; fonte só passa como rótulo seguro. O número que
    passa é o recebido, sem arredondar.
    """
    if not isinstance(bruto, dict):
        return dict(CLIMA_SEM_DADOS)
    if bruto.get("sem_dados") is True:
        return dict(CLIMA_SEM_DADOS)
    if "sem_dados" in bruto and bruto.get("sem_dados") is not False:
        return dict(CLIMA_SEM_DADOS)
    enps = bruto.get("enps")
    if isinstance(enps, bool) \
            or not isinstance(enps, (int, float)) \
            or not math.isfinite(enps) or not -100 <= enps <= 100:
        return dict(CLIMA_SEM_DADOS)
    respostas_brutas = bruto.get("respostas_qtd")
    if respostas_brutas is None:
        respostas = None
    else:
        respostas = _qtd(respostas_brutas)
        if respostas is None or respostas < 1:
            return dict(CLIMA_SEM_DADOS)
    return {
        "enps": (int(enps) if float(enps).is_integer() else float(enps)),
        "respostas_qtd": respostas,
        "fonte": _rotulo_seguro(bruto.get("fonte")),
        "sem_dados": False,
    }


def sanitizar_pessoas(bruto):
    """Só os campos do contrato de pessoas, com números validados.

    Contrato do ERP: dados.pessoas = null (sem fonte) ou dict com
    vagas_publicadas_qtd, vagas_abertas_qtd, vagas_nao_preenchidas_qtd,
    candidatos_em_processo_qtd, candidatos_por_etapa {etapa: qtd},
    banco_talentos_qtd, contratacoes_qtd,
    melhor_empresa_para_trabalhar {enps (-100..100 ou null),
    respostas_qtd, fonte, sem_dados}, agp (ver sanitizar_agp) e
    lideranca (ver sanitizar_lideranca).
    Qualquer coisa fora disso é descartada; número inválido/negativo
    vira None (nunca inventado).
    """
    if not isinstance(bruto, dict):
        return None
    pessoas = {campo: _qtd(bruto.get(campo))
               for campo in CAMPOS_PESSOAS_QTD}

    etapas = {}
    bruto_etapas = bruto.get("candidatos_por_etapa")
    if isinstance(bruto_etapas, dict):
        for etapa, qtd in list(bruto_etapas.items())[:50]:
            nome = _rotulo_seguro(etapa)
            numero = _qtd(qtd)
            if nome and numero is not None:
                etapas[nome] = numero
    pessoas["candidatos_por_etapa"] = etapas
    pessoas["melhor_empresa_para_trabalhar"] = sanitizar_clima(
        bruto.get("melhor_empresa_para_trabalhar"))
    # AGP ausente (ERP antigo) ou inválido vira o bloco sem dados.
    pessoas["agp"] = sanitizar_agp(bruto.get("agp"))
    # Liderança idem: só o agregado validado, sem dado pessoal.
    pessoas["lideranca"] = sanitizar_lideranca(bruto.get("lideranca"))
    return pessoas


def _fmt_exato(valor):
    """Número como recebido, sem arredondar (3,996 não vira 4).

    Decimal(str(...)) preserva a representação curta do JSON;
    a faixa é decidida sobre o valor bruto, então o texto tem de
    mostrar o mesmo valor — espelho, não aproximação.
    """
    texto = format(Decimal(str(valor)).normalize(), "f")
    return texto.replace(".", ",")


def _fmt_indice(valor):
    return _fmt_exato(valor)


def _fmt_media(valor):
    return _fmt_exato(valor)


def _fmt_data_iso(valor):
    ano, mes, dia = valor.split("-")
    return f"{dia}/{mes}/{ano}"


def achado_agp(bruto):
    """Achado da avaliação de pessoas (AGP), sempre desconto 0.

    Média alta (>= 4) é positivo, baixa (< 3) é atenção e a faixa do
    meio é observação. Sem dados (ausente, sem_dados ou inválido), a
    observação diz isso — índice nenhum é inventado.
    """
    agp = sanitizar_agp(bruto)
    if agp["sem_dados"]:
        return {"nivel": "observacao", "desconto": 0,
                "texto": "Avaliação de pessoas (AGP): sem dados — "
                         "nenhuma avaliação AGP registrada; índice "
                         "não inventado."}
    media = agp["media_geral"]
    if media >= 4:
        faixa, nivel = "alta", "positivo"
    elif media >= 3:
        faixa, nivel = "intermediária", "observacao"
    else:
        faixa, nivel = "baixa", "atencao"
    distribuicao = " · ".join(
        f"{nota}: {agp['distribuicao'][nota]}"
        for nota in ("1", "2", "3", "4", "5"))
    if agp["periodo_inicio"] and agp["periodo_fim"]:
        periodo = (f"período de {_fmt_data_iso(agp['periodo_inicio'])} "
                   f"a {_fmt_data_iso(agp['periodo_fim'])}")
    elif agp["periodo_inicio"] or agp["periodo_fim"]:
        periodo = ("período a partir de "
                   f"{_fmt_data_iso(agp['periodo_inicio'])}"
                   if agp["periodo_inicio"] else
                   f"período até {_fmt_data_iso(agp['periodo_fim'])}")
    else:
        periodo = "período não informado"
    return {"nivel": nivel, "desconto": 0,
            "texto": "Avaliação de pessoas (AGP): média "
                     f"{_fmt_media(media)} de 5 (faixa {faixa}), "
                     f"{agp['avaliados']} avaliado(s), distribuição "
                     f"{distribuicao}; {periodo}."}


def achado_lideranca(bruto):
    """Achado da avaliação de liderança, sempre desconto 0.

    Média alta (>= 4) é positivo, baixa (< 3) é atenção e a faixa
    do meio (3-3,99) é observação. Sem dados (ausente, media null
    ou inválido), a observação diz isso — índice nenhum é
    inventado. Só o agregado: sem autor nem dado pessoal.
    """
    lideranca = sanitizar_lideranca(bruto)
    if lideranca["sem_dados"]:
        return {"nivel": "observacao", "desconto": 0,
                "texto": "Avaliação de liderança: sem dados — "
                         "nenhuma avaliação de liderança registrada; "
                         "índice não inventado."}
    media = lideranca["media"]
    if media >= 4:
        faixa, nivel = "alta", "positivo"
    elif media >= 3:
        faixa, nivel = "intermediária", "observacao"
    else:
        faixa, nivel = "baixa", "atencao"
    periodo = lideranca["periodo"] or {}
    inicio, fim = periodo.get("inicio"), periodo.get("fim")
    if inicio and fim:
        periodo_texto = (f"período de {_fmt_data_iso(inicio)} "
                         f"a {_fmt_data_iso(fim)}")
    elif inicio or fim:
        periodo_texto = (f"período a partir de {_fmt_data_iso(inicio)}"
                         if inicio else
                         f"período até {_fmt_data_iso(fim)}")
    else:
        periodo_texto = "período não informado"
    return {"nivel": nivel, "desconto": 0,
            "texto": "Avaliação de liderança: média "
                     f"{_fmt_media(media)} de 5 (faixa {faixa}), "
                     f"{lideranca['avaliados']} avaliados, "
                     f"{lideranca['respostas']} respostas, "
                     f"{periodo_texto}."}


def achados_pessoas(pessoas):
    """Achados de pessoas, sempre com desconto 0.

    Não distorcem o score financeiro e não contam como sinal
    financeiro: são leitura de gente (vagas, candidatos, banco de
    talentos, contratações e clima/eNPS) ao lado do diagnóstico.
    Sem dados, o achado diz isso — índice nenhum é inventado.
    """
    if not pessoas:
        # Sem fonte de pessoas, AGP e liderança também são sem
        # dados (ausência = nenhuma avaliação registrada).
        return [{"nivel": "observacao", "desconto": 0,
                 "texto": "Pessoas: sem dados — o resumo do ERP não "
                          "trouxe indicadores de pessoas (vagas, "
                          "candidatos, banco de talentos e clima); "
                          "nada foi penalizado por isso."},
                achado_agp(None),
                achado_lideranca(None)]
    achados = []

    nao_preenchidas = pessoas.get("vagas_nao_preenchidas_qtd")
    if nao_preenchidas:
        candidatos = pessoas.get("candidatos_em_processo_qtd")
        detalhe = (f"há {candidatos} candidato(s) em processo seletivo"
                   if candidatos is not None
                   else "candidatos em processo não informados")
        achados.append({
            "nivel": "atencao", "desconto": 0,
            "texto": f"Pessoas: {nao_preenchidas} vaga(s) aberta(s) "
                     f"ainda não preenchida(s) — {detalhe}. Vaga aberta "
                     "por muito tempo custa operação e sobrecarrega a "
                     "equipe; revisar divulgação e etapas da seleção."})

    banco = pessoas.get("banco_talentos_qtd")
    if banco:
        achados.append({
            "nivel": "positivo", "desconto": 0,
            "texto": f"Pessoas: banco de talentos com {banco} pessoa(s) "
                     "cadastrada(s) para futuras vagas."})

    contratacoes = pessoas.get("contratacoes_qtd")
    if contratacoes:
        achados.append({
            "nivel": "positivo", "desconto": 0,
            "texto": f"Pessoas: {contratacoes} contratação(ões) "
                     "registrada(s) no período."})

    melhor = pessoas.get("melhor_empresa_para_trabalhar") or {}
    enps = melhor.get("enps")
    if enps is None or melhor.get("sem_dados"):
        achados.append({
            "nivel": "observacao", "desconto": 0,
            "texto": "Melhor empresa para se trabalhar (clima/eNPS): "
                     "sem dados — nenhuma pesquisa de clima registrada "
                     "no ERP; índice não inventado."})
    else:
        if enps >= 50:
            faixa, nivel = "excelente", "positivo"
        elif enps >= 0:
            faixa, nivel = "bom", "positivo"
        else:
            faixa, nivel = "atenção", "atencao"
        respostas = melhor.get("respostas_qtd")
        detalhe = (f"com {respostas} resposta(s)"
                   if respostas is not None
                   else "número de respostas não informado")
        if melhor.get("fonte"):
            detalhe += f", fonte: {melhor['fonte']}"
        achados.append({
            "nivel": nivel, "desconto": 0,
            "texto": "Melhor empresa para se trabalhar (clima/eNPS): "
                     f"índice {_fmt_indice(enps)} (faixa {faixa}), "
                     f"{detalhe}."})

    # AGP e liderança fecham a leitura de pessoas (ausente em ERP
    # antigo = sem dados, sem índice inventado).
    achados.append(achado_agp(pessoas.get("agp")))
    achados.append(achado_lideranca(pessoas.get("lideranca")))
    return achados



ACESSOS_SEM_DADOS = {
    "sem_dados": True,
    "total_30d": None,
    "fora_horario_30d": None,
    "liberados_por_codigo_30d": None,
    "liberados_por_excecao_30d": None,
    "recusados_30d": None,
    "ultimos": [],
}


def sanitizar_suporte_master(bruto):
    """Suporte master do ERP espelhado: só o contrato, sem segredo.

    Contrato: {liberado, solicitacao:{tipo,status,mensagem,por_nome,em},
    ultimo_log:{em,mensagem,acoes:[{em,acao,por}]}, ultimo_log_grupo}.
    Tipo errado vira None; texto é limitado.
    """
    if not isinstance(bruto, dict):
        return None

    def texto(v, maximo=300):
        return v.strip()[:maximo] if isinstance(v, str) and v.strip() else None

    def log(bruto_log):
        if not isinstance(bruto_log, dict):
            return None
        acoes = []
        for a in (bruto_log.get("acoes") or [])[-50:]:
            if isinstance(a, dict) and texto(a.get("acao"), 160):
                acoes.append({"em": texto(a.get("em"), 40),
                              "acao": texto(a.get("acao"), 160),
                              "por": texto(a.get("por"), 120)})
        return {"em": texto(bruto_log.get("em"), 40),
                "mensagem": texto(bruto_log.get("mensagem"), 500),
                "acoes": acoes}

    sol = bruto.get("solicitacao") if isinstance(bruto.get("solicitacao"), dict) else None
    return {
        "liberado": bruto.get("liberado") is True,
        "solicitacao": {
            "tipo": texto(sol.get("tipo"), 60),
            "status": texto(sol.get("status"), 60),
            "mensagem": texto(sol.get("mensagem"), 500),
            "por_nome": texto(sol.get("por_nome"), 120),
            "em": texto(sol.get("em"), 40),
        } if sol else None,
        "ultimo_log": log(bruto.get("ultimo_log")),
        "ultimo_log_grupo": log(bruto.get("ultimo_log_grupo")),
    }


def sanitizar_acessos(bruto):
    """Espelho de acessos fora do posto/horário, validado.

    Contrato do ERP: acessos = {sem_dados, total_30d,
    fora_horario_30d, liberados_por_codigo_30d,
    liberados_por_excecao_30d, recusados_30d, ultimos[{em,
    fora_horario, liberado_por_codigo, liberado_por_excecao,
    resultado}]}. Espelho e agregado: nome/matricula de usuario
    NAO entram (LGPD), mesmo se o ERP mandar. Sem fonte ou tipo
    errado = bloco sem dados (contagem nunca inventada). IP nunca
    entra. Não mexe em score nem em nível de confiança.
    """
    if not isinstance(bruto, dict) or bruto.get("sem_dados") is not False:
        return dict(ACESSOS_SEM_DADOS)
    contagens = {}
    for campo in ("total_30d", "fora_horario_30d",
                  "liberados_por_codigo_30d",
                  "liberados_por_excecao_30d", "recusados_30d"):
        valor = _qtd(bruto.get(campo))
        if valor is None:
            return dict(ACESSOS_SEM_DADOS)
        contagens[campo] = valor
    ultimos_brutos = bruto.get("ultimos")
    if not isinstance(ultimos_brutos, list):
        return dict(ACESSOS_SEM_DADOS)
    ultimos = []
    for evento in ultimos_brutos[:10]:
        if not isinstance(evento, dict):
            continue
        em = evento.get("em")
        if not isinstance(em, str) or not em:
            continue
        ultimos.append({
            "em": em[:40],
            "fora_horario": evento.get("fora_horario") is True,
            "liberado_por_codigo":
                evento.get("liberado_por_codigo") is True,
            "liberado_por_excecao":
                evento.get("liberado_por_excecao") is True,
            "resultado": "recusado"
                if evento.get("resultado") == "recusado" else "entrou",
        })
    return {"sem_dados": False, **contagens, "ultimos": ultimos}


def achado_acessos(acessos):
    """Achado do espelho de acessos, sempre desconto 0."""
    if not acessos or acessos.get("sem_dados"):
        return {"nivel": "observacao", "desconto": 0,
                "texto": "Acessos fora do posto/horário: sem dados "
                         "— nenhum login registrado no ERP ainda; "
                         "índice não inventado."}
    fora = acessos.get("fora_horario_30d") or 0
    recusados = acessos.get("recusados_30d") or 0
    liberados = acessos.get("liberados_por_codigo_30d") or 0
    excecoes = acessos.get("liberados_por_excecao_30d") or 0
    if fora or recusados:
        return {"nivel": "atencao", "desconto": 0,
                "texto": f"Acessos fora do posto/horário (30 dias): "
                         f"{fora} fora do horário comercial, "
                         f"{liberados} liberado(s) por código, "
                         f"{excecoes} por exceção do ADM e "
                         f"{recusados} recusado(s). Conferir os eventos "
                         f"agregados na seção de "
                         f"acessos do relatório."}
    return {"nivel": "positivo", "desconto": 0,
            "texto": "Acessos fora do posto/horário (30 dias): "
                     "nenhum acesso fora do horário comercial "
                     "registrado."}


EVENTOS_SEM_DADOS = {
    "sem_dados": True,
    "total": None,
    "proximos_30d": None,
    "orcamentos": None,
    "valor_contratado_30d": None,
    "ultimos": [],
    "site": None,
}


def sanitizar_eventos(bruto):
    """Espelho de eventos da loja, validado (padrão acessos).

    Contrato do ERP: eventos = {sem_dados, total, proximos_30d,
    orcamentos, valor_contratado_30d, ultimos[{nome_cliente, tipo,
    data_evento, status}], site:{total_7d}|null}. Sem fonte ou tipo
    errado = bloco sem dados (contagem nunca inventada). Campo fora
    do contrato é descartado. Não mexe em score nem confiança.
    """
    if not isinstance(bruto, dict) or bruto.get("sem_dados") is not False:
        return dict(EVENTOS_SEM_DADOS)
    contagens = {}
    for campo in ("total", "proximos_30d", "orcamentos"):
        valor = _qtd(bruto.get(campo))
        if valor is None:
            return dict(EVENTOS_SEM_DADOS)
        contagens[campo] = valor
    valor_contratado = _num(bruto.get("valor_contratado_30d"))
    if valor_contratado is None or valor_contratado < 0:
        return dict(EVENTOS_SEM_DADOS)
    ultimos_brutos = bruto.get("ultimos")
    if not isinstance(ultimos_brutos, list):
        return dict(EVENTOS_SEM_DADOS)
    ultimos = []
    for evento in ultimos_brutos[:5]:
        if not isinstance(evento, dict):
            continue
        ultimos.append({
            "nome_cliente": evento.get("nome_cliente")[:120]
                if isinstance(evento.get("nome_cliente"), str) else None,
            "tipo": evento.get("tipo")[:40]
                if isinstance(evento.get("tipo"), str) else None,
            "data_evento": evento.get("data_evento")[:10]
                if isinstance(evento.get("data_evento"), str) else None,
            "status": evento.get("status")[:40]
                if isinstance(evento.get("status"), str) else None,
        })
    site_bruto = bruto.get("site")
    site = None
    if isinstance(site_bruto, dict):
        total_7d = _qtd(site_bruto.get("total_7d"))
        if total_7d is not None:
            site = {"total_7d": total_7d}
    return {"sem_dados": False, **contagens,
            "valor_contratado_30d": round(valor_contratado, 2),
            "ultimos": ultimos, "site": site}


def achado_eventos(eventos):
    """Achado do espelho de eventos, sempre desconto 0."""
    if not eventos or eventos.get("sem_dados"):
        return {"nivel": "observacao", "desconto": 0,
                "texto": "Eventos: sem dados — nenhum evento "
                         "registrado no ERP ainda; índice não "
                         "inventado."}
    proximos = eventos.get("proximos_30d") or 0
    orcamentos = eventos.get("orcamentos") or 0
    valor = eventos.get("valor_contratado_30d") or 0
    if proximos:
        return {"nivel": "positivo", "desconto": 0,
                "texto": f"Eventos: {proximos} evento(s) nos "
                         f"próximos 30 dias, {orcamentos} "
                         f"orçamento(s) em aberto e "
                         f"R$ {valor:,.2f} contratado nos próximos "
                         f"eventos.".replace(",", "X").replace(".", ",").replace("X", ".")}
    return {"nivel": "observacao", "desconto": 0,
            "texto": "Eventos: nenhum evento nos próximos 30 dias "
                     f"({orcamentos} orçamento(s) em aberto)."}


DELIVERY_SEM_DADOS = {"sem_dados": True}


def sanitizar_delivery(bruto):
    """Espelho delivery/iFood do ERP: so agregados, sem cliente.

    Contrato: {pedidos_hoje_qtd, pedidos_30d_qtd, vendas_hoje,
    vendas_30d, cancelados_30d_qtd, ticket_medio_30d,
    conectado: bool}. Campo fora do contrato e descartado.
    """
    if not isinstance(bruto, dict):
        return dict(DELIVERY_SEM_DADOS)
    saida = {"sem_dados": False,
             "conectado": bruto.get("conectado") is True}
    for campo in ("pedidos_hoje_qtd", "pedidos_30d_qtd",
                  "cancelados_30d_qtd"):
        valor = _qtd(bruto.get(campo))
        if valor is None:
            return dict(DELIVERY_SEM_DADOS)
        saida[campo] = valor
    for campo in ("vendas_hoje", "vendas_30d"):
        valor = _valor_espelho(bruto.get(campo))
        if valor is None:
            return dict(DELIVERY_SEM_DADOS)
        saida[campo] = valor
    ticket = bruto.get("ticket_medio_30d")
    if ticket is not None:
        ticket = _valor_espelho(ticket)
        if ticket is None:
            return dict(DELIVERY_SEM_DADOS)
    saida["ticket_medio_30d"] = ticket
    return saida


def achado_delivery(delivery):
    if not delivery or delivery.get("sem_dados"):
        return []
    return [{"nivel": "observacao", "desconto": 0,
             "texto": (
                 "Delivery/iFood espelhado do LcA-ERP: "
                 f"{delivery['pedidos_hoje_qtd']} pedido(s) hoje "
                 f"({_brl_achado(delivery['vendas_hoje'])}), "
                 f"{delivery['pedidos_30d_qtd']} em 30 dias "
                 f"({_brl_achado(delivery['vendas_30d'])}), "
                 f"{delivery['cancelados_30d_qtd']} cancelado(s) "
                 "— só agregados, sem dado de cliente.")}]


# Indicadores base do espelho: contrato fechado com o montarDiagnostico
# do LcA-ERP (ponte-edras.js). Campo fora do contrato e DESCARTADO —
# a pagina do 360 da espelhada renderiza as secoes genericamente, e
# chave estranha (valor de modelo/demonstracao ou calculo com
# denominador errado, ex.: capital de giro/vendas por funcionario de
# milhoes) nao pode vazar para o relatorio real (Leandro 23/12).
CONTRATO_INDICADORES_BASE = {
    "faturamento": ("mes_atual", "mes_anterior", "total_90d"),
    "resultado": ("receitas_90d", "despesas_90d", "resultado_90d",
                  "margem_pct"),
    "contas": ("a_receber_aberto", "a_pagar_aberto", "vencidas_qtd",
               "vencidas_valor"),
    "estoque": ("itens", "valor_estoque", "abaixo_minimo_qtd"),
    "vendas": ("qtd_90d", "ticket_medio"),
    "clientes": ("ativos_qtd",),
}
CAMPOS_QTD_BASE = {"vencidas_qtd", "itens", "abaixo_minimo_qtd",
                   "qtd_90d", "ativos_qtd"}


def sanitizar_indicadores_base(dados):
    """So os campos do contrato, numericos validados; resto fora.

    Secao ausente/tipo errado = sem_dados honesto (nunca zero nem
    valor de modelo). Campo do contrato ausente/invalido = None
    (a tela mostra sem dados naquele campo).
    """
    dados = dados if isinstance(dados, dict) else {}
    saida = {}
    for secao, campos in CONTRATO_INDICADORES_BASE.items():
        bruto = dados.get(secao)
        if not isinstance(bruto, dict):
            saida[secao] = {"sem_dados": True}
            continue
        limpo = {}
        for campo in campos:
            if campo in CAMPOS_QTD_BASE:
                limpo[campo] = _qtd(bruto.get(campo))
            else:
                numero = _num(bruto.get(campo))
                limpo[campo] = (round(numero, 2)
                                if numero is not None else None)
        saida[secao] = limpo
    return saida


LOGISTICA_SEM_DADOS = {"sem_dados": True}
TESOURARIA_SEM_DADOS = {"sem_dados": True}


def _qtd_espelho(valor):
    """Contagem do espelho logistica/tesouraria: inteiro >= 0 ou None."""
    return _qtd(valor)


def _valor_espelho(valor):
    numero = _num(valor)
    if numero is None or numero < 0 or abs(numero) > 1_000_000_000_000:
        return None
    return round(numero, 2)


def _cargas_espelho(bruto):
    if not isinstance(bruto, dict):
        return None
    registros = _qtd_espelho(bruto.get("registros"))
    armazenadas = _qtd_espelho(bruto.get("armazenadas"))
    expedidas = _qtd_espelho(bruto.get("expedidas"))
    quantidade = _valor_espelho(bruto.get("quantidade_armazenada"))
    if None in (registros, armazenadas, expedidas, quantidade):
        return None
    return {"registros": registros, "armazenadas": armazenadas,
            "quantidade_armazenada": quantidade, "expedidas": expedidas}


def sanitizar_logistica(bruto):
    """Espelho Logistica e Armazens do ERP, validado e sem dado pessoal.

    Contrato do ERP (ponte-edras.js montarLogistica): agregados de
    cargas seco/frio, contagens de etiquetas/notas/conferencias/
    inventarios, cobrancas confirmadas e faturamento do cliente do
    mes separado em movimentacao/transporte/armazenamento. Nome de
    cliente, lote, pallet e endereco nao vem no contrato e campo
    fora dele e descartado. Bloco ausente (outro segmento) ou
    invalido = sem dados, nunca zero inventado.
    """
    if not isinstance(bruto, dict):
        return dict(LOGISTICA_SEM_DADOS)
    seco = _cargas_espelho(bruto.get("armazem_seco"))
    frio = _cargas_espelho(bruto.get("frio_sensivel"))
    if seco is None or frio is None:
        return dict(LOGISTICA_SEM_DADOS)
    contagens = {}
    for campo in ("etiquetas_entrada_qtd", "notas_movimentacao_qtd",
                  "conferencias_estoque_qtd", "conferencias_saida_qtd",
                  "inventarios_qtd"):
        valor = _qtd_espelho(bruto.get(campo))
        if valor is None:
            return dict(LOGISTICA_SEM_DADOS)
        contagens[campo] = valor
    cobrancas = bruto.get("cobrancas_confirmadas")
    faturamento = bruto.get("faturamento_cliente")
    if not isinstance(cobrancas, dict) or not isinstance(faturamento, dict):
        return dict(LOGISTICA_SEM_DADOS)
    cob_qtd = _qtd_espelho(cobrancas.get("qtd"))
    cob_valor = _valor_espelho(cobrancas.get("valor"))
    fat = {}
    for campo in ("qtd", "mes_atual_qtd"):
        valor = _qtd_espelho(faturamento.get(campo))
        if valor is None:
            return dict(LOGISTICA_SEM_DADOS)
        fat[campo] = valor
    for campo in ("total", "mes_atual_total", "mes_atual_movimentacao",
                  "mes_atual_transporte", "mes_atual_armazenamento"):
        valor = _valor_espelho(faturamento.get(campo))
        if valor is None:
            return dict(LOGISTICA_SEM_DADOS)
        fat[campo] = valor
    if cob_qtd is None or cob_valor is None:
        return dict(LOGISTICA_SEM_DADOS)
    return {"sem_dados": False, "segmento": "logistica_armazens",
            "armazem_seco": seco, "frio_sensivel": frio, **contagens,
            "cobrancas_confirmadas": {"qtd": cob_qtd, "valor": cob_valor},
            "faturamento_cliente": fat}


def sanitizar_tesouraria(bruto):
    """Espelho da tesouraria do ERP: status de hoje, saldo e caixas."""
    if not isinstance(bruto, dict):
        return dict(TESOURARIA_SEM_DADOS)
    status = bruto.get("hoje_status")
    if status not in ("aberta", "fechada", "sem_registro_hoje"):
        return dict(TESOURARIA_SEM_DADOS)
    saldo = bruto.get("saldo_atual")
    if saldo is not None:
        saldo = _num(saldo)
        if saldo is None or abs(saldo) > 1_000_000_000_000:
            return dict(TESOURARIA_SEM_DADOS)
        saldo = round(saldo, 2)
    ok, referencia = _data_iso(bruto.get("saldo_referencia_data"))
    caixas_qtd = _qtd_espelho(bruto.get("caixas_abertos_qtd"))
    caixas_saldo = _num(bruto.get("caixas_abertos_saldo"))
    if not ok or caixas_qtd is None or caixas_saldo is None:
        return dict(TESOURARIA_SEM_DADOS)
    return {"sem_dados": False, "hoje_status": status,
            "saldo_atual": saldo, "saldo_referencia_data": referencia,
            "caixas_abertos_qtd": caixas_qtd,
            "caixas_abertos_saldo": round(caixas_saldo, 2)}


def achados_logistica_tesouraria(logistica, tesouraria):
    """Achados do espelho logistica/tesouraria, sempre desconto 0."""
    achados = []
    if logistica and not logistica.get("sem_dados"):
        seco = logistica["armazem_seco"]
        frio = logistica["frio_sensivel"]
        fat = logistica["faturamento_cliente"]
        achados.append({
            "nivel": "observacao", "desconto": 0,
            "texto": (
                "Logística e Armazéns espelhada do LcA-ERP: "
                f"{seco['armazenadas']} carga(s) no seco e "
                f"{frio['armazenadas']} no frio sensível armazenadas, "
                f"{logistica['conferencias_saida_qtd']} conferência(s) "
                f"de saída, {logistica['inventarios_qtd']} inventário(s) "
                f"e faturamento do cliente no mês de "
                f"{_brl_achado(fat['mes_atual_total'])} "
                f"(movimentação {_brl_achado(fat['mes_atual_movimentacao'])}, "
                f"transporte {_brl_achado(fat['mes_atual_transporte'])}, "
                f"armazenamento {_brl_achado(fat['mes_atual_armazenamento'])}) "
                "— só agregados, sem nome de cliente, lote, pallet "
                "ou endereço.")})
    if tesouraria and not tesouraria.get("sem_dados"):
        saldo = tesouraria.get("saldo_atual")
        saldo_txt = ("sem saldo registrado" if saldo is None
                     else _brl_achado(saldo))
        achados.append({
            "nivel": "observacao", "desconto": 0,
            "texto": (
                f"Tesouraria espelhada do LcA-ERP: hoje "
                f"{tesouraria['hoje_status']}, saldo {saldo_txt}, "
                f"{tesouraria['caixas_abertos_qtd']} caixa(s) aberto(s).")})
    return achados



def nivel_calculado_ponte(dados, sinais):
    """Completude calculada dos dados da ponte (Bronze/Prata/Ouro).

    Mede completude, nao o score nem o selo efetivo: Prata/Ouro
    calculados aqui NAO viram selo sem termo LGPD da elevacao e
    validacao do administrador (regra de confiabilidade). Sem
    dado, Bronze — nunca confianca inventada.
    """
    if not isinstance(dados, dict):
        dados = {}
    secoes = [k for k in ("faturamento", "resultado", "contas",
                          "estoque", "vendas", "clientes")
              if isinstance(dados.get(k), dict) and dados.get(k)]
    pessoas = sanitizar_pessoas(dados.get("pessoas")) or {}
    pessoas_com_dados = any(
        isinstance(pessoas.get(k), dict)
        and not pessoas[k].get("sem_dados")
        for k in ("melhor_empresa_para_trabalhar", "agp", "lideranca"))
    if sinais >= 4 and len(secoes) >= 5 and pessoas_com_dados:
        return "OURO", ("Dados completos: %d sinais avaliados, %d "
                        "secoes do ERP e pessoas com dados reais."
                        % (sinais, len(secoes)))
    if sinais >= 3 and len(secoes) >= 4:
        falta = ("falta dado de pessoas (clima/AGP/lideranca)"
                 if not pessoas_com_dados else "faltam secoes do resumo")
        return "PRATA", ("Dados bons: %d sinais avaliados e %d secoes "
                         "do ERP; %s para Ouro."
                         % (sinais, len(secoes), falta))
    if sinais >= 1:
        return "BRONZE", ("Poucos dados: %d sinal(is) avaliado(s) e %d "
                          "secao(oes) do ERP. Complete os lancamentos "
                          "para subir a confianca."
                          % (sinais, len(secoes)))
    return "BRONZE", "Sem dados suficientes: confianca minima, nenhum indice inventado."


def confianca_ponte(dados, sinais):
    """(nivel_efetivo, nivel_calculado, motivo) do espelho ERP.

    Empresa espelhada sem validacao registrada e Bronze efetivo,
    mesmo que a completude da ponte calcule Prata/Ouro: o calculado
    vai como pendencia, nunca como selo automatico.
    """
    calculado, motivo = nivel_calculado_ponte(dados, sinais)
    if calculado == "BRONZE":
        return "BRONZE", calculado, motivo
    return "BRONZE", calculado, (
        motivo + " Selo efetivo Bronze: a elevacao para "
        + calculado.capitalize()
        + " exige termo LGPD novo da elevacao e validacao do "
          "administrador; sem isso nao ha selo automatico.")



def qr_relatorio_data_uri(conteudo):
    """QR Code do relatorio como SVG data URI (segno, sem servico
    externo: o conteudo nao sai do servidor). Sem a biblioteca,
    devolve None e o cabecalho mostra so o numero."""
    try:
        import io
        import segno
        buffer = io.BytesIO()
        segno.make(conteudo, error="m").save(
            buffer, kind="svg", scale=4, border=2)
        import base64
        return ("data:image/svg+xml;base64,"
                + base64.b64encode(buffer.getvalue()).decode("ascii"))
    except Exception:
        return None


def _brl_achado(valor):
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def achado_tributos(tributos):
    """Achado da Reforma só com número real espelhado, trazendo os números.

    Sem valor (bloco ausente, vazio, inválido ou só metadado), nenhum
    achado afirma espelho/valores. Destaque é rotulado como destaque
    (≠ a recolher); parte ausente não é inventada.
    """
    if not tributos_tem_valor(tributos):
        return []
    partes = []
    if tributos.get("total_antiga_recolher") is not None:
        partes.append("antiga a recolher "
                      + _brl_achado(tributos["total_antiga_recolher"]))
    if tributos.get("total_nova_recolher") is not None:
        partes.append("nova a recolher "
                      + _brl_achado(tributos["total_nova_recolher"]))
    if tributos.get("total_nova_destaque") is not None:
        partes.append("nova em destaque (destaque ≠ a recolher) "
                      + _brl_achado(tributos["total_nova_destaque"]))
    if not partes:
        detalhe = ", ".join(
            f"{campo.upper()} {_brl_achado(tributos[campo])}"
            for campo in ("icms", "iss", "pis", "cofins", "ibs", "cbs",
                          "icms_residual", "iss_residual")
            if tributos.get(campo) is not None)
        partes.append(detalhe)
    cabecalho = "Reforma Tributária"
    meta = [str(tributos[c]) for c in ("normativa", "competencia", "segmento")
            if tributos.get(c)]
    if meta:
        cabecalho += " (" + " · ".join(meta) + ")"
    texto = (cabecalho + ": " + " × ".join(partes)
             + " — valores espelhados do LcA-ERP, sem recálculo retroativo.")
    if tributos.get("aviso_contador"):
        texto += " Aviso do contador: " + tributos["aviso_contador"]
    if tributos.get("aviso_setor"):
        texto += " " + tributos["aviso_setor"]
    return [{"nivel": "observacao", "desconto": 0, "texto": texto}]



def sanitizar_segmento_operacao(bruto):
    """Espelho da operacao do segmento (colecoes proprias do ERP).

    Contrato do ERP (ponte-edras.js montarSegmentoOperacao):
    {segmento, colecoes: {nome: contagem}, vendas_segmento:
    {qtd_90d, total_90d, qtd_mes_atual, total_mes_atual, nota}}.
    So agregados sanitizados: nome de colecao em formato seguro,
    contagem inteira >= 0, totais numericos >= 0. Nome, documento
    ou contato nunca passam; campo fora do contrato e descartado.
    Bloco ausente/invalido/sem nenhuma contagem nem venda = None
    (nada e exibido nem inventado).
    """
    if not isinstance(bruto, dict):
        return None
    segmento = bruto.get("segmento")
    if not isinstance(segmento, str) or not re.fullmatch(
            r"[a-z0-9_\-]{1,60}", segmento.strip().lower()):
        return None
    colecoes = {}
    bruto_colecoes = bruto.get("colecoes")
    if isinstance(bruto_colecoes, dict):
        # ETL ligado (29/12/2026): as colecoes do espelho passam
        # pelo pipeline extrair->transformar->carregar de
        # services/etl.py. Entrada e saida identicas as do loop
        # anterior (prova: scripts/teste_etl_segmento_operacao.py,
        # oraculo = implementacao antiga): teto de 80 antes de
        # filtrar, nome fora do formato ou contagem invalida e
        # descartado (None na transformacao, nao vira 0 inventado),
        # ordem preservada. Destino e lista em memoria: nada e
        # gravado, como antes.
        def _transformar_colecao(registro):
            nome = registro.get("nome")
            if not isinstance(nome, str) or not re.fullmatch(
                    r"[a-z0-9_]{1,60}", nome):
                return None
            n = _inteiro_estrito(registro.get("qtd"))
            if n is None or n < 0:
                return None
            return {"nome": nome, "qtd": n}

        carregadas = []
        executar_pipeline(
            [{"nome": nome, "qtd": qtd}
             for nome, qtd in list(bruto_colecoes.items())[:80]],
            _transformar_colecao,
            carregadas)
        colecoes = {item["nome"]: item["qtd"] for item in carregadas}
    vendas = {"qtd_90d": 0, "total_90d": 0.0,
              "qtd_mes_atual": 0, "total_mes_atual": 0.0}
    bruto_vendas = bruto.get("vendas_segmento")
    if isinstance(bruto_vendas, dict):
        for campo in ("qtd_90d", "qtd_mes_atual"):
            n = _inteiro_estrito(bruto_vendas.get(campo))
            if n is not None and n >= 0:
                vendas[campo] = n
        for campo in ("total_90d", "total_mes_atual"):
            v = bruto_vendas.get(campo)
            if isinstance(v, (int, float)) and not isinstance(v, bool) \
                    and math.isfinite(v) and v >= 0:
                vendas[campo] = round(float(v), 2)
    if not any(colecoes.values()) and not vendas["qtd_90d"]:
        return None
    return {"segmento": segmento.strip().lower(),
            "colecoes": colecoes, "vendas_segmento": vendas}


def achado_segmento_operacao(bloco):
    """Achado da operacao do segmento, desconto 0 (nao distorce score).

    So numero real espelhado; bloco separado do faturamento do
    nucleo para nao duplicar venda vinculada ao PDV. Sem bloco,
    nenhum achado afirma operacao do segmento.
    """
    if not bloco:
        return []
    vendas = bloco["vendas_segmento"]
    registros = sum(bloco["colecoes"].values())
    texto = (
        f"Operacao do segmento ({bloco['segmento']}) espelhada do "
        f"LcA-ERP: {registros} registro(s) nas colecoes do segmento, "
        f"{vendas['qtd_90d']} venda(s)/pedido(s) em 90 dias "
        f"({_brl_achado(vendas['total_90d'])}), "
        f"{vendas['qtd_mes_atual']} no mes atual "
        f"({_brl_achado(vendas['total_mes_atual'])}) — bloco separado "
        "do faturamento do nucleo para nao duplicar venda vinculada "
        "ao PDV; so agregados, sem nome/documento/contato, exibido "
        "e descartado, nada gravado no EDRAS.")
    return [{"nivel": "observacao", "desconto": 0, "texto": texto}]

def montar_diagnostico(dados):
    """Score e achados transparentes a partir do resumo do ERP.

    Começa em 100 e desconta penalidades documentadas; cada achado
    diz o fato e o desconto. Só entra no cálculo o que veio no resumo:
    seção ausente não penaliza nem premia. Sem nenhum sinal aproveitável,
    score é None (sem dados suficientes), como no diagnóstico principal.
    """
    if not isinstance(dados, dict):
        dados = {}
    # Pessoas acompanham o diagnóstico com desconto 0, sem virar
    # sinal financeiro (empresa vazia continua com score None).
    pessoas_achados = achados_pessoas(sanitizar_pessoas(dados.get("pessoas")))
    # Reforma Tributária: tributos antiga x nova espelhados do ERP
    # entram como observação desconto 0 (não distorce score) e são
    # descartados com o payload — nada gravado no EDRAS.
    tributos = sanitizar_tributos_espelho(
        dados.get("tributos") or dados.get("reforma_tributaria"))
    tributos_achados = achado_tributos(tributos)
    acessos_achados = [achado_acessos(sanitizar_acessos(dados.get("acessos")))]
    eventos_achados = [achado_eventos(sanitizar_eventos(dados.get("eventos")))]
    logistica_espelho = sanitizar_logistica(dados.get("logistica"))
    tesouraria_espelho = sanitizar_tesouraria(dados.get("tesouraria"))
    logistica_achados = achados_logistica_tesouraria(
        logistica_espelho, tesouraria_espelho)
    delivery_espelho = sanitizar_delivery(dados.get("delivery"))
    delivery_achados = achado_delivery(delivery_espelho)
    segmento_operacao = sanitizar_segmento_operacao(
        dados.get("segmento_operacao"))
    segmento_achados = achado_segmento_operacao(segmento_operacao)
    faturamento = dados.get("faturamento") or {}
    resultado = dados.get("resultado") or {}
    contas = dados.get("contas") or {}
    estoque = dados.get("estoque") or {}

    margem_pct = _primeiro(
        _buscar(resultado, "margem"),
        _buscar(faturamento, "margem"),
    )
    if margem_pct is not None and margem_pct > 100:
        # Margem acima de 100% é impossível (lucro maior que a receita
        # com despesa >= 0): resposta malformada do ERP. O sinal é
        # ignorado — nunca vira elogio nem score premiado.
        margem_pct = None
    if margem_pct is None:
        receita = _primeiro(_buscar(resultado, "receita"),
                            _buscar(faturamento, "atual"),
                            _buscar(faturamento, "total"))
        lucro = _primeiro(_buscar(resultado, "lucro"),
                          _buscar(resultado, "resultado"))
        if receita is not None and receita > 0 and lucro is not None:
            margem_pct = round(lucro / receita * 100, 1)

    variacao_pct = _primeiro(
        _buscar(faturamento, "variacao"),
        _buscar(faturamento, "tendencia"),
        _buscar(faturamento, "crescimento"),
    )
    if variacao_pct is None:
        atual = _buscar(faturamento, "atual")
        anterior = _buscar(faturamento, "anterior")
        if atual is not None and anterior:
            variacao_pct = round((atual - anterior) / abs(anterior) * 100, 1)

    # Margem sem nenhuma despesa lancada (100% ou perto) nao e
    # sinal: e ausencia de lancamento, nao folga comprovada.
    despesas_90 = _buscar(resultado, "despesas")
    if margem_pct is not None and margem_pct > 0 and not despesas_90:
        margem_pct = None
    vencidas_qtd = _primeiro(_buscar(contas, "vencid", "qtd"),
                             _buscar(contas, "vencid", "quantidade"),
                             _buscar(contas, "vencid", "titulos"))
    vencidas_valor = _primeiro(_buscar(contas, "vencid", "valor"),
                               _buscar(contas, "vencid", "total"))
    abaixo_minimo = _primeiro(_buscar(estoque, "abaixo", "minimo"),
                              _buscar(estoque, "minimo", "qtd"),
                              _buscar(estoque, "critico"))

    # Sem atividade nenhuma (empresa vazia: tudo zero/ausente), score é
    # nulo — "nenhuma conta vencida" + "estoque ok" não viram 100
    # inventado para quem não tem dado nenhum.
    vendas = dados.get("vendas") or {}
    atividade = [
        _buscar(resultado, "receita"), _buscar(resultado, "despesa"),
        _buscar(resultado, "resultado"),
        _buscar(faturamento, "atual"), _buscar(faturamento, "anterior"),
        _buscar(faturamento, "total"),
        _buscar(contas, "receber"), _buscar(contas, "pagar"),
        vencidas_valor, _buscar(estoque, "valor"),
        _buscar(vendas, "qtd"), vencidas_qtd,
        _buscar(estoque, "itens"), abaixo_minimo,
        (logistica_espelho.get("faturamento_cliente") or {}).get("mes_atual_total")
        if not logistica_espelho.get("sem_dados") else None,
        (logistica_espelho.get("armazem_seco") or {}).get("armazenadas")
        if not logistica_espelho.get("sem_dados") else None,
        (logistica_espelho.get("frio_sensivel") or {}).get("armazenadas")
        if not logistica_espelho.get("sem_dados") else None,
    ]
    if not any(v is not None and v != 0 for v in atividade):
        return {
            "score": None,
            "achados": [{"nivel": "observacao", "desconto": 0,
                         "texto": "Sem dados suficientes para o diagnóstico: a empresa ainda não tem vendas, contas ou estoque no período."}]
                       + pessoas_achados + acessos_achados + eventos_achados + tributos_achados + logistica_achados + delivery_achados + segmento_achados,
            "tributos_reforma": tributos,
            "segmento_operacao": segmento_operacao,
            "sinais_avaliados": 0,
            "nivel_confianca": confianca_ponte(dados, 0)[0],
            "nivel_calculado_ponte": confianca_ponte(dados, 0)[1],
            "confianca_motivo": confianca_ponte(dados, 0)[2],
        }

    achados = []
    penalidade = 0.0
    sinais = 0

    # Resultado negativo sem margem calculável (sem receita ou receita
    # negativa): penaliza igual à margem negativa, sem inventar margem.
    resultado_90d = _buscar(resultado, "resultado")
    if margem_pct is None and resultado_90d is not None and resultado_90d < 0:
        sinais += 1
        penalidade += 30
        valor_txt = f"R$ {abs(resultado_90d):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        achados.append({"nivel": "critico", "desconto": 30,
                        "texto": f"Resultado negativo de {valor_txt} no período, sem faturamento que sustente as despesas."})

    if margem_pct is not None:
        sinais += 1
        if margem_pct < 0:
            penalidade += 30
            achados.append({"nivel": "critico", "desconto": 30,
                            "texto": f"Margem negativa ({margem_pct:.1f}%): a operação está gastando mais do que fatura no período."})
        elif margem_pct < 5:
            penalidade += 15
            achados.append({"nivel": "atencao", "desconto": 15,
                            "texto": f"Margem apertada ({margem_pct:.1f}%): pouco fôlego para imprevistos e investimento."})
        elif margem_pct < 10:
            penalidade += 5
            achados.append({"nivel": "observacao", "desconto": 5,
                            "texto": f"Margem de {margem_pct:.1f}%: saudável, mas com espaço para melhorar preço ou custo."})
        else:
            achados.append({"nivel": "positivo", "desconto": 0,
                            "texto": f"Margem de {margem_pct:.1f}%: operação com boa folga no período."})

    if (vencidas_qtd is not None and vencidas_qtd < 0) or (vencidas_valor is not None and vencidas_valor < 0):
        vencidas_qtd = vencidas_valor = None
    contas_atividade = sum(
        v for v in (_buscar(contas, "receber"), _buscar(contas, "pagar"),
                    vencidas_valor) if v)
    if (vencidas_qtd is not None or vencidas_valor is not None) and \
            (contas_atividade > 0 or (vencidas_qtd or 0) > 0):
        sinais += 1
        qtd = int(vencidas_qtd or 0)
        valor = vencidas_valor or 0.0
        if qtd > 0 or valor > 0:
            desconto = 20 if valor >= 10000 or qtd >= 20 else 10
            penalidade += desconto
            detalhe = f"{qtd} título(s)" if qtd else "títulos"
            if valor:
                detalhe += f" somando R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            achados.append({"nivel": "critico" if desconto == 20 else "atencao",
                            "desconto": desconto,
                            "texto": f"Contas vencidas: {detalhe}. Dinheiro parado ou risco de juros e protesto — priorizar cobrança/negociação."})
        else:
            achados.append({"nivel": "positivo", "desconto": 0,
                            "texto": "Nenhuma conta vencida no período: financeiro em dia."})

    estoque_atividade = (_buscar(estoque, "itens") or 0) > 0 or \
        (_buscar(estoque, "valor") or 0) > 0 or (abaixo_minimo or 0) > 0
    if abaixo_minimo is not None and abaixo_minimo >= 0 and estoque_atividade:
        sinais += 1
        itens = int(abaixo_minimo)
        if itens > 0:
            desconto = 15 if itens >= 20 else 8
            penalidade += desconto
            achados.append({"nivel": "atencao", "desconto": desconto,
                            "texto": f"{itens} item(ns) de estoque abaixo do mínimo: risco de ruptura e venda perdida; revisar ponto de reposição."})
        else:
            achados.append({"nivel": "positivo", "desconto": 0,
                            "texto": "Estoque sem itens abaixo do mínimo."})

    if variacao_pct is not None:
        sinais += 1
        if variacao_pct <= -10:
            penalidade += 15
            achados.append({"nivel": "critico", "desconto": 15,
                            "texto": f"Faturamento em queda de {abs(variacao_pct):.1f}% frente ao período anterior: investigar causa (preço, demanda, ruptura)."})
        elif variacao_pct < 0:
            penalidade += 5
            achados.append({"nivel": "observacao", "desconto": 5,
                            "texto": f"Faturamento recuou {abs(variacao_pct):.1f}% frente ao período anterior: acompanhar de perto."})
        elif variacao_pct > 0:
            achados.append({"nivel": "positivo", "desconto": 0,
                            "texto": f"Faturamento cresceu {variacao_pct:.1f}% frente ao período anterior."})

    if sinais == 0:
        return {
            "score": None,
            "achados": [{"nivel": "observacao", "desconto": 0,
                         "texto": "Sem dados suficientes para o diagnóstico: o resumo do ERP veio vazio ou sem os indicadores esperados."}]
                       + pessoas_achados + acessos_achados + eventos_achados + tributos_achados + logistica_achados + delivery_achados + segmento_achados,
            "tributos_reforma": tributos,
            "segmento_operacao": segmento_operacao,
            "sinais_avaliados": 0,
            "nivel_confianca": confianca_ponte(dados, 0)[0],
            "nivel_calculado_ponte": confianca_ponte(dados, 0)[1],
            "confianca_motivo": confianca_ponte(dados, 0)[2],
        }

    nivel, calculado, motivo = confianca_ponte(dados, sinais)
    # Score 100 exige base real (>=3 sinais validos, sem
    # penalidade); pouco sinal positivo nao vira 100 inventado.
    score = round(max(0.0, min(100.0, 100.0 - penalidade)), 1)
    if penalidade == 0 and sinais < 3:
        score = None
        achados.append({"nivel": "observacao", "desconto": 0,
                        "texto": "Sinais insuficientes para score: "
                                 f"{sinais} sinal(is) valido(s); "
                                 "score nao inventado."})
    return {
        "score": score,
        "achados": achados + pessoas_achados + acessos_achados + eventos_achados + tributos_achados + logistica_achados + delivery_achados + segmento_achados,
        "tributos_reforma": tributos,
        "segmento_operacao": segmento_operacao,
        "sinais_avaliados": sinais,
        "nivel_confianca": nivel,
        "nivel_calculado_ponte": calculado,
        "confianca_motivo": motivo,
    }


def sanitizar_autorizadas_erp(bruto):
    """Lista de empresas do ERP com ponte autorizada (verde ligado).

    Contrato do ERP: {ok, empresas:[{empresa_id, nome, segmento,
    autorizado_em}]} — so quem autorizou entra; revogou, sai da
    lista e para de mostrar no EDRAS. Item invalido e descartado,
    duplicado por empresa_id conta uma vez.
    """
    if not isinstance(bruto, dict) or not isinstance(bruto.get("empresas"), list):
        return None
    saida = []
    vistos = set()
    for item in bruto["empresas"][:1000]:
        if not isinstance(item, dict):
            continue
        empresa_id = _inteiro_estrito(item.get("empresa_id"))
        if empresa_id is None or empresa_id <= 0 or empresa_id in vistos:
            continue
        vistos.add(empresa_id)
        nome = item.get("nome")
        segmento = item.get("segmento")
        autorizado_em = item.get("autorizado_em")
        adm_matricula = item.get("adm_matricula")
        adm_nome = item.get("adm_nome")
        saida.append({
            "erp_empresa_id": empresa_id,
            "nome": nome[:160] if isinstance(nome, str) and nome.strip()
                    else f"Empresa {empresa_id} (LcA-ERP)",
            "segmento": segmento[:60] if isinstance(segmento, str)
                        and segmento.strip() else None,
            "autorizado_em": autorizado_em[:40]
                             if isinstance(autorizado_em, str) else None,
            "adm_matricula": adm_matricula[:80]
                             if isinstance(adm_matricula, str)
                             and adm_matricula.strip() else None,
            "adm_nome": adm_nome[:160]
                        if isinstance(adm_nome, str)
                        and adm_nome.strip() else None,
        })
    return saida


def buscar_autorizadas_erp():
    """Empresas autorizadas no ERP agora, ou None se ponte inacessivel.

    Regra Leandro 23/12/2026: deu verde no ERP, mostra no EDRAS sem
    vinculo manual; desligou, para de mostrar. A fonte e o ERP
    servidor-a-servidor com o segredo da ponte; sem segredo ou ERP
    fora, None honesto (radar avisa, nao inventa lista).
    """
    segredo = os.getenv("PONTE_EDRAS_SECRET", "").strip()
    if not segredo:
        return None
    base = (os.getenv("ERP_BASE_URL") or ERP_BASE_URL_PADRAO).strip().rstrip("/")
    try:
        resp = requests.get(
            f"{base}/api/ponte-edras/autorizadas",
            headers={"X-Ponte-Secret": segredo},
            timeout=TIMEOUT_SEGUNDOS,
        )
    except requests.RequestException as e:
        current_app.logger.warning(
            f"ponte-erp autorizadas: falha ao falar com o ERP: {e}")
        return None
    if resp.status_code != 200:
        current_app.logger.warning(
            f"ponte-erp autorizadas: ERP respondeu {resp.status_code}")
        return None
    try:
        autorizadas = sanitizar_autorizadas_erp(resp.json())
    except ValueError:
        return None
    if autorizadas:
        # Backfill: empresa que ja estava verde antes do usuario
        # automatico existir ganha o usuario EDRAS do ADM sem
        # precisar desligar/religar. Idempotente; quem esta fora da
        # lista (desligado/revogado) nunca e habilitado aqui.
        try:
            with _get_db() as conn, conn.cursor() as cur:
                for item in autorizadas:
                    if item.get("adm_matricula"):
                        _provisionar_usuario_espelhado(
                            cur, item["erp_empresa_id"],
                            item["adm_matricula"],
                            nome=item.get("adm_nome"),
                            empresa_nome=item.get("nome"),
                            segmento=item.get("segmento"),
                            ativo=True)
                conn.commit()
        except Exception as e:
            current_app.logger.warning(
                f"ponte-erp autorizadas backfill usuario: {e}")
    return autorizadas


def _buscar_diagnostico_erp(empresa_id):
    """Diagnostico da ponte pelo codigo ERP.

    Devolve (dados, None) ou (None, (resposta, status)). Compartilhado
    entre o administrador (Console ADM, puxa o relatorio de qualquer
    espelhada) e o cliente (meu-360, so a propria empresa vinculada).
    Verde desligado no ERP = 403 sem_autorizacao, sem dado velho.
    """

    segredo = os.getenv("PONTE_EDRAS_SECRET", "").strip()
    if not segredo:
        return None, (jsonify({
            "erro": "A ponte com o LcA-ERP está desligada: falta configurar "
                    "PONTE_EDRAS_SECRET no EDRAS 360° (mesmo segredo nos dois sistemas).",
            "codigo": "ponte_desligada",
        }), 503)

    base = (os.getenv("ERP_BASE_URL") or ERP_BASE_URL_PADRAO).strip().rstrip("/")
    try:
        resp = requests.get(
            f"{base}/api/ponte-edras/diagnostico",
            params={"empresa_id": empresa_id},
            headers={"X-Ponte-Secret": segredo},
            timeout=TIMEOUT_SEGUNDOS,
        )
    except requests.RequestException as e:
        current_app.logger.warning(f"ponte-erp: falha ao falar com o ERP: {e}")
        return None, (jsonify({
            "erro": "Não foi possível falar com o LcA-ERP agora. "
                    "Confira se o ERP está no ar e tente novamente.",
            "codigo": "erp_inacessivel",
        }), 502)

    if resp.status_code == 403:
        return None, (jsonify({
            "erro": "Esta empresa ainda não autorizou o EDRAS 360°. "
                    "A empresa precisa autorizar no painel do LcA-ERP "
                    "(autorização registrada e revogável) para o diagnóstico ser gerado.",
            "codigo": "sem_autorizacao",
        }), 403)
    if resp.status_code == 401:
        return None, (jsonify({
            "erro": "O LcA-ERP recusou o segredo da ponte. Confira se "
                    "PONTE_EDRAS_SECRET é o mesmo nos dois sistemas.",
            "codigo": "segredo_invalido",
        }), 502)
    if resp.status_code == 503:
        return None, (jsonify({
            "erro": "A ponte não está configurada no LcA-ERP "
                    "(falta o segredo do lado do ERP).",
            "codigo": "ponte_nao_configurada_erp",
        }), 503)
    if resp.status_code == 404:
        return None, (jsonify({
            "erro": "Empresa não encontrada no LcA-ERP. Confira o código da empresa.",
            "codigo": "empresa_nao_encontrada",
        }), 404)
    if resp.status_code != 200:
        current_app.logger.warning(
            f"ponte-erp: ERP respondeu {resp.status_code} para empresa {empresa_id}")
        return None, (jsonify({
            "erro": "O LcA-ERP respondeu com erro ao gerar o resumo. "
                    "Tente novamente mais tarde.",
            "codigo": "erro_erp",
        }), 502)

    try:
        dados = resp.json()
    except ValueError:
        return None, (jsonify({
            "erro": "O LcA-ERP devolveu uma resposta que não é um resumo válido.",
            "codigo": "resposta_invalida",
        }), 502)
    if not isinstance(dados, dict):
        return None, (jsonify({
            "erro": "O LcA-ERP devolveu uma resposta que não é um resumo válido.",
            "codigo": "resposta_invalida",
        }), 502)

    return dados, None


def _apie_da_espelhada(empresa_id):
    """Ultima APIE da empresa espelhada, pelo vinculo/usuario no
    banco. Sem registro ou banco fora: aguardando APIE honesto --
    perfil nunca e inventado do espelho."""
    from services import apie_perfil as apie
    try:
        with _get_db() as conn, conn.cursor() as cur:
            empresa_edras = None
            for tabela in ("ponte_erp_vinculos", "ponte_erp_usuarios"):
                try:
                    cur.execute(
                        f"/*apie:ponte-{tabela}*/ SELECT empresa_id "
                        f"FROM public.{tabela} "
                        "WHERE erp_empresa_id=%s LIMIT 1",
                        (int(empresa_id),))
                    row = cur.fetchone()
                except Exception:
                    row = None
                if row:
                    empresa_edras = str(dict(row)["empresa_id"])
                    break
            if not empresa_edras:
                conn.commit()
                return apie._publico(None)
            perfil = apie.perfil_atual(cur, "EMPRESA", empresa_edras)
            conn.commit()
            return perfil
    except Exception as e:
        current_app.logger.warning(f"ponte-erp apie: {e}")
        return apie._publico(None)


def _payload_diagnostico_ponte(dados, empresa_id, fonte_registro):
    diagnostico = montar_diagnostico(dados)
    # APIE: sem perfil vigente o diagnostico fica incompleto --
    # score/rating suprimidos e nenhuma recomendacao de
    # investimento; os agregados espelhados continuam visiveis.
    from services import apie_perfil as apie
    perfil_apie = _apie_da_espelhada(empresa_id)
    diagnostico_completo = bool(perfil_apie.get("vigente"))
    if not diagnostico_completo:
        diagnostico = dict(diagnostico)
        diagnostico["score"] = None
        diagnostico["achados"] = [{
            "nivel": "atencao", "desconto": 0,
            "texto": ("Diagnóstico incompleto — aguardando APIE "
                      "(Análise do Perfil do Investidor "
                      "Empresário): sem o perfil vigente não há "
                      "score, rating nem recomendação de "
                      "investimento. "
                      + (perfil_apie.get("mensagem") or "")),
        }] + list(diagnostico.get("achados") or [])
    # Protocolo persistido do relatorio: numero do hash do conteudo
    # real espelhado -- reimprimir o mesmo relatorio reutiliza o
    # mesmo numero; QR so com a URL de verificacao + numero, sem
    # dado do cliente na URL.
    from services import relatorio_protocolo as protocolo
    indicadores = {
        **sanitizar_indicadores_base(dados),
        "pessoas": sanitizar_pessoas(dados.get("pessoas")),
        "acessos": sanitizar_acessos(dados.get("acessos")),
        "eventos": sanitizar_eventos(dados.get("eventos")),
        "suporte_master": sanitizar_suporte_master(
            dados.get("suporte_master")),
        "logistica": sanitizar_logistica(dados.get("logistica")),
        "delivery": sanitizar_delivery(dados.get("delivery")),
        "tesouraria": sanitizar_tesouraria(dados.get("tesouraria")),
        "segmento_operacao": sanitizar_segmento_operacao(
            dados.get("segmento_operacao")),
    }
    empresa_payload = dados.get("empresa") or {}
    nome_empresa = (
        empresa_payload.get("nome")
        or empresa_payload.get("razao_social")
        or ("Empresa %s" % int(empresa_id))
    ) if isinstance(empresa_payload, dict) else (
        "Empresa %s" % int(empresa_id))
    identidade = {
        "erp_empresa_id": int(empresa_id),
        "empresa": empresa_payload,
        "indicadores": indicadores,
        "score": diagnostico.get("score"),
        "achados": diagnostico.get("achados"),
        "apie": {k: perfil_apie.get(k) for k in (
            "vigente", "status", "perfil", "pontuacao",
            "leitura_empresario", "respondido_em", "valido_ate")},
        "nivel_confianca": diagnostico.get("nivel_confianca"),
        "sinais_avaliados": diagnostico.get("sinais_avaliados"),
    }
    emitido = None
    try:
        with _get_db() as conn, conn.cursor() as cur:
            emitido = protocolo.emitir_protocolo(
                cur, identidade, escopo_tipo="EMPRESA_ESPELHADA",
                escopo_id=int(empresa_id),
                erp_empresa_id=int(empresa_id),
                empresa_nome=nome_empresa,
                nivel_confianca=diagnostico.get("nivel_confianca"),
                fonte="ponte_erp")
            conn.commit()
    except Exception as e:
        current_app.logger.warning(
            f"ponte-erp: protocolo do relatorio falhou: {e}")
    if emitido:
        numero_relatorio = emitido["numero_relatorio"]
        emitido_em = emitido["emitido_em"]
    else:
        numero_relatorio = protocolo.numero_do_hash(
            protocolo.hash_conteudo(identidade))
        emitido_em = None
    try:
        base_url = request.host_url.rstrip("/")
    except Exception:
        base_url = None
    url_verificacao = protocolo.url_verificacao(
        numero_relatorio, base=base_url)
    qr_code = protocolo.qr_data_uri(url_verificacao)
    # So o metadado minimo vai ao registro do Administrador Geral,
    # best-effort: falha no registro nao derruba o diagnostico.
    try:
        from routes.routes_admin_geral import (
            montar_registro_diagnostico, registrar_diagnostico)
        registrar_diagnostico(_get_db, montar_registro_diagnostico(
            fonte_registro, diagnostico.get("score"),
            erp_empresa_id=int(empresa_id),
            numero_relatorio=numero_relatorio,
            nivel_confianca=diagnostico.get("nivel_confianca"),
            empresa_nome=nome_empresa))
    except Exception as e:
        current_app.logger.warning(
            f"ponte-erp: registro do diagnóstico falhou: {e}")
    return {
        "ok": True,
        "empresa": dados.get("empresa") or {"id": int(empresa_id)},
        "autorizado_em": dados.get("autorizado_em"),
        "gerado_em": dados.get("gerado_em"),
        "periodo": dados.get("periodo"),
        "indicadores": indicadores,
        "score": diagnostico["score"],
        "achados": diagnostico["achados"],
        "apie": perfil_apie,
        "diagnostico_completo": diagnostico_completo,
        "rating_itens_considerados": [apie.item_considerado(perfil_apie)],
        # Tributos antiga x nova espelhados (plano + aninhado
        # sanitizados; null honesto quando o ERP não enviou valores).
        "tributos_reforma": diagnostico.get("tributos_reforma"),
        # Operacao do segmento espelhada (agregados sanitizados;
        # null honesto quando o ERP nao enviou o bloco).
        "segmento_operacao": diagnostico.get("segmento_operacao"),
        "sinais_avaliados": diagnostico["sinais_avaliados"],
        "numero_relatorio": numero_relatorio,
        "nivel_confianca": diagnostico.get("nivel_confianca"),
        "nivel_efetivo": diagnostico.get("nivel_confianca"),
        "nivel_calculado_ponte": diagnostico.get(
            "nivel_calculado_ponte"),
        "confianca_motivo": diagnostico.get("confianca_motivo"),
        "emitido_em": emitido_em,
        "url_verificacao": url_verificacao,
        "qr_code": qr_code,
    }



@ponte_erp_bp.route("/api/ponte-erp/diagnostico", methods=["GET", "OPTIONS"])
@admin_required_api
def diagnostico_ponte_erp():
    """Administrador puxa o relatorio 360 de uma espelhada (Console)."""
    empresa_id = (request.args.get("empresa_id") or "").strip()
    if not re.fullmatch(r"[0-9]+", empresa_id) or int(empresa_id) <= 0:
        return jsonify({
            "erro": "Informe o código (número) da empresa no LcA-ERP.",
            "codigo": "empresa_id_invalido",
        }), 400
    dados, erro = _buscar_diagnostico_erp(int(empresa_id))
    if erro:
        return erro
    return jsonify(_payload_diagnostico_ponte(
        dados, int(empresa_id), "ponte_erp")), 200


@ponte_erp_bp.route("/api/ponte-erp/meu-360", methods=["GET", "OPTIONS"])
@login_required_api
def meu_360_ponte_erp():
    """Visao 360 do proprio cliente espelhado (regra Leandro 23/12).

    Administrador so puxa o relatorio pelo Console ADM; quem tem a
    visao 360 e o cliente, e so a dele: a empresa vem da sessao e do
    vinculo gravado, nunca de parametro -- pedir outra empresa nao
    existe nesta rota. Sem vinculo ou verde desligado no ERP, a
    resposta e honesta (ligado=False) e nenhum dado velho e mostrado
    como atual. CEO/grupo nao tem papel proprio no EDRAS: grupo so
    pelo Console ADM; aqui cada conta ve a propria empresa.
    """
    ctx = _ctx_usuario()
    if _eh_admin(ctx):
        return jsonify({
            "erro": "Administrador puxa o relatório 360° pelo Console ADM. "
                    "A visão 360° desta rota é a do próprio cliente.",
            "codigo": "admin_use_console",
        }), 403
    empresa_id = str(ctx.get("empresa_id") or "").strip()
    if not empresa_id:
        return jsonify({
            "ok": True, "ligado": False, "motivo": "sem_vinculo",
            "mensagem": "Sua conta ainda não está vinculada a uma empresa "
                        "do LcA-ERP. Cadastre-se no EDRAS 360° com a sua "
                        "própria senha e peça o vínculo da sua empresa; "
                        "ninguém cria senha por você.",
        }), 200
    try:
        with _get_db() as conn, conn.cursor() as cur:
            cancelada = _assinatura_cancelada(cur, empresa_id)
            erp_empresa_id = _vinculo_da_empresa(cur, empresa_id)
            conn.commit()
    except Exception as e:
        current_app.logger.warning(f"ponte-erp meu-360: banco: {e}")
        return jsonify({
            "ok": True, "ligado": False, "motivo": "estado_indisponivel",
            "mensagem": MENSAGENS_ESTADO["estado_indisponivel"],
        }), 200
    if cancelada:
        return jsonify({
            "ok": True, "ligado": False, "motivo": "assinatura_cancelada",
            "mensagem": MENSAGENS_ESTADO["assinatura_cancelada"],
        }), 200
    if not erp_empresa_id:
        return jsonify({
            "ok": True, "ligado": False, "motivo": "sem_vinculo",
            "mensagem": "Sua empresa ainda não está vinculada a uma empresa "
                        "do LcA-ERP. Com o verde ligado no ERP e o vínculo "
                        "feito, sua visão 360° espelhada aparece aqui.",
        }), 200
    dados, erro = _buscar_diagnostico_erp(int(erp_empresa_id))
    if erro:
        resposta, status = erro
        if status == 403:
            # Verde desligado/revogado no ERP: corta na hora.
            return jsonify({
                "ok": True, "ligado": False, "motivo": "nao_autorizado",
                "mensagem": "O espelho está desconectado: o verde foi "
                            "desligado no LcA-ERP e nenhum dado atualizado "
                            "é mostrado. Ligue o interruptor EDRAS no menu "
                            "do ERP e aceite o LGPD para voltar a ver.",
            }), 200
        return erro
    payload = _payload_diagnostico_ponte(
        dados, int(erp_empresa_id), "ponte_erp_cliente")
    payload.update({
        "ligado": True, "visao": "cliente",
        "erp_empresa_id": int(erp_empresa_id),
    })
    return jsonify(payload), 200




def _email_usuario_espelhado(erp_empresa_id, matricula):
    slug = re.sub(r"[^a-z0-9]+", "-", str(matricula).lower()).strip("-")
    return f"erp{int(erp_empresa_id)}-{slug or 'adm'}@espelhado.edras360.local"


def _provisionar_usuario_espelhado(cur, erp_empresa_id, matricula,
                                   nome=None, empresa_nome=None,
                                   segmento=None, ativo=True):
    """Cria/habilita (ou desabilita) o usuario EDRAS do ADM do ERP.

    Idempotente por (empresa ERP, matricula): religar reabilita o
    mesmo usuario, sem duplicar empresa nem usuario. Empresa EDRAS
    reaproveita o vinculo existente; sem vinculo, cria a empresa
    espelhada e o vinculo. Desabilitar nao apaga historico.
    """
    from routes.routes_saas import _inserir
    from services.reforma_tributaria import setor_codigo_do_segmento
    from werkzeug.security import generate_password_hash

    _garantir_tabela_vinculos(cur)
    cur.execute(DDL_USUARIOS_ESPELHADOS)
    matricula = str(matricula).strip()
    cur.execute(
        "SELECT usuario_id, empresa_id FROM public.ponte_erp_usuarios "
        "WHERE erp_empresa_id = %s AND LOWER(matricula) = LOWER(%s) "
        "LIMIT 1", (int(erp_empresa_id), matricula))
    existente = cur.fetchone()
    # Empresa ja provisionada antes do mapa do segmento (ex.:
    # logistica_armazens gravado SEM_SETOR) ganha o setor certo na
    # sincronizacao, sem sobrescrever setor ja definido.
    setor_novo = setor_codigo_do_segmento(segmento)
    if ativo and setor_novo != "SEM_SETOR":
        cur.execute(
            "UPDATE public.empresas SET setor_codigo = %s "
            "WHERE id::text IN (SELECT empresa_id::text FROM "
            "public.ponte_erp_vinculos WHERE erp_empresa_id = %s) "
            "AND (setor_codigo IS NULL OR setor_codigo = 'SEM_SETOR')",
            (setor_novo, int(erp_empresa_id)))
    if existente:
        cur.execute(
            "UPDATE public.ponte_erp_usuarios SET ativo = %s, "
            "atualizado_em = now() WHERE erp_empresa_id = %s "
            "AND LOWER(matricula) = LOWER(%s)",
            (bool(ativo), int(erp_empresa_id), matricula))
        cur.execute(
            "UPDATE public.usuarios SET ativo = %s WHERE id::text = %s",
            (bool(ativo), str(existente["usuario_id"])))
        return {"usuario_id": str(existente["usuario_id"]),
                "empresa_id": str(existente["empresa_id"]),
                "criado": False, "ativo": bool(ativo)}
    if not ativo:
        return {"usuario_id": None, "empresa_id": None,
                "criado": False, "ativo": False}
    cur.execute(
        "SELECT empresa_id FROM public.ponte_erp_vinculos "
        "WHERE erp_empresa_id = %s LIMIT 1", (int(erp_empresa_id),))
    vinculo = cur.fetchone()
    if vinculo:
        empresa_id = str(vinculo["empresa_id"])
    else:
        empresa = _inserir(cur, "empresas", {
            "nome": empresa_nome or f"Empresa {int(erp_empresa_id)} (LcA-ERP)",
            "razao_social": empresa_nome
                or f"Empresa {int(erp_empresa_id)} (LcA-ERP)",
            "setor_codigo": setor_codigo_do_segmento(segmento),
            "porte": "ME",
        })
        empresa_id = str(empresa["id"])
        cur.execute(
            "INSERT INTO public.ponte_erp_vinculos "
            "(empresa_id, erp_empresa_id, vinculado_por) "
            "VALUES (%s, %s, %s) ON CONFLICT (empresa_id) DO NOTHING",
            (empresa_id, int(erp_empresa_id), "verde-erp"))
    email = _email_usuario_espelhado(erp_empresa_id, matricula)
    cur.execute(
        "SELECT id FROM public.usuarios WHERE LOWER(email) = %s LIMIT 1",
        (email,))
    usuario_existente = cur.fetchone()
    if usuario_existente:
        usuario_id = str(usuario_existente["id"])
        cur.execute(
            "UPDATE public.usuarios SET ativo = TRUE, empresa_id = %s "
            "WHERE id::text = %s", (empresa_id, usuario_id))
    else:
        usuario = _inserir(cur, "usuarios", {
            "empresa_id": empresa_id,
            "nome": nome or matricula,
            "email": email,
            # Aleatorio inutilizavel: a senha real vive so no ERP.
            "senha_hash": generate_password_hash(secrets.token_hex(32)),
            "perfil": "ADMIN_CLIENTE",
            "role": "ADMIN_CLIENTE",
            "ativo": True,
        }, obrigatorias=("email", "senha_hash"))
        usuario_id = str(usuario["id"])
    cur.execute(
        "INSERT INTO public.ponte_erp_usuarios "
        "(erp_empresa_id, matricula, usuario_id, empresa_id, ativo) "
        "VALUES (%s, %s, %s, %s, TRUE) "
        "ON CONFLICT (erp_empresa_id, matricula) DO UPDATE SET "
        "usuario_id = EXCLUDED.usuario_id, "
        "empresa_id = EXCLUDED.empresa_id, ativo = TRUE, "
        "atualizado_em = now()",
        (int(erp_empresa_id), matricula, usuario_id, empresa_id))
    return {"usuario_id": usuario_id, "empresa_id": empresa_id,
            "criado": True, "ativo": True, "email": email}


def _segredo_ponte_ok():
    segredo = os.getenv("PONTE_EDRAS_SECRET", "").strip()
    recebido = (request.headers.get("X-Ponte-Secret") or "").strip()
    return bool(segredo) and secrets.compare_digest(recebido, segredo)


@ponte_erp_bp.route("/api/ponte-erp/usuario-espelhado/estado",
                    methods=["POST", "OPTIONS"])
def usuario_espelhado_estado():
    """ERP avisa ligou/desligou o verde: cria/habilita/desabilita.

    Servidor-a-servidor com o segredo da ponte. So o ADM que ligou
    entra (matricula dele); nenhum outro usuario do ERP ganha
    acesso automatico por esta rota.
    """
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    if not _segredo_ponte_ok():
        return jsonify({"erro": "Segredo da ponte inválido ou ausente.",
                        "codigo": "segredo_invalido"}), 401
    dados = request.get_json(silent=True) or {}
    erp_id = _inteiro_estrito(dados.get("erp_empresa_id"))
    matricula = str(dados.get("matricula") or "").strip()
    autorizado = dados.get("autorizado")
    if not erp_id or erp_id <= 0 or not matricula \
            or not isinstance(autorizado, bool):
        return jsonify({"erro": "Informe erp_empresa_id, matricula e "
                                "autorizado (true/false).",
                        "codigo": "dados_invalidos"}), 400
    try:
        with _get_db() as conn, conn.cursor() as cur:
            resultado = _provisionar_usuario_espelhado(
                cur, erp_id, matricula,
                nome=str(dados.get("nome") or "")[:160] or None,
                empresa_nome=str(dados.get("empresa_nome") or "")[:160]
                or None,
                segmento=str(dados.get("segmento") or "")[:60] or None,
                ativo=autorizado)
            conn.commit()
    except Exception as e:
        current_app.logger.warning(
            f"ponte-erp usuario-espelhado estado: {e}")
        return jsonify({"erro": "Não foi possível sincronizar o usuário "
                                "agora."}), 503
    return jsonify({"ok": True, "autorizado": autorizado, **resultado}), 200


@ponte_erp_bp.route("/api/ponte-erp/login-matricula",
                    methods=["POST", "OPTIONS"])
def login_matricula_erp():
    """Login do cliente espelhado: codigo da empresa + matricula do
    ERP + mesma senha do ERP, validada contra o ERP (SSO interno).

    Matricula igual em empresas diferentes nao mistura: o codigo da
    empresa desambigua e a sessao nasce so daquela empresa.
    """
    if request.method == "OPTIONS":
        return jsonify({"ok": True}), 200
    dados = request.get_json(silent=True) or {}
    erp_id = _inteiro_estrito(
        dados.get("empresa_codigo") or dados.get("erp_empresa_id"))
    matricula = str(dados.get("matricula") or "").strip()
    senha = str(dados.get("senha") or "")
    if not erp_id or erp_id <= 0 or not matricula or not senha:
        return jsonify({"ok": False,
                        "erro": "Informe código da empresa, matrícula "
                                "do LcA-ERP e senha."}), 400
    from services.login_seguranca import (
        MENSAGEM_BLOQUEIO, MENSAGENS_BLOQUEIO, login_registrar_falha,
        login_registrar_sucesso, login_segundos_bloqueio)
    ip = request.remote_addr or "sem-ip"
    chave = f"erp:{erp_id}:{matricula.lower()}"
    espera = login_segundos_bloqueio(ip, chave)
    if espera:
        resp = jsonify({"ok": False, "erro": MENSAGEM_BLOQUEIO,
                        "mensagens": MENSAGENS_BLOQUEIO,
                        "retry_after": espera})
        resp.headers["Retry-After"] = str(espera)
        return resp, 429
    segredo = os.getenv("PONTE_EDRAS_SECRET", "").strip()
    if not segredo:
        return jsonify({"ok": False,
                        "erro": "A ponte com o LcA-ERP está desligada."}), 503
    base = (os.getenv("ERP_BASE_URL") or ERP_BASE_URL_PADRAO).strip().rstrip("/")
    try:
        resp = requests.post(
            f"{base}/api/ponte-edras/validar-acesso",
            json={"empresa_id": erp_id, "matricula": matricula,
                  "senha": senha},
            headers={"X-Ponte-Secret": segredo},
            timeout=TIMEOUT_ESTADO_SEGUNDOS + 10)
        corpo = resp.json()
    except (requests.RequestException, ValueError):
        return jsonify({"ok": False,
                        "erro": "Não foi possível falar com o LcA-ERP "
                                "agora. Tente novamente."}), 502
    if resp.status_code == 403 and isinstance(corpo, dict) \
            and corpo.get("codigo") == "verde_desligado":
        # Desligou: desabilita o usuario espelhado na hora.
        try:
            with _get_db() as conn, conn.cursor() as cur:
                _provisionar_usuario_espelhado(
                    cur, erp_id, matricula, ativo=False)
                conn.commit()
        except Exception:
            pass
        return jsonify({
            "ok": False, "codigo": "verde_desligado",
            "erro": "Acesso desabilitado: o EDRAS está desligado no "
                    "LcA-ERP. Ligue o interruptor EDRAS no menu do ERP "
                    "e aceite o LGPD para voltar a entrar.",
        }), 403
    if resp.status_code != 200 or not isinstance(corpo, dict) \
            or corpo.get("ok") is not True:
        login_registrar_falha(ip, chave)
        return jsonify({"ok": False,
                        "erro": "Código da empresa, matrícula ou senha "
                                "inválidos."}), 401
    login_registrar_sucesso(ip, chave)
    try:
        with _get_db() as conn, conn.cursor() as cur:
            resultado = _provisionar_usuario_espelhado(
                cur, erp_id, matricula,
                nome=str(corpo.get("nome") or "")[:160] or None,
                empresa_nome=str(corpo.get("empresa_nome") or "")[:160]
                or None,
                segmento=str(corpo.get("segmento") or "")[:60] or None,
                ativo=True)
            conn.commit()
    except Exception as e:
        current_app.logger.warning(f"ponte-erp login-matricula: {e}")
        return jsonify({"ok": False,
                        "erro": "Não foi possível abrir o seu acesso "
                                "agora. Tente novamente."}), 503
    email = _email_usuario_espelhado(erp_id, matricula)
    session.clear()
    session.permanent = True
    session["usuario_id"] = resultado["usuario_id"]
    session["empresa_id"] = resultado["empresa_id"]
    session["email"] = email
    session["role"] = "ADMIN_CLIENTE"
    token = None
    registrar = current_app.config.get("REGISTRAR_TOKEN")
    if registrar:
        token = registrar({
            "usuario_id": resultado["usuario_id"],
            "empresa_id": resultado["empresa_id"],
            "email": email, "role": "ADMIN_CLIENTE",
            "troca_senha_obrigatoria": False,
        })
    return jsonify({
        "ok": True, "token": token, "access_token": token,
        "redirect": "/entrar?meu_360=1",
        "usuario": {"id": resultado["usuario_id"], "email": email,
                    "empresa_id": resultado["empresa_id"],
                    "role": "ADMIN_CLIENTE", "perfil": "ADMIN_CLIENTE",
                    "matricula": matricula, "erp_empresa_id": erp_id},
    }), 200


# ============================================================================
# INDICADOR DE ECOSSISTEMA — selo verde "LcA Dash AI" / vermelho
# "LcA EDRAS 360". Verde só com autorização confirmada pelo LcA-ERP
# para a empresa vinculada; todo o resto é vermelho com motivo claro.
# ============================================================================

MENSAGENS_ESTADO = {
    "ligado": "Ecossistema ligado: LcA-ERP e EDRAS 360° conectados e autorizados.",
    "nao_autorizado": "A empresa ainda não autorizou (ou revogou) a ponte no painel do LcA-ERP.",
    "sem_vinculo": "Esta empresa ainda não está vinculada a uma empresa do LcA-ERP.",
    "assinatura_cancelada": "A assinatura do EDRAS 360° está cancelada.",
    "ponte_desligada": "A ponte com o LcA-ERP não está configurada (segredo ausente ou recusado).",
    "erp_inacessivel": "Não foi possível falar com o LcA-ERP agora para confirmar o estado.",
    "estado_indisponivel": "O estado da ponte não pôde ser confirmado no LcA-ERP.",
}


def _estado(ligado, motivo, **extra):
    corpo = {
        "ok": True,
        "ligado": bool(ligado),
        "motivo": motivo,
        "mensagem": MENSAGENS_ESTADO[motivo],
        "selo": "LcA Dash AI" if ligado else "LcA EDRAS 360",
    }
    corpo.update(extra)
    return corpo


def interpretar_resposta_estado(status_code, dados):
    """Traduz a resposta do ERP (só estado) em ligado/motivo.

    Função pura para teste. Fail-closed: qualquer coisa que não seja
    um 200 com autorizado=true explícito é vermelho.
    """
    if status_code == 200 and isinstance(dados, dict):
        if dados.get("autorizado") is True:
            return _estado(True, "ligado",
                           autorizado_em=dados.get("autorizado_em"))
        if dados.get("autorizado") is False:
            return _estado(False, "nao_autorizado")
        return _estado(False, "estado_indisponivel")
    if status_code == 403:
        return _estado(False, "nao_autorizado")
    if status_code in (401, 503):
        return _estado(False, "ponte_desligada")
    # 404 (empresa não encontrada ou rota de estado ainda não exposta
    # pelo ERP) e qualquer outro status: estado não confirmado.
    return _estado(False, "estado_indisponivel")


_cache_estado = {}


def consultar_estado_erp(erp_empresa_id, http_get=None, segredo=None,
                         base=None, usar_cache=True):
    """Consulta só o estado (autorizado sim/não) no LcA-ERP.

    Servidor a servidor, com o segredo da ponte — o segredo nunca vai
    ao navegador e nenhum dado financeiro é pedido ou devolvido.
    ERP fora do ar/timeout = vermelho claro (erp_inacessivel).
    """
    erp_empresa_id = int(erp_empresa_id)
    agora = time.monotonic()
    if usar_cache:
        em_cache = _cache_estado.get(erp_empresa_id)
        if em_cache and em_cache[0] > agora:
            return dict(em_cache[1])

    if segredo is None:
        segredo = os.getenv("PONTE_EDRAS_SECRET", "").strip()
    if not segredo:
        resultado = _estado(False, "ponte_desligada")
    else:
        if base is None:
            base = (os.getenv("ERP_BASE_URL")
                    or ERP_BASE_URL_PADRAO).strip().rstrip("/")
        get = http_get or requests.get
        try:
            resp = get(
                f"{base}/api/ponte-edras/estado",
                params={"empresa_id": erp_empresa_id},
                headers={"X-Ponte-Secret": segredo},
                timeout=TIMEOUT_ESTADO_SEGUNDOS,
            )
        except Exception as e:  # rede/timeout/DNS: vermelho, sem travar a tela
            if has_app_context():
                current_app.logger.warning(
                    f"ponte-erp estado: falha ao falar com o ERP: {e}")
            resultado = _estado(False, "erp_inacessivel")
        else:
            try:
                dados = resp.json()
            except Exception:
                dados = None
            resultado = interpretar_resposta_estado(resp.status_code, dados)

    # Registro da leitura de estado (só código + resultado, sem dado
    # da empresa): dá para auditar quando o selo foi conferido e o
    # que o ERP respondeu. Leituras servidas do cache não registram.
    if has_app_context():
        current_app.logger.info(
            "ponte-erp estado: erp_empresa_id=%s ligado=%s motivo=%s",
            erp_empresa_id, resultado["ligado"], resultado["motivo"])
    if usar_cache:
        _cache_estado[erp_empresa_id] = (
            agora + CACHE_ESTADO_SEGUNDOS, dict(resultado))
    return resultado


def _get_db():
    get_db = current_app.config.get("GET_DB")
    if not get_db:
        raise RuntimeError("GET_DB não configurado no app.")
    return get_db()


def _garantir_tabela_vinculos(cur):
    cur.execute(DDL_VINCULOS)


def _vinculo_da_empresa(cur, empresa_id):
    _garantir_tabela_vinculos(cur)
    cur.execute(
        "SELECT erp_empresa_id FROM public.ponte_erp_vinculos "
        "WHERE empresa_id = %s LIMIT 1",
        (str(empresa_id),),
    )
    row = cur.fetchone()
    return int(row["erp_empresa_id"]) if row else None


# --- Plano junto ao selo -------------------------------------------------
# Textos por situação (o front traduz os rótulos via i18n; a data vem
# real da tabela assinaturas — sem assinatura, "Sem plano", nunca
# data inventada).
ROTULOS_PLANO = {
    "EDRAS360": "EDRAS 360° — 6 meses grátis, depois plano a definir com a equipe",
    "ANTECIPADO": "Antecipado",
}


def montar_plano(row, hoje=None):
    """Bloco `plano` do selo a partir da assinatura mais recente.

    Função pura para teste. row: dict com plano_codigo, status,
    trial_ate, pago_ate (ou None). Situações: sem_plano, trial,
    ativo, aguardando_pagamento, cancelado, vencido, isento.
    """
    if not row:
        return {"situacao": "sem_plano", "rotulo": "Sem plano",
                "expira_em": None, "texto": "Sem plano"}
    codigo = (row.get("plano_codigo") or "EDRAS360").upper()
    rotulo = ROTULOS_PLANO.get(codigo, codigo)
    status = (row.get("status") or "").upper()
    trial_ate, pago_ate = row.get("trial_ate"), row.get("pago_ate")
    def _data(v):
        return v.date() if hasattr(v, "date") else v
    def _fmt(v):
        d = _data(v)
        return d.strftime("%d/%m/%Y") if d else None
    def _iso(v):
        d = _data(v)
        return d.isoformat() if d else None
    if status == "CANCELADA":
        return {"situacao": "cancelado", "rotulo": rotulo,
                "expira_em": _iso(pago_ate or trial_ate),
                "texto": f"{rotulo} · cancelado"}
    if status == "ISENTO":
        return {"situacao": "isento", "rotulo": rotulo,
                "expira_em": None,
                "texto": f"{rotulo} · isento · sem vencimento"}
    if status == "AGUARDANDO_PAGAMENTO":
        return {"situacao": "aguardando_pagamento", "rotulo": rotulo,
                "expira_em": _iso(trial_ate),
                "texto": f"{rotulo} · aguardando pagamento"
                         + (f" · expira {_fmt(trial_ate)}" if trial_ate else "")}
    from datetime import date as _date
    hoje = hoje or _date.today()
    if status == "TRIAL" or (trial_ate and not pago_ate):
        if trial_ate and _data(trial_ate) < hoje:
            return {"situacao": "vencido", "rotulo": rotulo,
                    "expira_em": _iso(trial_ate),
                    "texto": f"{rotulo} · vencido · venceu {_fmt(trial_ate)}"}
        return {"situacao": "trial", "rotulo": rotulo,
                "expira_em": _iso(trial_ate),
                "texto": f"{rotulo} · trial"
                         + (f" · expira {_fmt(trial_ate)}" if trial_ate
                            else " · sem vencimento")}
    # ATIVA ou outro status com pagamento registrado
    if pago_ate and _data(pago_ate) < hoje:
        return {"situacao": "vencido", "rotulo": rotulo,
                "expira_em": _iso(pago_ate),
                "texto": f"{rotulo} · vencido · venceu {_fmt(pago_ate)}"}
    return {"situacao": "ativo", "rotulo": rotulo,
            "expira_em": _iso(pago_ate),
            "texto": f"{rotulo} · ativo"
                     + (f" · vence {_fmt(pago_ate)}" if pago_ate
                        else " · sem vencimento")}


def _plano_da_empresa(cur, empresa_id):
    """Assinatura mais recente -> bloco plano (sem tabela = sem plano)."""
    cur.execute("SELECT to_regclass('public.assinaturas') AS reg")
    if not cur.fetchone()["reg"]:
        return montar_plano(None)
    cur.execute(
        "SELECT plano_codigo, status, trial_ate, pago_ate "
        "FROM public.assinaturas WHERE empresa_id = %s "
        "ORDER BY atualizada_em DESC LIMIT 1",
        (str(empresa_id),),
    )
    return montar_plano(cur.fetchone())


def _assinatura_cancelada(cur, empresa_id):
    """True só se a assinatura mais recente da empresa é CANCELADA.

    Sem a tabela (sql/04 pendente) ou sem assinatura, não bloqueia o
    selo — o estado continua decidido pela autorização no ERP.
    """
    cur.execute("SELECT to_regclass('public.assinaturas') AS reg")
    if not cur.fetchone()["reg"]:
        return False
    cur.execute(
        "SELECT status FROM public.assinaturas WHERE empresa_id = %s "
        "ORDER BY atualizada_em DESC LIMIT 1",
        (str(empresa_id),),
    )
    row = cur.fetchone()
    return bool(row) and (row.get("status") or "").upper() == "CANCELADA"


@ponte_erp_bp.route("/api/ponte-erp/ecossistema", methods=["GET", "OPTIONS"])
@login_required_api
def ecossistema_ponte_erp():
    """Estado do selo para a empresa da sessão (cliente ou admin).

    Admin pode passar ?erp_empresa_id=<código> para conferir o código
    digitado no console; para qualquer outro perfil o parâmetro é
    recusado — ninguém consulta o estado de outra empresa.
    """
    ctx = _ctx_usuario()
    erp_param = (request.args.get("erp_empresa_id") or "").strip()
    if erp_param:
        if not _eh_admin(ctx):
            return jsonify({
                "erro": "A consulta por código do LcA-ERP é restrita ao administrador.",
                "codigo": "restrito_admin",
            }), 403
        if not re.fullmatch(r"[0-9]+", erp_param) or int(erp_param) <= 0:
            return jsonify({
                "erro": "Informe o código (número) da empresa no LcA-ERP.",
                "codigo": "empresa_id_invalido",
            }), 400
        return jsonify(consultar_estado_erp(int(erp_param))), 200

    empresa_id = str(ctx.get("empresa_id") or "").strip()
    if not empresa_id:
        return jsonify(_estado(False, "sem_vinculo",
                               plano=montar_plano(None))), 200
    try:
        with _get_db() as conn, conn.cursor() as cur:
            plano = _plano_da_empresa(cur, empresa_id)
            if _assinatura_cancelada(cur, empresa_id):
                return jsonify(_estado(False, "assinatura_cancelada",
                                       plano=plano)), 200
            erp_empresa_id = _vinculo_da_empresa(cur, empresa_id)
            conn.commit()  # persiste a criação da tabela, se foi agora
    except Exception as e:
        current_app.logger.warning(f"ponte-erp ecossistema: banco: {e}")
        return jsonify(_estado(False, "estado_indisponivel",
                               plano=montar_plano(None))), 200
    if not erp_empresa_id:
        return jsonify(_estado(False, "sem_vinculo", plano=plano)), 200
    estado = consultar_estado_erp(erp_empresa_id)
    estado["plano"] = plano
    return jsonify(estado), 200


@ponte_erp_bp.route("/api/ponte-erp/vinculo", methods=["GET", "POST", "OPTIONS"])
@admin_required_api
def vinculo_ponte_erp():
    """Vínculo empresa EDRAS <-> empresa LcA-ERP (só admin).

    GET  ?empresa_id=<uuid do EDRAS> -> {vinculado, erp_empresa_id}
    POST {empresa_id, erp_empresa_id} -> vincula (erp_empresa_id
    vazio/null desvincula). Um código do ERP só pode pertencer a uma
    empresa do EDRAS (índice único; conflito = 409 claro).
    """
    if request.method == "GET":
        empresa_id = (request.args.get("empresa_id") or "").strip()
        if not empresa_id:
            return jsonify({"erro": "Informe a empresa do EDRAS 360°.",
                            "codigo": "empresa_id_invalido"}), 400
        try:
            with _get_db() as conn, conn.cursor() as cur:
                erp_empresa_id = _vinculo_da_empresa(cur, empresa_id)
                conn.commit()
        except Exception as e:
            current_app.logger.warning(f"ponte-erp vinculo GET: {e}")
            return jsonify({"erro": "Não foi possível consultar o vínculo agora."}), 503
        return jsonify({"ok": True, "empresa_id": empresa_id,
                        "vinculado": erp_empresa_id is not None,
                        "erp_empresa_id": erp_empresa_id}), 200

    dados = request.get_json(silent=True) or {}
    empresa_id = str(dados.get("empresa_id") or "").strip()
    erp_bruto = dados.get("erp_empresa_id")
    if not empresa_id:
        return jsonify({"erro": "Informe a empresa do EDRAS 360°.",
                        "codigo": "empresa_id_invalido"}), 400
    erp_empresa_id = None
    if erp_bruto is not None and str(erp_bruto).strip() != "":
        if not re.fullmatch(r"[0-9]+", str(erp_bruto).strip()) \
                or int(erp_bruto) <= 0:
            return jsonify({
                "erro": "Informe o código (número) da empresa no LcA-ERP.",
                "codigo": "empresa_id_invalido",
            }), 400
        erp_empresa_id = int(erp_bruto)

    ctx = _ctx_usuario()
    try:
        with _get_db() as conn, conn.cursor() as cur:
            _garantir_tabela_vinculos(cur)
            # A empresa do EDRAS precisa existir (sem vínculo órfão).
            cur.execute("SELECT to_regclass('public.empresas') AS reg")
            if cur.fetchone()["reg"]:
                cur.execute(
                    "SELECT id FROM public.empresas WHERE id::text = %s LIMIT 1",
                    (empresa_id,),
                )
                if not cur.fetchone():
                    return jsonify({
                        "erro": "Empresa não encontrada no EDRAS 360°.",
                        "codigo": "empresa_nao_encontrada",
                    }), 404
            anterior = _vinculo_da_empresa(cur, empresa_id)
            if erp_empresa_id is None:
                cur.execute(
                    "DELETE FROM public.ponte_erp_vinculos WHERE empresa_id = %s",
                    (empresa_id,),
                )
            else:
                cur.execute(
                    """
                    INSERT INTO public.ponte_erp_vinculos
                        (empresa_id, erp_empresa_id, vinculado_por)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (empresa_id) DO UPDATE SET
                        erp_empresa_id = EXCLUDED.erp_empresa_id,
                        vinculado_por = EXCLUDED.vinculado_por,
                        atualizado_em = now()
                    """,
                    (empresa_id, erp_empresa_id, ctx.get("email")),
                )
            conn.commit()
    except Exception as e:
        # Índice único do erp_empresa_id: código já vinculado a outra
        # empresa do EDRAS — erro claro, nada é sobrescrito.
        if "idx_ponte_erp_vinculos_erp" in str(e) or "unique" in str(e).lower():
            return jsonify({
                "erro": "Este código do LcA-ERP já está vinculado a outra "
                        "empresa do EDRAS 360°. Desvincule lá primeiro.",
                "codigo": "erp_ja_vinculado",
            }), 409
        current_app.logger.warning(f"ponte-erp vinculo POST: {e}")
        return jsonify({"erro": "Não foi possível salvar o vínculo agora."}), 503

    current_app.logger.info(
        "ponte-erp vinculo: empresa_id=%s erp_empresa_id=%s por=%s",
        empresa_id, erp_empresa_id, ctx.get("email"))
    for codigo in (anterior, erp_empresa_id):
        if codigo:
            _cache_estado.pop(int(codigo), None)
    return jsonify({"ok": True, "empresa_id": empresa_id,
                    "vinculado": erp_empresa_id is not None,
                    "erp_empresa_id": erp_empresa_id}), 200


GRUPOS_SEM_DADOS = {"ok": True, "sem_dados": True, "gerado_em": None,
                    "total_grupos": None, "total_empresas_em_grupo": None,
                    "total_diretores": None, "grupos": []}


def sanitizar_grupos(bruto):
    """Visão de grupos do ERP, validada (padrão acessos/eventos).

    Contrato: {ok, sem_dados, gerado_em, total_grupos,
    total_empresas_em_grupo, total_diretores,
    grupos:[{id, nome, ativo, empresas:[{empresa_id, nome,
    segmento}], diretores}]}. Sem fonte ou tipo errado = sem dados,
    contagem nunca inventada. Campo fora do contrato (ex.: dado
    pessoal de diretor) é descartado. Totais são recalculados da
    lista sanitizada para nunca divergir do que é exibido.
    """
    if not isinstance(bruto, dict) or bruto.get("sem_dados") is not False:
        return dict(GRUPOS_SEM_DADOS)
    grupos_brutos = bruto.get("grupos")
    if not isinstance(grupos_brutos, list):
        return dict(GRUPOS_SEM_DADOS)
    grupos = []
    for grupo in grupos_brutos[:200]:
        if not isinstance(grupo, dict):
            continue
        empresas_brutas = grupo.get("empresas")
        if not isinstance(empresas_brutas, list):
            continue
        empresas = []
        for empresa in empresas_brutas[:200]:
            if not isinstance(empresa, dict):
                continue
            resolvido = resolver_setor(empresa.get("segmento"))
            empresas.append({
                "empresa_id": _inteiro_estrito(empresa.get("empresa_id")),
                "nome": empresa.get("nome")[:160]
                    if isinstance(empresa.get("nome"), str) else None,
                "segmento": resolvido["segmento_erp"],
                "setor_codigo": resolvido["setor_codigo"],
                "setor_definido": resolvido["setor_definido"],
                "benchmark_disponivel": resolvido["benchmark_disponivel"],
                "aviso_setor": resolvido["aviso"],
            })
        diretores = _qtd(grupo.get("diretores"))
        grupos.append({
            "id": _inteiro_estrito(grupo.get("id")),
            "nome": grupo.get("nome")[:160]
                if isinstance(grupo.get("nome"), str) else None,
            "ativo": grupo.get("ativo") is not False,
            "empresas": empresas,
            "diretores": diretores if diretores is not None else 0,
        })
    return {
        "ok": True,
        "sem_dados": False,
        "gerado_em": bruto.get("gerado_em")[:40]
            if isinstance(bruto.get("gerado_em"), str) else None,
        "total_grupos": len(grupos),
        "total_empresas_em_grupo": sum(len(g["empresas"]) for g in grupos),
        "total_diretores": sum(g["diretores"] for g in grupos),
        "grupos": grupos,
    }


@ponte_erp_bp.route("/api/ponte-erp/grupos", methods=["GET", "OPTIONS"])
@admin_required_api
def grupos_ponte_erp():
    """Visão de grupos de empresas do LcA-ERP no Admin Geral.

    Só ADMIN/SUPERADMIN/CONSULTOR (admin_required_api, mesmo padrão
    do diagnóstico). Chama o ERP servidor-a-servidor com o segredo
    da ponte; erro de conexão vira mensagem clara, sem quebrar o
    painel.
    """
    segredo = os.getenv("PONTE_EDRAS_SECRET", "").strip()
    if not segredo:
        return jsonify({
            "erro": "A ponte com o LcA-ERP está desligada: falta configurar "
                    "PONTE_EDRAS_SECRET no EDRAS 360° (mesmo segredo nos dois sistemas).",
            "codigo": "ponte_desligada",
        }), 503
    base = (os.getenv("ERP_BASE_URL") or ERP_BASE_URL_PADRAO).strip().rstrip("/")
    try:
        resp = requests.get(
            f"{base}/api/ponte-edras/grupos",
            headers={"X-Ponte-Secret": segredo},
            timeout=TIMEOUT_SEGUNDOS,
        )
    except requests.RequestException as e:
        current_app.logger.warning(f"ponte-erp grupos: falha ao falar com o ERP: {e}")
        return jsonify({
            "erro": "Não foi possível falar com o LcA-ERP agora. "
                    "Confira se o ERP está no ar e tente novamente.",
            "codigo": "erp_inacessivel",
        }), 502
    if resp.status_code == 401:
        return jsonify({
            "erro": "O LcA-ERP recusou o segredo da ponte. Confira se "
                    "PONTE_EDRAS_SECRET é o mesmo nos dois sistemas.",
            "codigo": "segredo_invalido",
        }), 502
    if resp.status_code == 503:
        return jsonify({
            "erro": "A ponte não está configurada no LcA-ERP "
                    "(falta o segredo do lado do ERP).",
            "codigo": "ponte_nao_configurada_erp",
        }), 503
    if resp.status_code != 200:
        current_app.logger.warning(
            f"ponte-erp grupos: ERP respondeu {resp.status_code}")
        return jsonify({
            "erro": "O LcA-ERP respondeu com erro ao listar os grupos. "
                    "Tente novamente mais tarde.",
            "codigo": "erro_erp",
        }), 502
    try:
        dados = resp.json()
    except ValueError:
        return jsonify({
            "erro": "O LcA-ERP devolveu uma resposta que não é uma lista de grupos válida.",
            "codigo": "resposta_invalida",
        }), 502
    return jsonify(sanitizar_grupos(dados)), 200


# ============================================================================
# RELATÓRIO DETALHADO — movimentações do ERP por módulo/pessoa/dia.
# Espelho na hora (como o diagnóstico): nada é gravado no EDRAS.
# ============================================================================

def _texto_mov(valor, limite):
    return valor.strip()[:limite] if isinstance(valor, str) and valor.strip() else None


def sanitizar_movimentacoes(bruto):
    """Lista de movimentações do ERP, só os campos do contrato.

    Contrato: movimentacoes:[{quando, hora, pessoa, modulo, acao,
    descricao, valor}]. Item que não é dict é descartado; texto fora
    de string vira None; valor só número válido (_num), senão None —
    valor nunca inventado. Campo extra (ex.: dado pessoal além do
    nome da pessoa que movimentou) é descartado.
    """
    if not isinstance(bruto, list):
        return []
    saida = []
    for item in bruto[:2000]:
        if not isinstance(item, dict):
            continue
        saida.append({
            "quando": _texto_mov(item.get("quando"), 40),
            "hora": _texto_mov(item.get("hora"), 20),
            "pessoa": _texto_mov(item.get("pessoa"), 160),
            "modulo": _texto_mov(item.get("modulo"), 80),
            "acao": _texto_mov(item.get("acao"), 160),
            "descricao": _texto_mov(item.get("descricao"), 500),
            "valor": _num(item.get("valor")),
            "tributos": sanitizar_tributos_espelho(
                item.get("tributos") or item.get("reforma_tributaria")),
        })
    return saida


def _sanitizar_fontes_mov(bruto):
    """Fontes declaradas pelo ERP: só nome/módulo e contagem, se houver."""
    if not isinstance(bruto, list):
        return []
    saida = []
    for fonte in bruto[:50]:
        if isinstance(fonte, str) and fonte.strip():
            saida.append(fonte.strip()[:120])
        elif isinstance(fonte, dict):
            item = {}
            for chave in ("nome", "modulo", "fonte"):
                texto = _texto_mov(fonte.get(chave), 120)
                if texto:
                    item[chave] = texto
            for chave in ("total", "qtd", "quantidade"):
                numero = _inteiro_estrito(fonte.get(chave))
                if numero is not None and numero >= 0:
                    item[chave] = numero
            if item:
                saida.append(item)
    return saida


def _hoje_sao_paulo():
    try:
        from zoneinfo import ZoneInfo
        return datetime.datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    except Exception:
        return datetime.datetime.now(
            datetime.timezone(datetime.timedelta(hours=-3))).date()


@ponte_erp_bp.route("/api/ponte-erp/movimentacoes", methods=["GET", "OPTIONS"])
@admin_required_api
def movimentacoes_ponte_erp():
    """Movimentações do dia da empresa vinculada, espelhadas do ERP.

    GET ?empresa_id=<id do EDRAS ou código do LcA-ERP>&data=YYYY-MM-DD
    (data opcional: padrão hoje em America/Sao_Paulo). Só admin.
    Empresa do EDRAS sem vínculo = 404 sem_vinculo, sem chamar o ERP.
    """
    empresa_param = (request.args.get("empresa_id")
                     or request.args.get("erp_empresa_id") or "").strip()
    if not empresa_param:
        return jsonify({
            "erro": "Informe a empresa vinculada para ver as movimentações.",
            "codigo": "empresa_id_invalido",
        }), 400
    data_param = (request.args.get("data") or "").strip()
    if data_param:
        ok, data_iso = _data_iso(data_param)
        if not ok:
            return jsonify({
                "erro": "Informe o dia no formato AAAA-MM-DD.",
                "codigo": "data_invalida",
            }), 400
    else:
        data_iso = _hoje_sao_paulo().isoformat()

    if re.fullmatch(r"[0-9]+", empresa_param):
        if int(empresa_param) <= 0:
            return jsonify({
                "erro": "Informe a empresa vinculada para ver as movimentações.",
                "codigo": "empresa_id_invalido",
            }), 400
        erp_empresa_id = int(empresa_param)
    else:
        try:
            with _get_db() as conn, conn.cursor() as cur:
                erp_empresa_id = _vinculo_da_empresa(cur, empresa_param)
                conn.commit()
        except Exception as e:
            current_app.logger.warning(
                f"ponte-erp movimentacoes vinculo: {e}")
            return jsonify({
                "erro": "Não foi possível consultar o vínculo da empresa agora.",
                "codigo": "vinculo_indisponivel",
            }), 503
        if not erp_empresa_id:
            return jsonify({
                "erro": "Esta empresa ainda não está vinculada a uma empresa "
                        "do LcA-ERP. Vincule no card da ponte para ver as "
                        "movimentações.",
                "codigo": "sem_vinculo",
            }), 404

    segredo = os.getenv("PONTE_EDRAS_SECRET", "").strip()
    if not segredo:
        return jsonify({
            "erro": "A ponte com o LcA-ERP está desligada: falta configurar "
                    "PONTE_EDRAS_SECRET no EDRAS 360° (mesmo segredo nos dois sistemas).",
            "codigo": "ponte_desligada",
        }), 503
    base = (os.getenv("ERP_BASE_URL") or ERP_BASE_URL_PADRAO).strip().rstrip("/")
    try:
        resp = requests.get(
            f"{base}/api/ponte-edras/movimentacoes",
            params={"empresa_id": erp_empresa_id, "data": data_iso},
            headers={"X-Ponte-Secret": segredo},
            timeout=TIMEOUT_SEGUNDOS,
        )
    except requests.RequestException as e:
        current_app.logger.warning(
            f"ponte-erp movimentacoes: falha ao falar com o ERP: {e}")
        return jsonify({
            "erro": "Não foi possível falar com o LcA-ERP agora. "
                    "Confira se o ERP está no ar e tente novamente.",
            "codigo": "erp_inacessivel",
        }), 502
    if resp.status_code == 403:
        return jsonify({
            "erro": "Esta empresa ainda não autorizou o EDRAS 360°. "
                    "A empresa precisa autorizar no painel do LcA-ERP "
                    "(autorização registrada e revogável) para as "
                    "movimentações serem exibidas.",
            "codigo": "sem_autorizacao",
        }), 403
    if resp.status_code == 401:
        return jsonify({
            "erro": "O LcA-ERP recusou o segredo da ponte. Confira se "
                    "PONTE_EDRAS_SECRET é o mesmo nos dois sistemas.",
            "codigo": "segredo_invalido",
        }), 502
    if resp.status_code == 503:
        return jsonify({
            "erro": "A ponte não está configurada no LcA-ERP "
                    "(falta o segredo do lado do ERP).",
            "codigo": "ponte_nao_configurada_erp",
        }), 503
    if resp.status_code == 404:
        return jsonify({
            "erro": "Empresa não encontrada no LcA-ERP. Confira o código da empresa.",
            "codigo": "empresa_nao_encontrada",
        }), 404
    if resp.status_code != 200:
        current_app.logger.warning(
            "ponte-erp movimentacoes: ERP respondeu %s para empresa %s",
            resp.status_code, erp_empresa_id)
        return jsonify({
            "erro": "O LcA-ERP respondeu com erro ao listar as movimentações. "
                    "Tente novamente mais tarde.",
            "codigo": "erro_erp",
        }), 502
    try:
        dados = resp.json()
    except ValueError:
        dados = None
    if not isinstance(dados, dict) \
            or not isinstance(dados.get("movimentacoes"), list):
        return jsonify({
            "erro": "O LcA-ERP devolveu uma resposta que não é uma lista "
                    "de movimentações válida.",
            "codigo": "resposta_invalida",
        }), 502

    movimentacoes = sanitizar_movimentacoes(dados.get("movimentacoes"))
    empresa_bruta = dados.get("empresa")
    if isinstance(empresa_bruta, dict):
        resolvido = resolver_setor(empresa_bruta.get("segmento"))
        empresa = {
            "id": _inteiro_estrito(empresa_bruta.get("id")) or erp_empresa_id,
            "nome": _texto_mov(empresa_bruta.get("nome"), 160)
                    or _texto_mov(empresa_bruta.get("razao_social"), 160),
            "segmento": resolvido["segmento_erp"],
            "setor_codigo": resolvido["setor_codigo"],
            "setor_definido": resolvido["setor_definido"],
            "benchmark_disponivel": resolvido["benchmark_disponivel"],
            "aviso_setor": resolvido["aviso"],
        }
    else:
        resolvido = resolver_setor(None)
        empresa = {"id": erp_empresa_id,
                   "nome": _texto_mov(empresa_bruta, 160),
                   "segmento": None,
                   "setor_codigo": resolvido["setor_codigo"],
                   "setor_definido": False,
                   "benchmark_disponivel": False,
                   "aviso_setor": resolvido["aviso"]}
    # Espelho na hora: devolve e descarta — nada é gravado no EDRAS.
    return jsonify({
        "ok": True,
        "sucesso": True,
        "empresa": empresa,
        "empresa_id": empresa_param,
        "erp_empresa_id": erp_empresa_id,
        "data": data_iso,
        "total": len(movimentacoes),
        "movimentacoes": movimentacoes,
        "fontes": _sanitizar_fontes_mov(dados.get("fontes")),
        "tributos_reforma": sanitizar_tributos_espelho(
            dados.get("tributos") or dados.get("reforma_tributaria")),
    }), 200


def sanitizar_bot_conhecimento(bruto):
    """Itens da base do bot espelhados do ERP: só metadados e trecho.

    O conteúdo inteiro nunca vem nem é gravado no EDRAS — inclusão e
    edição continuam só no console geral do LcA-ERP.
    """
    if not isinstance(bruto, list):
        return []
    saida = []
    for item in bruto[:50]:
        if not isinstance(item, dict):
            continue
        caracteres = _inteiro_estrito(item.get("caracteres"))
        saida.append({
            "id": _texto_mov(item.get("id"), 80),
            "titulo": _texto_mov(item.get("titulo"), 160),
            "escopo": _texto_mov(item.get("escopo"), 20),
            "segmento": _texto_mov(item.get("segmento"), 60),
            "segmento_rotulo": _texto_mov(item.get("segmento_rotulo"), 120),
            "ativo": item.get("ativo") is not False,
            "fonte_tipo": _texto_mov(item.get("fonte_tipo"), 20),
            "caracteres": caracteres if caracteres is not None and caracteres >= 0 else None,
            "trecho": _texto_mov(item.get("trecho"), 1200),
            "atualizado_em": _texto_mov(item.get("atualizado_em"), 40),
        })
    return saida


@ponte_erp_bp.route("/api/ponte-erp/bot-conhecimento", methods=["GET", "OPTIONS"])
@admin_required_api
def bot_conhecimento_ponte_erp():
    """Base de conhecimento do bot da empresa vinculada, espelhada.

    GET ?empresa_id=<id do EDRAS ou código do LcA-ERP>&q=<busca>
    Só admin. Lê do ERP pela ponte autorizada e descarta — nada é
    gravado no EDRAS e não há inclusão por aqui.
    """
    empresa_param = (request.args.get("empresa_id")
                     or request.args.get("erp_empresa_id") or "").strip()
    if not empresa_param:
        return jsonify({
            "erro": "Informe a empresa vinculada para ver a base de conhecimento.",
            "codigo": "empresa_id_invalido",
        }), 400
    busca = (request.args.get("q") or "").strip()[:200]
    if re.fullmatch(r"[0-9]+", empresa_param):
        if int(empresa_param) <= 0:
            return jsonify({
                "erro": "Informe a empresa vinculada para ver a base de conhecimento.",
                "codigo": "empresa_id_invalido",
            }), 400
        erp_empresa_id = int(empresa_param)
    else:
        try:
            with _get_db() as conn, conn.cursor() as cur:
                erp_empresa_id = _vinculo_da_empresa(cur, empresa_param)
                conn.commit()
        except Exception as e:
            current_app.logger.warning(
                f"ponte-erp bot-conhecimento vinculo: {e}")
            return jsonify({
                "erro": "Não foi possível consultar o vínculo da empresa agora.",
                "codigo": "vinculo_indisponivel",
            }), 503
        if not erp_empresa_id:
            return jsonify({
                "erro": "Esta empresa ainda não está vinculada a uma empresa "
                        "do LcA-ERP. Vincule no card da ponte para ver a "
                        "base de conhecimento.",
                "codigo": "sem_vinculo",
            }), 404
    segredo = os.getenv("PONTE_EDRAS_SECRET", "").strip()
    if not segredo:
        return jsonify({
            "erro": "A ponte com o LcA-ERP está desligada: falta configurar "
                    "PONTE_EDRAS_SECRET no EDRAS 360° (mesmo segredo nos dois sistemas).",
            "codigo": "ponte_desligada",
        }), 503
    base = (os.getenv("ERP_BASE_URL") or ERP_BASE_URL_PADRAO).strip().rstrip("/")
    try:
        resp = requests.get(
            f"{base}/api/ponte-edras/bot-conhecimento",
            params={"empresa_id": erp_empresa_id, "q": busca},
            headers={"X-Ponte-Secret": segredo},
            timeout=TIMEOUT_SEGUNDOS,
        )
    except requests.RequestException as e:
        current_app.logger.warning(
            f"ponte-erp bot-conhecimento: falha ao falar com o ERP: {e}")
        return jsonify({
            "erro": "Não foi possível falar com o LcA-ERP agora. "
                    "Confira se o ERP está no ar e tente novamente.",
            "codigo": "erp_inacessivel",
        }), 502
    if resp.status_code == 403:
        return jsonify({
            "erro": "Esta empresa ainda não autorizou o EDRAS 360°. "
                    "A empresa precisa autorizar no painel do LcA-ERP "
                    "para a base de conhecimento ser exibida.",
            "codigo": "sem_autorizacao",
        }), 403
    if resp.status_code == 401:
        return jsonify({
            "erro": "O LcA-ERP recusou o segredo da ponte. Confira se "
                    "PONTE_EDRAS_SECRET é o mesmo nos dois sistemas.",
            "codigo": "segredo_invalido",
        }), 502
    if resp.status_code == 503:
        return jsonify({
            "erro": "A ponte não está configurada no LcA-ERP "
                    "(falta o segredo do lado do ERP).",
            "codigo": "ponte_nao_configurada_erp",
        }), 503
    if resp.status_code == 404:
        return jsonify({
            "erro": "Empresa não encontrada no LcA-ERP. Confira o código da empresa.",
            "codigo": "empresa_nao_encontrada",
        }), 404
    if resp.status_code != 200:
        current_app.logger.warning(
            "ponte-erp bot-conhecimento: ERP respondeu %s para empresa %s",
            resp.status_code, erp_empresa_id)
        return jsonify({
            "erro": "O LcA-ERP respondeu com erro ao listar a base de conhecimento. "
                    "Tente novamente mais tarde.",
            "codigo": "erro_erp",
        }), 502
    try:
        dados = resp.json()
    except ValueError:
        dados = None
    if not isinstance(dados, dict) or not isinstance(dados.get("itens"), list):
        return jsonify({
            "erro": "O LcA-ERP devolveu uma resposta que não é uma lista "
                    "de conhecimento válida.",
            "codigo": "resposta_invalida",
        }), 502
    itens = sanitizar_bot_conhecimento(dados.get("itens"))
    empresa_bruta = dados.get("empresa")
    if isinstance(empresa_bruta, dict):
        empresa = {
            "id": _inteiro_estrito(empresa_bruta.get("id")) or erp_empresa_id,
            "nome": _texto_mov(empresa_bruta.get("nome"), 160),
            "segmento": _texto_mov(empresa_bruta.get("segmento"), 60),
        }
    else:
        empresa = {"id": erp_empresa_id, "nome": None, "segmento": None}
    return jsonify({
        "ok": True,
        "sucesso": True,
        "empresa": empresa,
        "empresa_id": empresa_param,
        "erp_empresa_id": erp_empresa_id,
        "busca": busca or None,
        "total": len(itens),
        "itens": itens,
    }), 200
