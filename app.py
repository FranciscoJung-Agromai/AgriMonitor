# app.py
import streamlit as st
import pandas as pd
from datetime import datetime, timedelta, date

from config import get_sh_config, COLOR_PALETTES
from services.copernicus_api import fetch_sentinel_data, classify_risk
from services.indices import calculate_statistics, generate_time_series_df
from services.visualization import display_rendered_image, display_legend
from components.map_component import (
    render_map,
    render_wkt_importer,
    extract_bbox_from_drawing,
    extract_bbox_from_geometry,
    display_bbox_on_map
)
from components.charts import plot_time_series, plot_statistics_cards

# ══════════════════════════════════════════════════════════════════
# 1. CONFIGURAÇÃO DA PÁGINA  ← deve ser SEMPRE o primeiro comando
# ══════════════════════════════════════════════════════════════════
st.set_page_config(
    page_title="AgriMonitor — Sentinel",
    page_icon="🛰️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ══════════════════════════════════════════════════════════════════
# 2. CSS
# ══════════════════════════════════════════════════════════════════
st.markdown("""
<style>
    .main-header {
        background: linear-gradient(135deg, #1a1a2e 0%, #16213e 50%, #0f3460 100%);
        padding: 20px 30px; border-radius: 12px;
        margin-bottom: 20px; color: white;
    }
    div[data-testid="stMetric"] {
        background: #f0f2f6; border-radius: 8px;
        padding: 10px; border: 1px solid #e0e0e0;
    }
</style>
""", unsafe_allow_html=True)

# ══════════════════════════════════════════════════════════════════
# 3. HEADER
# ══════════════════════════════════════════════════════════════════
st.markdown("""
<div class="main-header">
    <h1 style="margin:0; font-size:2rem;">🛰️ AgriMonitor Sentinel</h1>
    <p style="margin:5px 0 0; opacity:0.8;">
        Monitoramento de Seca e Inundações em Plantações via Satélite
    </p>
</div>
""", unsafe_allow_html=True)

# ══════════════════════════════════════════════════════════════════
# 4. SIDEBAR
# ══════════════════════════════════════════════════════════════════
with st.sidebar:
    st.markdown("## ⚙️ Configurações")

    index_name = st.selectbox(
        "Índice Espectral",
        options=["NDVI", "NDMI", "NDWI", "TRUE_COLOR"],
        help="NDVI=Vegetação | NDMI=Umidade | NDWI=Água"
    )

    st.markdown("**📅 Período de Análise**")
    col_d1, col_d2 = st.columns(2)
    date_start = col_d1.date_input("Início", value=date.today() - timedelta(days=30))
    date_end   = col_d2.date_input("Fim",    value=date.today())

    st.markdown("---")
    st.markdown("**📈 Série Temporal**")
    enable_ts   = st.checkbox("Ativar análise temporal", value=False)
    ts_interval = st.slider(
        "Intervalo (dias)", 5, 30, 10,
        disabled=not enable_ts
    )

    st.markdown("---")
    resolution = st.selectbox(
        "Resolução Espacial",
        [10, 20, 60],
        index=1,
        help="10m=Alta qualidade | 60m=Mais rápido"
    )

    st.markdown("---")
    st.markdown("**🔑 Credenciais**")
    use_env = st.checkbox("Usar variáveis de ambiente (.env)", value=True)
    if not use_env:
        client_id     = st.text_input("Client ID",     type="password")
        client_secret = st.text_input("Client Secret", type="password")

# ══════════════════════════════════════════════════════════════════
# 5. INICIALIZA SESSION STATE  ← evita erros de chave inexistente
# ══════════════════════════════════════════════════════════════════
if "bbox" not in st.session_state:
    st.session_state["bbox"] = None

if "last_data" not in st.session_state:
    st.session_state["last_data"] = None

if "last_index" not in st.session_state:
    st.session_state["last_index"] = None

if "ts_results" not in st.session_state:
    st.session_state["ts_results"] = None

# ══════════════════════════════════════════════════════════════════
# 6. CRIAÇÃO DAS ABAS  ← obrigatório antes de qualquer "with tab_x"
# ══════════════════════════════════════════════════════════════════
tab_map, tab_analysis, tab_series, tab_help = st.tabs([
    "🗺️ Seleção de Área",
    "📊 Análise de Índices",
    "📈 Série Temporal",
    "❓ Como Usar"
])

# ══════════════════════════════════════════════════════════════════
# 7. ABA 1 — SELEÇÃO DE ÁREA
# ══════════════════════════════════════════════════════════════════
with tab_map:
    st.markdown("### Selecione a área de interesse")

    method = st.radio(
        "Como deseja definir a área?",
        options=["🖊️ Desenhar no mapa", "📐 Importar WKT", "🔢 Coordenadas manuais"],
        horizontal=True
    )
    st.markdown("---")

    if method == "🖊️ Desenhar no mapa":
        st.info("Use os ícones de retângulo ou polígono no mapa para desenhar sua área.")
        map_result = render_map(center_lat=-15.8, center_lon=-47.9, zoom=5)
        bbox = extract_bbox_from_drawing(map_result)
        if bbox:
            st.session_state["bbox"] = bbox
            area_km2 = (bbox[2]-bbox[0]) * (bbox[3]-bbox[1]) * 111**2
            st.success(f"✅ Área selecionada — {area_km2:.1f} km²")

    elif method == "📐 Importar WKT":
        geom = render_wkt_importer()
        if geom:
            render_map()

    elif method == "🔢 Coordenadas manuais":
        col1, col2 = st.columns(2)
        lon_min = col1.number_input("Lon Min (Oeste)", value=-48.0, format="%.5f")
        lat_min = col1.number_input("Lat Min (Sul)",   value=-16.0, format="%.5f")
        lon_max = col2.number_input("Lon Max (Leste)", value=-47.5, format="%.5f")
        lat_max = col2.number_input("Lat Max (Norte)", value=-15.5, format="%.5f")

        if st.button("✅ Confirmar Coordenadas", type="primary"):
            st.session_state["bbox"] = [lon_min, lat_min, lon_max, lat_max]
            st.success("✅ Coordenadas salvas!")

    if st.session_state["bbox"]:
        bbox = st.session_state["bbox"]
        with st.expander("🔍 Preview da área selecionada", expanded=True):
            display_bbox_on_map(
                bbox,
                center_lat=(bbox[1]+bbox[3])/2,
                center_lon=(bbox[0]+bbox[2])/2
            )

# ══════════════════════════════════════════════════════════════════
# 8. ABA 2 — ANÁLISE DE ÍNDICES
# ══════════════════════════════════════════════════════════════════
with tab_analysis:
    st.markdown(f"### Análise de {index_name} — {date_start} até {date_end}")

    bbox = st.session_state.get("bbox")

    if not bbox:
        st.warning("⚠️ Selecione uma área no mapa primeiro (Aba: Seleção de Área)")
    else:
        with st.expander("📍 Área Selecionada", expanded=False):
            center_lat = (bbox[1] + bbox[3]) / 2
            center_lon = (bbox[0] + bbox[2]) / 2
            display_bbox_on_map(bbox, center_lat, center_lon)

        if st.button(
            f"🚀 Executar Análise de {index_name}",
            type="primary",
            use_container_width=True
        ):
            try:
                config = get_sh_config()
                with st.spinner(f"Buscando dados Sentinel-2... ({index_name})"):
                    data = fetch_sentinel_data(
                        bbox_coords=bbox,
                        date_start=str(date_start),
                        date_end=str(date_end),
                        index_name=index_name,
                        config=config,
                        resolution=resolution
                    )
                    st.session_state["last_data"]  = data
                    st.session_state["last_index"] = index_name
                st.success("✅ Dados carregados com sucesso!")

            except Exception as e:
                st.error(f"❌ Erro ao buscar dados: {str(e)}")

        if (
            st.session_state["last_data"] is not None
            and st.session_state["last_index"] == index_name
        ):
            data = st.session_state["last_data"]
            col_img, col_stats = st.columns([3, 2])

            with col_img:
                display_rendered_image(data, index_name, bbox=bbox)
                display_legend(index_name)

            with col_stats:
                st.markdown("#### 📋 Estatísticas")
                stats = calculate_statistics(data, index_name)
                if "erro" not in stats:
                    plot_statistics_cards(stats, index_name, config=None)
                    st.markdown("---")
                    stats_df = pd.DataFrame([{
                        "Métrica": k.replace("_", " ").title(),
                        "Valor":   v
                    } for k, v in stats.items()])
                    st.dataframe(stats_df, hide_index=True, use_container_width=True)
                else:
                    st.error(stats["erro"])

# ══════════════════════════════════════════════════════════════════
# 9. ABA 3 — SÉRIE TEMPORAL
# ══════════════════════════════════════════════════════════════════
with tab_series:
    st.markdown("### 📈 Análise de Série Temporal")

    bbox = st.session_state.get("bbox")

    if not bbox:
        st.warning("⚠️ Selecione uma área no mapa primeiro.")
    elif not enable_ts:
        st.info("Ative a **Série Temporal** na barra lateral para usar esta funcionalidade.")
    else:
        dates = []
        current = date_start
        while current <= date_end:
            dates.append(str(current))
            current += timedelta(days=ts_interval)

        st.info(f"Serão consultadas {len(dates)} datas com intervalo de {ts_interval} dias")

        if st.button("📡 Gerar Série Temporal", type="primary", use_container_width=True):
            config   = get_sh_config()
            progress = st.progress(0, text="Iniciando consultas...")
            ts_results = {"dates": [], "mean": [], "min": [], "max": [], "std": []}

            for i, d in enumerate(dates):
                progress.progress((i+1)/len(dates), text=f"Consultando {d}...")
                date_end_req = (
                    datetime.strptime(d, "%Y-%m-%d") + timedelta(days=ts_interval)
                ).strftime("%Y-%m-%d")

                try:
                    data  = fetch_sentinel_data(bbox, d, date_end_req, index_name, config, resolution=20)
                    stats = calculate_statistics(data, index_name)
                    if "mean" in stats:
                        ts_results["dates"].append(d)
                        ts_results["mean"].append(stats["mean"])
                        ts_results["min"].append(stats["min"])
                        ts_results["max"].append(stats["max"])
                        ts_results["std"].append(stats["std"])
                except Exception:
                    continue

            progress.empty()
            st.session_state["ts_results"] = ts_results

        if st.session_state["ts_results"]:
            df = generate_time_series_df(st.session_state["ts_results"])
            if not df.empty:
                plot_time_series(df, index_name)
                with st.expander("📋 Tabela de Dados"):
                    st.dataframe(df, use_container_width=True)
                csv = df.to_csv(index=False).encode("utf-8")
                st.download_button(
                    "⬇️ Baixar CSV", data=csv,
                    file_name=f"{index_name}_serie_temporal.csv",
                    mime="text/csv"
                )
            else:
                st.warning("Sem dados disponíveis para o período selecionado.")

# ══════════════════════════════════════════════════════════════════
# 10. ABA 4 — AJUDA
# ══════════════════════════════════════════════════════════════════
with tab_help:
    st.markdown("""
    ### ❓ Como Usar o AgriMonitor

    **Passo a passo:**
    1. Configure as credenciais na barra lateral (ou use o arquivo `.env`)
    2. Selecione o índice mais adequado ao seu objetivo
    3. Defina o período de análise
    4. Desenhe a área no mapa, importe um WKT ou insira coordenadas manuais
    5. Execute a análise e interprete os resultados

    ---

    ### 📊 Interpretação dos Índices

    | Índice | Uso Principal            | Valor Crítico          |
    |--------|--------------------------|------------------------|
    | NDVI   | Saúde geral da vegetação | < 0.2 = Seca           |
    | NDMI   | Umidade na vegetação     | < -0.2 = Seco          |
    | NDWI   | Detecção de água         | > 0.3 = Inundado       |

    ---

    ### 🔑 Obtendo Credenciais Copernicus
    1. Acesse: dataspace.copernicus.eu
    2. Crie uma conta gratuita
    3. Acesse **User Settings → OAuth Clients**
    4. Crie um novo cliente e copie ID e Secret
    5. Cole no arquivo `.env`

    ---

    ### ⚠️ Limitações Conhecidas
    - Imagens com alta cobertura de nuvens podem retornar dados inválidos
    - Áreas muito grandes (>500 km²) podem demorar ou falhar
    - A cota gratuita tem limite mensal de processamento
    """)