"""ETL puro e testável do EDRAS 360° (extrair → transformar → carregar).

Desenho (2026-12-29, tecnologias da vaga FranQ aplicadas ao EDRAS):
- Pipeline genérico sem banco, sem rede e sem dependência nova: a
  fonte, a transformação e o destino são funções de quem chama.
  Serve para normalizar importações (ex.: registros vindos da ponte
  ERP→EDRAS, OFX/eCAC) antes de gravar — sem inventar dado: campo
  ausente continua ausente, registro inválido vira erro nomeado.
- Erro por registro não derruba o lote (modo padrão): o registro ruim
  é coletado em ``erros`` com índice e motivo, e os bons seguem.
  Com ``estrito=True``, o primeiro erro interrompe com exceção e
  nada é carregado.
- Vazio é vazio: fonte vazia/None gera resultado zerado e o destino
  **não** é chamado — carregar vazio nunca apaga o que já existe.
- Honestidade de alcance: isto é a etapa de transformação em memória,
  não um orquestrador de ETL (sem agendamento, sem checkpoint, sem
  carga incremental). Orquestração futura entra por fora, chamando
  este pipeline.
"""
from dataclasses import dataclass, field


class ErroETL(Exception):
    """Erro de um registro/pipeline ETL, com índice quando houver."""

    def __init__(self, mensagem, indice=None):
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.indice = indice


@dataclass(frozen=True)
class ResultadoETL:
    """Contadores honestos do pipeline: lidos, carregados e erros."""

    lidos: int = 0
    transformados: int = 0
    carregados: int = 0
    erros: tuple = ()
    registros: tuple = field(default=())

    @property
    def ok(self):
        return not self.erros


def extrair(fonte):
    """Extrai registros de uma fonte chamável ou iterável.

    ``None`` e fonte vazia devolvem lista vazia (não é erro).
    Registro que não é dict é erro nomeado pelo índice — ETL não
    adivinha formato.
    """
    if fonte is None:
        return []
    registros = fonte() if callable(fonte) else fonte
    if registros is None:
        return []
    if isinstance(registros, dict):
        registros = [registros]
    saida = []
    for indice, registro in enumerate(registros):
        if not isinstance(registro, dict):
            raise ErroETL(
                f"Registro {indice} não é um objeto (dict): "
                f"{type(registro).__name__}.", indice=indice)
        saida.append(dict(registro))
    return saida


def transformar(registros, funcao, *, estrito=False):
    """Aplica ``funcao`` registro a registro.

    Devolve ``(bons, erros)``. ``funcao`` pode devolver ``None``
    para descartar o registro de propósito (filtro) — descarte não
    é erro. Devolver algo que não é dict é erro do registro.
    """
    if not callable(funcao):
        raise ErroETL("Transformação deve ser uma função chamável.")
    bons, erros = [], []
    for indice, registro in enumerate(registros or []):
        try:
            novo = funcao(dict(registro))
        except Exception as exc:
            if estrito:
                raise ErroETL(
                    f"Registro {indice}: {type(exc).__name__}: {exc}",
                    indice=indice) from exc
            erros.append({"indice": indice,
                          "erro": f"{type(exc).__name__}: {exc}"})
            continue
        if novo is None:
            continue
        if not isinstance(novo, dict):
            erro = (f"Registro {indice}: transformação devolveu "
                    f"{type(novo).__name__}, esperado dict ou None.")
            if estrito:
                raise ErroETL(erro, indice=indice)
            erros.append({"indice": indice, "erro": erro})
            continue
        bons.append(novo)
    return bons, erros


def carregar(registros, destino):
    """Carrega os registros no destino e devolve quantos foram.

    Destino chamável recebe a lista; destino lista recebe ``extend``.
    Lista vazia não chama o destino (não apaga nada por engano).
    """
    registros = list(registros or [])
    if not registros:
        return 0
    if callable(destino):
        retorno = destino(registros)
        # Destino pode confirmar quantos gravou; sem retorno, vale o
        # tamanho do lote entregue.
        # bool e subclasse de int: True nao e contagem de carregados.
        if isinstance(retorno, int) and not isinstance(retorno, bool):
            return int(retorno)
        return len(registros)
    if isinstance(destino, list):
        destino.extend(registros)
        return len(registros)
    raise ErroETL("Destino deve ser função chamável ou lista.")


def executar_pipeline(fonte, funcao_transformacao, destino, *,
                      estrito=False):
    """Extrair → transformar → carregar, com resultado auditável."""
    brutos = extrair(fonte)
    bons, erros = transformar(brutos, funcao_transformacao,
                               estrito=estrito)
    carregados = carregar(bons, destino)
    return ResultadoETL(
        lidos=len(brutos), transformados=len(bons),
        carregados=carregados, erros=tuple(erros),
        registros=tuple(bons))


# ---------------------------------------------------------------------------
# Transformações prontas (puras, compõem com transformar/pipeline)
# ---------------------------------------------------------------------------
def selecionar_campos(*campos):
    """Mantém só os campos pedidos que existirem (não inventa)."""
    def _fn(registro):
        return {c: registro[c] for c in campos if c in registro}
    return _fn


def renomear_campos(mapa):
    """Renomeia chaves conforme ``mapa`` {antigo: novo}."""
    mapa = dict(mapa or {})

    def _fn(registro):
        return {mapa.get(chave, chave): valor
                for chave, valor in registro.items()}
    return _fn


def exigir_campos(*campos):
    """Recusa registro sem campo obrigatório (ausente ou vazio)."""
    def _fn(registro):
        faltando = [c for c in campos
                    if registro.get(c) is None
                    or (isinstance(registro.get(c), str)
                        and not registro[c].strip())]
        if faltando:
            raise ErroETL(
                "Campos obrigatórios ausentes: " + ", ".join(faltando))
        return registro
    return _fn


def compor(*funcoes):
    """Compõe transformações em ordem; None no meio descarta."""
    def _fn(registro):
        atual = registro
        for funcao in funcoes:
            if atual is None:
                return None
            atual = funcao(atual)
        return atual
    return _fn
