"""Testes locais da verificação em 2 etapas (funções puras, sem banco
e sem envio real): TOTP válido/inválido/janela/replay, cifra do
segredo, códigos de recuperação de uso único, código por e-mail
expirado/reusado, tentativas e bloqueio temporário, exigência da
empresa com prazo, desafio expirado e QR em SVG.

Rodar: python3 scripts/teste_dois_fatores.py
"""

import base64
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services import dois_fatores as df  # noqa: E402

FALHAS = []


def check(nome, condicao):
    print(("OK  " if condicao else "FALHA ") + nome)
    if not condicao:
        FALHAS.append(nome)


AGORA = 1_700_000_000  # instante fixo p/ determinismo
SEGREDO = df.gerar_segredo()


def estado_ativo():
    estado = df.estado_novo()
    estado["ativo"] = True
    estado["segredo"] = SEGREDO
    estado["usuario_id"] = "42"
    return estado


# --- TOTP: vetor RFC 6238 (segredo ASCII 12345678901234567890) ---
seg_rfc = base64.b32encode(b"12345678901234567890").decode().rstrip("=")
check("TOTP vetor RFC 6238 T=59", df.codigo_totp(seg_rfc, 59) == "287082")
check("TOTP vetor RFC 6238 T=1111111109",
      df.codigo_totp(seg_rfc, 1111111109) == "081804")
check("segredo novo tem 32 caracteres base32", len(SEGREDO) == 32)
check("chave manual em grupos de 4",
      df.segredo_formatado(SEGREDO).replace(" ", "") == SEGREDO)

codigo = df.codigo_totp(SEGREDO, AGORA)
errado = "000000" if codigo != "000000" else "111111"
check("TOTP válido confere",
      df.verificar_totp(SEGREDO, codigo, AGORA) is not None)
check("TOTP inválido recusado",
      df.verificar_totp(SEGREDO, errado, AGORA) is None)
check("TOTP da janela anterior aceito (relógio atrasado)",
      df.verificar_totp(SEGREDO, df.codigo_totp(SEGREDO, AGORA - 30),
                        AGORA) is not None)
check("TOTP da janela seguinte aceito (relógio adiantado)",
      df.verificar_totp(SEGREDO, df.codigo_totp(SEGREDO, AGORA + 30),
                        AGORA) is not None)
check("TOTP fora da janela recusado",
      df.verificar_totp(SEGREDO, df.codigo_totp(SEGREDO, AGORA + 120),
                        AGORA) is None)
check("TOTP com espaços confere",
      df.verificar_totp(SEGREDO, codigo[:3] + " " + codigo[3:],
                        AGORA) is not None)
check("código curto recusado",
      df.verificar_totp(SEGREDO, "12345", AGORA) is None)

# --- avaliar_tentativa: TOTP + replay ---
estado = estado_ativo()
r = df.avaliar_tentativa(estado, codigo, AGORA)
check("tentativa TOTP válida entra", r["ok"] and r["metodo"] == "totp")
r = df.avaliar_tentativa(estado, codigo, AGORA)
check("mesmo código de novo é recusado (replay)",
      not r["ok"] and "já foi usado" in r["motivo"])
r = df.avaliar_tentativa(estado, df.codigo_totp(SEGREDO, AGORA + 30),
                         AGORA)
check("próximo código entra depois do replay recusado", r["ok"])

# --- tentativas e bloqueio temporário ---
estado = estado_ativo()
for i in range(df.MAX_FALHAS - 1):
    r = df.avaliar_tentativa(estado, errado, AGORA)
    check("erro %d ainda não bloqueia" % (i + 1),
          not r["ok"] and not r["bloqueado"]
          and r["tentativas_restantes"] == df.MAX_FALHAS - i - 1)
r = df.avaliar_tentativa(estado, errado, AGORA)
check("5º erro bloqueia por 15 minutos",
      not r["ok"] and r["bloqueado"]
      and estado["bloqueado_ate"] == AGORA + df.BLOQUEIO_SEGUNDOS)
r = df.avaliar_tentativa(estado, codigo, AGORA + 60)
check("código certo durante o bloqueio é recusado",
      not r["ok"] and r["bloqueado"])
depois = AGORA + df.BLOQUEIO_SEGUNDOS + 1
r = df.avaliar_tentativa(estado, df.codigo_totp(SEGREDO, depois), depois)
check("depois do bloqueio o código certo entra", r["ok"])
check("acerto zera as falhas", estado["falhas"] == 0
      and estado["bloqueado_ate"] is None)

# --- códigos de recuperação: uso único, só hash ---
codigos, hashes = df.gerar_codigos_recuperacao()
check("10 códigos de recuperação gerados", len(codigos) == 10
      and len(set(codigos)) == 10)
check("hash não contém o código",
      all(c.replace("-", "") not in h for c, h in zip(codigos, hashes)))
estado = estado_ativo()
estado["recuperacao_hashes"] = list(hashes)
r = df.avaliar_tentativa(estado, codigos[0].lower(), AGORA)
check("código de recuperação entra (minúsculas aceitas)",
      r["ok"] and r["metodo"] == "recuperacao")
r = df.avaliar_tentativa(estado, codigos[0], AGORA)
check("código de recuperação reusado é recusado", not r["ok"])
r = df.avaliar_tentativa(estado, "AAAA-BBBB-CCCC", AGORA)
check("código de recuperação inventado é recusado", not r["ok"])
check("restaram 9 códigos", len(estado["recuperacao_hashes"]) == 9)

# --- código por e-mail: validade e uso único ---
estado = estado_ativo()
estado["email_codigo_hash"] = df.hash_codigo_email("123456", "42")
estado["email_expira_em"] = AGORA + df.EMAIL_CODIGO_VALIDADE_SEGUNDOS
r = df.avaliar_tentativa(estado, "123456", AGORA + 60)
check("código de e-mail válido entra", r["ok"] and r["metodo"] == "email")
r = df.avaliar_tentativa(estado, "123456", AGORA + 120)
check("código de e-mail reusado é recusado", not r["ok"])
estado["email_codigo_hash"] = df.hash_codigo_email("654321", "42")
estado["email_expira_em"] = AGORA + 60
r = df.avaliar_tentativa(estado, "654321", AGORA + 120)
check("código de e-mail expirado é recusado com motivo",
      not r["ok"] and "expirado" in r["motivo"])
check("hash do código de e-mail depende do usuário",
      df.hash_codigo_email("123456", "42")
      != df.hash_codigo_email("123456", "43"))

# --- cifra do segredo ---
cifrado = df.cifrar_segredo(SEGREDO, chave_base="chave-de-teste")
check("segredo cifrado não contém o texto", SEGREDO not in cifrado)
check("decifrar devolve o segredo",
      df.decifrar_segredo(cifrado, chave_base="chave-de-teste") == SEGREDO)
try:
    df.decifrar_segredo(cifrado, chave_base="outra-chave")
    check("chave errada é recusada", False)
except ValueError:
    check("chave errada é recusada", True)
adulterado = cifrado[:-2] + ("AA" if not cifrado.endswith("AA") else "BB")
try:
    df.decifrar_segredo(adulterado, chave_base="chave-de-teste")
    check("cifra adulterada é recusada", False)
except ValueError:
    check("cifra adulterada é recusada", True)
check("cifras do mesmo segredo diferem (nonce)",
      df.cifrar_segredo(SEGREDO, chave_base="k")
      != df.cifrar_segredo(SEGREDO, chave_base="k"))

# --- desafio pendente: expira e tem limite de tentativas ---
token = df.gerar_token_desafio()
check("token do desafio só vai como hash",
      token not in df.hash_token_desafio(token))
check("desafio dentro da validade vale",
      df.desafio_valido(AGORA + 600, 0, AGORA))
check("desafio expirado não vale",
      not df.desafio_valido(AGORA - 1, 0, AGORA))
check("desafio com tentativas esgotadas não vale",
      not df.desafio_valido(AGORA + 600, df.MAX_FALHAS, AGORA))

# --- exigência da empresa ---
check("sem exigência: livre",
      not df.avaliar_exigencia(None, ativo=False, agora=AGORA)["exigido"])
futura = {"exigir": True, "prazo_ate": AGORA + 7 * 86400, "aviso": "oi"}
a = df.avaliar_exigencia(futura, ativo=False, agora=AGORA)
check("exigência com prazo futuro: aviso, sem restringir",
      a["exigido"] and not a["vencido"] and not a["pendente"])
vencida = {"exigir": True, "prazo_ate": AGORA - 1, "aviso": ""}
a = df.avaliar_exigencia(vencida, ativo=False, agora=AGORA)
check("exigência vencida sem 2FA: pendente (sessão restrita)",
      a["pendente"] and a["vencido"])
a = df.avaliar_exigencia(vencida, ativo=True, agora=AGORA)
check("exigência vencida com 2FA ativo: sem pendência",
      not a["pendente"])
a = df.avaliar_exigencia({"exigir": False, "prazo_ate": AGORA - 1},
                         ativo=False, agora=AGORA)
check("exigência desligada: livre", not a["exigido"])

# --- QR em SVG (sem binário) ---
uri = df.uri_otpauth(SEGREDO, "pessoa@empresa.com.br")
check("URI otpauth com segredo e emissor",
      uri.startswith("otpauth://totp/") and SEGREDO in uri
      and "issuer=EDRAS" in uri)
matriz = df.qr_matriz(uri)
check("matriz QR quadrada versão 9 (53x53)",
      len(matriz) == 53 and all(len(l) == 53 for l in matriz))
check("cantos de localização do QR presentes",
      matriz[0][0] and matriz[0][6] and matriz[6][0]
      and not matriz[1][1] and matriz[3][3])
svg = df.qr_svg(uri)
check("QR sai como SVG em texto",
      svg.startswith("<svg") and "<path" in svg and "base64" not in svg)
check("QR curto também gera", len(df.qr_matriz("EDRAS")) == 21)

print()
if FALHAS:
    print("FALHOU: %d teste(s): %s" % (len(FALHAS), ", ".join(FALHAS)))
    sys.exit(1)
print("Todos os testes de 2FA passaram.")
