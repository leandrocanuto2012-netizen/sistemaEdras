"""Validação estrita das superfícies públicas do EDRAS 360°.

Regras (teste ao vivo 2026-12-12):
- Consentimento LGPD só vale como booleano ``True``. A string "false"
  (truthy em Python) NÃO é aceite — era o defeito grave encontrado.
- Campo de texto com objeto/array/número é erro 400 em português
  nomeando o campo, nunca 500.
- CPF/CNPJ com dígito verificador conferido no servidor.
- Data precisa existir no calendário (99/99/9999 é recusado).
- Número aceita número JSON ou texto numérico ("12,50"), sempre com
  teto e sem negativo onde não cabe.
"""
import re
from datetime import date, datetime

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
TETO_VALOR = 1_000_000_000.0  # R$ 1 bilhão: acima disso é entrada absurda


class ErroValidacao(Exception):
    """Erro de entrada do usuário: vira 400 JSON em português."""

    def __init__(self, campo, mensagem):
        super().__init__(mensagem)
        self.campo = campo
        self.mensagem = mensagem

    def resposta(self):
        return {"erro": self.mensagem, "campo": self.campo}, 400


def corpo_json(request):
    """Corpo da requisição como dict; qualquer outra coisa é 400."""
    data = request.get_json(silent=True)
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ErroValidacao("corpo", "Envie os dados em formato JSON válido.")
    return data


def texto(data, campo, padrao="", max_len=500, rotulo=None):
    """Campo de texto: None vira padrão; tipo errado é 400 nomeando o campo."""
    valor = data.get(campo)
    if valor is None:
        return padrao
    if not isinstance(valor, str):
        raise ErroValidacao(
            campo, f"O campo {rotulo or campo} deve ser texto."
        )
    return valor.strip()[:max_len]


def aceite_lgpd(data, campo):
    """Consentimento estrito: somente o booleano True conta como aceite."""
    return data.get(campo) is True


def email_valido(data, campo="email"):
    email = texto(data, campo, max_len=254, rotulo="e-mail").lower()
    if not EMAIL_RE.match(email):
        raise ErroValidacao(campo, "Informe um e-mail válido.")
    return email


def _digitos(valor):
    return re.sub(r"\D", "", valor or "")


def cpf_valido(valor):
    d = _digitos(valor)
    if len(d) != 11 or len(set(d)) == 1:
        return False
    for pos in (9, 10):
        soma = sum(int(d[i]) * (pos + 1 - i) for i in range(pos))
        resto = (soma * 10) % 11
        if resto == 10:
            resto = 0
        if resto != int(d[pos]):
            return False
    return True


def cnpj_valido(valor):
    d = _digitos(valor)
    if len(d) != 14 or len(set(d)) == 1:
        return False
    for pos, pesos in (
        (12, [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]),
        (13, [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]),
    ):
        soma = sum(int(d[i]) * pesos[i] for i in range(pos))
        resto = soma % 11
        digito = 0 if resto < 2 else 11 - resto
        if digito != int(d[pos]):
            return False
    return True


def documento_valido(valor):
    """CPF (11 dígitos) ou CNPJ (14), com dígito verificador."""
    d = _digitos(valor)
    if len(d) == 11:
        return cpf_valido(d)
    if len(d) == 14:
        return cnpj_valido(d)
    return False


def numero(valor, campo, rotulo=None, minimo=0.0, teto=TETO_VALOR):
    """Número JSON ou texto numérico brasileiro; resto é 400."""
    rotulo = rotulo or campo
    if isinstance(valor, bool) or isinstance(valor, (dict, list)):
        raise ErroValidacao(campo, f"O campo {rotulo} deve ser um número.")
    if isinstance(valor, str):
        limpo = valor.strip().replace(".", "").replace(",", ".")
        try:
            valor = float(limpo)
        except ValueError:
            raise ErroValidacao(campo, f"O campo {rotulo} deve ser um número.")
    if not isinstance(valor, (int, float)):
        raise ErroValidacao(campo, f"O campo {rotulo} deve ser um número.")
    valor = float(valor)
    if valor != valor or valor in (float("inf"), float("-inf")):
        raise ErroValidacao(campo, f"O campo {rotulo} deve ser um número válido.")
    if valor < minimo:
        raise ErroValidacao(campo, f"O campo {rotulo} não pode ser negativo.")
    if valor > teto:
        raise ErroValidacao(campo, f"O campo {rotulo} está acima do limite aceito.")
    return valor


def data_valida(valor, campo, rotulo=None, nao_futura=False):
    """Data real do calendário em AAAA-MM-DD ou DD/MM/AAAA; resto é 400."""
    rotulo = rotulo or campo
    if not isinstance(valor, str):
        raise ErroValidacao(campo, f"O campo {rotulo} deve ser uma data válida.")
    texto_data = valor.strip()
    parsed = None
    for formato in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            parsed = datetime.strptime(texto_data, formato).date()
            break
        except ValueError:
            continue
    if parsed is None:
        raise ErroValidacao(campo, f"O campo {rotulo} deve ser uma data válida.")
    if nao_futura and parsed > date.today():
        raise ErroValidacao(campo, f"O campo {rotulo} não pode estar no futuro.")
    return parsed.isoformat()
