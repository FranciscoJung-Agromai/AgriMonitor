import os
from dotenv import load_dotenv
from sentinelhub import SHConfig

load_dotenv()

def get_sh_config():
    """Configura credenciais do Sentinel Hub"""
    config = SHConfig()
    config.sh_client_id     = os.getenv("COPERNICUS_CLIENT_ID")
    config.sh_client_secret = os.getenv("COPERNICUS_CLIENT_SECRET")
    config.sh_base_url      = "https://sh.dataspace.copernicus.eu"
    config.sh_token_url     = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
    return config

# Paletas de cores para cada índice
COLOR_PALETTES = {
    "NDVI": {
        "colorscale": "RdYlGn",
        "range":      [-1, 1],
        "thresholds": {
            "seca_severa":    (-1.0, -0.1),
            "seca_moderada":  (-0.1,  0.2),
            "normal":         ( 0.2,  0.5),
            "saudavel":       ( 0.5,  0.8),
            "muito_saudavel": ( 0.8,  1.0)
        }
    },
    "NDMI": {
        "colorscale": "RdBu",
        "range":      [-1, 1],
        "thresholds": {
            "seca_severa":   (-1.0, -0.3),
            "seca_moderada": (-0.3, -0.1),
            "normal":        (-0.1,  0.2),
            "umido":         ( 0.2,  0.4),
            "saturado":      ( 0.4,  1.0)
        }
    },
    "NDWI": {
        "colorscale": "Blues",
        "range":      [-1, 1],
        "thresholds": {
            "solo_seco":    (-1.0,  0.0),
            "normal":       ( 0.0,  0.2),
            "encharcado":   ( 0.2,  0.4),
            "inundacao":    ( 0.4,  1.0)
        }
    }
}