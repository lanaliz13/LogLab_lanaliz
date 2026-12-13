
import streamlit as st
import plotly.express as px

from filtros import consultar_filtrado as consultar


def formatar(valor):
    return f"{int(valor):,}".replace(",", ".")


def exibir():

    st.header("01 | Tráfego e erros")

    st.caption(
        "Análise do volume de eventos, "
        "disponibilidade e falhas dos serviços."
    )

    metricas = consultar("""
        SELECT
            COUNT(*) AS total,

            COUNT(*) FILTER (
                WHERE level = 'ERROR'
            ) AS erros,

            COUNT(*) FILTER (
                WHERE level = 'WARN'
            ) AS avisos,

            COUNT(*) FILTER (
                WHERE status BETWEEN 400 AND 499
            ) AS erros_4xx,

            COUNT(*) FILTER (
                WHERE status BETWEEN 500 AND 599
            ) AS erros_5xx,

            COUNT(DISTINCT service) AS servicos,

            COALESCE(
                100.0 * COUNT(*) FILTER (
                    WHERE level = 'ERROR'
                ) / NULLIF(COUNT(*), 0),
                0
            ) AS taxa_erro

        FROM logs
    """).iloc[0]

    if metricas["total"] == 0:
        st.warning(
            "Nenhum evento encontrado "
            "para os filtros selecionados."
        )
        return

    c1, c2, c3, c4 = st.columns(4)

    c1.metric(
        "Total de eventos",
        formatar(metricas["total"])
    )

    c2.metric(
        "Eventos ERROR",
        formatar(metricas["erros"])
    )

    c3.metric(
        "Taxa de erro",
        f'{metricas["taxa_erro"]:.2f}%'
    )

    c4.metric(
        "Serviços ativos",
        formatar(metricas["servicos"])
    )

    c1, c2, c3 = st.columns(3)

    c1.metric(
        "Eventos WARN",
        formatar(metricas["avisos"])
    )

    c2.metric(
        "Falhas HTTP 4xx",
        formatar(metricas["erros_4xx"])
    )

    c3.metric(
        "Falhas HTTP 5xx",
        formatar(metricas["erros_5xx"])
    )

    st.caption(
        "Taxa de erro: eventos com level ERROR "
        "divididos pelo total de eventos."
    )

    st.divider()

    # Evolução temporal
    st.subheader("Volume de eventos ao longo do tempo")

    intervalo = st.selectbox(
        "Intervalo de agrupamento",
        [5, 15, 30, 60],
        format_func=lambda x: f"{x} minutos"
    )

    temporal = consultar(f"""
        SELECT
            time_bucket(
                INTERVAL '{intervalo} minutes',
                timestamp
            ) AS periodo,

            service,

            COUNT(*) AS eventos,

            COUNT(*) FILTER (
                WHERE level = 'ERROR'
            ) AS erros

        FROM logs
        GROUP BY periodo, service
        ORDER BY periodo
    """)

    fig = px.line(
        temporal,
        x="periodo",
        y="eventos",
        color="service",
        labels={
            "periodo": "Horário (UTC)",
            "eventos": "Quantidade de eventos",
            "service": "Serviço"
        }
    )

    fig.update_layout(
        height=450,
        hovermode="x unified"
    )

    st.plotly_chart(fig, width="stretch")

    # Picos de tráfego
    st.subheader("Maiores picos de tráfego")

    picos = (
        temporal.groupby("periodo", as_index=False)
        ["eventos"].sum()
        .sort_values("eventos", ascending=False)
        .head(10)
    )

    st.dataframe(
        picos,
        hide_index=True,
        width="stretch"
    )

    st.divider()

    # Distribuição por serviço
    st.subheader("Distribuição dos eventos")

    servicos = consultar("""
        SELECT
            service,
            COUNT(*) AS total,

            COUNT(*) FILTER (
                WHERE level = 'INFO'
            ) AS info,

            COUNT(*) FILTER (
                WHERE level = 'WARN'
            ) AS avisos,

            COUNT(*) FILTER (
                WHERE level = 'ERROR'
            ) AS erros,

            ROUND(
                100.0 * COUNT(*) FILTER (
                    WHERE level = 'ERROR'
                ) / COUNT(*),
                2
            ) AS taxa_erro

        FROM logs
        GROUP BY service
        ORDER BY total DESC
    """)

    c1, c2 = st.columns(2)

    with c1:

        fig_servicos = px.bar(
            servicos,
            x="total",
            y="service",
            orientation="h",
            color_discrete_sequence=["#10B981"],
            labels={
                "total": "Eventos",
                "service": "Serviço"
            }
        )

        fig_servicos.update_yaxes(
            autorange="reversed"
        )

        st.plotly_chart(
            fig_servicos,
            width="stretch"
        )

    with c2:

        niveis = consultar("""
            SELECT
                level,
                COUNT(*) AS quantidade
            FROM logs
            GROUP BY level
        """)

        fig_niveis = px.pie(
            niveis,
            names="level",
            values="quantidade",
            hole=0.65,
            color="level",
            color_discrete_map={
                "INFO": "#10B981",
                "WARN": "#F59E0B",
                "ERROR": "#EF4444"
            }
        )

        st.plotly_chart(
            fig_niveis,
            width="stretch"
        )

    st.dataframe(
        servicos,
        hide_index=True,
        width="stretch"
    )

    st.divider()

    # Status HTTP
    st.subheader("Distribuição dos códigos HTTP")

    status = consultar("""
        SELECT
            CAST(status AS VARCHAR) AS status,
            COUNT(*) AS quantidade
        FROM logs
        WHERE status BETWEEN 100 AND 599
        GROUP BY status
        ORDER BY quantidade DESC
    """)

    fig_status = px.bar(
        status,
        x="status",
        y="quantidade",
        color_discrete_sequence=["#38BDF8"],
        labels={
            "status": "Código HTTP",
            "quantidade": "Eventos"
        }
    )

    fig_status.update_xaxes(type="category")

    st.plotly_chart(
        fig_status,
        width="stretch"
    )

    st.divider()

    # Taxas HTTP ao longo do tempo
    st.subheader("Evolução das taxas de falhas HTTP")

    taxas = consultar(f"""
        SELECT
            time_bucket(
                INTERVAL '{intervalo} minutes',
                timestamp
            ) AS periodo,

            COUNT(*) AS total_http,

            ROUND(
                100.0 * COUNT(*) FILTER (
                    WHERE status BETWEEN 400 AND 499
                ) / COUNT(*),
                2
            ) AS taxa_4xx,

            ROUND(
                100.0 * COUNT(*) FILTER (
                    WHERE status BETWEEN 500 AND 599
                ) / COUNT(*),
                2
            ) AS taxa_5xx

        FROM logs
        WHERE status BETWEEN 100 AND 599
        GROUP BY periodo
        ORDER BY periodo
    """)

    fig_taxas = px.line(
        taxas,
        x="periodo",
        y=["taxa_4xx", "taxa_5xx"],
        color_discrete_sequence=[
            "#F59E0B",
            "#EF4444"
        ],
        labels={
            "periodo": "Horário (UTC)",
            "value": "Taxa de falhas (%)",
            "variable": "Tipo de falha"
        }
    )

    fig_taxas.update_layout(
        height=400,
        hovermode="x unified"
    )

    st.plotly_chart(
        fig_taxas,
        width="stretch"
    )

    st.caption(
        "As taxas HTTP consideram somente eventos "
        "com códigos de resposta entre 100 e 599."
    )

    st.divider()

    # Evidências
    st.subheader("Explorador de logs")

    nivel = st.selectbox(
        "Nível de severidade",
        ["Todos", "INFO", "WARN", "ERROR"]
    )

    quantidade = st.selectbox(
        "Quantidade de registros",
        [100, 500, 1000]
    )

    filtro = "WHERE 1 = 1"
    parametros = []

    if nivel != "Todos":
        filtro += " AND level = ?"
        parametros.append(nivel)

    registros = consultar(f"""
        SELECT
            timestamp,
            level,
            service,
            event,
            method,
            route,
            status,
            duration_ms,
            client_ip,
            trace_id

        FROM logs
        {filtro}
        ORDER BY timestamp DESC
        LIMIT {quantidade}
    """, parametros)

    st.dataframe(
        registros,
        hide_index=True,
        width="stretch"
    )

    st.download_button(
        "Exportar registros selecionados",
        data=registros.to_csv(index=False),
        file_name="evidencias_trafego.csv",
        mime="text/csv"
    )
