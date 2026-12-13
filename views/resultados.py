
import streamlit as st
import plotly.express as px
import pandas as pd

from pathlib import Path
from database import consultar


RELATORIO_PATH = (
    Path(__file__).resolve().parent.parent
    / "incidentes.csv"
)


@st.cache_data
def carregar(sql, parametros=None):
    return consultar(sql, parametros)


def formatar(numero):
    return f"{int(numero):,}".replace(",", ".")


def moeda(valor):
    return (
        f"R$ {valor:,.2f}"
        .replace(",", "@")
        .replace(".", ",")
        .replace("@", ".")
    )


def exibir():

    st.header("04 | Resultados da análise")

    st.caption(
        "Consolidação dos resultados da auditoria, "
        "investigação de incidentes e análise financeira."
    )

    st.info(
        "Esta seção considera o dataset completo, "
        "independentemente dos filtros globais."
    )

    aba1, aba2, aba3 = st.tabs([
        "Receita e pedidos",
        "Investigação de incidentes",
        "Relatório de incidentes"
    ])

    with aba1:
        receita()

    with aba2:
        incidentes()

    with aba3:
        relatorio()


def receita():

    st.subheader("Desempenho financeiro")

    pedidos = """
        WITH pedidos_unicos AS (
            SELECT
                order_id,
                timestamp,
                order_value
            FROM logs
            WHERE event = 'purchase_completed'
            AND order_id IS NOT NULL
            AND order_value > 0
            QUALIFY ROW_NUMBER() OVER (
                PARTITION BY order_id
                ORDER BY timestamp, order_value DESC
            ) = 1
        )
    """

    metricas = carregar(pedidos + """
        SELECT
            COUNT(*) AS total_pedidos,
            COALESCE(SUM(order_value), 0) AS receita,
            COALESCE(AVG(order_value), 0) AS ticket_medio,
            COALESCE(MAX(order_value), 0) AS maior_pedido
        FROM pedidos_unicos
    """).iloc[0]

    c1, c2, c3, c4 = st.columns(4)

    c1.metric(
        "Receita total",
        moeda(metricas["receita"])
    )

    c2.metric(
        "Pedidos concluídos",
        formatar(metricas["total_pedidos"])
    )

    c3.metric(
        "Ticket médio",
        moeda(metricas["ticket_medio"])
    )

    c4.metric(
        "Maior pedido",
        moeda(metricas["maior_pedido"])
    )

    st.caption(
        "Receita calculada exclusivamente a partir "
        "dos eventos purchase_completed, considerando "
        "um único registro por order_id."
    )

    st.divider()


    duplicidades = carregar("""
        SELECT
            COUNT(*) AS registros,
            COUNT(DISTINCT order_id) AS pedidos_unicos,
            COUNT(*) - COUNT(DISTINCT order_id)
                AS duplicados
        FROM logs
        WHERE event = 'purchase_completed'
        AND order_id IS NOT NULL
        AND order_value > 0
    """).iloc[0]

    st.subheader("Auditoria do cálculo da receita")

    c1, c2, c3 = st.columns(3)

    c1.metric(
        "Registros de compra",
        formatar(duplicidades["registros"])
    )

    c2.metric(
        "Pedidos únicos",
        formatar(duplicidades["pedidos_unicos"])
    )

    c3.metric(
        "Duplicidades removidas",
        formatar(duplicidades["duplicados"])
    )


    divergencias = carregar("""
        SELECT
            order_id,
            COUNT(*) AS registros,
            MIN(order_value) AS menor_valor,
            MAX(order_value) AS maior_valor
        FROM logs
        WHERE event = 'purchase_completed'
        AND order_id IS NOT NULL
        AND order_value > 0
        GROUP BY order_id
        HAVING COUNT(DISTINCT order_value) > 1
    """)

    if not divergencias.empty:

        st.warning(
            "Existem pedidos com valores divergentes. "
            "O cálculo utiliza o primeiro registro válido "
            "de cada pedido. Revise as divergências."
        )

        st.dataframe(
            divergencias,
            hide_index=True,
            width="stretch"
        )

    else:

        st.success(
            "Nenhuma divergência de valor encontrada "
            "entre os registros válidos de um mesmo pedido."
        )

    st.divider()

    st.subheader("Evolução da receita")

    temporal = carregar(pedidos + """
        SELECT
            time_bucket(
                INTERVAL '1 hour',
                timestamp
            ) AS periodo,
            COUNT(*) AS pedidos,
            SUM(order_value) AS receita
        FROM pedidos_unicos
        GROUP BY periodo
        ORDER BY periodo
    """)

    fig = px.area(
        temporal,
        x="periodo",
        y="receita",
        color_discrete_sequence=["#10B981"],
        labels={
            "periodo": "Horário (UTC)",
            "receita": "Receita (R$)"
        }
    )

    fig.update_layout(
        height=400,
        hovermode="x unified"
    )

    st.plotly_chart(
        fig,
        width="stretch"
    )


    st.subheader("Pedidos concluídos por hora")

    fig_pedidos = px.bar(
        temporal,
        x="periodo",
        y="pedidos",
        color_discrete_sequence=["#38BDF8"],
        labels={
            "periodo": "Horário (UTC)",
            "pedidos": "Pedidos concluídos"
        }
    )

    st.plotly_chart(
        fig_pedidos,
        width="stretch"
    )

    st.divider()

    # Resumo diário

    st.subheader("Resumo financeiro por dia")

    diario = carregar(pedidos + """
        SELECT
            CAST(timestamp AS DATE) AS data,
            COUNT(*) AS pedidos,
            ROUND(SUM(order_value), 2) AS receita,
            ROUND(AVG(order_value), 2) AS ticket_medio
        FROM pedidos_unicos
        GROUP BY data
        ORDER BY data
    """)

    st.dataframe(
        diario,
        hide_index=True,
        width="stretch",
        column_config={
            "data": "Data",
            "pedidos": "Pedidos concluídos",
            "receita": st.column_config.NumberColumn(
                "Receita (R$)",
                format="R$ %.2f"
            ),
            "ticket_medio": st.column_config.NumberColumn(
                "Ticket médio (R$)",
                format="R$ %.2f"
            )
        }
    )

    st.caption(
        "O primeiro e o último dia podem ter "
        "cobertura parcial de registros."
    )

    st.download_button(
        "Exportar resumo financeiro",
        data=diario.to_csv(index=False),
        file_name="resumo_financeiro.csv",
        mime="text/csv"
    )


def incidentes():

    st.subheader("Identificação de períodos críticos")

    st.caption(
        "Investigação de possíveis incidentes "
        "a partir de falhas HTTP e erros dos serviços."
    )

    c1, c2 = st.columns(2)

    with c1:

        intervalo = st.selectbox(
            "Janela de investigação",
            [5, 15, 30, 60],
            format_func=lambda x: f"{x} minutos",
            key="inc_intervalo"
        )

    with c2:

        limite = st.slider(
            "Taxa mínima de falhas HTTP 5xx (%)",
            min_value=1,
            max_value=50,
            value=5,
            key="inc_limite"
        )

    # Agrupamento dos eventos por janela e serviço

    janelas = carregar(f"""
        SELECT
            time_bucket(
                INTERVAL '{intervalo} minutes',
                timestamp
            ) AS inicio,

            time_bucket(
                INTERVAL '{intervalo} minutes',
                timestamp
            ) + INTERVAL '{intervalo} minutes'
                AS fim,

            service,

            COUNT(*) AS eventos,

            COUNT(*) FILTER (
                WHERE status BETWEEN 100 AND 599
            ) AS eventos_http,

            COUNT(*) FILTER (
                WHERE level = 'ERROR'
            ) AS erros,

            COUNT(*) FILTER (
                WHERE status BETWEEN 500 AND 599
            ) AS falhas_5xx,

            ROUND(
                100.0 * COUNT(*) FILTER (
                    WHERE status BETWEEN 500 AND 599
                ) / NULLIF(
                    COUNT(*) FILTER (
                        WHERE status BETWEEN 100 AND 599
                    ), 0
                ),
                2
            ) AS taxa_5xx,

            ROUND(
                QUANTILE_CONT(duration_ms, 0.95)
                FILTER (
                    WHERE duration_ms > 0
                    AND event NOT IN (
                        'checkout_received',
                        'checkout_started'
                    )
                ),
                2
            ) AS p95_ms

        FROM logs
        GROUP BY inicio, fim, service
        ORDER BY inicio
    """)

    suspeitas = janelas[
        (janelas["taxa_5xx"] >= limite)
        & (janelas["eventos_http"] >= 30)
    ].sort_values(
        "taxa_5xx",
        ascending=False
    ).reset_index(drop=True)

    c1, c2, c3 = st.columns(3)

    c1.metric(
        "Janelas suspeitas",
        len(suspeitas)
    )

    c2.metric(
        "Serviços envolvidos",
        suspeitas["service"].nunique()
    )

    c3.metric(
        "Falhas 5xx nas janelas",
        formatar(suspeitas["falhas_5xx"].sum())
    )

    st.caption(
        "Critério: taxa de respostas HTTP 5xx "
        "acima ou igual ao limite selecionado, "
        "com pelo menos 30 eventos HTTP na janela."
    )

    st.divider()

    st.subheader("Evolução das falhas por serviço")

    fig = px.line(
        janelas,
        x="inicio",
        y="taxa_5xx",
        color="service",
        labels={
            "inicio": "Horário (UTC)",
            "taxa_5xx": "Falhas HTTP 5xx (%)",
            "service": "Serviço"
        }
    )

    fig.add_hline(
        y=limite,
        line_dash="dash",
        line_color="#EF4444",
        annotation_text="Limite de investigação"
    )

    fig.update_layout(
        height=450,
        hovermode="x unified"
    )

    st.plotly_chart(
        fig,
        width="stretch"
    )

    st.subheader("Janelas candidatas a incidentes")

    if suspeitas.empty:

        st.info(
            "Nenhuma janela encontrada "
            "com os critérios atuais."
        )

        return

    st.warning(
        "Foram identificadas janelas que "
        "necessitam de investigação."
    )

    st.dataframe(
        suspeitas,
        hide_index=True,
        width="stretch"
    )

    st.download_button(
        "Exportar janelas de investigação",
        data=suspeitas.to_csv(index=False),
        file_name="janelas_incidentes.csv",
        mime="text/csv"
    )

    st.divider()

    st.subheader("Investigar uma janela")

    indice = st.selectbox(
        "Selecione uma ocorrência",
        options=suspeitas.index.tolist(),
        format_func=lambda i: (
            f"{suspeitas.loc[i, 'service']} | "
            f"{suspeitas.loc[i, 'inicio']:%d/%m %H:%M} UTC | "
            f"{suspeitas.loc[i, 'taxa_5xx']:.2f}% de falhas"
        )
    )

    janela = suspeitas.loc[indice]

    parametros = [
        janela["inicio"].to_pydatetime(),
        janela["fim"].to_pydatetime(),
        janela["service"]
    ]

    st.markdown(
        f"**Serviço:** {janela['service']}"
    )

    st.markdown(
        f"**Período:** {janela['inicio']} "
        f"até {janela['fim']}"
    )

    c1, c2, c3 = st.columns(3)

    c1.metric(
        "Eventos na janela",
        formatar(janela["eventos"])
    )

    c2.metric(
        "Taxa de falhas 5xx",
        f'{janela["taxa_5xx"]:.2f}%'
    )

    c3.metric(
        "P95 observado",
        (
            f'{janela["p95_ms"]:.2f} ms'
            if pd.notna(janela["p95_ms"])
            else "N/D"
        )
    )

    eventos = carregar("""
        SELECT
            event,
            level,
            status,
            COUNT(*) AS quantidade
        FROM logs
        WHERE timestamp >= ?
        AND timestamp < ?
        AND service = ?
        GROUP BY event, level, status
        ORDER BY quantidade DESC
    """, parametros)

    st.subheader("Eventos observados na janela")

    st.dataframe(
        eventos,
        hide_index=True,
        width="stretch"
    )

    evidencias = carregar("""
        SELECT
            timestamp,
            service,
            host,
            event,
            level,
            status,
            route,
            duration_ms,
            trace_id,
            order_id
        FROM logs
        WHERE timestamp >= ?
        AND timestamp < ?
        AND service = ?
        AND (
            level = 'ERROR'
            OR status BETWEEN 500 AND 599
        )
        ORDER BY timestamp
        LIMIT 500
    """, parametros)

    st.subheader("Evidências da ocorrência")

    st.dataframe(
        evidencias,
        hide_index=True,
        width="stretch"
    )

    st.caption(
        "Exibição limitada a 500 registros "
        "de erro da janela selecionada."
    )

    st.download_button(
        "Exportar evidências do incidente",
        data=evidencias.to_csv(index=False),
        file_name="evidencias_incidente.csv",
        mime="text/csv"
    )

    st.divider()

    # Correlação entre serviços pelo trace_id

    st.subheader("Serviços correlacionados")

    correlacao = carregar("""
        WITH traces_afetados AS (
            SELECT DISTINCT trace_id
            FROM logs
            WHERE timestamp >= ?
            AND timestamp < ?
            AND service = ?
            AND status BETWEEN 500 AND 599
            AND trace_id IS NOT NULL
        )

        SELECT
            l.service,
            COUNT(*) AS eventos,
            COUNT(DISTINCT l.trace_id) AS traces,

            COUNT(*) FILTER (
                WHERE l.level = 'ERROR'
            ) AS erros,

            COUNT(*) FILTER (
                WHERE l.status BETWEEN 500 AND 599
            ) AS falhas_5xx

        FROM logs l

        INNER JOIN traces_afetados t
            ON l.trace_id = t.trace_id

        GROUP BY l.service
        ORDER BY erros DESC
    """, parametros)

    st.dataframe(
        correlacao,
        hide_index=True,
        width="stretch"
    )

    st.caption(
        "A correlação utiliza todos os eventos dos "
        "traces afetados, inclusive fora da janela. "
        "A presença de outro serviço no trace não "
        "significa necessariamente que ele causou a falha."
    )

def relatorio():

    st.subheader("Registro de incidentes")

    st.caption(
        "Documente os resultados encontrados "
        "durante a investigação dos logs."
    )

    with st.form("form_incidente"):

        titulo = st.text_input(
            "Título da ocorrência"
        )

        c1, c2 = st.columns(2)

        with c1:

            categoria = st.selectbox(
                "Categoria",
                [
                    "Disponibilidade",
                    "Desempenho",
                    "Segurança",
                    "Pagamento",
                    "Estoque",
                    "Outro"
                ]
            )

        with c2:

            severidade = st.selectbox(
                "Severidade",
                [
                    "Baixa",
                    "Média",
                    "Alta",
                    "Crítica"
                ]
            )

        servicos = carregar("""
            SELECT DISTINCT service
            FROM logs
            WHERE service IS NOT NULL
            ORDER BY service
        """)["service"].tolist()

        afetados = st.multiselect(
            "Serviços afetados",
            servicos
        )

        c1, c2 = st.columns(2)

        with c1:

            inicio = st.text_input(
                "Início da ocorrência (UTC)",
                placeholder="2026-12-07 00:00:00"
            )

        with c2:

            fim = st.text_input(
                "Fim da ocorrência (UTC)",
                placeholder="2026-12-07 00:05:00"
            )

        descricao = st.text_area(
            "Descrição da ocorrência",
            placeholder=(
                "Descreva o comportamento "
                "identificado nos logs."
            )
        )

        evidencias = st.text_area(
            "Evidências encontradas",
            placeholder=(
                "Status HTTP, trace_id, IPs, "
                "taxas de erro, eventos e latência."
            )
        )

        impacto = st.text_area(
            "Impacto observado",
            placeholder=(
                "Informe os impactos comprovados "
                "durante a investigação."
            )
        )

        conclusao = st.text_area(
            "Conclusão ou hipótese de causa"
        )

        situacao = st.selectbox(
            "Situação da investigação",
            [
                "Em investigação",
                "Confirmado",
                "Descartado"
            ]
        )

        salvar = st.form_submit_button(
            "Registrar ocorrência"
        )

        if salvar:

            inicio_dt = pd.to_datetime(
                inicio,
                errors="coerce",
                utc=True
            )

            fim_dt = pd.to_datetime(
                fim,
                errors="coerce",
                utc=True
            )

            if (
                not titulo.strip()
                or not descricao.strip()
                or not evidencias.strip()
                or not afetados
            ):

                st.warning(
                    "Preencha o título, os serviços, "
                    "a descrição e as evidências."
                )

            elif (
                pd.isna(inicio_dt)
                or pd.isna(fim_dt)
                or fim_dt < inicio_dt
            ):

                st.warning(
                    "Informe um período válido em UTC."
                )

            else:

                registro = pd.DataFrame([{
                    "titulo": titulo,
                    "categoria": categoria,
                    "severidade": severidade,
                    "servicos": ", ".join(afetados),
                    "inicio_utc": inicio_dt.isoformat(),
                    "fim_utc": fim_dt.isoformat(),
                    "descricao": descricao,
                    "evidencias": evidencias,
                    "impacto": impacto,
                    "conclusao": conclusao,
                    "situacao": situacao
                }])

                registro.to_csv(
                    RELATORIO_PATH,
                    mode="a",
                    header=not RELATORIO_PATH.exists(),
                    index=False,
                    encoding="utf-8-sig"
                )

                st.success(
                    "Ocorrência registrada com sucesso!"
                )

    st.divider()

    st.subheader("Ocorrências registradas")

    if RELATORIO_PATH.exists():

        dados = pd.read_csv(RELATORIO_PATH)

        c1, c2, c3 = st.columns(3)

        c1.metric(
            "Total de ocorrências",
            len(dados)
        )

        c2.metric(
            "Incidentes confirmados",
            int(
                (dados["situacao"] == "Confirmado").sum()
            )
        )

        c3.metric(
            "Em investigação",
            int(
                (
                    dados["situacao"]
                    == "Em investigação"
                ).sum()
            )
        )

        st.dataframe(
            dados,
            hide_index=True,
            width="stretch"
        )

        st.download_button(
            "Exportar relatório de incidentes",
            data=dados.to_csv(index=False),
            file_name="relatorio_incidentes.csv",
            mime="text/csv"
        )

    else:

        st.info(
            "Nenhuma ocorrência registrada até o momento."
        )
