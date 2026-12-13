
import streamlit as st
import plotly.express as px
from filtros import consultar_filtrado as consultar

def exibir():

    st.header("02 | Latência por serviço")

    st.caption(
        "Monitoramento de desempenho e "
        "identificação de períodos de degradação."
    )

    servicos = consultar("""
        SELECT DISTINCT service
        FROM logs
        ORDER BY service
    """)["service"].tolist()

    col1, col2 = st.columns(2)

    with col1:
        selecionado = st.selectbox(
            "Serviço",
            ["Todos"] + servicos
        )

    with col2:
        intervalo = st.selectbox(
            "Intervalo de análise",
            [5, 15, 30, 60],
            format_func=lambda x: f"{x} minutos"
        )

    filtro = """
        WHERE duration_ms > 0
        AND event NOT IN (
            'checkout_received',
            'checkout_started'
        )
    """

    parametros = []

    if selecionado != "Todos":
        filtro += " AND service = ?"
        parametros.append(selecionado)

    # Indicadores gerais
    metricas = consultar(f"""
        SELECT
            COUNT(*) AS total,
            ROUND(AVG(duration_ms), 2) AS media,
            ROUND(
                QUANTILE_CONT(duration_ms, 0.50), 2
            ) AS p50,
            ROUND(
                QUANTILE_CONT(duration_ms, 0.95), 2
            ) AS p95,
            ROUND(
                QUANTILE_CONT(duration_ms, 0.99), 2
            ) AS p99
        FROM logs
        {filtro}
    """, parametros).iloc[0]

    if metricas["total"] == 0:
        st.warning("Nenhum registro encontrado.")
        return

    c1, c2, c3, c4 = st.columns(4)

    c1.metric(
        "Latência média",
        f'{metricas["media"]:.2f} ms'
    )

    c2.metric(
        "P50",
        f'{metricas["p50"]:.2f} ms'
    )

    c3.metric(
        "P95",
        f'{metricas["p95"]:.2f} ms'
    )

    c4.metric(
        "P99",
        f'{metricas["p99"]:.2f} ms'
    )

    st.caption(
        "Análise baseada em eventos com duração positiva, "
        "excluindo eventos de início do checkout."
    )

    st.divider()

    st.subheader("Comparação de latência por serviço")

    comparacao = consultar(f"""
        SELECT
            service,
            COUNT(*) AS eventos,
            ROUND(
                QUANTILE_CONT(duration_ms, 0.50), 2
            ) AS p50,
            ROUND(
                QUANTILE_CONT(duration_ms, 0.95), 2
            ) AS p95,
            ROUND(
                QUANTILE_CONT(duration_ms, 0.99), 2
            ) AS p99
        FROM logs
        {filtro}
        GROUP BY service
        ORDER BY p95 DESC
    """, parametros)

    dados_grafico = comparacao.melt(
        id_vars=["service"],
        value_vars=["p50", "p95", "p99"],
        var_name="Percentil",
        value_name="Latência"
    )

    fig = px.bar(
        dados_grafico,
        x="service",
        y="Latência",
        color="Percentil",
        barmode="group",
        color_discrete_map={
            "p50": "#10B981",
            "p95": "#F59E0B",
            "p99": "#EF4444"
        },
        labels={
            "service": "Serviço",
            "Latência": "Latência (ms)"
        }
    )

    st.plotly_chart(fig, width="stretch")

    st.dataframe(
        comparacao,
        hide_index=True,
        width="stretch"
    )

    st.divider()

    st.subheader("Evolução temporal da latência")

    temporal = consultar(f"""
        SELECT
            time_bucket(
                INTERVAL '{intervalo} minutes',
                timestamp
            ) AS periodo,
            service,
            COUNT(*) AS eventos,
            ROUND(
                QUANTILE_CONT(duration_ms, 0.50), 2
            ) AS p50,
            ROUND(
                QUANTILE_CONT(duration_ms, 0.95), 2
            ) AS p95,
            ROUND(
                QUANTILE_CONT(duration_ms, 0.99), 2
            ) AS p99
        FROM logs
        {filtro}
        GROUP BY periodo, service
        ORDER BY periodo
    """, parametros)

    percentil = st.radio(
        "Percentil analisado",
        ["p50", "p95", "p99"],
        index=1,
        horizontal=True
    )

    fig_temporal = px.line(
        temporal,
        x="periodo",
        y=percentil,
        color="service",
        labels={
            "periodo": "Horário (UTC)",
            percentil: "Latência (ms)",
            "service": "Serviço"
        }
    )

    fig_temporal.update_layout(
        height=450,
        hovermode="x unified"
    )

    st.plotly_chart(
        fig_temporal,
        width="stretch"
    )

    st.divider()

    st.subheader("Possíveis janelas de degradação")

    multiplicador = st.slider(
        "Multiplicador do P95 de referência",
        min_value=1.5,
        max_value=5.0,
        value=2.0,
        step=0.5
    )

    referencia = comparacao[
        ["service", "p95"]
    ].rename(
        columns={"p95": "p95_referencia"}
    )

    janelas = temporal.merge(
        referencia,
        on="service"
    )

    janelas["limite"] = (
        janelas["p95_referencia"] * multiplicador
    )

    janelas["fator_degradacao"] = (
        janelas["p95"] / janelas["p95_referencia"]
    ).round(2)

    suspeitas = janelas[
        (janelas["p95"] > janelas["limite"])
        & (janelas["eventos"] >= 30)
    ].sort_values(
        "fator_degradacao",
        ascending=False
    )

    st.metric(
        "Janelas suspeitas",
        len(suspeitas)
    )

    st.caption(
        "Critério: P95 acima do limite de referência "
        "do próprio serviço, com pelo menos "
        "30 eventos na janela."
    )

    if suspeitas.empty:
        st.info(
            "Nenhuma janela suspeita encontrada "
            "com os critérios selecionados."
        )

    else:
        st.warning(
            "Foram identificados períodos "
            "com possível degradação de desempenho."
        )

        st.dataframe(
            suspeitas,
            hide_index=True,
            width="stretch"
        )

        st.download_button(
            "Exportar janelas suspeitas",
            data=suspeitas.to_csv(index=False),
            file_name="janelas_degradacao.csv",
            mime="text/csv"
        )

    st.divider()

    st.subheader("Evidências de alta latência")

    evidencias = consultar(f"""
        SELECT
            timestamp,
            service,
            event,
            route,
            status,
            duration_ms,
            trace_id,
            order_id
        FROM logs
        {filtro}
        ORDER BY duration_ms DESC
        LIMIT 100
    """, parametros)

    st.dataframe(
        evidencias,
        hide_index=True,
        width="stretch"
    )

    st.download_button(
        "Exportar evidências de latência",
        data=evidencias.to_csv(index=False),
        file_name="evidencias_latencia.csv",
        mime="text/csv"
    )
