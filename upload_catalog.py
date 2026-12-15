"""
Pas 2: definirea proprietatilor si incarcarea jocurilor in Recombee.

- AddItemProperty pentru fiecare proprietate (cele existente sunt sarite);
- SetItemValues in loturi (Batch) de cate 100;
- sterge din Recombee item-urile care nu mai sunt in data/games.csv,
  ca baza de date sa ramana sub limita de 2500 de item-uri.

Rulare:  python upload_catalog.py
"""
from recombee_api_client.api_requests import AddItemProperty, Batch, DeleteItem, ListItems, SetItemValues
from recombee_api_client.exceptions import APIException

from catalog import ITEM_PROPERTIES, load_games, recombee_values
from config import get_client


def send_in_batches(client, requests, label, size=100):
    for start in range(0, len(requests), size):
        client.send(Batch(requests[start:start + size]))
    print(f"Trimise {len(requests)} cereri: {label}")


def main():
    client = get_client()
    games = load_games()

    for name, prop_type in ITEM_PROPERTIES.items():
        try:
            client.send(AddItemProperty(name, prop_type))
            print(f"Proprietate adaugata: {name} ({prop_type})")
        except APIException as e:
            if "already exists" in str(e).lower():
                print(f"Proprietatea '{name}' exista deja.")
            else:
                raise

    requests = [SetItemValues(item_id, recombee_values(row), cascade_create=True) for item_id, row in games.iterrows()]
    send_in_batches(client, requests, "jocuri incarcate")

    existing = set(client.send(ListItems()))
    extra = sorted(existing - set(games.index))
    if extra:
        send_in_batches(client, [DeleteItem(item_id) for item_id in extra], "jocuri vechi sterse")
    print(f"In Recombee sunt acum {len(existing) - len(extra)} jocuri.")


if __name__ == "__main__":
    main()
