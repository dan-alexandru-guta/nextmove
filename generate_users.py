"""
Pas 3: generarea automata de utilizatori si interactiuni in Recombee.

Fiecare utilizator generat primeste:
  - un id (user_001, user_002, ...) si un `username` aleatoriu (ex.: SneakyMeeple42);
  - un profil de gust (cooperativ, party, strategie, ...) si preferintele lui:
    numarul de jucatori, durata maxima si complexitatea maxima;
  - interactiuni: vizualizari (AddDetailView), ratinguri (AddRating) si wishlist (AddBookmark),
    in majoritate pe jocuri care se potrivesc profilului, ca filtrarea colaborativa sa aiba ce invata.

Se mai creeaza `demo_user`, care a vazut cateva jocuri cooperative (pentru demonstratie).

Rulare:  python generate_users.py
"""
import random
import time

from recombee_api_client.api_requests import (
    AddBookmark, AddDetailView, AddRating, AddUserProperty, Batch, RecommendItemsToUser, SetUserValues,
)
from recombee_api_client.exceptions import APIException

from catalog import load_games
from config import get_client

NUMAR_UTILIZATORI = 200
VIZUALIZARI_PE_UTILIZATOR = (15, 30)
RANDOM_SEED = 42
DEMO_USER_ID = "demo_user"
DEMO_GAMES = ["Pandemic", "Pandemic Legacy: Season 1", "Defenders of the Realm"]

USER_PROPERTIES = {
    "username": "string",
    "taste_profile": "string",
    "preferred_players": "int",
    "max_play_time": "int",
    "max_complexity": "double",
    "synthetic": "boolean",
}

# profil -> (ce jocuri ii plac, jucatori, durata maxima, complexitate maxima)
PROFILES = {
    "cooperativ": (lambda g: "Cooperative Game" in g["mechanics"], 4, 90, 3.5),
    "party": (lambda g: "Party" in g["domains"], 6, 30, 2.0),
    "strategie": (lambda g: "Strategy" in g["domains"] and g["complexity"] >= 3, 3, 180, 5.0),
    "familie": (lambda g: "Family" in g["domains"], 4, 60, 2.5),
    "wargame": (lambda g: "Wargames" in g["domains"], 2, 240, 5.0),
    "deck-building": (lambda g: any("Deck" in m for m in g["mechanics"]), 2, 60, 3.0),
    "abstract": (lambda g: "Abstract" in g["domains"], 2, 45, 3.0),
}

ADJECTIVES = ["Sneaky", "Lucky", "Brave", "Clever", "Sleepy", "Mighty", "Quiet", "Wild", "Happy", "Grumpy", "Swift", "Cosmic"]
NOUNS = ["Meeple", "Dice", "Pawn", "Knight", "Dragon", "Token", "Card", "Rook", "Wizard", "Goblin", "Bard", "Robot"]


def random_username(rng, taken):
    while True:
        name = f"{rng.choice(ADJECTIVES)}{rng.choice(NOUNS)}{rng.randint(1, 99)}"
        if name not in taken:
            taken.add(name)
            return name


def stars_to_recombee(stars):
    """Rating 1-5 stele -> intervalul [-1, 1] cerut de Recombee."""
    return (stars - 3) / 2


def pick_games(rng, games, profile_filter, count):
    """80% jocuri din profil, 20% aleatoare; jocurile populare au sanse mai mari."""
    liked = games[games.apply(profile_filter, axis=1)]
    picked = set()
    while len(picked) < count:
        pool = liked if rng.random() < 0.8 and len(liked) else games
        weights = (pool["users_rated"] ** 0.5).tolist()
        picked.add(rng.choices(pool.index.tolist(), weights=weights)[0])
    return list(picked), set(liked.index)


def build_requests(games, rng):
    requests, taken = [], set()
    now = time.time()

    for i in range(1, NUMAR_UTILIZATORI + 1):
        user_id = f"user_{i:03d}"
        profile = rng.choice(list(PROFILES))
        profile_filter, players, max_time, max_cplx = PROFILES[profile]
        requests.append(SetUserValues(user_id, {
            "username": random_username(rng, taken),
            "taste_profile": profile,
            "preferred_players": players,
            "max_play_time": max_time,
            "max_complexity": max_cplx,
            "synthetic": True,
        }, cascade_create=True))

        viewed, liked = pick_games(rng, games, profile_filter, rng.randint(*VIZUALIZARI_PE_UTILIZATOR))
        for item_id in viewed:
            ts = int(now - rng.uniform(1, 60) * 86400)
            requests.append(AddDetailView(user_id, item_id, timestamp=ts, cascade_create=True))
            if rng.random() < 0.5:  # cam jumatate din jocurile vazute primesc si rating
                stars = rng.choice([4, 5, 5]) if item_id in liked else rng.choice([1, 2, 3, 4])
                requests.append(AddRating(user_id, item_id, stars_to_recombee(stars), timestamp=ts, cascade_create=True))
            if item_id in liked and rng.random() < 0.15:
                requests.append(AddBookmark(user_id, item_id, timestamp=ts, cascade_create=True))

    # Utilizatorul demonstrativ: cateva vizualizari de jocuri cooperative
    requests.append(SetUserValues(DEMO_USER_ID, {
        "username": DEMO_USER_ID, "taste_profile": "demo", "preferred_players": 4,
        "max_play_time": 60, "max_complexity": 3.0, "synthetic": True,
    }, cascade_create=True))
    by_name = games.reset_index(drop=True).set_index("name")["id"]
    for name in DEMO_GAMES:
        requests.append(AddDetailView(DEMO_USER_ID, by_name[name], cascade_create=True))
    return requests


def main():
    client = get_client()
    games = load_games()
    rng = random.Random(RANDOM_SEED)

    for name, prop_type in USER_PROPERTIES.items():
        try:
            client.send(AddUserProperty(name, prop_type))
            print(f"Proprietate utilizator adaugata: {name} ({prop_type})")
        except APIException as e:
            if "already exists" not in str(e).lower():
                raise

    requests = build_requests(games, rng)
    for start in range(0, len(requests), 100):
        client.send(Batch(requests[start:start + 100]))
    counts = {}
    for r in requests:
        counts[type(r).__name__] = counts.get(type(r).__name__, 0) + 1
    print(f"Trimise in Recombee: {counts}")

    # Verificare: recomandari pentru utilizatorul demonstrativ
    response = client.send(RecommendItemsToUser(DEMO_USER_ID, 5, cascade_create=True, return_properties=True))
    print(f"\nRecomandari pentru '{DEMO_USER_ID}':")
    for idx, rec in enumerate(response.get("recomms", []), start=1):
        print(f"  {idx}. {rec['id']} - {rec.get('values', {}).get('name')}")


if __name__ == "__main__":
    main()
