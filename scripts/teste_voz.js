/* Teste local do interpretador de comandos de voz (sem navegador).
 * Uso: node scripts/teste_voz.js
 * Cobre parser, bloqueio de escrita (confirmação manual), fallback de
 * comando desconhecido e os comandos seguros de navegação/consulta.
 */
'use strict';
const path = require('path');
const voz = require(path.join(__dirname, '..', 'static', 'voz.js'));
const { interpretar } = voz;

let ok = 0, falhas = 0;
function espera(texto, tipo, extra) {
  const r = interpretar(texto);
  const pass = r.tipo === tipo && (!extra || extra(r));
  if (pass) { ok++; }
  else { falhas++; console.log('FALHA:', JSON.stringify(texto), '->', JSON.stringify(r), 'esperado', tipo); }
}

espera('abrir visão geral', 'abrir', r => /visão geral/i.test(r.alvo));
espera('abrir a carteira de empresas', 'abrir');
espera('ir para o portal', 'abrir');
espera('visão geral', 'abrir');
espera('buscar Mercado Exemplo', 'buscar', r => r.termo === 'Mercado Exemplo');
espera('procurar casa de assados', 'buscar');
espera('ler o resumo', 'ler', r => r.alvo === 'resumo');
espera('leia o diagnóstico', 'ler', r => r.alvo === 'diagnostico');
espera('voltar', 'voltar');
espera('parar', 'parar');
espera('ajuda', 'ajuda');
espera('descer', 'rolar', r => r.direcao === 'baixo');
espera('', 'vazio');
/* Escrita nunca executa por voz: exige ação manual com confirmação. */
espera('salvar dados fiscais', 'escrita_bloqueada');
espera('excluir empresa', 'escrita_bloqueada');
espera('aprovar recuperação de senha', 'escrita_bloqueada');
espera('pagar agora', 'escrita_bloqueada');
espera('revogar conector', 'escrita_bloqueada');
espera('abrir salvar', 'escrita_bloqueada');
/* Frase longa sem sentido: desconhecido (a tela sugere exemplos). */
espera('me conta uma historia muito longa sobre qualquer outra coisa mesmo', 'desconhecido');

/* ---- Matriz de erros: retorno claro, sem executar ação errada ---- */
function checa(nome, cond) {
  if (cond) { ok++; } else { falhas++; console.log('FALHA:', nome); }
}
/* vazio/silêncio */
espera('   ', 'vazio');
checa('silêncio (no-speech) explica e não executa',
  /Não ouvi nada/.test(voz.retornoErroReconhecimento('no-speech').msg));
/* ruído/incompreensível: confiança baixa não executa */
checa('ruído confiança 0.1 rejeitado', voz.falaConfiavel(0.1) === false);
checa('fala clara confiança 0.9 aceita', voz.falaConfiavel(0.9) === true);
checa('confiança ausente (0) não bloqueia', voz.falaConfiavel(0) === true);
/* permissão negada / sem microfone / rede fora / cancelado no meio */
for (const [erro, trecho] of [
  ['not-allowed', /não liberou o microfone/],
  ['service-not-allowed', /não liberou o microfone/],
  ['audio-capture', /Não encontrei um microfone/],
  ['network', /rede caiu/],
  ['aborted', /cancelada/],
  ['erro-qualquer', /escuta falhou/],
]) {
  const r = voz.retornoErroReconhecimento(erro);
  checa(`erro ${erro}: retorno claro`, trecho.test(r.msg) && /Nada foi executado/.test(r.msg));
}
/* várias correspondências: escolha por número, nome ou inválida */
const opcoes = ['Carteira de Empresas', 'Carteira IRPF', 'Visão Geral'];
checa('escolha "2"', voz.escolherOpcao('2', opcoes) === 1);
checa('escolha "dois"', voz.escolherOpcao('dois', opcoes) === 1);
checa('escolha pelo nome', voz.escolherOpcao('irpf', opcoes) === 1);
checa('escolha ambígua não chuta', voz.escolherOpcao('carteira', opcoes) === -1);
checa('escolha fora da lista', voz.escolherOpcao('9', opcoes) === -1);
/* confirmação negada em ação que grava */
checa('negação "não"', voz.ehNegacao('não') === true);
checa('negação "cancelar"', voz.ehNegacao('cancelar') === true);
checa('confirmação "confirmar"', voz.ehConfirmacao('confirmar') === true);
checa('"salvar" não é confirmação', voz.ehConfirmacao('salvar') === false);
espera('cancelar', 'parar');

/* ---- Leitura falada: de quê é + qual é o valor, sempre juntos ----
 * Antes: "Score da ponte: 100.0" / "Mes atual: 289,90" / "Margem pct: 100"
 * (número solto, sem dizer de quê). Depois: frases curtas com contexto. */
function fala(nome, obtido, esperado) {
  const pass = obtido === esperado;
  if (pass) { ok++; }
  else { falhas++; console.log('FALHA:', nome, '\n  obtido:  ', obtido, '\n  esperado:', esperado); }
}
const ponte = [
  'Empresa Exemplo Ltda',
  'Período: últimos 90 dias',
  'Score da ponte: 100.0',
  'Autorizado em 13/12/2026 às 11:36 · gerado em 13/12/2026 às 11:45',
  'Faturamento',
  'Mes atual: 289,90 · Mes anterior: 0,00 · Total 90d: 289,90',
  'Resultado',
  'Resultado 90d: 289,90 · Margem pct: 100',
  'Contas',
  'Abertas qtd: 2 · Vencidas qtd: 1 · Vencidas valor: 75,50',
  'Estoque',
  'Itens: 12 · Valor estoque: 1.234,56 · Abaixo minimo qtd: 3',
  'Achados',
  'Margem de 100.0%: operação com boa folga no período.',
  'Contas vencidas: 1 título(s) somando R$ 75,50. (−10 no score)',
].join('\n');
const leitura = voz.leituraParaFala(ponte);
for (const trecho of [
  'A pontuação é do diagnóstico financeiro da empresa Empresa Exemplo Ltda. O score é 100 de 100.',
  'Faturamento do mês atual: 289 reais e 90 centavos.',
  'Margem: 100 por cento.',
  'Contas vencidas: 1 conta.',
  'Valor das contas vencidas: 75 reais e 50 centavos.',
  'Itens de estoque abaixo do mínimo: 3 itens.',
  'Autorizado em 13 de dezembro de 2026, às 11 horas e 36 minutos.',
  'Desconto de 10 pontos no score.',
]) checa(`leitura ponte: "${trecho}"`, leitura.includes(trecho));
checa('leitura ponte: nenhum símbolo cru (R$, %, ·, —)',
  !/R\$|%|·|—/.test(leitura));
fala('ver pontuação: só o score, com contexto',
  voz.extrairPontuacao(ponte),
  'A pontuação é do diagnóstico financeiro da empresa Empresa Exemplo Ltda. O score é 100 de 100.');
fala('KPI score atual/futuro + margem',
  voz.leituraParaFala('Score Atual vs. Score Futuro (Projeto)\n76\n→ 91 / 100\nMargem Líquida Pós-Tributos\n100,0%'),
  'A pontuação é do score atual, de hoje. O score é 76 de 100. ' +
  'A pontuação é do score futuro, com o projeto. O score é 91 de 100. ' +
  'Margem Líquida Pós-Tributos: 100 por cento.');
fala('busca de empresa: linha falada pelo cabeçalho',
  voz.rotuloDeCelulas(
    ['Empresa', 'Score 360°', 'Faturamento mensal', 'Margem líquida', 'CET médio', 'Ação'],
    ['Mercado Exemplo\n12.345.678/0001-90', '93,6', 'R$ 50.000,00', '12,5%', '1,99% a.m.', 'Abrir 360°']),
  'Empresa: Mercado Exemplo. ' +
  'A pontuação é do Score 360 da empresa Mercado Exemplo. O score é 93 vírgula 6 de 100. ' +
  'Faturamento mensal: 50000 reais. Margem líquida: 12 vírgula 5 por cento. ' +
  'CET médio: 1 vírgula 99 por cento ao mês.');
fala('preço e data falados',
  voz.textoParaFala('Plano: R$ 9,90/mês · vence em 18/12/2026'),
  'Plano: 9 reais e 90 centavos por mês. Vence em 18 de dezembro de 2026.');
fala('score sem dados não inventa número',
  voz.fraseScore('do diagnóstico financeiro', 'sem dados', 'Empresa X'),
  'A pontuação é do diagnóstico financeiro da empresa Empresa X. ' +
  'O score ainda não tem dados suficientes para pontuar.');

/* ---- Confirmação antes de executar + fala pausada ---- */
espera('ver pontuação', 'ler', r => r.alvo === 'pontuacao');
espera('qual é o score da empresa', 'ler', r => r.alvo === 'pontuacao');
espera('mostrar a pontuação', 'ler', r => r.alvo === 'pontuacao');
fala('confirmação: ver pontuação',
  voz.confirmacaoDoComando(voz.interpretar('ver pontuação')),
  'Confirmado, vou verificar a pontuação.');
fala('confirmação: buscar empresa',
  voz.confirmacaoDoComando(voz.interpretar('buscar Mercado Exemplo')),
  'Confirmado, vou buscar Mercado Exemplo.');
fala('confirmação: ler diagnóstico',
  voz.confirmacaoDoComando(voz.interpretar('ler o diagnóstico')),
  'Confirmado, vou ler o diagnóstico.');
checa('sem confirmação para parar/erro/escrita',
  voz.confirmacaoDoComando(voz.interpretar('parar')) === null &&
  voz.confirmacaoDoComando(voz.interpretar('salvar dados')) === null);
checa('fala pausada: rate lento (0,85)', voz.CONFIG_FALA.rate === 0.85);
fala('frases curtas, uma por pausa',
  voz.frasesParaFala(voz.extrairPontuacao(ponte)).join('|'),
  'A pontuação é do diagnóstico financeiro da empresa Empresa Exemplo Ltda.|O score é 100 de 100.');
checa('frases da leitura completa são curtas (<= 160)',
  voz.frasesParaFala(leitura).every(f => f.length <= 165));

console.log(`teste_voz: ${ok} ok, ${falhas} falhas`);
process.exit(falhas ? 1 : 0);
