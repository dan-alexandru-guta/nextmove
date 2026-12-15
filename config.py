"""
Configurarea proiectului.

Tokenul Recombee si celelalte date confidentiale NU se scriu in cod.
Ele se citesc din fisierul `.env` (care este in .gitignore si nu ajunge pe GitHub).
Pornind de la `.env.example`, creati propriul `.env` si completati valorile.

Orice script sau modul care are nevoie de Recombee apeleaza `get_client()`.
"""
import os
from pathlib import Path

from dotenv import load_dotenv
from recombee_api_client.api_client import RecombeeClient, Region

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# Fisiere de date
RAW_DATASET = BASE_DIR / "data" / "BGG_Data_Set.csv"
GAMES_CSV = BASE_DIR / "data" / "games.csv"  # dataset-ul redus, generat de reduce_dataset.py

# Limita de item-uri a planului gratuit Recombee
ITEM_LIMIT = 15000

FLASK_SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "schimba-ma-in-env")

_REGIONS = {
    "eu-west": Region.EU_WEST,
    "us-west": Region.US_WEST,
    "ap-se": Region.AP_SE,
    "ca-east": Region.CA_EAST,
}


def get_client() -> RecombeeClient:
    """Creeaza clientul Recombee folosind datele din .env."""
    db_id = os.getenv("RECOMBEE_DB_ID")
    token = os.getenv("RECOMBEE_PRIVATE_TOKEN")
    region = os.getenv("RECOMBEE_REGION", "eu-west").lower()

    if not db_id or not token:
        raise RuntimeError(
            "Lipsesc RECOMBEE_DB_ID sau RECOMBEE_PRIVATE_TOKEN. "
            "Copiati .env.example in .env si completati valorile."
        )
    if region not in _REGIONS:
        raise RuntimeError(f"Regiune necunoscuta '{region}'. Valori posibile: {list(_REGIONS)}")

    return RecombeeClient(db_id, token, region=_REGIONS[region])
