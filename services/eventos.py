"""Eventos pub/sub em processo do EDRAS 360° (soluções baseadas em eventos).

Desenho (2026-12-29, tecnologias da vaga FranQ aplicadas ao EDRAS):
- Publicador e assinantes desacoplados: quem publica não conhece quem
  consome; quem consome assina por nome de evento (``diagnostico.pronto``)
  ou pelo curinga ``*`` (todos os eventos).
- Módulo puro, sem banco, sem rede e sem dependência nova: só biblioteca
  padrão. É a base testável para ligar, no futuro, um barramento
  durável (fila/broker) sem mudar a interface de publicar/assinar.
- Honestidade de alcance: isto roda **dentro de um processo**. Não é
  fila durável, não atravessa instâncias/workers e um evento publicado
  sem assinante não fica guardado. Quem precisa de garantia de entrega
  hoje continua usando os mecanismos já existentes (webhooks do
  conector de IA com fila/retry no banco, notificações com dedup).
- Erro de um assinante nunca derruba o publicador nem os demais
  assinantes: o erro volta no resultado da publicação, nomeando o
  assinante que falhou — nada é engolido em silêncio.
- LGPD: o payload é o que o publicador mandar; este módulo não grava,
  não registra aceite/consentimento e não substitui as rotas LGPD
  (aceite e ofertas só a própria empresa registra/revoga).
"""
import copy
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

CURINGA = "*"


@dataclass(frozen=True)
class Evento:
    """Um fato publicado: nome, payload (cópia), id e instante UTC."""

    nome: str
    payload: dict = field(default_factory=dict)
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    publicado_em: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass(frozen=True)
class ResultadoPublicacao:
    """Desfecho de uma publicação: entregas, resultados e erros."""

    evento: Evento
    entregues: int
    resultados: tuple = ()
    erros: tuple = ()

    @property
    def ok(self):
        return not self.erros


def _validar_nome(nome, *, permitir_curinga=False):
    if not isinstance(nome, str) or not nome.strip():
        raise ValueError("Nome do evento deve ser texto não vazio.")
    nome = nome.strip()
    if nome == CURINGA:
        if permitir_curinga:
            return nome
        raise ValueError("Publique com o nome real do evento, não '*'.")
    if any(parte == "" for parte in nome.split(".")):
        raise ValueError(f"Nome de evento inválido: {nome!r}.")
    if any(c.isspace() for c in nome):
        raise ValueError(f"Nome de evento sem espaços: {nome!r}.")
    return nome


class BarramentoEventos:
    """Pub/sub síncrono e thread-safe, em memória, de um processo.

    Uso::

        bus = BarramentoEventos()
        cancelar = bus.assinar("diagnostico.pronto", handler)
        resultado = bus.publicar("diagnostico.pronto", {"empresa_id": 1})
        cancelar()  # desassina

    ``handler`` recebe o :class:`Evento` e pode devolver qualquer
    valor (coletado em ``resultado.resultados``). Assinante de ``*``
    recebe todos os eventos. ``uma_vez=True`` desassina após a
    primeira entrega (mesmo se o handler falhar).
    """

    def __init__(self):
        self._trava = threading.Lock()
        self._assinantes = {}  # nome -> {token: (handler, uma_vez)}

    # -- assinatura ----------------------------------------------------
    def assinar(self, nome, handler, *, uma_vez=False):
        nome = _validar_nome(nome, permitir_curinga=True)
        if not callable(handler):
            raise ValueError("Assinante deve ser chamável (função).")
        token = uuid.uuid4().hex
        with self._trava:
            self._assinantes.setdefault(nome, {})[token] = (
                handler, bool(uma_vez))

        def cancelar():
            return self.desassinar(nome, token)

        return cancelar

    def desassinar(self, nome, token):
        """Remove um assinante pelo token; True se existia."""
        with self._trava:
            grupo = self._assinantes.get(nome) or {}
            existia = grupo.pop(token, None) is not None
            if not grupo:
                self._assinantes.pop(nome, None)
            return existia

    def assinantes(self, nome=None):
        """Quantidade de assinantes (de um evento, ou total)."""
        with self._trava:
            if nome is not None:
                return len(self._assinantes.get(nome) or {})
            return sum(len(g) for g in self._assinantes.values())

    def limpar(self):
        """Remove todos os assinantes (testes/desligamento)."""
        with self._trava:
            self._assinantes.clear()

    # -- publicação ----------------------------------------------------
    def publicar(self, nome, payload=None):
        nome = _validar_nome(nome)
        if payload is None:
            payload = {}
        if not isinstance(payload, dict):
            raise ValueError("Payload do evento deve ser um dict.")
        # Cópia profunda: assinante mutando o payload não altera o
        # objeto do publicador nem o que os próximos assinantes veem
        # a partir da mesma referência original.
        evento = Evento(nome=nome, payload=copy.deepcopy(payload))

        with self._trava:
            alvos = []
            for chave in (nome, CURINGA):
                for token, (handler, uma_vez) in list(
                        (self._assinantes.get(chave) or {}).items()):
                    alvos.append((chave, token, handler, uma_vez))
                    if uma_vez:
                        # Sai antes de entregar: reentrância do handler
                        # publicando o mesmo evento não o chama de novo.
                        self._assinantes[chave].pop(token, None)
                        if not self._assinantes[chave]:
                            self._assinantes.pop(chave, None)

        resultados, erros = [], []
        for _chave, _token, handler, _uma_vez in alvos:
            try:
                resultados.append(handler(evento))
            except Exception as exc:  # isola a falha neste assinante
                erros.append({
                    "assinante": getattr(handler, "__name__", repr(handler)),
                    "erro": f"{type(exc).__name__}: {exc}",
                })
        return ResultadoPublicacao(
            evento=evento, entregues=len(alvos),
            resultados=tuple(resultados), erros=tuple(erros))
