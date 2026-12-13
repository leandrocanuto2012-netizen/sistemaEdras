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

console.log(`teste_voz: ${ok} ok, ${falhas} falhas`);
process.exit(falhas ? 1 : 0);
