from datetime import date, datetime, timedelta
from decimal import Decimal
from sqlalchemy import func
from models.models import (
    db, Empresa, Produto, ContaReceber, ContaPagar,
    EnderecoArmazem, Cliente, PedidoVenda, OportunidadeFunil,
    LancamentoContabil
)
from models.models_consultoria import (
    Diagnostico360, IndicadorMensal, ProblemaOportunidade, PlanoAcao
)


def _f(val) -> float:
    if val is None:
        return 0.0
    return float(val) if isinstance(val, Decimal) else float(val)


class DiagnosticoEngine:
    @classmethod
    def consolidar_competencia(cls, empresa_id: int, competencia: str, consultor_id: int = None) -> Diagnostico360:
        empresa = Empresa.query.get_or_404(empresa_id)
        ano, mes = map(int, competencia.split("-"))
        inicio_mes = date(ano, mes, 1)
        fim_mes = (
            date(ano + 1, 1, 1) - timedelta(days=1)
            if mes == 12
            else date(ano, mes + 1, 1) - timedelta(days=1)
        )

        # Carrega indicador já existente na competência (preserva dados importados/seed se ERP estiver vazio)
        ind_existente = IndicadorMensal.query.filter_by(
            empresa_id=empresa_id, competencia=competencia
        ).first()

        # 1. Financeiro (ERP + SAP)
        receitas_pagas = _f(
            db.session.query(func.coalesce(func.sum(ContaReceber.valor), 0))
            .filter(
                ContaReceber.empresa_id == empresa_id,
                ContaReceber.status == "PAGO",
                ContaReceber.data_vencimento.between(inicio_mes, fim_mes),
            )
            .scalar()
        )
        receitas_atrasadas = _f(
            db.session.query(func.coalesce(func.sum(ContaReceber.valor), 0))
            .filter(ContaReceber.empresa_id == empresa_id, ContaReceber.status == "ATRASADO")
            .scalar()
        )
        total_carteira = _f(
            db.session.query(func.coalesce(func.sum(ContaReceber.valor), 0))
            .filter(
                ContaReceber.empresa_id == empresa_id,
                ContaReceber.status.in_(["PENDENTE", "ATRASADO", "PAGO"]),
                ContaReceber.data_vencimento.between(inicio_mes, fim_mes),
            )
            .scalar()
        )
        despesas_mes = _f(
            db.session.query(func.coalesce(func.sum(ContaPagar.valor), 0))
            .filter(
                ContaPagar.empresa_id == empresa_id,
                ContaPagar.data_vencimento.between(inicio_mes, fim_mes),
            )
            .scalar()
        )

        hoje = date.today()
        em_30d = hoje + timedelta(days=30)
        entradas_30d = _f(
            db.session.query(func.coalesce(func.sum(ContaReceber.valor), 0))
            .filter(
                ContaReceber.empresa_id == empresa_id,
                ContaReceber.status == "PENDENTE",
                ContaReceber.data_vencimento.between(hoje, em_30d),
            )
            .scalar()
        )
        saidas_30d = _f(
            db.session.query(func.coalesce(func.sum(ContaPagar.valor), 0))
            .filter(
                ContaPagar.empresa_id == empresa_id,
                ContaPagar.status.in_(["PENDENTE", "ATRASADO"]),
                ContaPagar.data_vencimento <= em_30d,
            )
            .scalar()
        )
        saldo_30d = entradas_30d - saidas_30d

        faturamento = receitas_pagas if receitas_pagas > 0 else total_carteira
        cmv_mes = 0.0

        # Fallback financeiro caso o ERP ainda não possua títulos lançados na competência
        if faturamento == 0 and ind_existente and _f(ind_existente.faturamento_bruto) > 0:
            faturamento = _f(ind_existente.faturamento_bruto)
            cmv_mes = _f(ind_existente.custos_variaveis_cmv)
            despesas_mes = _f(ind_existente.despesas_operacionais)
            lucro_liq = _f(ind_existente.lucro_liquido) or (faturamento - cmv_mes - despesas_mes)
            margem_pct = _f(ind_existente.margem_liquida_pct) or (
                (lucro_liq / faturamento * 100.0) if faturamento > 0 else 0.0
            )
            saldo_30d = _f(ind_existente.saldo_caixa_projetado_30d)
            inadimplencia_pct = _f(ind_existente.taxa_inadimplencia_pct)
        else:
            lucro_liq = faturamento - despesas_mes
            margem_pct = (lucro_liq / faturamento * 100.0) if faturamento > 0 else 0.0
            inadimplencia_pct = (
                (receitas_atrasadas / (total_carteira + receitas_atrasadas)) * 100.0
                if (total_carteira + receitas_atrasadas) > 0
                else 0.0
            )

        # 2. Comercial (CRM)
        pedidos = PedidoVenda.query.filter(
            PedidoVenda.empresa_id == empresa_id,
            func.date(PedidoVenda.criado_em).between(inicio_mes, fim_mes),
        ).all()
        qtd_pedidos = len(pedidos)
        ticket_medio = (sum(_f(getattr(p, "valor_total", 0)) for p in pedidos) / qtd_pedidos) if qtd_pedidos > 0 else 0.0
        if ticket_medio == 0 and ind_existente and _f(ind_existente.ticket_medio) > 0:
            ticket_medio = _f(ind_existente.ticket_medio)
            if qtd_pedidos == 0 and faturamento > 0:
                qtd_pedidos = max(1, int(faturamento / ticket_medio))

        total_op = OportunidadeFunil.query.filter_by(empresa_id=empresa_id).count()
        ganhas = OportunidadeFunil.query.filter_by(empresa_id=empresa_id, estagio="GANHO").count()
        conversao_pct = (ganhas / total_op * 100.0) if total_op > 0 else 0.0
        if conversao_pct == 0 and ind_existente and _f(ind_existente.taxa_conversao_funil_pct) > 0:
            conversao_pct = _f(ind_existente.taxa_conversao_funil_pct)
            if total_op == 0:
                total_op = 10

        # 3. Operacional (ERP Estoque + WMS)
        produtos = Produto.query.filter_by(empresa_id=empresa_id).all()
        total_prod = len(produtos)
        rupturas = sum(
            1 for p in produtos
            if _f(getattr(p, "estoque_atual", 0)) <= _f(getattr(p, "estoque_minimo", 0))
        )
        if total_prod == 0 and ind_existente:
            rupturas = int(ind_existente.itens_ruptura_estoque or 0)

        giro_estoque = _f(ind_existente.giro_estoque) if ind_existente else 0.0

        enderecos = EnderecoArmazem.query.filter_by(empresa_id=empresa_id).all()
        if enderecos:
            cap = sum(_f(getattr(e, "capacidade", 0)) for e in enderecos)
            ocup = sum(_f(getattr(e, "ocupacao_atual", 0)) for e in enderecos)
            ocup_pct = (ocup / cap * 100.0) if cap > 0 else 0.0
        else:
            ocup_pct = _f(ind_existente.ocupacao_armazem_pct) if ind_existente else 0.0

        # 4. Administrativo (SAP Contábil + Cadastros Base + Plano de Ação — SEM PDA e SEM VOM)
        lancamentos_sap = LancamentoContabil.query.filter(
            LancamentoContabil.empresa_id == empresa_id,
            func.date(LancamentoContabil.data_lancamento).between(inicio_mes, fim_mes),
        ).count()
        if lancamentos_sap == 0 and faturamento > 0 and ind_existente:
            lancamentos_sap = 5  # Considera escrituração consolidada via indicadores

        clientes_qtd = Cliente.query.filter_by(empresa_id=empresa_id).count()
        acoes_total = PlanoAcao.query.filter_by(empresa_id=empresa_id).count()
        acoes_concluidas = PlanoAcao.query.filter_by(empresa_id=empresa_id, status="CONCLUIDO").count()

        # Sem nenhum dado (financeiro, comercial, operacional ou contabil),
        # a ausencia nao pode valer pontos: o diagnostico fica zerado e
        # registra o achado ADM_SEM_DADOS (ver abaixo).
        tem_dados = (
            faturamento > 0 or qtd_pedidos > 0 or total_prod > 0
            or clientes_qtd > 0 or total_op > 0 or lancamentos_sap > 0
        )

        meta_margem = _f(getattr(empresa, "meta_margem_liquida", 15.0)) or 15.0
        pts_margem = min(50.0, max(0.0, (margem_pct / meta_margem) * 50.0)) if faturamento > 0 else 15.0
        pts_inad = max(0.0, 30.0 - (inadimplencia_pct * 2.0))
        pts_caixa = 20.0 if saldo_30d >= 0 else max(0.0, 20.0 + (saldo_30d / max(faturamento, 1.0)) * 20.0)
        score_fin = round(min(100.0, pts_margem + pts_inad + pts_caixa), 1)

        pts_conv = min(50.0, (conversao_pct / 25.0) * 50.0) if total_op > 0 else 20.0
        pts_vol = 50.0 if qtd_pedidos >= 10 else (qtd_pedidos * 5.0)
        score_com = round(min(100.0, pts_conv + pts_vol), 1)

        if total_prod > 0:
            pts_est = (((total_prod - rupturas) / total_prod) * 100.0) * 0.60
        elif faturamento > 0:
            pts_est = max(20.0, 60.0 - (rupturas * 5.0))
        else:
            pts_est = 30.0

        if 40.0 <= ocup_pct <= 85.0:
            pts_wms = 40.0
        elif ocup_pct > 85.0:
            pts_wms = 22.0
        else:
            pts_wms = 28.0 if enderecos else 25.0
        score_ope = round(min(100.0, pts_est + pts_wms), 1)

        pts_sap = 45.0 if lancamentos_sap >= 5 else (lancamentos_sap * 9.0)
        pts_cad = 25.0 if ((total_prod > 0 and clientes_qtd > 0) or faturamento > 0) else 10.0
        pts_exec = 30.0 if acoes_total == 0 else ((acoes_concluidas / acoes_total) * 30.0)
        score_adm = round(min(100.0, pts_sap + pts_cad + pts_exec), 1)

        score_geral = round(
            (score_fin * 0.35) + (score_com * 0.25) + (score_ope * 0.20) + (score_adm * 0.20),
            1,
        )

        if not tem_dados:
            score_fin = score_com = score_ope = score_adm = score_geral = 0.0

        ind = ind_existente or IndicadorMensal(empresa_id=empresa_id, competencia=competencia)
        if not ind_existente:
            db.session.add(ind)

        ind.faturamento_bruto = faturamento
        if cmv_mes > 0:
            ind.custos_variaveis_cmv = cmv_mes
        ind.despesas_operacionais = despesas_mes
        ind.lucro_liquido = lucro_liq
        ind.margem_liquida_pct = round(margem_pct, 2)
        ind.saldo_caixa_projetado_30d = saldo_30d
        ind.taxa_inadimplencia_pct = round(inadimplencia_pct, 2)
        ind.ticket_medio = round(ticket_medio, 2)
        ind.taxa_conversao_funil_pct = round(conversao_pct, 2)
        ind.giro_estoque = round(giro_estoque, 2)
        ind.ocupacao_armazem_pct = round(ocup_pct, 2)
        ind.itens_ruptura_estoque = rupturas
        ind.atualizado_em = datetime.utcnow()

        diag = Diagnostico360.query.filter_by(empresa_id=empresa_id, competencia=competencia).first()
        if not diag:
            diag = Diagnostico360(empresa_id=empresa_id, competencia=competencia)
            db.session.add(diag)

        if consultor_id:
            diag.consultor_id = consultor_id
        diag.score_geral = score_geral
        diag.score_financeiro = score_fin
        diag.score_comercial = score_com
        diag.score_operacional = score_ope
        diag.score_administrativo = score_adm
        db.session.flush()

        ProblemaOportunidade.query.filter_by(
            diagnostico_id=diag.id, origem="AUTOMATICO", status="ABERTO"
        ).delete()

        achados = []
        if not tem_dados:
            achados.append((
                "ADMINISTRATIVO", "PROBLEMA", "ADM_SEM_DADOS", "ALTA",
                "Sem dados suficientes para o diagnóstico",
                "Nenhum dado financeiro, comercial, operacional ou contábil foi "
                "encontrado na competência. Importe os dados do ERP ou preencha os "
                "indicadores antes de gerar o diagnóstico.",
                0.0,
            ))
        if saldo_30d < 0:
            achados.append((
                "FINANCEIRO", "PROBLEMA", "FIN_CAIXA_30D", "CRITICA",
                "Projeção de caixa negativa em 30 dias",
                f"Saídas previstas superam entradas em R$ {abs(saldo_30d):,.2f}. Priorizar cobrança e revisão de pagamentos.",
                abs(saldo_30d),
            ))
        if inadimplencia_pct > _f(getattr(empresa, "meta_inadimplencia_max", 5.0) or 5.0):
            achados.append((
                "FINANCEIRO", "PROBLEMA", "FIN_INADIMPLENCIA", "ALTA",
                f"Inadimplência em {inadimplencia_pct:.1f}%",
                f"Existem R$ {receitas_atrasadas:,.2f} em contas a receber atrasadas.",
                receitas_atrasadas,
            ))
        if tem_dados and conversao_pct < 15.0:
            achados.append((
                "COMERCIAL", "OPORTUNIDADE", "COM_CONVERSAO", "ALTA",
                f"Conversão do funil em {conversao_pct:.1f}%",
                "Ajustar follow-up comercial no CRM para elevar taxa de fechamento.",
                0.0,
            ))
        elif conversao_pct >= 35.0:
            achados.append((
                "COMERCIAL", "OPORTUNIDADE", "COM_TICKET_EXPANSAO", "BAIXA",
                f"Conversão forte em {conversao_pct:.1f}% — Potencial de Upsell",
                f"Ticket médio atual de R$ {ticket_medio:,.2f}. Criar combos promocionais para ampliar receita recorrente.",
                round(faturamento * 0.08, 2),
            ))
        if rupturas > 0:
            achados.append((
                "OPERACIONAL", "PROBLEMA", "OPE_RUPTURA", "ALTA",
                f"{rupturas} produto(s) em nível crítico/mínimo de estoque",
                "Emitir ordem de compra no ERP para evitar ruptura de venda.",
                0.0,
            ))
        if ocup_pct > 85.0:
            achados.append((
                "OPERACIONAL", "PROBLEMA", "OPE_WMS", "MEDIA",
                f"Ocupação do armazém em {ocup_pct:.1f}%",
                "Reorganizar endereços no WMS e realizar inventário cíclico.",
                0.0,
            ))
        if tem_dados and lancamentos_sap == 0:
            achados.append((
                "ADMINISTRATIVO", "PROBLEMA", "ADM_SAP_SEM_LANC", "MEDIA",
                "Sem lançamentos contábeis registrados na competência",
                "Registrar movimentações contábeis no SAP para manter DRE e balancete atualizados.",
                0.0,
            ))

        # Resumo executivo automatico (rascunho editavel pelo consultor: so
        # preenche quando o campo esta vazio, nunca sobrescreve o texto
        # digitado por ele).
        if not diag.resumo_executivo:
            if not tem_dados:
                diag.resumo_executivo = (
                    "Sem dados suficientes para gerar o diagnóstico nesta "
                    f"competência ({competencia}) — importe os dados e rode o "
                    "diagnóstico novamente."
                )
            else:
                ordem_sev = {"CRITICA": 0, "ALTA": 1, "MEDIA": 2, "BAIXA": 3}
                principais = sorted(
                    achados, key=lambda a: ordem_sev.get(a[3], 9)
                )[:2]
                pontos = "; ".join(a[4] for a in principais)
                diag.resumo_executivo = (
                    f"Diagnóstico 360° da competência {competencia}: score geral "
                    f"{score_geral:.1f} (financeiro {score_fin:.1f}; comercial "
                    f"{score_com:.1f}; operacional {score_ope:.1f}; administrativo "
                    f"{score_adm:.1f})."
                    + (f" Principais pontos: {pontos}." if pontos else "")
                )

        for pilar, tipo, cod, sev, titulo, desc, imp in achados:
            db.session.add(ProblemaOportunidade(
                diagnostico_id=diag.id,
                empresa_id=diag.empresa_id,
                pilar=pilar,
                tipo=tipo,
                origem="AUTOMATICO",
                codigo_regra=cod,
                titulo=titulo,
                descricao=desc,
                impacto_financeiro_estimado=imp,
                severidade=sev,
                status="ABERTO",
            ))

        db.session.commit()
        return diag
