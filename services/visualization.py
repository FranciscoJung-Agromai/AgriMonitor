import numpy as np
import matplotlib
matplotlib.use("Agg")  # Backend sem interface gráfica (compatível com Streamlit)
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
from matplotlib.patches import Patch
from matplotlib.colorbar import ColorbarBase
import matplotlib.cm as cm
from PIL import Image
import io
import streamlit as st

# ══════════════════════════════════════════════════════════════════
# PALETAS E CONFIGURAÇÕES VISUAIS POR ÍNDICE
# ══════════════════════════════════════════════════════════════════

INDEX_CONFIG = {
    "NDVI": {
        "cmap":   "RdYlGn",
        "vmin":   -1.0,
        "vmax":    1.0,
        "label":  "NDVI — Saúde da Vegetação",
        "unit":   "Valor do Índice",
        "thresholds": [
            (-1.0, -0.1, "#d73027", "Seca Severa / Solo Exposto"),
            (-0.1,  0.2, "#fc8d59", "Vegetação Esparsa / Estresse"),
            ( 0.2,  0.5, "#fee08b", "Vegetação Moderada"),
            ( 0.5,  0.8, "#91cf60", "Vegetação Saudável"),
            ( 0.8,  1.0, "#1a9850", "Vegetação Densa"),
        ]
    },
    "NDMI": {
        "cmap":   "RdBu",
        "vmin":   -1.0,
        "vmax":    1.0,
        "label":  "NDMI — Umidade na Vegetação",
        "unit":   "Valor do Índice",
        "thresholds": [
            (-1.0, -0.3, "#d73027", "Seca Severa"),
            (-0.3, -0.1, "#fc8d59", "Seca Moderada"),
            (-0.1,  0.2, "#fee08b", "Normal"),
            ( 0.2,  0.4, "#74add1", "Úmido"),
            ( 0.4,  1.0, "#313695", "Saturado / Encharcado"),
        ]
    },
    "NDWI": {
        "cmap":   "Blues_r",
        "vmin":   -1.0,
        "vmax":    1.0,
        "label":  "NDWI — Detecção de Água",
        "unit":   "Valor do Índice",
        "thresholds": [
            (-1.0,  0.0, "#a6611a", "Solo Seco"),
            ( 0.0,  0.2, "#dfc27d", "Umidade Baixa"),
            ( 0.2,  0.4, "#80cdc1", "Encharcado"),
            ( 0.4,  1.0, "#018571", "Inundação / Água Aberta"),
        ]
    },
    "TRUE_COLOR": {
        "cmap":   None,
        "vmin":   0.0,
        "vmax":   1.0,
        "label":  "True Color — RGB Natural",
        "unit":   "",
        "thresholds": []
    }
}


# ══════════════════════════════════════════════════════════════════
# FUNÇÕES DE PROCESSAMENTO DE IMAGEM
# ══════════════════════════════════════════════════════════════════

def normalize_array(array, vmin=None, vmax=None):
    """
    Normaliza um array para o intervalo [0, 1].
    Remove NaNs e aplica clipping nos extremos.
    """
    arr = np.copy(array).astype(np.float32)
    arr = np.nan_to_num(arr, nan=0.0, posinf=1.0, neginf=-1.0)

    vmin = vmin if vmin is not None else float(np.nanmin(arr))
    vmax = vmax if vmax is not None else float(np.nanmax(arr))

    if vmax == vmin:
        return np.zeros_like(arr)

    arr = np.clip(arr, vmin, vmax)
    return (arr - vmin) / (vmax - vmin)


def apply_colormap(normalized_array, cmap_name):
    """
    Aplica um colormap matplotlib a um array normalizado.

    Returns:
        numpy array RGBA (H, W, 4) com valores uint8
    """
    cmap    = plt.get_cmap(cmap_name)
    colored = cmap(normalized_array)                    # RGBA float [0,1]
    return (colored * 255).astype(np.uint8)


def apply_mask(rgba_array, mask):
    """
    Aplica máscara de pixels válidos.
    Pixels inválidos ficam transparentes.

    Args:
        rgba_array : numpy array (H, W, 4)
        mask       : numpy array booleano (H, W)

    Returns:
        numpy array RGBA com transparência nos inválidos
    """
    result = rgba_array.copy()
    result[~mask, 3] = 0   # Canal alpha = 0 onde máscara é False
    return result


def render_index_image(data, index_name):
    """
    Converte os dados brutos do Sentinel em imagem colorida.

    Args:
        data       : numpy array retornado pelo SentinelHub
        index_name : 'NDVI' | 'NDMI' | 'NDWI' | 'TRUE_COLOR'

    Returns:
        PIL.Image pronta para exibição
    """
    config = INDEX_CONFIG.get(index_name, INDEX_CONFIG["NDVI"])

    # ── True Color: processamento direto RGB ──────────────────────
    if index_name == "TRUE_COLOR":
        rgb = np.clip(data[:, :, :3], 0, 1)
        img = (rgb * 255).astype(np.uint8)
        return Image.fromarray(img, mode="RGB")

    # ── Índices escalares ─────────────────────────────────────────
    index_data = data[:, :, 0].astype(np.float32)
    mask       = data[:, :, 1] > 0 if data.shape[2] > 1 else np.ones(data.shape[:2], dtype=bool)

    # Substitui inválidos por NaN
    index_data[~mask] = np.nan

    # Normaliza para [0, 1] dentro do range configurado
    normalized = normalize_array(
        index_data,
        vmin=config["vmin"],
        vmax=config["vmax"]
    )

    # Aplica colormap
    rgba = apply_colormap(normalized, config["cmap"])

    # Máscara de transparência
    rgba = apply_mask(rgba, mask)

    return Image.fromarray(rgba, mode="RGBA")


# ══════════════════════════════════════════════════════════════════
# GERAÇÃO DE FIGURAS MATPLOTLIB PARA EXPORTAÇÃO
# ══════════════════════════════════════════════════════════════════

def build_index_figure(data, index_name, title=None, bbox=None):
    """
    Gera uma figura Matplotlib completa com:
    - Imagem do índice com colormap
    - Colorbar lateral com legenda
    - Linhas de threshold
    - Metadados no rodapé

    Args:
        data       : numpy array do Sentinel
        index_name : nome do índice
        title      : título personalizado (opcional)
        bbox       : [lon_min, lat_min, lon_max, lat_max] (opcional)

    Returns:
        matplotlib.figure.Figure
    """
    config = INDEX_CONFIG.get(index_name, INDEX_CONFIG["NDVI"])

    fig, axes = plt.subplots(
        1, 2,
        figsize      = (14, 7),
        gridspec_kw  = {"width_ratios": [10, 1]},
        facecolor    = "#1a1a2e"
    )

    ax_img, ax_cb = axes
    ax_img.set_facecolor("#1a1a2e")
    ax_cb.set_facecolor("#1a1a2e")

    # ── Imagem do índice ─────────────────────────────────────────
    if index_name == "TRUE_COLOR":
        rgb = np.clip(data[:, :, :3], 0, 1)
        ax_img.imshow(rgb, origin="upper")
    else:
        index_data       = data[:, :, 0].astype(np.float32)
        mask             = data[:, :, 1] > 0 if data.shape[2] > 1 else np.ones(data.shape[:2], dtype=bool)
        index_data[~mask]= np.nan

        im = ax_img.imshow(
            index_data,
            cmap   = config["cmap"],
            vmin   = config["vmin"],
            vmax   = config["vmax"],
            origin = "upper",
            aspect = "auto"
        )

        # ── Colorbar ─────────────────────────────────────────────
        norm = mcolors.Normalize(vmin=config["vmin"], vmax=config["vmax"])
        cb   = ColorbarBase(
            ax_cb,
            cmap       = plt.get_cmap(config["cmap"]),
            norm       = norm,
            orientation= "vertical"
        )
        cb.set_label(config["unit"], color="white", fontsize=10)
        cb.ax.yaxis.set_tick_params(color="white")
        plt.setp(cb.ax.yaxis.get_ticklabels(), color="white")

        # Linhas de threshold na colorbar
        for tmin, tmax, color, label in config["thresholds"]:
            cb.ax.axhline(
                y          = (tmin - config["vmin"]) / (config["vmax"] - config["vmin"]),
                color      = "white",
                linewidth  = 0.8,
                linestyle  = "--",
                alpha      = 0.6
            )

    # ── Estilo dos eixos ─────────────────────────────────────────
    ax_img.set_title(
        title or config["label"],
        color    = "white",
        fontsize = 14,
        pad      = 12,
        fontweight="bold"
    )
    ax_img.tick_params(colors="white")
    for spine in ax_img.spines.values():
        spine.set_edgecolor("#444")

    # ── Legenda de classes ────────────────────────────────────────
    if config["thresholds"]:
        legend_patches = [
            Patch(facecolor=color, label=f"{tmin:.1f} → {tmax:.1f}  {label}")
            for tmin, tmax, color, label in config["thresholds"]
        ]
        ax_img.legend(
            handles         = legend_patches,
            loc             = "lower left",
            fontsize        = 8,
            facecolor       = "#22223b",
            edgecolor       = "#444",
            labelcolor      = "white",
            framealpha      = 0.85,
            title           = "Classes",
            title_fontsize  = 9
        )

    # ── Rodapé com metadados ──────────────────────────────────────
    footer_text = f"Fonte: Sentinel-2 L2A via Copernicus Data Space"
    if bbox:
        footer_text += f"  |  BBox: [{bbox[0]:.3f}, {bbox[1]:.3f}, {bbox[2]:.3f}, {bbox[3]:.3f}]"

    fig.text(
        0.5, 0.01,
        footer_text,
        ha        = "center",
        color     = "#aaaaaa",
        fontsize  = 8
    )

    plt.tight_layout(rect=[0, 0.03, 1, 1])
    return fig


def build_comparison_figure(data_dict, bbox=None):
    """
    Gera uma figura com múltiplos índices lado a lado para comparação.

    Args:
        data_dict : { 'NDVI': array, 'NDMI': array, 'NDWI': array }
        bbox      : coordenadas da área (opcional)

    Returns:
        matplotlib.figure.Figure
    """
    indices = [k for k in data_dict if k != "TRUE_COLOR"]
    n       = len(indices)

    if n == 0:
        return None

    fig, axes = plt.subplots(
        1, n,
        figsize    = (6 * n, 6),
        facecolor  = "#1a1a2e"
    )

    if n == 1:
        axes = [axes]

    for ax, index_name in zip(axes, indices):
        config = INDEX_CONFIG[index_name]
        data   = data_dict[index_name]

        index_data       = data[:, :, 0].astype(np.float32)
        mask             = data[:, :, 1] > 0 if data.shape[2] > 1 else np.ones(data.shape[:2], dtype=bool)
        index_data[~mask]= np.nan

        im = ax.imshow(
            index_data,
            cmap   = config["cmap"],
            vmin   = config["vmin"],
            vmax   = config["vmax"],
            origin = "upper",
            aspect = "auto"
        )

        plt.colorbar(im, ax=ax, fraction=0.046, pad=0.04).ax.yaxis.set_tick_params(color="white")
        ax.set_title(config["label"], color="white", fontsize=11, fontweight="bold")
        ax.set_facecolor("#1a1a2e")
        ax.tick_params(colors="white")
        for spine in ax.spines.values():
            spine.set_edgecolor("#555")

    fig.suptitle(
        "Comparativo de Índices Espectrais — Sentinel-2",
        color     = "white",
        fontsize  = 15,
        fontweight= "bold",
        y         = 1.02
    )
    plt.tight_layout()
    return fig


# ══════════════════════════════════════════════════════════════════
# EXPORTAÇÃO
# ══════════════════════════════════════════════════════════════════

def figure_to_bytes(fig, dpi=150, fmt="PNG"):
    """
    Converte uma figura Matplotlib em bytes para download.

    Returns:
        bytes
    """
    buf = io.BytesIO()
    fig.savefig(buf, format=fmt, dpi=dpi, bbox_inches="tight", facecolor=fig.get_facecolor())
    buf.seek(0)
    plt.close(fig)
    return buf.getvalue()


def pil_to_bytes(pil_image, fmt="PNG"):
    """Converte PIL Image em bytes."""
    buf = io.BytesIO()
    pil_image.save(buf, format=fmt)
    buf.seek(0)
    return buf.getvalue()


# ══════════════════════════════════════════════════════════════════
# COMPONENTES STREAMLIT
# ══════════════════════════════════════════════════════════════════

def display_rendered_image(data, index_name, bbox=None):
    """
    Exibe a imagem renderizada no Streamlit com opção de download.

    Args:
        data       : numpy array do Sentinel
        index_name : nome do índice
        bbox       : coordenadas para o rodapé
    """
    config = INDEX_CONFIG.get(index_name, INDEX_CONFIG["NDVI"])

    # Gera imagem PIL para preview rápido
    pil_img = render_index_image(data, index_name)
    st.image(pil_img, caption=config["label"], use_column_width=True)

    # Gera figura completa para download
    col1, col2 = st.columns(2)

    with col1:
        fig       = build_index_figure(data, index_name, bbox=bbox)
        fig_bytes = figure_to_bytes(fig, dpi=200)
        st.download_button(
            label     = "⬇️ Baixar Mapa (PNG)",
            data      = fig_bytes,
            file_name = f"{index_name}_mapa.png",
            mime      = "image/png",
            use_container_width=True
        )

    with col2:
        img_bytes = pil_to_bytes(pil_img)
        st.download_button(
            label     = "⬇️ Baixar Imagem Raw",
            data      = img_bytes,
            file_name = f"{index_name}_raw.png",
            mime      = "image/png",
            use_container_width=True
        )


def display_legend(index_name):
    """
    Exibe a legenda de classes do índice no Streamlit.
    """
    config = INDEX_CONFIG.get(index_name)
    if not config or not config["thresholds"]:
        return

    st.markdown(f"**Legenda — {config['label']}**")

    for tmin, tmax, color, label in config["thresholds"]:
        st.markdown(f"""
        <div style="display:flex; align-items:center; margin:4px 0;">
            <div style="
                width:18px; height:18px; background:{color};
                border-radius:3px; margin-right:10px; flex-shrink:0;
                border:1px solid #555;">
            </div>
            <span style="color:#ddd; font-size:0.88rem;">
                <b>{tmin:.1f} → {tmax:.1f}</b> &nbsp; {label}
            </span>
        </div>
        """, unsafe_allow_html=True)


def display_comparison(data_dict, bbox=None):
    """
    Exibe figura de comparação de múltiplos índices com download.

    Args:
        data_dict : { 'NDVI': array, 'NDMI': array, ... }
    """
    fig = build_comparison_figure(data_dict, bbox=bbox)
    if fig is None:
        st.warning("Sem dados suficientes para comparação.")
        return

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight", facecolor="#1a1a2e")
    buf.seek(0)

    st.image(buf, caption="Comparativo de Índices", use_column_width=True)

    buf.seek(0)
    st.download_button(
        label     = "⬇️ Baixar Comparativo (PNG)",
        data      = buf.getvalue(),
        file_name = "comparativo_indices.png",
        mime      = "image/png",
        use_container_width=True
    )
    plt.close(fig)