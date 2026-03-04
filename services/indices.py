import numpy as np
import pandas as pd

def calculate_statistics(data, index_name):
    """Calcula estatísticas completas de um array de índice."""
    if index_name == "TRUE_COLOR":
        return {}

    index_data = data[:, :, 0]
    mask       = data[:, :, 1] > 0
    valid      = index_data[mask]

    if len(valid) == 0:
        return {"erro": "Sem pixels válidos (possível cobertura de nuvens)"}

    stats = {
        "mean":       round(float(np.mean(valid)),   4),
        "median":     round(float(np.median(valid)), 4),
        "std":        round(float(np.std(valid)),    4),
        "min":        round(float(np.min(valid)),    4),
        "max":        round(float(np.max(valid)),    4),
        "total_px":   int(np.sum(mask)),
        "pct_critico": _calc_critical_pct(index_name, valid)
    }
    return stats


def _calc_critical_pct(index_name, values):
    """Calcula % de pixels em estado crítico."""
    thresholds = {
        "NDVI": lambda v: v < 0.2,
        "NDMI": lambda v: v < -0.2,
        "NDWI": lambda v: v > 0.3,
    }
    fn = thresholds.get(index_name)
    if fn:
        return round(float(np.mean(fn(values)) * 100), 2)
    return 0.0


def generate_time_series_df(time_series_data):
    """Converte resultado da série temporal em DataFrame."""
    if not time_series_data["dates"]:
        return pd.DataFrame()

    df = pd.DataFrame({
        "Data":   pd.to_datetime(time_series_data["dates"]),
        "Média":  time_series_data["mean"],
        "Mínimo": time_series_data["min"],
        "Máximo": time_series_data["max"],
        "Desvio": time_series_data["std"]
    })
    df["Tendência"] = df["Média"].rolling(window=2, min_periods=1).mean()
    return df.sort_values("Data")