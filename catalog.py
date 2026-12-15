"""
Catalogul de jocuri: citirea dataset-ului redus si datele folosite de recomandari.

- `GAMES`: DataFrame cu un rand per joc (index = id-ul jocului, ca string, la fel ca in Recombee)
- vectorii de continut (mecanici + domenii + complexitate) pentru similaritatea cosinus
- scorul de popularitate (media bayesiana a rating-ului)
"""
import numpy as np
import pandas as pd

from config import GAMES_CSV

BAYES_M = 200  # cate voturi "virtuale" trage scorul spre media generala


def _split(value):
    return [x.strip() for x in str(value).split(",") if x.strip()] if isinstance(value, str) else []


def load_games(path=GAMES_CSV):
    df = pd.read_csv(path)
    df = df.rename(columns={
        "ID": "id", "Name": "name", "Year Published": "year", "Min Players": "min_players",
        "Max Players": "max_players", "Play Time": "play_time", "Min Age": "min_age",
        "Users Rated": "users_rated", "Rating Average": "rating", "BGG Rank": "bgg_rank",
        "Complexity Average": "complexity", "Owned Users": "owned_users",
        "Mechanics": "mechanics", "Domains": "domains",
    })
    df["id"] = df["id"].astype(int).astype(str)
    for col in ["year", "min_players", "max_players", "play_time", "min_age", "users_rated", "owned_users"]:
        df[col] = df[col].fillna(0).astype(int)
    df["min_players"] = df["min_players"].clip(lower=1)
    df["max_players"] = df[["min_players", "max_players"]].max(axis=1)
    df["complexity"] = df["complexity"].fillna(0).astype(float)
    df["mechanics"] = df["mechanics"].apply(_split)
    df["domains"] = df["domains"].apply(lambda v: [d.replace(" Games", "") for d in _split(v)])

    # Popularitate: media bayesiana, ca un joc cu 30 de voturi de 9 sa nu treaca inaintea unui clasic
    c = df["rating"].mean()
    v = df["users_rated"]
    df["popularity"] = ((v * df["rating"] + BAYES_M * c) / (v + BAYES_M)).round(3)
    return df.set_index("id", drop=False)


def build_vectors(df):
    """
    Vector de mecanici si domenii (ponderat IDF: o mecanica rara, ca Cooperative Game,
    conteaza mai mult decat una foarte des intalnita, ca Dice Rolling)
    + complexitatea normalizata, apoi normalizat L2 (ca produsul scalar sa fie chiar cosinusul).
    """
    features = sorted({m for ms in df["mechanics"] for m in ms} | {"D:" + d for ds in df["domains"] for d in ds})
    index = {f: i for i, f in enumerate(features)}
    x = np.zeros((len(df), len(features) + 1), dtype=np.float32)
    for row, (ms, ds) in enumerate(zip(df["mechanics"], df["domains"])):
        for m in ms:
            x[row, index[m]] = 1.0
        for d in ds:
            x[row, index["D:" + d]] = 1.0
    doc_freq = x[:, :-1].sum(axis=0)
    x[:, :-1] *= np.log(len(df) / np.maximum(doc_freq, 1))
    x[:, -1] = df["complexity"].to_numpy() / 5.0 * 2
    norms = np.linalg.norm(x, axis=1, keepdims=True)
    return x / np.where(norms == 0, 1, norms)


def recombee_values(row):
    """Proprietatile unui joc, in formatul trimis catre Recombee."""
    return {
        "name": row["name"],
        "year": int(row["year"]),
        "min_players": int(row["min_players"]),
        "max_players": int(row["max_players"]),
        "play_time": int(row["play_time"]),
        "min_age": int(row["min_age"]),
        "users_rated": int(row["users_rated"]),
        "rating": float(row["rating"]),
        "complexity": float(row["complexity"]),
        "mechanics": list(row["mechanics"]),
        "domains": list(row["domains"]),
        "popularity": float(row["popularity"]),
    }


# Profilurile de gust: ce jocuri se potrivesc fiecarui profil
TASTE_PROFILES = {
    "cooperativ": lambda g: "Cooperative Game" in g["mechanics"],
    "party": lambda g: "Party" in g["domains"],
    "strategie": lambda g: "Strategy" in g["domains"] and g["complexity"] >= 3,
    "familie": lambda g: "Family" in g["domains"],
    "wargame": lambda g: "Wargames" in g["domains"],
    "deck-building": lambda g: any("Deck" in m for m in g["mechanics"]),
    "abstract": lambda g: "Abstract" in g["domains"],
}

ITEM_PROPERTIES = {
    "name": "string", "year": "int", "min_players": "int", "max_players": "int",
    "play_time": "int", "min_age": "int", "users_rated": "int", "rating": "double",
    "complexity": "double", "mechanics": "set", "domains": "set", "popularity": "double",
}