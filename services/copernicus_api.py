import numpy as np
from datetime import datetime, timedelta
from sentinelhub import (
    SentinelHubRequest, DataCollection, MimeType,
    CRS, BBox, SHConfig, bbox_to_dimensions
)

# ── Scripts Evalscript por índice ──────────────────────────────────────────────

EVALSCRIPTS = {
    "NDVI": """
        //VERSION=3
        function setup() {
            return { input: ["B04","B08","dataMask"], output: { bands: 2, sampleType: "FLOAT32" } };
        }
        function evaluatePixel(s) {
            let ndvi = (s.B08 - s.B04) / (s.B08 + s.B04 + 1e-10);
            return [ndvi, s.dataMask];
        }
    """,
    "NDMI": """
        //VERSION=3
        function setup() {
            return { input: ["B08","B11","dataMask"], output: { bands: 2, sampleType: "FLOAT32" } };
        }
        function evaluatePixel(s) {
            let ndmi = (s.B08 - s.B11) / (s.B08 + s.B11 + 1e-10);
            return [ndmi, s.dataMask];
        }
    """,
    "NDWI": """
        //VERSION=3
        function setup() {
            return { input: ["B03","B08","dataMask"], output: { bands: 2, sampleType: "FLOAT32" } };
        }
        function evaluatePixel(s) {
            let ndwi = (s.B03 - s.B08) / (s.B03 + s.B08 + 1e-10);
            return [ndwi, s.dataMask];
        }
    """,
    "TRUE_COLOR": """
        //VERSION=3
        function setup() {
            return { input: ["B02","B03","B04"], output: { bands: 3 } };
        }
        function evaluatePixel(s) {
            return [3.5*s.B04, 3.5*s.B03, 3.5*s.B02];
        }
    """
}

# ── Funções principais ─────────────────────────────────────────────────────────

def fetch_sentinel_data(bbox_coords, date_start, date_end, index_name, config, resolution=10):
    """
    Busca dados do Sentinel-2 para um índice específico.

    Args:
        bbox_coords : [lon_min, lat_min, lon_max, lat_max]
        date_start  : 'YYYY-MM-DD'
        date_end    : 'YYYY-MM-DD'
        index_name  : 'NDVI' | 'NDMI' | 'NDWI' | 'TRUE_COLOR'
        config      : SHConfig
        resolution  : Resolução em metros (padrão 10m)

    Returns:
        numpy array com os dados do índice
    """
    bbox    = BBox(bbox=bbox_coords, crs=CRS.WGS84)
    size    = bbox_to_dimensions(bbox, resolution=resolution)
    script  = EVALSCRIPTS[index_name]

    request = SentinelHubRequest(
        evalscript    = script,
        input_data    = [
            SentinelHubRequest.input_data(
                data_collection = DataCollection.SENTINEL2_L2A.define_from(
                    "s2l2a",
                    service_url="https://sh.dataspace.copernicus.eu"
                ),
                time_interval   = (date_start, date_end),
                mosaicking_order= "leastCC"   # Menor cobertura de nuvem
            )
        ],
        responses     = [SentinelHubRequest.output_response("default", MimeType.TIFF)],
        bbox          = bbox,
        size          = size,
        config        = config
    )

    data = request.get_data()[0]
    return data


def fetch_time_series(bbox_coords, dates, index_name, config):
    """
    Busca série temporal de um índice para múltiplas datas.

    Returns:
        dict com { 'dates': [...], 'mean': [...], 'min': [...], 'max': [...] }
    """
    results = {"dates": [], "mean": [], "min": [], "max": [], "std": []}

    for date in dates:
        try:
            date_end = (
                datetime.strptime(date, "%Y-%m-%d") + timedelta(days=5)
            ).strftime("%Y-%m-%d")

            data = fetch_sentinel_data(
                bbox_coords, date, date_end, index_name, config, resolution=20
            )

            # Extrai canal do índice e remove pixels inválidos
            if index_name != "TRUE_COLOR":
                index_data = data[:, :, 0]
                mask       = data[:, :, 1] > 0
                valid      = index_data[mask]

                if len(valid) > 0:
                    results["dates"].append(date)
                    results["mean"].append(float(np.mean(valid)))
                    results["min"].append(float(np.min(valid)))
                    results["max"].append(float(np.max(valid)))
                    results["std"].append(float(np.std(valid)))

        except Exception as e:
            print(f"Erro na data {date}: {e}")
            continue

    return results


def classify_risk(index_name, mean_value):
    """Classifica o nível de risco com base no valor médio do índice."""
    rules = {
        "NDVI": [
            (0.5,  "🟢 Saudável",        "green"),
            (0.3,  "🟡 Atenção",         "orange"),
            (0.1,  "🟠 Estresse Leve",   "darkorange"),
            (-999, "🔴 Seca / Crítico",  "red"),
        ],
        "NDMI": [
            (0.2,  "🟢 Úmido",           "blue"),
            (0.0,  "🟡 Normal",          "green"),
            (-0.2, "🟠 Seco",            "orange"),
            (-999, "🔴 Seca Severa",     "red"),
        ],
        "NDWI": [
            (0.4,  "🔵 Inundação",       "darkblue"),
            (0.2,  "🟡 Encharcado",      "blue"),
            (0.0,  "🟢 Normal",          "green"),
            (-999, "🟤 Solo Seco",       "brown"),
        ]
    }

    for threshold, label, color in rules.get(index_name, []):
        if mean_value >= threshold:
            return label, color

    return "⚪ Sem dados", "gray"