
import streamlit as st
import pandas as pd

from datetime import datetime, timezone
from database import consultar


@st.cache_data
def carregar_limites():

    periodo = consultar("""
        SELECT
            MIN(timestamp) AS inicio,
            MAX(timestamp) AS fim
        FROM logs
    """).iloc[0]

    servicos = consultar("""
        SELECT DISTINCT service
        FROM logs
        WHERE service IS NOT NULL
        ORDER BY service
    """)["service"].tolist()

    return periodo, servicos


def exibir_filtros():

    periodo, servicos = carregar_limites()

    inicio = pd.to_datetime(periodo["inicio"], utc=True)
    fim = pd.to_datetime(periodo["fim"], utc=True)

    with st.sidebar:

        st.divider()

        st.subheader("Filtros globais")

        st.caption("Todos os horários estão em UTC.")

        if st.button(
            "Restaurar filtros",
            use_container_width=True
        ):
            for chave in [
                "data_inicio",
                "data_fim",
                "hora_inicio",
                "hora_fim",
                "servicos_globais"
            ]:
                st.session_state.pop(chave, None)

        data_inicio = st.date_input(
            "Data inicial",
            value=inicio.date(),
            min_value=inicio.date(),
            max_value=fim.date(),
            key="data_inicio"
        )

        hora_inicio = st.time_input(
            "Horário inicial",
            value=datetime.strptime(
                "00:00", "%H:%M"
            ).time(),
            key="hora_inicio"
        )

        data_fim = st.date_input(
            "Data final",
            value=fim.date(),
            min_value=inicio.date(),
            max_value=fim.date(),
            key="data_fim"
        )

        hora_fim = st.time_input(
            "Horário final",
            value=datetime.strptime(
                "23:59", "%H:%M"
            ).time(),
            key="hora_fim"
        )

        selecionados = st.multiselect(
            "Serviços",
            options=servicos,
            default=servicos,
            key="servicos_globais"
        )

        inicio_filtro = datetime.combine(
            data_inicio,
            hora_inicio,
            tzinfo=timezone.utc
        )

        fim_filtro = datetime.combine(
            data_fim,
            hora_fim,
            tzinfo=timezone.utc
        )

        if fim_filtro < inicio_filtro:
            st.error("O período selecionado é inválido.")
            st.stop()

        if not selecionados:
            st.warning("Selecione pelo menos um serviço.")
            st.stop()

        # Inclui todo o último minuto selecionado
        fim_exclusivo = (
            pd.Timestamp(fim_filtro)
            + pd.Timedelta(minutes=1)
        ).to_pydatetime()

        st.session_state["filtros_globais"] = {
            "inicio": inicio_filtro,
            "fim": fim_exclusivo,
            "servicos": selecionados
        }

        st.caption(
            f"{len(selecionados)} de "
            f"{len(servicos)} serviços selecionados"
        )


def obter_filtros():

    return st.session_state.get("filtros_globais")


def gerar_where(alias=None):

    filtros = obter_filtros()

    if filtros is None:
        return "WHERE 1 = 1", []

    prefixo = f"{alias}." if alias else ""

    marcadores = ", ".join(
        ["?"] * len(filtros["servicos"])
    )

    where = f"""
        WHERE {prefixo}timestamp >= ?
        AND {prefixo}timestamp < ?
        AND {prefixo}service IN ({marcadores})
    """

    parametros = [
        filtros["inicio"],
        filtros["fim"],
        *filtros["servicos"]
    ]

    return where, parametros


@st.cache_data
def executar_consulta(sql, parametros):
    return consultar(sql, parametros)


def consultar_filtrado(sql, parametros=None):

    where, valores = gerar_where()

    sql_filtrado = f"""
        WITH logs AS (
            SELECT *
            FROM main.logs
            {where}
        )
        SELECT *
        FROM (
            {sql.strip().rstrip(";")}
        ) AS resultado
    """

    return executar_consulta(
        sql_filtrado,
        valores + list(parametros or [])
    )
