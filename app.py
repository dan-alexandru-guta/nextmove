"""
Aplicatia web NextMove (Flask).

Rulare:  python app.py   ->  http://127.0.0.1:5000
"""
import hashlib
import uuid
from datetime import datetime

from flask import Flask, flash, redirect, render_template, request, session, url_for

from config import FLASK_SECRET_KEY, get_client
from recommender import GAMES, INTERACTION_WEIGHT, Recommender, stars_to_recombee, weights

COVER_COLORS = ["#2E7D5B", "#E07A1F", "#3C6E91", "#B23A48", "#7A5C99", "#C9A227", "#1F6F78", "#8C4F2B"]
TIME_OPTIONS = [30, 45, 60, 90, 120, 180]
BEGINNER_MAX_COMPLEXITY = 2.0


def create_app(client=None):
    app = Flask(__name__)
    app.secret_key = FLASK_SECRET_KEY
    rec = Recommender(client or get_client())

    @app.template_filter("cover")
    def cover_color(item_id):
        return COVER_COLORS[int(hashlib.md5(str(item_id).encode()).hexdigest(), 16) % len(COVER_COLORS)]

    @app.template_filter("initials")
    def initials(name):
        words = [w for w in name.replace(":", " ").split() if w[0].isalnum()]
        return "".join(w[0] for w in words[:2]).upper()

    @app.template_filter("date")
    def format_date(ts):
        return datetime.fromtimestamp(float(ts)).strftime("%d.%m.%Y %H:%M")

    def current_user():
        user_id = session.get("user_id")
        if not user_id:
            return None, None
        return user_id, rec.get_user(user_id) or {}

    def user_context(props):
        return {
            "players": request.args.get("players", props.get("preferred_players") or 4, type=int),
            "max_time": request.args.get("max_time", props.get("max_play_time") or 60, type=int),
            "max_complexity": request.args.get("max_complexity", props.get("max_complexity") or 3, type=float),
        }

    @app.context_processor
    def inject_user():
        user_id = session.get("user_id")
        return {"session_user": user_id, "session_username": session.get("username")}

    @app.route("/")
    def login():
        if session.get("user_id"):
            return redirect(url_for("home"))
        return render_template("login.html", users=rec.list_users())

    @app.post("/login")
    def do_login():
        user_id = request.form["user_id"]
        props = rec.get_user(user_id) or {}
        session["user_id"], session["username"] = user_id, props.get("username", user_id)
        return redirect(url_for("home"))

    @app.route("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.route("/onboarding", methods=["GET", "POST"])
    def onboarding():
        if request.method == "POST":
            beginner = request.form.get("beginner") == "1"
            liked = [] if beginner else request.form.getlist("liked")
            if not beginner and len(liked) != 3:
                flash("Alege exact 3 jocuri pe care le cunoști sau bifează că ești nou în boardgames.")
                return redirect(url_for("onboarding"))
            max_complexity = float(request.form["max_complexity"])
            if beginner:  # incepatorii pornesc de la jocuri usor de invatat
                max_complexity = min(max_complexity, BEGINNER_MAX_COMPLEXITY)
            user_id = "web_" + uuid.uuid4().hex[:8]
            username = request.form["username"].strip() or user_id
            rec.create_user(user_id, username, request.form["players"], request.form["max_time"],
                            max_complexity, liked, profile="incepator" if beginner else "nou")
            session["user_id"], session["username"] = user_id, username
            return redirect(url_for("home"))
        return render_template("onboarding.html", games=rec.onboarding_games(), times=TIME_OPTIONS)

    @app.route("/home")
    def home():
        user_id, props = current_user()
        if not user_id:
            return redirect(url_for("login"))
        ctx = user_context(props)
        recs, meta = rec.recommend(user_id, ctx)
        return render_template("home.html", recs=recs, meta=meta, ctx=ctx, props=props, times=TIME_OPTIONS)

    @app.post("/context")
    def save_context():
        user_id, _ = current_user()
        ctx = {k: request.form[k] for k in ("players", "max_time", "max_complexity")}
        rec.save_context(user_id, ctx)
        return redirect(url_for("home"))

    @app.route("/game/<item_id>")
    def game(item_id):
        user_id, _ = current_user()
        if not user_id:
            return redirect(url_for("login"))
        if item_id not in GAMES.index:
            return "Jocul nu există în catalog.", 404
        rec.add_view(user_id, item_id)
        return render_template(
            "game.html", game=GAMES.loc[item_id].to_dict(),
            similar=rec.similar_content(item_id), collaborative=rec.similar_collaborative(item_id, user_id),
        )

    @app.post("/game/<item_id>/rate")
    def rate(item_id):
        user_id, _ = current_user()
        rec.add_rating(user_id, item_id, request.form["stars"])
        flash(f"Ai dat {request.form['stars']} stele. Recomandările se actualizează.")
        new_profile = rec.update_taste_profile(user_id, item_id, stars_to_recombee(request.form["stars"]))
        if new_profile:
            flash(f"Profilul tău de gust este acum: {new_profile}.")
        return redirect(url_for("game", item_id=item_id))

    @app.post("/game/<item_id>/bookmark")
    def bookmark(item_id):
        user_id, _ = current_user()
        rec.add_bookmark(user_id, item_id)
        flash("Adăugat în wishlist.")
        new_profile = rec.update_taste_profile(user_id, item_id, INTERACTION_WEIGHT["bookmark"])
        if new_profile:
            flash(f"Profilul tău de gust este acum: {new_profile}.")
        return redirect(url_for("game", item_id=item_id))

    @app.route("/catalog")
    def catalog():
        if not session.get("user_id"):
            return redirect(url_for("login"))
        q = request.args.get("q", "").strip()
        games = GAMES[GAMES["name"].str.contains(q, case=False, regex=False)] if q else GAMES
        games = games.sort_values("popularity", ascending=False).head(40)
        return render_template("catalog.html", games=[g.to_dict() for _, g in games.iterrows()], q=q)

    @app.route("/profile")
    def profile():
        user_id, props = current_user()
        if not user_id:
            return redirect(url_for("login"))
        hist = rec.history(user_id)
        k = len(hist["item_weight"])
        events = (
            [("vizualizare", v["itemId"], v["timestamp"], None) for v in hist["views"]]
            + [("rating", r["itemId"], r["timestamp"], round(r["rating"] * 2 + 3)) for r in hist["ratings"]]
            + [("wishlist", b["itemId"], b["timestamp"], None) for b in hist["bookmarks"]]
        )
        events.sort(key=lambda e: e[2], reverse=True)
        return render_template("profile.html", user_id=user_id, props=props, events=events[:25],
                               k=k, w=weights(k), names=GAMES["name"], hist=hist)

    return app


if __name__ == "__main__":
    create_app().run(debug=True)