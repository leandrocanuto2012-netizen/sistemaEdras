"""Teste local do bootstrap admin com banco falso em memória.

Sem Flask/werkzeug no ambiente local: hash falso determinístico injetado
(a lógica testada é a do bootstrap; em produção entra o hash werkzeug,
o mesmo que o login confere). Rode: python3 scripts/teste_bootstrap_admin.py
"""
import hashlib
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from services.bootstrap_admin import executar_bootstrap_admin


def gerar_hash(senha):
    return "fake$" + hashlib.sha256(senha.encode()).hexdigest()


def conferir_hash(hash_, senha):
    return hash_ == gerar_hash(senha)


class Logger:
    def __init__(self):
        self.msgs = []

    def info(self, m):
        self.msgs.append(m)

    def warning(self, m):
        self.msgs.append(m)


class Cursor:
    def __init__(self, banco):
        self.banco = banco
        self._rows = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=()):
        sql_norm = " ".join(sql.split())
        if "information_schema.columns" in sql_norm:
            self._rows = [{"column_name": c} for c in self.banco["colunas"]]
        elif sql_norm.startswith("SELECT * FROM public.usuarios"):
            email = params[0]
            self._rows = [dict(u) for u in self.banco["usuarios"]
                          if u["email"].lower() == email][:1]
        elif sql_norm.startswith("INSERT INTO public.usuarios"):
            cols = sql_norm.split("(", 1)[1].split(")", 1)[0]
            cols = [c.strip() for c in cols.split(",")]
            novo = dict(zip(cols, params))
            novo["id"] = len(self.banco["usuarios"]) + 1
            self.banco["usuarios"].append(novo)
            self._rows = []
        elif sql_norm.startswith("UPDATE public.usuarios"):
            sets = sql_norm.split("SET ", 1)[1].split(" WHERE ", 1)[0]
            cols = [s.split("=")[0].strip() for s in sets.split(",")]
            alvo_id = params[-1]
            for u in self.banco["usuarios"]:
                if u["id"] == alvo_id:
                    u.update(dict(zip(cols, params[:-1])))
            self._rows = []
        else:
            raise AssertionError(f"SQL inesperado: {sql_norm}")

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return self._rows


class Conn:
    def __init__(self, banco):
        self.banco = banco

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def cursor(self):
        return Cursor(self.banco)

    def commit(self):
        self.banco["commits"] += 1


def banco_novo(usuarios=()):
    return {
        "colunas": {"id", "empresa_id", "nome", "email", "senha_hash",
                    "perfil", "role", "ativo", "criado_em"},
        "usuarios": [dict(u) for u in usuarios],
        "commits": 0,
    }


def rodar(banco, env):
    log = Logger()
    resultado = executar_bootstrap_admin(
        lambda: Conn(banco), log, environ=env,
        gerar_hash=gerar_hash, conferir_hash=conferir_hash,
    )
    return resultado, log


SENHA = "senha-forte-de-teste-123"
falhas = []


def checar(nome, cond):
    print(("OK  " if cond else "FALHA ") + nome)
    if not cond:
        falhas.append(nome)


# Sem variáveis: nada muda.
b = banco_novo()
r, _ = rodar(b, {})
checar("sem variáveis = desligado, nenhum usuário", r == "desligado" and not b["usuarios"])

# Só uma variável: incompleto.
r, _ = rodar(b, {"ADMIN_BOOTSTRAP_EMAIL": "admin@edras.com.br"})
checar("só e-mail = incompleto", r == "incompleto" and not b["usuarios"])
r, _ = rodar(b, {"ADMIN_BOOTSTRAP_SENHA": SENHA})
checar("só senha = incompleto", r == "incompleto" and not b["usuarios"])

# Senha fraca e e-mail inválido recusados.
r, log = rodar(b, {"ADMIN_BOOTSTRAP_EMAIL": "admin@edras.com.br",
                   "ADMIN_BOOTSTRAP_SENHA": "curta"})
checar("senha fraca recusada", r == "senha_fraca" and not b["usuarios"])
r, _ = rodar(b, {"ADMIN_BOOTSTRAP_EMAIL": "nao-e-email",
                 "ADMIN_BOOTSTRAP_SENHA": SENHA})
checar("e-mail inválido recusado", r == "email_invalido" and not b["usuarios"])
checar("senha nunca aparece no log", all(SENHA not in m for m in log.msgs))

# Cria admin; login (conferência de hash) funciona.
env = {"ADMIN_BOOTSTRAP_EMAIL": "Admin@EDRAS.com.br", "ADMIN_BOOTSTRAP_SENHA": SENHA}
r, log = rodar(b, env)
u = b["usuarios"][0] if b["usuarios"] else {}
checar("cria SUPERADMIN ativo", r == "criado" and u.get("perfil") == "SUPERADMIN"
       and u.get("role") == "SUPERADMIN" and u.get("ativo") is True
       and u.get("email") == "admin@edras.com.br")
checar("login confere com a senha definida",
       conferir_hash(u.get("senha_hash", ""), SENHA)
       and not conferir_hash(u.get("senha_hash", ""), "outra-senha-qualquer"))
checar("senha não logada na criação", all(SENHA not in m for m in log.msgs))

# Restart idempotente: já_ok, sem novo commit nem usuário duplicado.
commits_antes = b["commits"]
r, _ = rodar(b, env)
checar("restart idempotente (ja_ok)", r == "ja_ok" and len(b["usuarios"]) == 1
       and b["commits"] == commits_antes)

# Reset: senha nova troca o hash e promove perfil.
env2 = {"ADMIN_BOOTSTRAP_EMAIL": "admin@edras.com.br",
        "ADMIN_BOOTSTRAP_SENHA": "outra-senha-forte-456"}
r, _ = rodar(b, env2)
u = b["usuarios"][0]
checar("reset troca a senha", r == "resetado"
       and conferir_hash(u["senha_hash"], "outra-senha-forte-456")
       and not conferir_hash(u["senha_hash"], SENHA))

# Usuário existente comum/inativo vira SUPERADMIN ativo.
b2 = banco_novo([{"id": 7, "nome": "Alguém", "email": "admin@edras.com.br",
                  "senha_hash": gerar_hash("senha-antiga-123"),
                  "perfil": "ADMIN_CLIENTE", "role": "ADMIN_CLIENTE",
                  "ativo": False}])
r, _ = rodar(b2, env)
u = b2["usuarios"][0]
checar("existente promovido e reativado", r == "resetado"
       and u["perfil"] == "SUPERADMIN" and u["ativo"] is True
       and conferir_hash(u["senha_hash"], SENHA))

# Banco fora do ar: erro_banco, sem exceção.
def get_db_quebrado():
    raise RuntimeError("sem conexão")

log = Logger()
r = executar_bootstrap_admin(get_db_quebrado, log, environ=env,
                             gerar_hash=gerar_hash, conferir_hash=conferir_hash)
checar("banco fora do ar não derruba", r == "erro_banco")

print()
if falhas:
    print(f"{len(falhas)} FALHA(S): {falhas}")
    sys.exit(1)
print("Todos os testes do bootstrap admin passaram.")
