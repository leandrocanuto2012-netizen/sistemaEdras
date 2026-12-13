"""Verificação em 2 etapas (2FA) do EDRAS 360° — núcleo puro.

Desenho (2026-12-13, pedido do Leandro):
- Método principal: TOTP (RFC 6238, app autenticador), código de 6
  dígitos a cada 30s, janela de ±1 passo para relógio levemente fora.
  Código já usado não vale de novo (último contador guardado).
- Código por e-mail (6 dígitos, 10 min, uso único) só existe quando o
  SMTP do ambiente está configurado — sem SMTP a opção aparece
  indisponível com o motivo, nunca finge envio.
- Códigos de recuperação de uso único, mostrados uma vez e guardados
  só como hash SHA-256 (entropia alta, como token).
- O segredo TOTP nunca fica em texto no banco: vai cifrado
  (encrypt-then-MAC com HMAC-SHA256, só biblioteca padrão) com chave
  derivada de DOIS_FATORES_CHAVE_CIFRA quando definida, senão da
  SECRET_KEY do ambiente (que já existe no Render). Trocar a chave
  invalida os segredos guardados — por isso os códigos de recuperação
  continuam valendo para desativar e reativar.
- Tentativas: 5 erros seguidos bloqueiam a 2ª etapa por 15 minutos.
- QR do otpauth gerado aqui como SVG (texto, sem binário no repo e
  sem enviar o segredo para serviço externo): codificador QR byte
  mode, correção M, versões 1–10, máscara fixa válida.

Este módulo não acessa banco nem rede: as rotas
(routes/routes_dois_fatores.py) fazem a persistência e chamam
avaliar_tentativa() com o estado carregado. Assim tudo aqui é
testável localmente (scripts/teste_dois_fatores.py).
"""

import base64
import hashlib
import hmac
import os
import secrets
import struct
import time
from urllib.parse import quote

PASSO_SEGUNDOS = 30
JANELA_PASSOS = 1
MAX_FALHAS = 5
BLOQUEIO_SEGUNDOS = 15 * 60
DESAFIO_VALIDADE_SEGUNDOS = 10 * 60
EMAIL_CODIGO_VALIDADE_SEGUNDOS = 10 * 60
PENDENTE_VALIDADE_SEGUNDOS = 15 * 60
QTD_CODIGOS_RECUPERACAO = 10

MOTIVO_SEM_SMTP = (
    "Código por e-mail indisponível: o servidor não tem SMTP "
    "configurado (SMTP_HOST/SMTP_FROM). Use o app autenticador ou um "
    "código de recuperação."
)


# ============================================================================
# Chave de cifra e cifra do segredo TOTP (encrypt-then-MAC, stdlib)
# ============================================================================
def _chave_base():
    return (os.getenv("DOIS_FATORES_CHAVE_CIFRA") or "").strip() \
        or (os.getenv("SECRET_KEY") or "").strip() \
        or "edras-saas-prod-secret-key-2026-fixed"


def _derivar(rotulo, chave_base=None):
    return hmac.new(
        (chave_base or _chave_base()).encode("utf-8"),
        ("edras-2fa:" + rotulo).encode("utf-8"),
        hashlib.sha256,
    ).digest()


def _fluxo(chave, nonce, tamanho):
    saida = b""
    contador = 0
    while len(saida) < tamanho:
        saida += hmac.new(chave, nonce + struct.pack(">I", contador),
                          hashlib.sha256).digest()
        contador += 1
    return saida[:tamanho]


def cifrar_segredo(segredo, chave_base=None):
    """Segredo TOTP (base32) -> texto cifrado 'v1:nonce:cifra:tag'."""
    dados = (segredo or "").encode("utf-8")
    nonce = secrets.token_bytes(16)
    fluxo = _fluxo(_derivar("cifra", chave_base), nonce, len(dados))
    cifra = bytes(a ^ b for a, b in zip(dados, fluxo))
    tag = hmac.new(_derivar("mac", chave_base), nonce + cifra,
                   hashlib.sha256).digest()
    b64 = lambda b: base64.urlsafe_b64encode(b).decode("ascii").rstrip("=")
    return "v1:%s:%s:%s" % (b64(nonce), b64(cifra), b64(tag))


def decifrar_segredo(texto_cifrado, chave_base=None):
    """Inverso de cifrar_segredo. ValueError se adulterado/chave errada."""
    partes = (texto_cifrado or "").split(":")
    if len(partes) != 4 or partes[0] != "v1":
        raise ValueError("Segredo guardado em formato desconhecido.")
    def unb64(s):
        return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
    try:
        nonce, cifra, tag = unb64(partes[1]), unb64(partes[2]), unb64(partes[3])
    except Exception:
        raise ValueError("Segredo guardado ilegível.")
    esperado = hmac.new(_derivar("mac", chave_base), nonce + cifra,
                        hashlib.sha256).digest()
    if not hmac.compare_digest(tag, esperado):
        raise ValueError(
            "Segredo guardado não confere (chave de cifra trocada?).")
    fluxo = _fluxo(_derivar("cifra", chave_base), nonce, len(cifra))
    return bytes(a ^ b for a, b in zip(cifra, fluxo)).decode("utf-8")


# ============================================================================
# TOTP (RFC 4226/6238)
# ============================================================================
def gerar_segredo():
    """Segredo novo de 160 bits em base32 sem padding (32 caracteres)."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii") \
        .rstrip("=")


def _segredo_bytes(segredo):
    s = "".join((segredo or "").split()).upper().rstrip("=")
    return base64.b32decode(s + "=" * (-len(s) % 8))


def codigo_para_contador(segredo, contador):
    msg = struct.pack(">Q", int(contador))
    digest = hmac.new(_segredo_bytes(segredo), msg, hashlib.sha1).digest()
    desloc = digest[-1] & 0x0F
    valor = struct.unpack(">I", digest[desloc:desloc + 4])[0] & 0x7FFFFFFF
    return "%06d" % (valor % 1000000)


def codigo_totp(segredo, agora=None):
    agora = time.time() if agora is None else agora
    return codigo_para_contador(segredo, int(agora // PASSO_SEGUNDOS))


def verificar_totp(segredo, codigo, agora=None, ultimo_contador=None):
    """Retorna o contador que casou, ou None.

    Janela de ±1 passo. Contador <= ultimo_contador é recusado mesmo
    casando (código já usado não entra de novo).
    """
    codigo = "".join((codigo or "").split())
    if len(codigo) != 6 or not codigo.isdigit() or not segredo:
        return None
    agora = time.time() if agora is None else agora
    atual = int(agora // PASSO_SEGUNDOS)
    for delta in (0, -1, 1):
        contador = atual + delta
        if contador < 0:
            continue
        if ultimo_contador is not None and contador <= ultimo_contador:
            continue
        if hmac.compare_digest(codigo_para_contador(segredo, contador),
                               codigo):
            return contador
    return None


def totp_casa_mas_ja_usado(segredo, codigo, agora=None,
                          ultimo_contador=None):
    """True quando o código é o certo, mas já foi usado (replay)."""
    if ultimo_contador is None:
        return False
    codigo = "".join((codigo or "").split())
    if len(codigo) != 6 or not codigo.isdigit() or not segredo:
        return False
    agora = time.time() if agora is None else agora
    atual = int(agora // PASSO_SEGUNDOS)
    for delta in (0, -1, 1):
        contador = atual + delta
        if 0 <= contador <= ultimo_contador and hmac.compare_digest(
                codigo_para_contador(segredo, contador), codigo):
            return True
    return False


def segredo_formatado(segredo):
    """Chave manual em grupos de 4 para digitar no app."""
    s = (segredo or "").upper()
    return " ".join(s[i:i + 4] for i in range(0, len(s), 4))


def uri_otpauth(segredo, email, emissor="EDRAS 360°"):
    rotulo = quote("%s:%s" % (emissor, email or "usuario"), safe="")
    return ("otpauth://totp/%s?secret=%s&issuer=%s&algorithm=SHA1"
            "&digits=6&period=30"
            % (rotulo, segredo, quote(emissor, safe="")))


# ============================================================================
# Códigos de recuperação (uso único, só hash guardado)
# ============================================================================
_ALFABETO_RECUPERACAO = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # sem 0/O/1/I/L


def _normalizar_recuperacao(codigo):
    return "".join(ch for ch in (codigo or "").upper() if ch.isalnum())


def hash_recuperacao(codigo):
    return hashlib.sha256(
        _normalizar_recuperacao(codigo).encode("utf-8")).hexdigest()


def gerar_codigos_recuperacao(qtd=QTD_CODIGOS_RECUPERACAO):
    """Retorna (códigos em texto p/ mostrar uma vez, hashes p/ guardar)."""
    codigos = []
    while len(codigos) < qtd:
        bruto = "".join(secrets.choice(_ALFABETO_RECUPERACAO)
                        for _ in range(12))
        codigo = "%s-%s-%s" % (bruto[:4], bruto[4:8], bruto[8:])
        if codigo not in codigos:
            codigos.append(codigo)
    return codigos, [hash_recuperacao(c) for c in codigos]


# ============================================================================
# Código por e-mail (hash guardado, validade curta, uso único)
# ============================================================================
def gerar_codigo_email():
    return "%06d" % secrets.randbelow(1000000)


def hash_codigo_email(codigo, usuario_id):
    return hashlib.sha256(
        ("edras-2fa-email:%s:%s" % (usuario_id, (codigo or "").strip()))
        .encode("utf-8")).hexdigest()


# ============================================================================
# Avaliação de uma tentativa da 2ª etapa (estado puro, mutável)
# ============================================================================
def estado_novo():
    return {
        "ativo": False,
        "segredo": None,            # texto, só em memória
        "ultimo_contador": None,
        "falhas": 0,
        "bloqueado_ate": None,      # epoch ou None
        "recuperacao_hashes": [],
        "email_codigo_hash": None,
        "email_expira_em": None,    # epoch ou None
        "usuario_id": "",
    }


def avaliar_tentativa(estado, codigo, agora=None):
    """Confere um código da 2ª etapa contra o estado e atualiza o estado.

    Retorna dict {ok, metodo, motivo, bloqueado_ate, tentativas_restantes}.
    metodo: 'totp' | 'email' | 'recuperacao' | None.
    Quem chama persiste o estado (falhas, bloqueio, último contador,
    hashes restantes, código de e-mail consumido).
    """
    agora = time.time() if agora is None else agora
    bloqueado_ate = estado.get("bloqueado_ate")
    if bloqueado_ate and bloqueado_ate > agora:
        minutos = max(1, int((bloqueado_ate - agora + 59) // 60))
        return {"ok": False, "metodo": None, "bloqueado": True,
                "bloqueado_ate": bloqueado_ate, "tentativas_restantes": 0,
                "motivo": ("Muitas tentativas erradas. A verificação em "
                           "2 etapas está bloqueada por cerca de %d "
                           "minuto(s). Tente novamente depois."
                           % minutos)}

    bruto = (codigo or "").strip()
    digitos = "".join(bruto.split())
    metodo = None
    motivo_falha = "Código inválido. Confira e tente novamente."

    if len(digitos) == 6 and digitos.isdigit():
        segredo = estado.get("segredo")
        contador = verificar_totp(segredo, digitos, agora,
                                  estado.get("ultimo_contador")) \
            if estado.get("ativo") else None
        if contador is not None:
            estado["ultimo_contador"] = contador
            metodo = "totp"
        elif estado.get("email_codigo_hash"):
            esperado = hash_codigo_email(digitos,
                                         estado.get("usuario_id") or "")
            if hmac.compare_digest(esperado,
                                   estado["email_codigo_hash"]):
                if estado.get("email_expira_em") \
                        and estado["email_expira_em"] > agora:
                    metodo = "email"
                else:
                    motivo_falha = ("Código de e-mail expirado. Peça um "
                                    "novo código.")
                estado["email_codigo_hash"] = None
                estado["email_expira_em"] = None
            elif totp_casa_mas_ja_usado(segredo, digitos, agora,
                                        estado.get("ultimo_contador")):
                motivo_falha = ("Este código já foi usado. Aguarde o "
                                "próximo código do aplicativo.")
        elif totp_casa_mas_ja_usado(segredo, digitos, agora,
                                    estado.get("ultimo_contador")):
            motivo_falha = ("Este código já foi usado. Aguarde o "
                            "próximo código do aplicativo.")
    elif len(_normalizar_recuperacao(bruto)) >= 8:
        h = hash_recuperacao(bruto)
        hashes = estado.get("recuperacao_hashes") or []
        for guardado in hashes:
            if hmac.compare_digest(h, guardado):
                hashes.remove(guardado)
                estado["recuperacao_hashes"] = hashes
                metodo = "recuperacao"
                break
        else:
            motivo_falha = ("Código de recuperação inválido ou já "
                            "utilizado.")

    if metodo:
        estado["falhas"] = 0
        estado["bloqueado_ate"] = None
        return {"ok": True, "metodo": metodo, "motivo": "",
                "bloqueado": False, "bloqueado_ate": None,
                "tentativas_restantes": MAX_FALHAS}

    falhas = int(estado.get("falhas") or 0) + 1
    if falhas >= MAX_FALHAS:
        estado["falhas"] = 0
        estado["bloqueado_ate"] = agora + BLOQUEIO_SEGUNDOS
        return {"ok": False, "metodo": None, "bloqueado": True,
                "bloqueado_ate": estado["bloqueado_ate"],
                "tentativas_restantes": 0,
                "motivo": ("Muitas tentativas erradas. A verificação em "
                           "2 etapas foi bloqueada por 15 minutos.")}
    estado["falhas"] = falhas
    restantes = MAX_FALHAS - falhas
    return {"ok": False, "metodo": None, "bloqueado": False,
            "bloqueado_ate": None, "tentativas_restantes": restantes,
            "motivo": "%s Restam %d tentativa(s) antes do bloqueio."
                      % (motivo_falha, restantes)}


# ============================================================================
# Desafio pendente (senha certa, 2ª etapa ainda não) — só o hash é guardado
# ============================================================================
def gerar_token_desafio():
    return secrets.token_urlsafe(32)


def hash_token_desafio(token):
    return hashlib.sha256((token or "").encode("utf-8")).hexdigest()


def desafio_valido(expira_em_epoch, tentativas, agora=None):
    """Desafio expirado ou com tentativas esgotadas não autentica ninguém
    e não acessa rota autenticada (sessão só nasce após a 2ª etapa)."""
    agora = time.time() if agora is None else agora
    if not expira_em_epoch or expira_em_epoch <= agora:
        return False
    return int(tentativas or 0) < MAX_FALHAS


# ============================================================================
# Exigência da empresa (admin exige 2FA dos usuários/funcionários)
# ============================================================================
def avaliar_exigencia(exigencia, ativo, agora=None):
    """exigencia: {exigir, prazo_ate(epoch|None), aviso} ou None.

    Retorna {exigido, prazo_ate, vencido, pendente, aviso}: pendente =
    sob exigência vencida e sem 2FA — a sessão entra restrita à tela
    de ativação (não tranca fora, conduz a ativar). Antes do prazo é
    só aviso.
    """
    agora = time.time() if agora is None else agora
    if not exigencia or not exigencia.get("exigir"):
        return {"exigido": False, "prazo_ate": None, "vencido": False,
                "pendente": False, "aviso": ""}
    prazo = exigencia.get("prazo_ate")
    vencido = prazo is None or prazo <= agora
    return {"exigido": True, "prazo_ate": prazo, "vencido": vencido,
            "pendente": bool(vencido and not ativo),
            "aviso": exigencia.get("aviso") or ""}


# ============================================================================
# QR Code em SVG (byte mode, correção M, versões 1-10, máscara fixa)
# ============================================================================
# (codewords de correção por bloco, [(blocos, codewords de dados/bloco), ...])
_QR_M = {
    1: (10, [(1, 16)]),
    2: (16, [(1, 28)]),
    3: (26, [(1, 44)]),
    4: (18, [(2, 32)]),
    5: (24, [(2, 43)]),
    6: (16, [(4, 27)]),
    7: (18, [(4, 31)]),
    8: (22, [(2, 38), (2, 39)]),
    9: (22, [(3, 36), (2, 37)]),
    10: (26, [(4, 43), (1, 44)]),
}
_QR_ALINHAMENTO = {
    1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34],
    7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46], 10: [6, 28, 50],
}
_QR_RESTO_BITS = {1: 0, 2: 7, 3: 7, 4: 7, 5: 7, 6: 7, 7: 0, 8: 0, 9: 0,
                  10: 0}
_QR_MASCARA = 0  # (linha + coluna) % 2 == 0 — máscara válida qualquer


def _gf_tabelas():
    exp = [0] * 512
    log = [0] * 256
    x = 1
    for i in range(255):
        exp[i] = x
        log[x] = i
        x <<= 1
        if x & 0x100:
            x ^= 0x11D
    for i in range(255, 512):
        exp[i] = exp[i - 255]
    return exp, log


_GF_EXP, _GF_LOG = _gf_tabelas()


def _gf_mul(a, b):
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_gerador(n):
    poli = [1]
    for i in range(n):
        poli = _poli_mul(poli, [1, _GF_EXP[i]])
    return poli


def _poli_mul(p, q):
    saida = [0] * (len(p) + len(q) - 1)
    for i, a in enumerate(p):
        for j, b in enumerate(q):
            saida[i + j] ^= _gf_mul(a, b)
    return saida


def _rs_correcao(dados, n_correcao):
    gerador = _rs_gerador(n_correcao)
    resto = list(dados) + [0] * n_correcao
    for i in range(len(dados)):
        coef = resto[i]
        if coef:
            for j, g in enumerate(gerador):
                resto[i + j] ^= _gf_mul(g, coef)
    return resto[len(dados):]


def _qr_bits_codewords(dados_bytes, versao):
    n_correcao, grupos = _QR_M[versao]
    total_dados = sum(qtd * tam for qtd, tam in grupos)
    bits = []

    def empurrar(valor, largura):
        for i in range(largura - 1, -1, -1):
            bits.append((valor >> i) & 1)

    empurrar(0b0100, 4)                       # byte mode
    empurrar(len(dados_bytes), 16 if versao >= 10 else 8)
    for b in dados_bytes:
        empurrar(b, 8)
    capacidade = total_dados * 8
    empurrar(0, min(4, capacidade - len(bits)))   # terminador
    while len(bits) % 8:
        bits.append(0)
    preenchimento = (0xEC, 0x11)
    i = 0
    while len(bits) < capacidade:
        empurrar(preenchimento[i % 2], 8)
        i += 1
    codewords = []
    for i in range(0, len(bits), 8):
        valor = 0
        for bit in bits[i:i + 8]:
            valor = (valor << 1) | bit
        codewords.append(valor)

    blocos_dados, blocos_correcao = [], []
    pos = 0
    for qtd, tam in grupos:
        for _ in range(qtd):
            bloco = codewords[pos:pos + tam]
            pos += tam
            blocos_dados.append(bloco)
            blocos_correcao.append(_rs_correcao(bloco, n_correcao))
    resultado = []
    for i in range(max(len(b) for b in blocos_dados)):
        for bloco in blocos_dados:
            if i < len(bloco):
                resultado.append(bloco[i])
    for i in range(n_correcao):
        for bloco in blocos_correcao:
            resultado.append(bloco[i])
    return resultado


def _qr_versao_para(dados_bytes):
    for versao in range(1, 11):
        n_correcao, grupos = _QR_M[versao]
        total_dados = sum(qtd * tam for qtd, tam in grupos)
        cabecalho = 4 + (16 if versao >= 10 else 8)
        if cabecalho + len(dados_bytes) * 8 <= total_dados * 8:
            return versao
    raise ValueError("Texto longo demais para o QR (máx. versão 10-M).")


def qr_matriz(texto):
    """Matriz de módulos (True = escuro), sem margem."""
    dados = (texto or "").encode("utf-8")
    versao = _qr_versao_para(dados)
    tamanho = 17 + 4 * versao
    matriz = [[None] * tamanho for _ in range(tamanho)]

    def por(x, y, valor):
        if 0 <= x < tamanho and 0 <= y < tamanho:
            matriz[y][x] = valor

    def padrao_localizador(x0, y0):
        for dy in range(-1, 8):
            for dx in range(-1, 8):
                x, y = x0 + dx, y0 + dy
                if 0 <= x < tamanho and 0 <= y < tamanho:
                    escuro = (0 <= dx <= 6 and dy in (0, 6)) \
                        or (0 <= dy <= 6 and dx in (0, 6)) \
                        or (2 <= dx <= 4 and 2 <= dy <= 4)
                    matriz[y][x] = escuro

    padrao_localizador(0, 0)
    padrao_localizador(tamanho - 7, 0)
    padrao_localizador(0, tamanho - 7)

    centros = _QR_ALINHAMENTO[versao]
    for cy in centros:
        for cx in centros:
            if (cx <= 8 and cy <= 8) or (cx >= tamanho - 9 and cy <= 8) \
                    or (cx <= 8 and cy >= tamanho - 9):
                continue
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    matriz[cy + dy][cx + dx] = \
                        max(abs(dx), abs(dy)) != 1

    for i in range(8, tamanho - 8):
        matriz[6][i] = i % 2 == 0
        matriz[i][6] = i % 2 == 0
    matriz[tamanho - 8][8] = True  # módulo escuro fixo

    # Reserva das áreas de formato (e versão, se >= 7).
    for i in range(9):
        if matriz[8][i] is None:
            matriz[8][i] = False
        if matriz[i][8] is None:
            matriz[i][8] = False
    for i in range(8):
        if matriz[8][tamanho - 1 - i] is None:
            matriz[8][tamanho - 1 - i] = False
        if matriz[tamanho - 1 - i][8] is None:
            matriz[tamanho - 1 - i][8] = False
    if versao >= 7:
        for i in range(6):
            for j in range(3):
                matriz[i][tamanho - 11 + j] = False
                matriz[tamanho - 11 + j][i] = False

    # Dados em zigue-zague a partir do canto inferior direito.
    codewords = _qr_bits_codewords(dados, versao)
    bits = []
    for cw in codewords:
        for i in range(7, -1, -1):
            bits.append((cw >> i) & 1)
    bits.extend([0] * _QR_RESTO_BITS[versao])
    pos = 0
    coluna = tamanho - 1
    subindo = True
    while coluna > 0:
        if coluna == 6:
            coluna -= 1
        linhas = range(tamanho - 1, -1, -1) if subindo else range(tamanho)
        for y in linhas:
            for x in (coluna, coluna - 1):
                if matriz[y][x] is None:
                    bit = bits[pos] if pos < len(bits) else 0
                    pos += 1
                    if (x + y) % 2 == 0:      # máscara 0
                        bit ^= 1
                    matriz[y][x] = bool(bit)
        coluna -= 2
        subindo = not subindo

    # Informação de formato: correção M = 00, máscara, BCH(15,5).
    dados_formato = (0b00 << 3) | _QR_MASCARA
    resto = dados_formato << 10
    for i in range(14, 9, -1):
        if (resto >> i) & 1:
            resto ^= 0x537 << (i - 10)
    formato = ((dados_formato << 10) | resto) ^ 0x5412
    bits_formato = [(formato >> i) & 1 for i in range(14, -1, -1)]
    posicoes1 = [(0, 8), (1, 8), (2, 8), (3, 8), (4, 8), (5, 8), (7, 8),
                 (8, 8), (8, 7), (8, 5), (8, 4), (8, 3), (8, 2), (8, 1),
                 (8, 0)]
    posicoes2 = [(8, tamanho - 1), (8, tamanho - 2), (8, tamanho - 3),
                 (8, tamanho - 4), (8, tamanho - 5), (8, tamanho - 6),
                 (8, tamanho - 7), (tamanho - 8, 8), (tamanho - 7, 8),
                 (tamanho - 6, 8), (tamanho - 5, 8), (tamanho - 4, 8),
                 (tamanho - 3, 8), (tamanho - 2, 8), (tamanho - 1, 8)]
    for (x, y), bit in zip(posicoes1, bits_formato):
        matriz[y][x] = bool(bit)
    for (x, y), bit in zip(posicoes2, bits_formato):
        matriz[y][x] = bool(bit)
    matriz[tamanho - 8][8] = True

    # Informação de versão (versões >= 7): BCH(18,6).
    if versao >= 7:
        resto = versao << 12
        for i in range(17, 11, -1):
            if (resto >> i) & 1:
                resto ^= 0x1F25 << (i - 12)
        info = (versao << 12) | resto
        for i in range(18):
            bit = bool((info >> i) & 1)
            matriz[i // 3][tamanho - 11 + i % 3] = bit
            matriz[tamanho - 11 + i % 3][i // 3] = bit

    return [[bool(c) for c in linha] for linha in matriz]


def qr_svg(texto, modulo=8, margem=4):
    """QR como SVG (texto) com margem clara — pronto para a tela."""
    matriz = qr_matriz(texto)
    n = len(matriz)
    lado = (n + 2 * margem) * modulo
    caminho = []
    for y, linha in enumerate(matriz):
        for x, escuro in enumerate(linha):
            if escuro:
                caminho.append("M%d %dh%dv%dh-%dz" % (
                    (x + margem) * modulo, (y + margem) * modulo,
                    modulo, modulo, modulo))
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" '
            'height="%d" viewBox="0 0 %d %d" role="img" '
            'aria-label="QR Code para o aplicativo autenticador">'
            '<rect width="100%%" height="100%%" fill="#ffffff"/>'
            '<path d="%s" fill="#000000"/></svg>'
            % (lado, lado, lado, lado, "".join(caminho)))
