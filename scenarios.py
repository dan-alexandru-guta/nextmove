"""
Scenariile Recombee folosite de sistemul hibrid (aceeasi definitie e folosita de aplicatie
si de setup_scenarios.py).

Sistemul hibrid NextMove = continut (similaritate cosinus, calculata local in recommender.py)
                         + filtrare colaborativa (Recombee, scenariile de mai jos)
                         + popularitate (media bayesiana, pentru cold start).
"""
from recombee_api_client.inputs import Logic

SCENARIOS = {
    "homepage-hybrid": {
        "endpoint": "RecommendItemsToUser",
        "logic": "recombee:personal",
        "booster": "if 'popularity' >= 7 then 1.2 else 1",
        "description": "Partea colaborativa a listei 'Alese pentru tine' de pe pagina principala.",
    },
    "similar-games": {
        "endpoint": "RecommendItemsToItem",
        "logic": "recombee:similar",
        "booster": None,
        "description": "Randul 'Jucatorii care l-au apreciat au mai jucat' de pe pagina unui joc.",
    },
}


def context_filter(players=None, max_time=None, max_complexity=None):
    """Filtru ReQL din contextul ales de utilizator (jucatori, durata, complexitate)."""
    parts = []
    if players:
        parts.append(f"'min_players' <= {int(players)} and 'max_players' >= {int(players)}")
    if max_time:
        parts.append(f"'play_time' <= {int(max_time)} and 'play_time' > 0")
    if max_complexity:
        parts.append(f"'complexity' <= {float(max_complexity)}")
    return " and ".join(parts) or None


def request_params(name, reql_filter=None):
    """Parametrii trimisi la Recombee pentru un scenariu."""
    cfg = SCENARIOS[name]
    params = {"scenario": name, "logic": Logic(name=cfg["logic"]), "return_properties": False}
    if cfg["booster"]:
        params["booster"] = cfg["booster"]
    if reql_filter:
        params["filter"] = reql_filter
    return params
