from datetime import datetime
from decimal import Decimal
from sqlalchemy import func
from models.models import db
from models.models_consultoria import PartidaContabil, FechamentoContabil


def _dec(valor) -> Decimal:
    return Decimal(str(valor if valor is not None else "0.00")).quantize(Decimal("0.01"))


class ContabilidadeError(Exception):
    pass


class SapContabilService:
    @staticmethod
    def validar_competencia_aberta(empresa_id: int, competencia: str):
        fechado = FechamentoContabil.query.filter_by(
            empresa_id=empresa_id, competencia=competencia, status="FECHADO"
        ).first()
        if fechado:
            raise ContabilidadeError(
                f"A competência {competencia} está FECHADA. Reabra a competência para lançar ou estornar."
            )

    @classmethod
    def registrar_lancamento_partidas_dobradas(
        cls,
        empresa_id: int,
        lancamento_id: int,
        competencia: str,
        partidas: list[dict],
    ) -> dict:
        cls.validar_competencia_aberta(empresa_id, competencia)

        if not partidas or len(partidas) < 2:
            raise ContabilidadeError("O lançamento exige ao menos duas partidas (Débito e Crédito).")

        total_debito = Decimal("0.00")
        total_credito = Decimal("0.00")
        linhas = []

        for item in partidas:
            natureza = (item.get("natureza") or "").upper().strip()
            valor = _dec(item.get("valor"))
            if natureza not in ("DEBITO", "CREDITO"):
                raise ContabilidadeError(f"Natureza contábil inválida: {natureza}")
            if valor <= Decimal("0.00"):
                raise ContabilidadeError("O valor de cada partida deve ser maior que zero.")

            if natureza == "DEBITO":
                total_debito += valor
            else:
                total_credito += valor

            linhas.append(
                PartidaContabil(
                    empresa_id=empresa_id,
                    lancamento_id=lancamento_id,
                    conta_id=int(item["conta_id"]),
                    centro_custo_id=item.get("centro_custo_id"),
                    natureza=natureza,
                    valor=valor,
                    historico_linha=item.get("historico_linha", ""),
                    competencia=competencia,
                )
            )

        if total_debito != total_credito:
            raise ContabilidadeError(
                f"Partidas dobradas inválidas: Débito ({total_debito}) != Crédito ({total_credito})."
            )

        db.session.add_all(linhas)
        return {
            "total_debito": float(total_debito),
            "total_credito": float(total_credito),
            "quantidade_partidas": len(linhas),
        }

    @classmethod
    def estornar_lancamento(
        cls,
        empresa_id: int,
        lancamento_original_id: int,
        novo_lancamento_id: int,
        competencia: str,
        motivo: str,
    ) -> dict:
        cls.validar_competencia_aberta(empresa_id, competencia)
        originais = PartidaContabil.query.filter_by(
            empresa_id=empresa_id, lancamento_id=lancamento_original_id
        ).all()
        if not originais:
            raise ContabilidadeError("Lançamento original não encontrado para estorno.")

        partidas_inversas = []
        for p in originais:
            natureza_inversa = "CREDITO" if p.natureza == "DEBITO" else "DEBITO"
            partidas_inversas.append({
                "conta_id": p.conta_id,
                "centro_custo_id": p.centro_custo_id,
                "natureza": natureza_inversa,
                "valor": p.valor,
                "historico_linha": f"ESTORNO Lanc #{lancamento_original_id}: {motivo}",
            })

        return cls.registrar_lancamento_partidas_dobradas(
            empresa_id=empresa_id,
            lancamento_id=novo_lancamento_id,
            competencia=competencia,
            partidas=partidas_inversas,
        )

    @classmethod
    def fechar_competencia(cls, empresa_id: int, competencia: str, usuario_id: int):
        partidas = PartidaContabil.query.filter_by(empresa_id=empresa_id, competencia=competencia).all()
        deb = sum((_dec(p.valor) for p in partidas if p.natureza == "DEBITO"), Decimal("0.00"))
        cred = sum((_dec(p.valor) for p in partidas if p.natureza == "CREDITO"), Decimal("0.00"))
        if deb != cred:
            raise ContabilidadeError(
                f"Não é possível fechar {competencia}: há desequilíbrio entre Débitos ({deb}) e Créditos ({cred})."
            )

        fech = FechamentoContabil.query.filter_by(empresa_id=empresa_id, competencia=competencia).first()
        if not fech:
            fech = FechamentoContabil(empresa_id=empresa_id, competencia=competencia)
            db.session.add(fech)

        fech.status = "FECHADO"
        fech.fechado_por_usuario_id = usuario_id
        fech.fechado_em = datetime.utcnow()
        db.session.commit()
        return fech

    @staticmethod
    def balancete_competencia(empresa_id: int, competencia: str) -> list[dict]:
        rows = (
            db.session.query(
                PartidaContabil.conta_id,
                PartidaContabil.natureza,
                func.coalesce(func.sum(PartidaContabil.valor), 0).label("soma"),
            )
            .filter(PartidaContabil.empresa_id == empresa_id, PartidaContabil.competencia == competencia)
            .group_by(PartidaContabil.conta_id, PartidaContabil.natureza)
            .all()
        )

        contas_map = {}
        for conta_id, natureza, soma in rows:
            entry = contas_map.setdefault(
                conta_id, {"conta_id": conta_id, "debitos": 0.0, "creditos": 0.0, "saldo_liquido": 0.0}
            )
            val = float(_dec(soma))
            if natureza == "DEBITO":
                entry["debitos"] = val
            else:
                entry["creditos"] = val
            entry["saldo_liquido"] = round(entry["debitos"] - entry["creditos"], 2)

        return list(contas_map.values())

    @staticmethod
    def calcular_dre(
        receita_bruta: float,
        deducoes_impostos: float,
        cmv_cpv: float,
        despesas_operacionais: float,
        resultado_financeiro: float,
        irpj_csll: float = 0.0,
    ) -> dict:
        rb = _dec(receita_bruta)
        ded = _dec(deducoes_impostos)
        receita_liquida = rb - ded

        cmv = _dec(cmv_cpv)
        lucro_bruto = receita_liquida - cmv

        desp = _dec(despesas_operacionais)
        fin = _dec(resultado_financeiro)
        lair = lucro_bruto - desp + fin

        tributos = _dec(irpj_csll)
        lucro_liquido = lair - tributos
        margem_pct = (
            float((lucro_liquido / receita_liquida) * Decimal("100"))
            if receita_liquida > Decimal("0.00")
            else 0.0
        )

        return {
            "receita_bruta": float(rb),
            "deducoes_impostos": float(ded),
            "receita_liquida": float(receita_liquida),
            "cmv_cpv": float(cmv),
            "lucro_bruto": float(lucro_bruto),
            "despesas_operacionais": float(desp),
            "resultado_financeiro": float(fin),
            "lair": float(lair),
            "irpj_csll": float(tributos),
            "lucro_liquido": float(lucro_liquido),
            "margem_liquida_pct": round(margem_pct, 2),
        }
