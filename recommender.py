"""
Sistemul de recomandare hibrid NextMove.

scor(joc) = alpha * continut + beta * colaborativ + gamma * popularitate

- continut:     similaritatea cosinus dintre profilul utilizatorului (media vectorilor jocurilor
                cu care a interactionat) si vectorul jocului (mecanici + domenii + complexitate),
                inmultita cu un factor de calitate (0.5 + 0.5 * popularitate);
- colaborativ:  pozitia jocului in recomandarile Recombee (scenariul homepage-hybrid,
                logica recombee:personal), transformata in scor 0..1;
- popularitate: media bayesiana a rating-ului din dataset, normalizata 0..1.

Ponderile depind de numarul de interactiuni k al utilizatorului (cold start):
k = 0 -> doar popularitate; pe masura ce k creste, conteaza tot mai mult filtrarea colaborativa.
"""
import numpy as np
from recombee_api_client.api_requests import (
    AddBookmark, AddDetailView, AddRating, GetUserValues, ListUserBookmarks, ListUserDetailViews,
    ListUserRatings, ListUsers, RecommendItemsToItem, RecommendItemsToUser, SetUserValues,
)
from recombee_api_client.exceptions import APIException

from catalog import TASTE_PROFILES, build_vectors, load_games
from scenarios import context_filter, request_params

GAMES = load_games()
VECTORS = build_vectors(GAMES)
POS = {item_id: i for i, item_id in enumerate(GAMES.index)}
_pop = GAMES["popularity"].to_numpy()
POPULARITY = (_pop - _pop.min()) / (_pop.max() - _pop.min())

VOTES = GAMES["users_rated"].to_numpy()

LONG_TAIL_MAX_VOTES = 500  # jocurile cu mai putine voturi sunt "long tail"
INTERACTION_WEIGHT = {"view": 0.3, "bookmark": 0.8}  # rating-ul vine cu valoarea lui din [-1, 1]
MIN_LIKED_FOR_PROFILE = 3  # de la cate jocuri apreciate se poate stabili profilul de gust


def weights(k):
    """Ponderile (alpha, beta, gamma) in functie de numarul de interactiuni."""
    if k == 0:
        return 0.0, 0.0, 1.0
    beta = min(0.6, k / 30)
    gamma = max(0.1, 0.4 - k / 40)
    return round(1 - beta - gamma, 2), round(beta, 2), round(gamma, 2)


def stars_to_recombee(stars):
    return (int(stars) - 3) / 2


def base_title(name):
    return name.split(":")[0].strip().lower()


TITLES = [base_title(name) for name in GAMES["name"]]


class Recommender:
    def __init__(self, client):
        self.client = client

    # ---------- utilizatori ----------
    def list_users(self):
        users = self.client.send(ListUsers(return_properties=True))
        return sorted(users, key=lambda u: (u.get("userId") != "demo_user", u.get("userId")))

    def get_user(self, user_id):
        try:
            return self.client.send(GetUserValues(user_id))
        except APIException:
            return None

    def create_user(self, user_id, username, players, max_time, max_complexity, liked_ids, profile="nou"):
        self.client.send(SetUserValues(user_id, {
            "username": username, "taste_profile": profile, "preferred_players": int(players),
            "max_play_time": int(max_time), "max_complexity": float(max_complexity), "synthetic": False,
        }, cascade_create=True))
        for item_id in liked_ids:  # jocurile alese in quiz = primele interactiuni (4 stele)
            self.client.send(AddRating(user_id, item_id, stars_to_recombee(4), cascade_create=True))

    def save_context(self, user_id, ctx):
        self.client.send(SetUserValues(user_id, {
            "preferred_players": int(ctx["players"]), "max_play_time": int(ctx["max_time"]),
            "max_complexity": float(ctx["max_complexity"]),
        }))

    # ---------- interactiuni ----------
    def add_view(self, user_id, item_id):
        self.client.send(AddDetailView(user_id, item_id, cascade_create=True))

    def add_rating(self, user_id, item_id, stars):
        self.client.send(AddRating(user_id, item_id, stars_to_recombee(stars), cascade_create=True))

    def add_bookmark(self, user_id, item_id):
        self.client.send(AddBookmark(user_id, item_id, cascade_create=True))

    def update_taste_profile(self, user_id, new_item=None, new_weight=0.0):
        """
        Recalculeaza profilul de gust din jocurile apreciate (pondere pozitiva in istoric):
        castiga profilul care se potriveste cu cele mai multe jocuri, ponderat cu interesul.
        Intoarce noul profil daca s-a schimbat, altfel None.
        """
        item_weight = dict(self.history(user_id)["item_weight"])
        if new_item and new_item not in item_weight:  # interactiunea abia trimisa poate lipsi din istoric
            item_weight[new_item] = new_weight
        liked = {item_id: w for item_id, w in item_weight.items() if w > 0}
        if len(liked) < MIN_LIKED_FOR_PROFILE:
            return None

        scores = {name: sum(w for item_id, w in liked.items() if matches(GAMES.loc[item_id]))
                  for name, matches in TASTE_PROFILES.items()}
        best = max(scores, key=scores.get)
        current = (self.get_user(user_id) or {}).get("taste_profile")
        if scores[best] == 0 or best == current:
            return None
        self.client.send(SetUserValues(user_id, {"taste_profile": best}))
        return best

    def history(self, user_id):
        """Interactiunile utilizatorului, citite din Recombee, si ponderea fiecarui joc in profil."""
        def safe(request):
            try:
                return [x for x in self.client.send(request) if x["itemId"] in POS]
            except APIException:
                return []

        views = safe(ListUserDetailViews(user_id))
        ratings = safe(ListUserRatings(user_id))
        bookmarks = safe(ListUserBookmarks(user_id))

        item_weight = {}
        for v in views:
            item_weight[v["itemId"]] = item_weight.get(v["itemId"], 0) + INTERACTION_WEIGHT["view"]
        for b in bookmarks:
            item_weight[b["itemId"]] = item_weight.get(b["itemId"], 0) + INTERACTION_WEIGHT["bookmark"]
        for r in ratings:
            item_weight[r["itemId"]] = item_weight.get(r["itemId"], 0) + r["rating"]
        return {"views": views, "ratings": ratings, "bookmarks": bookmarks, "item_weight": item_weight}

    # ---------- recomandari ----------
    def _profile(self, item_weight):
        vec = np.zeros(VECTORS.shape[1], dtype=np.float32)
        for item_id, w in item_weight.items():
            vec += w * VECTORS[POS[item_id]]
        norm = np.linalg.norm(vec)
        return vec / norm if norm else None

    def _context_mask(self, ctx):
        g = GAMES
        mask = np.ones(len(g), dtype=bool)
        if ctx.get("players"):
            p = int(ctx["players"])
            mask &= (g["min_players"] <= p).to_numpy() & (g["max_players"] >= p).to_numpy()
        if ctx.get("max_time"):
            mask &= ((g["play_time"] <= int(ctx["max_time"])) & (g["play_time"] > 0)).to_numpy()
        if ctx.get("max_complexity"):
            mask &= (g["complexity"] <= float(ctx["max_complexity"])).to_numpy()
        return mask

    def _collaborative(self, user_id, ctx, count=50):
        """Scor 0..1 dupa pozitia in recomandarile Recombee. None daca Recombee nu raspunde."""
        try:
            response = self.client.send(RecommendItemsToUser(
                user_id, count, cascade_create=True,
                **request_params("homepage-hybrid", context_filter(ctx.get("players"), ctx.get("max_time"), ctx.get("max_complexity"))),
            ))
        except Exception:
            return None
        scores = np.zeros(len(GAMES), dtype=np.float32)
        for rank, rec in enumerate(response.get("recomms", [])):
            if rec["id"] in POS:
                scores[POS[rec["id"]]] = 1 - rank / count
        return scores

    def _reason(self, i, parts, liked_ids, ctx):
        game = GAMES.iloc[i]
        main = max(parts, key=parts.get)
        if main == "content" and liked_ids:
            sims = [(float(VECTORS[i] @ VECTORS[POS[h]]), h) for h in liked_ids]
            _, best = max(sims)
            common = sorted(set(game["mechanics"]) & set(GAMES.loc[best, "mechanics"]))[:2]
            text = f"Seamănă cu {GAMES.loc[best, 'name']}"
            reason = text + (f": {', '.join(common)}" if common else "")
        elif main == "cf":
            reason = "Apreciat de jucători cu gusturi asemănătoare cu ale tale"
        else:
            reason = "Printre cele mai bine cotate jocuri care se potrivesc filtrului"
        if ctx.get("players") and ctx.get("max_time"):
            reason += f" · se joacă în {ctx['players']}, în cel mult {ctx['max_time']} min"
        return reason

    def recommend(self, user_id, ctx, n=10):
        hist = self.history(user_id)
        item_weight = hist["item_weight"]
        k = len(item_weight)
        alpha, beta, gamma = weights(k)

        candidates = self._context_mask(ctx)
        for item_id in item_weight:
            candidates[POS[item_id]] = False

        profile = self._profile(item_weight)
        content = np.clip(VECTORS @ profile, 0, 1) if profile is not None else np.zeros(len(GAMES))
        content = content * (0.5 + 0.5 * POPULARITY)  # la similaritate egala, castiga jocul mai bine cotat
        cf = self._collaborative(user_id, ctx) if beta > 0 else np.zeros(len(GAMES))
        cf_ok = cf is not None
        if not cf_ok:  # Recombee indisponibil: ponderea lui trece la continut
            cf, alpha, beta = np.zeros(len(GAMES)), alpha + beta, 0.0

        score = alpha * content + beta * cf + gamma * POPULARITY
        order = [i for i in np.argsort(-score) if candidates[i]]

        picked, used_titles = [], set()
        for i in order:  # diversitate: o singura editie din aceeasi serie (ex. Pandemic: ...)
            if TITLES[i] not in used_titles:
                picked.append(i)
                used_titles.add(TITLES[i])
            if len(picked) == n:
                break

        # long tail: ultimul loc merge la cel mai bun joc mai putin cunoscut, daca nu e deja unul in lista
        long_tail = next((i for i in order if VOTES[i] < LONG_TAIL_MAX_VOTES and TITLES[i] not in used_titles), None)
        if picked and long_tail is not None and all(VOTES[i] >= LONG_TAIL_MAX_VOTES for i in picked):
            picked[-1] = long_tail

        liked_ids = [h for h, w in item_weight.items() if w > 0]
        results = []
        for i in picked:
            parts = {"content": alpha * content[i], "cf": beta * cf[i], "pop": gamma * POPULARITY[i]}
            game = GAMES.iloc[i].to_dict()
            game.update(
                score=round(float(score[i]), 3),
                parts={key: round(float(v), 3) for key, v in parts.items()},
                reason=self._reason(i, parts, liked_ids, ctx),
                long_tail=game["users_rated"] < LONG_TAIL_MAX_VOTES,
            )
            results.append(game)

        meta = {"k": k, "alpha": alpha, "beta": beta, "gamma": gamma, "cf_ok": cf_ok,
                "candidates": int(candidates.sum())}
        return results, meta

    def similar_content(self, item_id, n=6):
        i = POS[item_id]
        sims = VECTORS @ VECTORS[i]
        out, used = [], {TITLES[i]}
        for j in np.argsort(-sims):
            if TITLES[j] in used:
                continue
            used.add(TITLES[j])
            game = GAMES.iloc[j].to_dict()
            game["similarity"] = round(float(sims[j]), 2)
            game["common"] = sorted(set(game["mechanics"]) & set(GAMES.iloc[i]["mechanics"]))[:3]
            out.append(game)
            if len(out) == n:
                break
        return out

    def similar_collaborative(self, item_id, user_id, n=6):
        try:
            response = self.client.send(RecommendItemsToItem(
                item_id, user_id, n, cascade_create=True, **request_params("similar-games")))
        except Exception:
            return None
        return [GAMES.loc[r["id"]].to_dict() for r in response.get("recomms", []) if r["id"] in POS]

    def onboarding_games(self, n=24):
        """Cele mai cunoscute jocuri (cele mai multe voturi), din care utilizatorul nou alege 3 in quiz."""
        known = GAMES.sort_values("users_rated", ascending=False).head(n)
        return [row.to_dict() for _, row in known.iterrows()]