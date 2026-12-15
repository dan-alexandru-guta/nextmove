"""
Pas 1: reducerea dataset-ului la limita planului gratuit Recombee (2500 de item-uri).

Dataset-ul original (data/BGG_Data_Set.csv) are peste 20.000 de jocuri.
Scriptul:
  1. elimina randurile fara ID sau fara nume si ID-urile duplicate;
  2. pastreaza intotdeauna cateva jocuri cunoscute, folosite in demonstratie;
  3. sterge aleator restul randurilor pana raman ITEM_LIMIT jocuri;
  4. salveaza rezultatul in data/games.csv (UTF-8).

Rulare:  python reduce_dataset.py
"""
import pandas as pd

from config import GAMES_CSV, ITEM_LIMIT, RAW_DATASET

RANDOM_SEED = 42  # acelasi seed => acelasi subset la fiecare rulare

# Jocuri cunoscute, pastrate mereu in subset
KEEP_GAMES = [
    "Pandemic", "Pandemic Legacy: Season 1", "Pandemic Legacy: Season 0",
    "Defenders of the Realm", "Wingspan", "Azul", "Catan", "Codenames",
    "Ticket to Ride", "Gloomhaven", "Brass: Birmingham", "7 Wonders",
    "Carcassonne", "Splendor", "Dixit", "Just One", "Sushi Go Party!",
    "The Quacks of Quedlinburg", "The Crew: The Quest for Planet Nine",
    "Star Realms: Frontiers", "Terraforming Mars", "Spirit Island",
]


def main():
    df = pd.read_csv(RAW_DATASET, encoding="latin-1")
    print(f"Dataset original: {len(df)} randuri")

    df = df.dropna(subset=["ID", "Name"])
    df = df.drop_duplicates(subset="ID")
    df["ID"] = df["ID"].astype(int)
    df["Mechanics"] = df["Mechanics"].fillna("")
    df["Domains"] = df["Domains"].fillna("")
    print(f"Dupa curatare (fara ID/nume lipsa, fara duplicate): {len(df)} randuri")

    keep = df[df["Name"].isin(KEEP_GAMES)]
    missing = sorted(set(KEEP_GAMES) - set(keep["Name"]))
    if missing:
        print(f"Atentie, nu s-au gasit in dataset: {missing}")

    rest = df.drop(keep.index)
    sampled = rest.sample(n=ITEM_LIMIT - len(keep), random_state=RANDOM_SEED)
    result = pd.concat([keep, sampled]).sort_values("Users Rated", ascending=False)

    result.to_csv(GAMES_CSV, index=False, encoding="utf-8")
    print(f"Au fost sterse aleator {len(df) - len(result)} randuri.")
    print(f"Salvat {len(result)} jocuri in {GAMES_CSV} (limita Recombee: {ITEM_LIMIT}).")


if __name__ == "__main__":
    main()
