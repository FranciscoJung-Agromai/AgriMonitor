import plotly.graph_objects as go
import plotly.express as px
import numpy as np
import streamlit as st

def plot_index_heatmap(data, index_name, color_range=(-1, 1)):
    """Gera heatmap do índice espectral."""
    if index_name == "TRUE_COLOR":
        st.image(data, caption="Imagem True Color", use_column_width=True)
        return

    index_data = data[:, :, 0]
    mask       = data[:, :, 1] > 0 if data.shape[2] > 1 else np.ones_like(index_data, dtype=bool)
    display    = np.where(mask, index_data, np.nan)

    colorscales = {
        "NDVI": "RdYlGn",
        "NDMI": "RdBu",
        "NDWI": "Blues_r"
    }

    fig = go.Figure(data=go.Heatmap(
        z          = display,
        colorscale = colorscales.get(index_name, "RdYlGn"),
        zmin       = color_range[0],
        zmax       = color_range[1],
        colorbar   = dict(title=index_name),
        hoverongaps= False
    ))

    fig.update_layout(
        title  = f"Mapa de {index_name}",
        height = 450,
        margin = dict(l=0, r=0, t=40, b=0),
        xaxis  = dict(showticklabels=False),
        yaxis  = dict(showticklabels=False)
    )
    st.plotly_chart(fig, use_container_width=True)


def plot_time_series(df, index_name):
    """Gera gráfico de série temporal com bandas de confiança."""
    if df.empty:
        st.warning("Sem dados para a série temporal.")
        return

    fig = go.Figure()

    # Banda de min/max
    fig.add_trace(go.Scatter(
        x    = list(df["Data"]) + list(df["Data"][::-1]),
        y    = list(df["Máximo"]) + list(df["Mínimo"][::-1]),
        fill = "toself",
        fillcolor = "rgba(99,110,250,0.15)",
        line = dict(color="rgba(255,255,255,0)"),
        name = "Intervalo Min/Max"
    ))

    # Linha da média
    fig.add_trace(go.Scatter(
        x    = df["Data"],
        y    = df["Média"],
        mode = "lines+markers",
        name = f"{index_name} Médio",
        line = dict(color="#636EFA", width=2.5),
        marker=dict(size=8)
    ))

    # Linha de tendência
    fig.add_trace(go.Scatter(
        x    = df["Data"],
        y    = df["Tendência"],
        mode = "lines",
        name = "Tendência",
        line = dict(color="#FF6B6B", width=2, dash="dot")
    ))

    # Linhas de threshold
    thresholds = {
        "NDVI": [(0.2, "Limite Seca",     "red"),   (0.5, "Saudável", "green")],
        "NDMI": [(-0.2,"Limite Seca",     "red"),   (0.2, "Úmido",    "blue")],
        "NDWI": [(0.3, "Limite Inundação","blue"),  (0.0, "Normal",   "green")]
    }

    for val, label, color in thresholds.get(index_name, []):
        fig.add_hline(
            y           = val,
            line_dash   = "dash",
            line_color  = color,
            annotation_text=label,
            annotation_position="right"
        )

    fig.update_layout(
        title      = f"Série Temporal — {index_name}",
        xaxis_title= "Data",
        yaxis_title= index_name,
        height     = 400,
        hovermode  = "x unified",
        legend     = dict(orientation="h", y=-0.2)
    )
    st.plotly_chart(fig, use_container_width=True)


def plot_statistics_cards(stats, index_name, config):
    """Exibe cards com as estatísticas principais."""
    from services.copernicus_api import classify_risk

    label, color = classify_risk(index_name, stats.get("mean", 0))

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("📊 Média",          f"{stats.get('mean',  'N/A'):.3f}")
    col2.metric("📉 Mínimo",         f"{stats.get('min',   'N/A'):.3f}")
    col3.metric("📈 Máximo",         f"{stats.get('max',   'N/A'):.3f}")
    col4.metric("⚠️ Área Crítica",   f"{stats.get('pct_critico', 0)}%")

    st.markdown(f"""
    <div style='background:{color}22; border-left:4px solid {color};
                padding:12px; border-radius:6px; margin-top:10px;'>
        <b>Status da Área:</b> {label}
    </div>
    """, unsafe_allow_html=True)