"""Console ADM unico do EDRAS (pedido Leandro 22/12/2026).

Antes havia duas telas chamadas Console ADM: a embutida no painel
(/entrar, #visao-admin) e /static/admin.html (Cadastro e demais).
Agora e uma so: /static/admin.html, com carteira/radar e parceiros
migrados; o painel so inspeciona empresa pelo deep link
/entrar?inspecionar_empresa_id=<id> (so o id na URL).

Rodar: python3 scripts/teste_console_adm_unico.py
"""
import json
import os
import re
import subprocess
import sys
import tempfile

RAIZ = os.path.join(os.path.dirname(__file__), "..")
falhas = []


def checa(cond, msg):
    print(("ok  " if cond else "FALHA ") + msg)
    if not cond:
        falhas.append(msg)


def ler(rel):
    with open(os.path.join(RAIZ, rel), encoding="utf-8") as f:
        return f.read()


index = ler("static/index.html")
admin = ler("static/admin.html")

# --- Um so destino chamado Console ADM -------------------------------
for rel in ["static/cadastro-cliente.html", "static/planejamento-fiscal.html",
            "static/sucessao-patrimonial.html"]:
    checa('<a href="/static/admin.html">Console ADM</a>' in ler(rel),
          f"{rel}: Console ADM -> /static/admin.html")
checa('id="btn-console-adm"' in index
      and 'href="/static/admin.html">Console ADM</a>' in index,
      "painel: botao do topo Console ADM -> /static/admin.html")
checa("url: '/static/admin.html'" in ler("static/voz.js"),
      "voz: console -> /static/admin.html")
for morto in ['id="visao-admin"', "abrirConsoleAdm", "carregarCarteiraAdmin",
              "renderizarCarteiraAdmin", "tabela-admin-empresas-body",
              "card-parceiros-adm", "carregarParceirosAdm",
              "criarParceiro", "liberarCarteiraParceiro"]:
    checa(morto not in index, f"painel sem a tela duplicada: {morto}")
checa(not os.path.exists(os.path.join(RAIZ, "static/admin")),
      "sem arquivo/pasta extra static/admin sobrando")

# Entrada do ADM apos login e voltar da inspecao: console unico.
checa("window.location.href = '/static/admin.html';" in index,
      "ADM logado sem inspecao vai ao console unico")
checa("[Voltar ao Console ADM]</a>" in index
      and 'href="/static/admin.html"' in index,
      "voltar da inspecao vai ao console unico")

# --- Migracao: radar/KPIs/filtro e parceiros no console --------------
for trecho in ['id="card-carteira-radar"', 'id="total-empresas"',
               'id="total-oportunidades"', 'id="total-faturamento"',
               'id="total-potencial"', 'id="adm-filtro-oportunidade"',
               'value="GRANDES"', "Status Conexão", "Score 360°",
               "Nível de Confiança", "Oportunidades",
               "function renderizarCarteiraConsole()",
               "function carregarCarteira()",
               "'/api/admin/carteira-360'",
               'id="card-parceiros-adm"', 'id="parc-tipo"',
               'id="parc-clientes-lgpd"', 'id="parc-lista"',
               "function carregarParceirosAdm()",
               "function criarParceiro()",
               "function liberarCarteiraParceiro(",
               "function ativarParceiro(",
               "'X-Confirm-Password'",
               "apiFetch('/api/parceiros'"]:
    checa(trecho in admin, f"console unico tem: {trecho}")
checa('id="card-relatorios-exemplos-adm"' in admin
      and '/entrar?relatorios_exemplos=OURO' in admin
      and '/entrar?relatorios_exemplos=COMUNICADO' in admin,
      "console ADM tem menu Relatorios exemplos + rever comunicado")
checa(admin.count('id="card-parceiros-adm"') == 1
      and admin.count('id="card-carteira-radar"') == 1,
      "radar e parceiros uma vez so no console")

# Deep link: so o id, sem CNPJ/faturamento/caixa/senha na URL.
checa("/entrar?inspecionar_empresa_id=${encodeURIComponent(id)}" in admin,
      "Abrir 360 do console leva so o id")
checa(not re.search(r"inspecionar_empresa_id=[^\"']*(cnpj|faturamento|caixa|senha)",
                    admin, re.I),
      "deep link sem dado sensivel na URL")
checa("dashboard.html" not in admin,
      "console sem link morto dashboard.html")
checa('class="nome-360" href="/entrar?inspecionar_empresa_id=${encodeURIComponent(id)}"' in admin
      and 'class="nome-360" href="/entrar?inspecionar_cliente_id=${encodeURIComponent(id)}"' in admin,
      "nome no radar abre o mesmo 360 da empresa/PF, sem pop-up")
checa("inspecionarClienteComoAdmin('${" not in index,
      "inspecao nao recebe nome/CNPJ inline (sem injecao por aspas)")

# Visoes que ficam no painel.
for trecho in ['id="visao-cliente"', 'id="visao-parceiro"',
               'id="tela-login"', 'id="tela-troca-senha"',
               'id="tela-dois-fatores"', 'id="tela-pagamento-pendente"',
               "carregarMinhaCarteiraParceiro",
               "function inspecionarClienteComoAdmin(emp)",
               "atualizarTituloEmpresaAtual(nome);"]:
    checa(trecho in index, f"painel mantem: {trecho}")


# --- Comportamento JS (node, funcoes extraidas da tela real) ---------
def extrair(html, nome):
    ini = html.index(f"function {nome}(")
    # volta ao inicio da linha (async etc.)
    ini = html.rfind("\n", 0, ini) + 1
    profundidade = 0
    for i in range(html.index("{", ini), len(html)):
        if html[i] == "{":
            profundidade += 1
        elif html[i] == "}":
            profundidade -= 1
            if profundidade == 0:
                return html[ini:i + 1]
    raise AssertionError(nome)


harness = r"""
const falhas = [];
function checa(cond, msg) { console.log((cond ? 'ok  ' : 'FALHA ') + msg); if (!cond) falhas.push(msg); }

// --- stubs do painel ---
let avisoHtml = null, inspecionada = null, fetchChamado = 0;
let respostaCarteira = null;
const elementos = {};
function el(id) {
  if (!elementos[id]) elementos[id] = { style: {}, innerHTML: '', innerText: '', textContent: '', value: '' };
  return elementos[id];
}
global.document = { getElementById: el, title: '', querySelectorAll: () => [] };
global.localStorage = { getItem: () => 'token-teste' };
global.window = { location: { search: '?inspecionar_empresa_id=42' } };
let inspecionandoEmpresaComoAdmin = false;
let clienteAtualInfo = {}, nivelConfiancaAtual = null, numeroContaAtual = '';
let lgpdEmpresaInspecionadaId = null;
let inspecaoSolicitadaChave = null, inspecaoCargaSeq = 0;
let scoreBaseApi = null, dados360ReaisCarregados = false;
function neutralizar360Real(m){ dados360ReaisCarregados = false; scoreBaseApi = null; }
function escParc(v){ return String(v==null?'':v).replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
function seloNivel(n){ return '[' + n + ']'; }
function atualizarTituloEmpresaAtual(nome){ inspecionada = nome || null; }
function limparTituloEmpresaAtual(){ inspecionada = null; }
function formatarCadastroEmpresa(v){ return v || '—'; }
function formatBRL(v){ return 'R$ ' + Number(v).toFixed(2); }
function mostrarCadastroEmpresa(v){}
function carregarStatusLgpd(){}
function abrirFichario(n){}
function recalcularEstrategiaEdras(o){}
function carregarRelatorioConfiabilidade(empresaId, clienteId){}
global.fetch = async function(url){ fetchChamado++; global.__ultimaUrl = url; return respostaCarteira; };

__FUNCOES_INDEX__

(async () => {
  checa(idInspecaoDaUrl() === '42', 'deep link le o id');
  window.location.search = '';
  checa(idInspecaoDaUrl() === null, 'sem parametro = entrada normal do ADM');

  // id invalido: nem chama a carteira, nenhuma empresa aberta
  fetchChamado = 0; inspecionada = null;
  await abrirInspecaoPorId('42; DROP');
  checa(fetchChamado === 0 && inspecionada === null
        && el('aviso-inspecao').innerHTML.includes('Nenhuma empresa foi aberta'),
        'id invalido: aviso claro, sem abrir empresa');

  // id inexistente
  respostaCarteira = { ok: false, status: 404, json: async () => ({ erro: 'Empresa não encontrada.' }) };
  inspecionada = null;
  await abrirInspecaoPorId('999');
  checa(inspecionada === null
        && el('aviso-inspecao').innerHTML.includes('não encontrada'),
        'id inexistente: aviso claro, sem abrir empresa errada');

  // sem permissao
  respostaCarteira = { ok: false, status: 403, json: async () => ({}) };
  inspecionada = null;
  await abrirInspecaoPorId('7');
  checa(inspecionada === null
        && el('aviso-inspecao').innerHTML.includes('restrito ao administrador'),
        'sem permissao: aviso claro, sem abrir empresa');

  // resposta vazia/invalida
  respostaCarteira = { ok: true, status: 200, json: async () => ({}) };
  inspecionada = null;
  await abrirInspecaoPorId('7');
  checa(inspecionada === null
        && el('aviso-inspecao').innerHTML.includes('Resposta vazia'),
        'resposta vazia: nada inventado, nada aberto, erro claro');

  // valido: abre a empresa certa, titulo com o nome dela
  respostaCarteira = { ok: true, status: 200, json: async () => ({ empresa:
    { id: '7', nome: 'Empresa do Zé', documento_mascarado: '**.***.***/****-01', setor: 'X', nivel_confianca: 'OURO',
      dados_disponiveis: true, score_360: 80,
      faturamento_mensal: 1000, saldo_caixa: 200, cadastrada_em: '2026-12-01' } }) };
  await abrirInspecaoPorId('7');
  checa(inspecionada === 'Empresa do Zé' && clienteAtualInfo.nome === 'Empresa do Zé'
        && lgpdEmpresaInspecionadaId === '7'
        && el('badge-perfil-logado').innerHTML.includes('/static/admin.html'),
        'id valido: abre a empresa certa e voltar e o console unico');
  checa(global.__ultimaUrl === '/api/admin/empresa-360/7',
        'inspecao busca so a empresa clicada, nao a carteira inteira');

  // --- radar do console: filtro, KPIs e deep link so com id ---
  __FUNCOES_ADMIN__
  pessoasFisicasConsoleCache = [];
  carteiraConsoleCache = [
    { id: '7', nome: 'Grande <b>', cnpj: '1', oportunidade_grande: true,
      oportunidades_lista: ['Credito'], faturamento_mensal: 100, potencial_receita_edras: 10, score_360: 80 },
    { id: '8', nome: 'Pequena', cnpj: '2', oportunidade_grande: false,
      oportunidades_lista: [], faturamento_mensal: 50, potencial_receita_edras: 5, score_360: null }];
  window.__carteiraTotalEmpresas = 2; window.__carteiraTemMais = false;
  el('adm-filtro-oportunidade').value = 'TODOS';
  renderizarCarteiraConsole();
  let corpo = el('tabela-carteira').innerHTML;
  checa(corpo.includes('Grande &lt;b&gt;') && corpo.includes('Pequena'),
        'radar lista todas, nome escapado');
  checa(corpo.includes('/entrar?inspecionar_empresa_id=7')
        && corpo.includes('class="nome-360" href="/entrar?inspecionar_empresa_id=7"')
        && !corpo.includes('dashboard.html')
        && !corpo.includes('faturamento') && !corpo.includes('cnpj='),
        'radar: nome e Abrir 360 so com id na URL, sem link morto');
  checa(String(el('total-oportunidades').textContent) === '1',
        'KPI oportunidades grandes = 1');
  el('adm-filtro-oportunidade').value = 'GRANDES';
  renderizarCarteiraConsole();
  corpo = el('tabela-carteira').innerHTML;
  checa(corpo.includes('Grande') && !corpo.includes('Pequena'),
        'filtro GRANDES mostra so oportunidade grande');
  pessoasFisicasConsoleCache = [];
  carteiraConsoleCache = [];
  el('adm-filtro-oportunidade').value = 'EMPRESAS';
  renderizarCarteiraConsole();
  checa(el('tabela-carteira').innerHTML.includes('Nenhuma empresa cadastrada'),
        'radar vazio: mensagem honesta, sem dado inventado');

  console.log('\n' + falhas.length + ' falha(s) JS');
  process.exit(falhas.length ? 1 : 0);
})();
"""

funcoes_index = "\n".join(
    ["const VOLTAR_CONSOLE_HTML = ' <a href=\"/static/admin.html\" style=\"font-weight:700;\">Voltar ao Console ADM</a>';"] +
    [extrair(index, n) for n in [
        "idInspecaoDaUrl", "idInspecaoClienteDaUrl", "inspecaoDaUrl",
        "mostrarAvisoInspecao", "repetirInspecao", "mostrarErroInspecao",
        "buscarInspecao", "erroInspecaoDeStatus", "prepararTelaInspecao",
        "esconderFichariosInspecao", "mostrarFichariosInspecao",
        "linhaResumoInspecao", "valorBRLouSemDados",
        "abrirInspecaoPorId", "abrirInspecaoPessoaFisicaPorId",
        "inspecionarPessoaFisicaComoAdmin",
        "inspecionarClienteComoAdmin"]])
funcoes_admin = "\n".join(
    ["let carteiraConsoleCache = [];",
     "let pessoasFisicasConsoleCache = [];",
     "let carteiraErroCarga = '';",
     "let carteiraCarregando = false;"] +
    [extrair(admin, n) for n in [
        "formatarBRL", "seloNivel", "escHtml", "formatarDataHora",
        "renderizarCarteiraConsole"]])
codigo = (harness.replace("__FUNCOES_INDEX__", funcoes_index)
                 .replace("__FUNCOES_ADMIN__", funcoes_admin))
with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False,
                                 encoding="utf-8") as f:
    f.write(codigo)
    caminho = f.name
try:
    r = subprocess.run(["node", caminho], capture_output=True, text=True,
                       timeout=60)
    print(r.stdout, end="")
    if r.stderr:
        print(r.stderr)
    checa(r.returncode == 0, "comportamento JS do console unico (node)")
finally:
    os.unlink(caminho)

print(f"\n{len(falhas)} falha(s)")
sys.exit(1 if falhas else 0)
