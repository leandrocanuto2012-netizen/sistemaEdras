/* Teste local do interpretador de comandos de voz (sem navegador).
 * Uso: node scripts/teste_voz.js
 * Cobre parser, bloqueio de escrita (confirmação manual), fallback de
 * comando desconhecido e os comandos seguros de navegação/consulta.
 */
'use strict';
const path = require('path');
const { interpretar } = require(path.join(__dirname, '..', 'static', 'voz.js'));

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

console.log(`teste_voz: ${ok} ok, ${falhas} falhas`);
process.exit(falhas ? 1 : 0);
