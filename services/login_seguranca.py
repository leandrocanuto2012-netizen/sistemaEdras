"""Proteção contra força bruta no login por senha e em chaves de API.

Limitador de tentativas falhas em memória, por processo (mesmo padrão
do teto de chamadas do conector de IA): com 2 workers no Render o teto
efetivo pode chegar ao dobro do configurado e um restart zera os
contadores — limite honesto, suficiente para travar força bruta online
sem depender de tabela nova nem derrubar o login se o banco cair.

Regras do login (janela e bloqueio de 15 minutos):
  - mesmo IP + mesma conta: 5 falhas -> bloqueio temporário;
  - mesma conta, de qualquer IP: 10 falhas -> bloqueio temporário;
  - mesmo IP, qualquer conta: 30 falhas -> bloqueio temporário.
Sucesso limpa os contadores da conta e do par IP+conta (o do IP fica,
para não premiar varredura de contas a partir do mesmo endereço).

A conta é guardada só como hash SHA-256 no contador (sem e-mail em
claro na memória do processo além do necessário) e o mapa tem teto de
tamanho com poda, para o próprio limitador não virar vetor de DoS.
"""

import hashlib
import threading
import time

from werkzeug.security import check_password_hash, generate_password_hash

JANELA_SEGUNDOS = 15 * 60
BLOQUEIO_SEGUNDOS = 15 * 60
_MAX_CHAVES = 10000

MENSAGEM_BLOQUEIO = (
    "Muitas tentativas de login. Aguarde alguns minutos e tente novamente."
)
MENSAGENS_BLOQUEIO = {
    "pt": MENSAGEM_BLOQUEIO,
    "en": "Too many login attempts. Wait a few minutes and try again.",
    "es": "Demasiados intentos de inicio de sesión. "
          "Espere unos minutos e inténtelo de nuevo.",
}


class LimitadorTentativas:
    """Contador de falhas com janela deslizante e bloqueio temporário.

    ``limites`` é uma lista de (prefixo, teto): cada tentativa falha é
    registrada em todas as chaves montadas a partir dos identificadores
    passados, e o bloqueio vale se qualquer uma estourar o teto.
    """

    def __init__(self, janela=JANELA_SEGUNDOS, bloqueio=BLOQUEIO_SEGUNDOS):
        self.janela = janela
        self.bloqueio = bloqueio
        self._lock = threading.Lock()
        # chave -> {"falhas": [instantes], "bloqueado_ate": instante}
        self._registros = {}

    def _podar(self, agora):
        expiradas = [
            chave for chave, reg in self._registros.items()
            if reg["bloqueado_ate"] <= agora
            and (not reg["falhas"] or reg["falhas"][-1] <= agora - self.janela)
        ]
        for chave in expiradas:
            del self._registros[chave]
        # Teto duro: sem poda suficiente, descarta os mais antigos.
        while len(self._registros) > _MAX_CHAVES:
            mais_antiga = min(
                self._registros,
                key=lambda c: (self._registros[c]["falhas"] or [0])[-1],
            )
            del self._registros[mais_antiga]

    def segundos_bloqueio(self, chaves):
        """Segundos restantes de bloqueio para as chaves (0 = liberado)."""
        agora = time.monotonic()
        with self._lock:
            restante = 0
            for chave in chaves:
                reg = self._registros.get(chave)
                if reg and reg["bloqueado_ate"] > agora:
                    restante = max(restante, reg["bloqueado_ate"] - agora)
            return int(restante + 0.999) if restante else 0

    def registrar_falha(self, pares_chave_teto):
        """Registra uma falha; devolve segundos de bloqueio (0 se não)."""
        agora = time.monotonic()
        restante = 0
        with self._lock:
            self._podar(agora)
            for chave, teto in pares_chave_teto:
                reg = self._registros.setdefault(
                    chave, {"falhas": [], "bloqueado_ate": 0.0})
                reg["falhas"] = [
                    t for t in reg["falhas"] if t > agora - self.janela]
                reg["falhas"].append(agora)
                if len(reg["falhas"]) >= teto:
                    reg["bloqueado_ate"] = max(
                        reg["bloqueado_ate"], agora + self.bloqueio)
                if reg["bloqueado_ate"] > agora:
                    restante = max(restante, reg["bloqueado_ate"] - agora)
            return int(restante + 0.999) if restante else 0

    def limpar(self, chaves):
        with self._lock:
            for chave in chaves:
                self._registros.pop(chave, None)


def _hash_conta(email):
    return hashlib.sha256(
        (email or "").strip().lower().encode("utf-8")).hexdigest()[:32]


def _chaves_login(ip, email):
    conta = _hash_conta(email)
    ip = (ip or "sem-ip").strip() or "sem-ip"
    return (
        (f"login:ip-conta:{ip}|{conta}", 5),
        (f"login:conta:{conta}", 10),
        (f"login:ip:{ip}", 30),
    )


_LIMITADOR_LOGIN = LimitadorTentativas()
_LIMITADOR_PARCEIRO = LimitadorTentativas()


def login_segundos_bloqueio(ip, email):
    return _LIMITADOR_LOGIN.segundos_bloqueio(
        [chave for chave, _ in _chaves_login(ip, email)])


def login_registrar_falha(ip, email):
    return _LIMITADOR_LOGIN.registrar_falha(_chaves_login(ip, email))


def login_registrar_sucesso(ip, email):
    pares = _chaves_login(ip, email)
    # Limpa conta e par IP+conta; o contador só-do-IP permanece.
    _LIMITADOR_LOGIN.limpar([pares[0][0], pares[1][0]])


def parceiro_segundos_bloqueio(ip):
    return _LIMITADOR_PARCEIRO.segundos_bloqueio(
        [f"parceiro:ip:{(ip or 'sem-ip').strip() or 'sem-ip'}"])


def parceiro_registrar_falha(ip):
    chave = f"parceiro:ip:{(ip or 'sem-ip').strip() or 'sem-ip'}"
    return _LIMITADOR_PARCEIRO.registrar_falha([(chave, 10)])


# Hash fictício (senha aleatória gerada na subida, nunca usada para
# entrar): conferir a senha contra ele quando a conta não existe ou
# não tem hash mantém o tempo de resposta parecido com o de uma conta
# real, para o relógio não revelar se o e-mail existe.
_HASH_FICTICIO = generate_password_hash(
    hashlib.sha256(str(time.time_ns()).encode()).hexdigest())


def senha_confere(senha_hash, senha):
    """check_password_hash sem vazar existência da conta pelo tempo."""
    alvo = senha_hash or _HASH_FICTICIO
    try:
        ok = check_password_hash(alvo, senha or "")
    except Exception:
        ok = False
    return bool(ok and senha_hash)
