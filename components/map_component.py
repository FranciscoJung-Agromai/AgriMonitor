# components/map_component.py
import folium
import folium.plugins
import json
import re
import streamlit as st
from streamlit_folium import st_folium
from shapely import wkt
from shapely.geometry import mapping, shape
from shapely.ops import transform
import pyproj

# ══════════════════════════════════════════════════════════════════
# FUNÇÕES DE PARSING WKT
# ══════════════════════════════════════════════════════════════════

def parse_wkt(wkt_string):
    """
    Converte uma string WKT em geometria Shapely.

    Suporta:
        - POLYGON
        - MULTIPOLYGON
        - GEOMETRYCOLLECTION
        - Com ou sem SRID (ex: SRID=4326;POLYGON(...))

    Returns:
        shapely.geometry ou None se inválido
    """
    wkt_string = wkt_string.strip()

    # Remove SRID se existir (ex: SRID=4326;POLYGON(...))
    if wkt_string.upper().startswith("SRID"):
        wkt_string = wkt_string.split(";", 1)[-1].strip()

    try:
        geom = wkt.loads(wkt_string)
        return geom
    except Exception as e:
        st.error(f"❌ WKT inválido: {e}")
        return None


def validate_geometry_bounds(geom):
    """
    Valida se a geometria está dentro dos limites geográficos válidos.
    Retorna (True, None) se válido ou (False, mensagem) se inválido.
    """
    bounds = geom.bounds  # (minx, miny, maxx, maxy)

    if bounds[0] < -180 or bounds[2] > 180:
        return False, "Longitude fora do intervalo [-180, 180]. Verifique o sistema de coordenadas."
    if bounds[1] < -90 or bounds[3] > 90:
        return False, "Latitude fora do intervalo [-90, 90]. Verifique o sistema de coordenadas."
    if geom.is_empty:
        return False, "A geometria está vazia."
    if not geom.is_valid:
        return False, f"Geometria inválida: {geom.is_valid}"

    # Verifica se a área não é absurdamente grande (> 5 graus quadrados)
    area = (bounds[2] - bounds[0]) * (bounds[3] - bounds[1])
    if area > 25:
        return False, (
            f"Área muito grande ({area:.1f}°²). "
            "A API pode rejeitar. Considere reduzir a área para menos de 500 km²."
        )

    return True, None


def extract_bbox_from_geometry(geom):
    """
    Extrai bounding box [lon_min, lat_min, lon_max, lat_max] da geometria.
    """
    bounds = geom.bounds
    return [bounds[0], bounds[1], bounds[2], bounds[3]]


def geometry_to_geojson(geom):
    """Converte geometria Shapely para dict GeoJSON."""
    return mapping(geom)


def calculate_area_km2(geom):
    """
    Calcula área aproximada da geometria em km².
    Usa projeção Equal Area para maior precisão.
    """
    try:
        wgs84    = pyproj.CRS("EPSG:4326")
        eck4     = pyproj.CRS("EPSG:6933")   # World Cylindrical Equal Area
        project  = pyproj.Transformer.from_crs(wgs84, eck4, always_xy=True).transform
        geom_proj= transform(project, geom)
        return geom_proj.area / 1_000_000     # m² → km²
    except Exception:
        # Fallback: estimativa simples por graus
        bounds = geom.bounds
        return (bounds[2] - bounds[0]) * (bounds[3] - bounds[1]) * 111**2


# ══════════════════════════════════════════════════════════════════
# COMPONENTE WKT NO STREAMLIT
# ══════════════════════════════════════════════════════════════════

def render_wkt_importer():
    """
    Renderiza o painel de importação WKT e retorna a geometria
    Shapely se válida, ou None caso contrário.
    """
    st.markdown("#### 📐 Importar Polígono via WKT")

    # Exemplos rápidos
    with st.expander("📋 Ver exemplos de WKT válidos"):
        st.code(
            "POLYGON ((-48.5 -15.8, -48.0 -15.8, -48.0 -15.3, -48.5 -15.3, -48.5 -15.8))",
            language="text"
        )
        st.code(
            "MULTIPOLYGON (((-48.5 -15.8, -48.0 -15.8, -48.0 -15.3, -48.5 -15.3, -48.5 -15.8)))",
            language="text"
        )
        st.code(
            "SRID=4326;POLYGON ((-47.0 -16.0, -46.5 -16.0, -46.5 -15.5, -47.0 -15.5, -47.0 -16.0))",
            language="text"
        )
        st.info("⚠️ As coordenadas devem estar em **WGS84 (EPSG:4326)** — longitude primeiro, latitude depois.")

    # Input do WKT
    wkt_input = st.text_area(
        label       = "Cole seu WKT aqui:",
        placeholder = "POLYGON ((-48.5 -15.8, -48.0 -15.8, -48.0 -15.3, -48.5 -15.3, -48.5 -15.8))",
        height      = 120,
        key         = "wkt_input"
    )

    col_btn1, col_btn2 = st.columns([1, 1])

    geom = None

    with col_btn1:
        if st.button("✅ Validar e Importar WKT", use_container_width=True, type="primary"):
            if not wkt_input.strip():
                st.warning("⚠️ Cole um WKT antes de importar.")
            else:
                geom = parse_wkt(wkt_input)

                if geom:
                    valid, msg = validate_geometry_bounds(geom)

                    if not valid:
                        st.error(f"❌ {msg}")
                        geom = None
                    else:
                        bbox     = extract_bbox_from_geometry(geom)
                        area_km2 = calculate_area_km2(geom)
                        geojson  = geometry_to_geojson(geom)

                        # Salva no session_state
                        st.session_state["bbox"]          = bbox
                        st.session_state["wkt_geom"]      = geom
                        st.session_state["wkt_geojson"]   = geojson
                        st.session_state["wkt_area_km2"]  = area_km2
                        st.session_state["wkt_raw"]       = wkt_input.strip()

                        st.success("✅ Geometria importada com sucesso!")

    with col_btn2:
        if st.button("🗑️ Limpar WKT", use_container_width=True):
            for key in ["wkt_geom", "wkt_geojson", "wkt_area_km2", "wkt_raw", "bbox"]:
                st.session_state.pop(key, None)
            st.rerun()

    # Exibe detalhes se geometria já estiver carregada
    if "wkt_geom" in st.session_state:
        geom     = st.session_state["wkt_geom"]
        bbox     = st.session_state["bbox"]
        area_km2 = st.session_state.get("wkt_area_km2", 0)

        st.markdown("---")
        st.markdown("**📊 Informações da Geometria Importada:**")

        col1, col2, col3 = st.columns(3)
        col1.metric("Tipo",        geom.geom_type)
        col2.metric("Área",        f"{area_km2:.2f} km²")
        col3.metric("Vértices",    _count_vertices(geom))

        st.markdown("**Bounding Box:**")
        col_a, col_b, col_c, col_d = st.columns(4)
        col_a.metric("Lon Min", f"{bbox[0]:.5f}")
        col_b.metric("Lat Min", f"{bbox[1]:.5f}")
        col_c.metric("Lon Max", f"{bbox[2]:.5f}")
        col_d.metric("Lat Max", f"{bbox[3]:.5f}")

        # Alerta de área grande
        if area_km2 > 500:
            st.warning(
                f"⚠️ Área de {area_km2:.0f} km² pode ser grande demais para a API. "
                "Considere reduzir ou aumentar a resolução para 60m."
            )

    return st.session_state.get("wkt_geom")


def _count_vertices(geom):
    """Conta o número total de vértices na geometria."""
    try:
        if geom.geom_type == "Polygon":
            return sum(len(ring.coords) for ring in [geom.exterior] + list(geom.interiors))
        elif geom.geom_type == "MultiPolygon":
            total = 0
            for poly in geom.geoms:
                total += sum(len(ring.coords) for ring in [poly.exterior] + list(poly.interiors))
            return total
        return len(list(geom.coords))
    except Exception:
        return "N/A"


# ══════════════════════════════════════════════════════════════════
# MAPA COM SUPORTE A WKT
# ══════════════════════════════════════════════════════════════════

def render_map(center_lat=-15.0, center_lon=-50.0, zoom=5):
    """
    Renderiza mapa interativo com suporte a desenho de polígonos.
    Se houver geometria WKT no session_state, exibe automaticamente.
    """
    # Define centro baseado na geometria WKT se existir
    if "wkt_geom" in st.session_state:
        bbox       = st.session_state["bbox"]
        center_lat = (bbox[1] + bbox[3]) / 2
        center_lon = (bbox[0] + bbox[2]) / 2
        zoom       = _estimate_zoom(bbox)

    m = folium.Map(
        location   = [center_lat, center_lon],
        zoom_start = zoom,
        tiles      = "CartoDB positron"
    )

    # Camadas alternativas
    folium.TileLayer(
        tiles   = "https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}",
        attr    = "Google Satellite",
        name    = "Satélite Google",
        overlay = False,
        control = True
    ).add_to(m)
    folium.TileLayer("OpenStreetMap", name="OpenStreetMap").add_to(m)

    # Exibe geometria WKT no mapa se existir
    if "wkt_geojson" in st.session_state:
        geojson = st.session_state["wkt_geojson"]
        area_km2= st.session_state.get("wkt_area_km2", 0)

        folium.GeoJson(
            data      = geojson,
            name      = "Área WKT",
            style_function=lambda _: {
                "fillColor":   "#FF4B4B",
                "color":       "#FF4B4B",
                "weight":      3,
                "fillOpacity": 0.25
            },
            tooltip   = folium.GeoJsonTooltip(
                fields  = [],
                aliases = [],
                sticky  = True,
                labels  = False
            ),
            popup     = folium.Popup(
                f"<b>Área Importada via WKT</b><br>Área: {area_km2:.2f} km²",
                max_width=250
            )
        ).add_to(m)

    # Plugin de desenho (ainda disponível para ajustes manuais)
    folium.plugins.Draw(
        export       = True,
        draw_options = {
            "polyline":     False,
            "polygon":      True,
            "circle":       False,
            "marker":       False,
            "circlemarker": False,
            "rectangle":    True
        },
        edit_options={"edit": True}
    ).add_to(m)

    folium.LayerControl().add_to(m)

    result = st_folium(m, width="100%", height=500, returned_objects=["all_drawings"])
    return result


def _estimate_zoom(bbox):
    """Estima o nível de zoom ideal para o bounding box."""
    delta = max(bbox[2] - bbox[0], bbox[3] - bbox[1])
    if delta > 10:  return 5
    if delta > 5:   return 6
    if delta > 2:   return 8
    if delta > 1:   return 9
    if delta > 0.5: return 11
    return 13


def extract_bbox_from_drawing(drawing_result):
    """Extrai bounding box do desenho manual no mapa."""
    if not drawing_result or not drawing_result.get("all_drawings"):
        return None

    drawings = drawing_result["all_drawings"]
    if not drawings:
        return None

    last     = drawings[-1]
    geometry = last.get("geometry", {})
    geo_type = geometry.get("type", "")
    coords   = geometry.get("coordinates", [])

    lons, lats = [], []

    if geo_type == "Polygon":
        for ring in coords:
            for lon, lat in ring:
                lons.append(lon)
                lats.append(lat)

    if lons and lats:
        return [min(lons), min(lats), max(lons), max(lats)]

    return None


def display_bbox_on_map(bbox, center_lat, center_lon):
    """Exibe o bounding box selecionado no mapa de preview."""
    m = folium.Map(location=[center_lat, center_lon], zoom_start=10)

    folium.Rectangle(
        bounds       = [[bbox[1], bbox[0]], [bbox[3], bbox[2]]],
        color        = "#FF4B4B",
        fill         = True,
        fill_opacity = 0.2,
        weight       = 3,
        popup        = f"BBox: [{bbox[0]:.4f}, {bbox[1]:.4f}, {bbox[2]:.4f}, {bbox[3]:.4f}]"
    ).add_to(m)

    # Se houver geometria WKT, exibe também
    if "wkt_geojson" in st.session_state:
        folium.GeoJson(
            data           = st.session_state["wkt_geojson"],
            name           = "Polígono WKT",
            style_function = lambda _: {
                "fillColor":   "#4B9BFF",
                "color":       "#4B9BFF",
                "weight":      2,
                "fillOpacity": 0.3
            }
        ).add_to(m)

    st_folium(m, width="100%", height=300)