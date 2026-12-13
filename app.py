
import streamlit as st

from database import inicializar_banco
from views import trafego
from views import latencia
from views import seguranca
from views import resultados
from filtros import exibir_filtros

st.set_page_config(
    page_title="LogScope | Observabilidade",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)


@st.cache_resource
def preparar_banco():
    inicializar_banco()
    return True


preparar_banco()

# Barra lateral
with st.sidebar:
    st.title("LogScope")

    st.caption("AUDITORIA E SEGURANÇA")

    st.divider()

    pagina = st.radio(
        "Navegação",
        [
            "Tráfego e erros",
            "Latência por serviço",
            "Transações e segurança",
            "Resultados da análise"
        ]
    )

    exibir_filtros()

    st.divider()

    st.markdown("### Dataset")

    st.caption("Sistema de e-commerce")
    st.caption("2 milhões de registros")
    st.caption("Horários em UTC")

    st.success("Banco de dados conectado")

# Cabeçalho
st.title("Dashboard de Logs")

st.caption(
    "Monitoramento, investigação de incidentes "
    "e análise de serviços de e-commerce."
)

st.divider()

# Navegação
if pagina == "Tráfego e erros":
    trafego.exibir()

elif pagina == "Latência por serviço":
    latencia.exibir()

elif pagina == "Transações e segurança":
    seguranca.exibir()

elif pagina == "Resultados da análise":
    resultados.exibir()
