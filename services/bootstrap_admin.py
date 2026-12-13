"""Bootstrap seguro do administrador (SUPERADMIN) via variáveis de ambiente.

Problema que resolve: o superadmin não tem senha padrão (é criado por
``scripts/create_superadmin.py`` com senha escolhida na criação) e em
produção pode não existir admin válido — sem acesso ao shell do Render,
ninguém entra no painel.

Desenho:
- Só age quando ``ADMIN_BOOTSTRAP_EMAIL`` **e** ``ADMIN_BOOTSTRAP_SENHA``
  estão definidas no ambiente e a senha tem 12+ caracteres.
- Na subida do app, cria o usuário SUPERADMIN com esse e-mail ou reseta
  a senha/perfil do usuário existente com esse e-mail (hash werkzeug,
  o mesmo que o login confere). Idempotente: se já estiver tudo certo,
  não grava nada de novo a cada restart.
- A senha nunca é logada. Avisos de configuração incompleta/fraca não
  mostram valores.
- Não existe endpoint público de reset: sem as variáveis no ambiente,
  nada acontece. Depois de entrar, APAGUE ``ADMIN_BOOTSTRAP_SENHA`` do
  Render — enquanto ela existir, cada restart reaplica essa senha.
- Falha de banco não derruba o app: loga aviso e segue.
"""
import os
import re

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
SENHA_MINIMA = 12
PERFIL_ADMIN = "SUPERADMIN"


def _colunas(cur, tabela):
    cur.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = %s",
        (tabela,),
    )
    return {r["column_name"] for r in cur.fetchall()}


def executar_bootstrap_admin(get_db, logger, environ=None,
                             gerar_hash=None, conferir_hash=None):
    """Aplica o bootstrap se configurado. Retorna um código de resultado
    (para testes/log): 'desligado', 'incompleto', 'senha_fraca',
    'email_invalido', 'criado', 'resetado', 'ja_ok' ou 'erro_banco'."""
    env = os.environ if environ is None else environ
    email = (env.get("ADMIN_BOOTSTRAP_EMAIL") or "").strip().lower()
    senha = env.get("ADMIN_BOOTSTRAP_SENHA") or ""

    if not email and not senha:
        return "desligado"
    if not email or not senha:
        logger.warning(
            "Bootstrap admin ignorado: defina ADMIN_BOOTSTRAP_EMAIL e "
            "ADMIN_BOOTSTRAP_SENHA juntos, ou nenhum dos dois."
        )
        return "incompleto"
    if not EMAIL_RE.match(email):
        logger.warning("Bootstrap admin ignorado: ADMIN_BOOTSTRAP_EMAIL inválido.")
        return "email_invalido"
    if len(senha) < SENHA_MINIMA:
        logger.warning(
            "Bootstrap admin ignorado: ADMIN_BOOTSTRAP_SENHA precisa de "
            f"pelo menos {SENHA_MINIMA} caracteres."
        )
        return "senha_fraca"

    if gerar_hash is None or conferir_hash is None:
        from werkzeug.security import check_password_hash, generate_password_hash
        gerar_hash = gerar_hash or generate_password_hash
        conferir_hash = conferir_hash or check_password_hash

    try:
        with get_db() as conn, conn.cursor() as cur:
            colunas = _colunas(cur, "usuarios")
            if "email" not in colunas or "senha_hash" not in colunas:
                logger.warning(
                    "Bootstrap admin ignorado: public.usuarios sem "
                    "email/senha_hash (rode sql/06 no Supabase)."
                )
                return "erro_banco"

            cur.execute(
                "SELECT * FROM public.usuarios WHERE LOWER(email) = %s LIMIT 1",
                (email,),
            )
            existente = cur.fetchone()

            if existente:
                hash_atual = existente.get("senha_hash") or ""
                try:
                    senha_ja_vale = bool(hash_atual) and conferir_hash(hash_atual, senha)
                except Exception:
                    senha_ja_vale = False
                perfil_ok = (
                    (existente.get("perfil") or PERFIL_ADMIN) == PERFIL_ADMIN
                    and (existente.get("role") or PERFIL_ADMIN) == PERFIL_ADMIN
                )
                if senha_ja_vale and perfil_ok and existente.get("ativo") is not False:
                    logger.info(
                        "Bootstrap admin: usuário já configurado; nada a fazer. "
                        "Apague ADMIN_BOOTSTRAP_SENHA do ambiente."
                    )
                    return "ja_ok"

                sets, vals = ["senha_hash = %s"], [gerar_hash(senha)]
                for coluna in ("perfil", "role"):
                    if coluna in colunas:
                        sets.append(f"{coluna} = %s")
                        vals.append(PERFIL_ADMIN)
                if "ativo" in colunas:
                    sets.append("ativo = %s")
                    vals.append(True)
                vals.append(existente["id"])
                cur.execute(
                    f"UPDATE public.usuarios SET {', '.join(sets)} WHERE id = %s",
                    vals,
                )
                conn.commit()
                logger.info(
                    "Bootstrap admin: senha/perfil do administrador "
                    "redefinidos. Apague ADMIN_BOOTSTRAP_SENHA do ambiente "
                    "depois de entrar."
                )
                return "resetado"

            valores = {
                "nome": "Administrador EDRAS",
                "email": email,
                "senha_hash": gerar_hash(senha),
                "perfil": PERFIL_ADMIN,
                "role": PERFIL_ADMIN,
                "ativo": True,
            }
            cols = [c for c in valores if c in colunas]
            placeholders = ", ".join(["%s"] * len(cols))
            cur.execute(
                f"INSERT INTO public.usuarios ({', '.join(cols)}) "
                f"VALUES ({placeholders})",
                [valores[c] for c in cols],
            )
            conn.commit()
            logger.info(
                "Bootstrap admin: administrador criado. Apague "
                "ADMIN_BOOTSTRAP_SENHA do ambiente depois de entrar."
            )
            return "criado"
    except Exception as e:
        # Nunca derruba a subida do app e nunca loga a senha.
        logger.warning(f"Bootstrap admin não aplicado (banco indisponível?): {e}")
        return "erro_banco"
