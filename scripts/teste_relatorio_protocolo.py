"""Protocolo persistido do relatorio 360 (Leandro 24/12): mesmo
conteudo reutiliza o mesmo numero, QR so com URL+numero e
verificacao publica mascarada sem abrir relatorio."""
import os
import sys

RAIZ = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, RAIZ)
falhas = []


def checa(cond, msg):
    print(("ok  " if cond else "FALHA ") + msg)
    if not cond:
        falhas.append(msg)


from services import relatorio_protocolo as protocolo  # noqa: E402


class CursorFake:
    def __init__(self):
        self.registros = {}
        self._row = None

    def execute(self, sql, params=None):
        if "INSERT INTO public.relatorios_360_emitidos" in sql:
            numero, chave = params[0], params[1]
            if chave not in self.registros:
                self.registros[chave] = {
                    "numero": numero, "empresa_nome": params[6],
                    "nivel_confianca": params[7], "fonte": params[8],
                    "emitido_em": "2026-12-24T04:18:00+00:00"}
            self._row = None
        elif "WHERE chave_conteudo" in sql:
            self._row = self.registros.get(params[0])
        elif "WHERE numero" in sql:
            self._row = next(
                (r for r in self.registros.values()
                 if r["numero"] == params[0]), None)

    def fetchone(self):
        return self._row


cur = CursorFake()
payload = {"empresa": "Empresa Generica", "score": None,
           "indicadores": {"faturamento": 100}}
um = protocolo.emitir_protocolo(
    cur, payload, escopo_tipo="EMPRESA", escopo_id="987",
    empresa_nome="Empresa Generica Ltda",
    nivel_confianca="BRONZE", fonte="edras_360")
dois = protocolo.emitir_protocolo(
    cur, dict(payload), escopo_tipo="EMPRESA", escopo_id="987",
    empresa_nome="Empresa Generica Ltda",
    nivel_confianca="BRONZE", fonte="edras_360")
checa(um["numero_relatorio"] == dois["numero_relatorio"]
      and um["numero_relatorio"].startswith("EDRAS-360-"),
      "mesmo relatorio reutiliza o mesmo numero")
outro = protocolo.emitir_protocolo(
    cur, {**payload, "score": 80}, escopo_tipo="EMPRESA",
    escopo_id="987", empresa_nome="Empresa Generica Ltda",
    nivel_confianca="BRONZE", fonte="edras_360")
checa(outro["numero_relatorio"] != um["numero_relatorio"],
      "conteudo diferente gera outro numero")
url = protocolo.url_verificacao(um["numero_relatorio"],
                                base="https://exemplo.test")
checa(url == "https://exemplo.test/verificar-relatorio/"
      + um["numero_relatorio"]
      and "Generica" not in url and "987" not in url,
      "QR/URL so com o numero, sem dado do cliente")
ver = protocolo.buscar_verificacao(cur, um["numero_relatorio"])
checa(ver and ver["autentico"]
      and ver["empresa_mascarada"] == "E*** G*** L***"
      and ver["nivel_rotulo"] == "Bronze"
      and "score" not in ver,
      "verificacao confirma mascarado, data e nivel")
checa(protocolo.buscar_verificacao(cur, "EDRAS-360-0000000000")
      is None
      and protocolo.buscar_verificacao(cur, "lixo") is None,
      "numero desconhecido/invalido nao autentica")

index_html = open(os.path.join(RAIZ, "static", "index.html"),
                  encoding="utf-8").read()
for trecho in ['id="rel-protocolo"', 'id="rel-protocolo-qr"',
               'id="rel-protocolo-numero"',
               "function aplicarProtocoloRelatorio",
               "aplicarProtocoloRelatorio(d)",
               "#card-pessoa-fisica-360, #cabecalho-empresa-atual",
               'id="card-pessoa-fisica-360" class="card no-print"',
               "function rotuloSetorAmigavel",
               "logistica_armazens: 'Logística e Armazéns'",
               "'Setor não informado'",
               "Relatório nº ' + protocoloRelatorioAtual"]:
    checa(trecho in index_html, f"tela/impressao protocolo: {trecho}")

conf = open(os.path.join(RAIZ, "routes", "routes_confiabilidade.py"),
            encoding="utf-8").read()
checa('"/verificar-relatorio/<numero>"' in conf
      and '"/api/verificar-relatorio/<numero>"' in conf
      and "emitir_protocolo" in conf,
      "rotas de verificacao e emissao no relatorio cadastrado")
ponte = open(os.path.join(RAIZ, "routes", "routes_ponte_erp.py"),
             encoding="utf-8").read()
checa("emitir_protocolo" in ponte
      and "secrets.token_hex(3)" not in ponte
      and "qr_conteudo" not in ponte,
      "espelhada sem numero aleatorio nem QR com dado do cliente")

print(f"\n{len(falhas)} falha(s)")
sys.exit(1 if falhas else 0)
