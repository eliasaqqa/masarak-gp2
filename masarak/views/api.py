"""JSON endpoints used by the pages' JavaScript."""
from flask import Blueprint, abort, g, jsonify, request

from .. import login_required
from ..models import ChatMessage, Interaction, Order, ScrapedItem, ScrapeRun, db
from ..scraping.service import item_json, live_search
from ..services import assistant, catalog
from ..services.commerce import sync_status

bp = Blueprint("api", __name__, url_prefix="/api")


@bp.route("/search")
@login_required
def search():
    q = request.args.get("q", "")
    if q.strip():
        db.session.add(Interaction(user_id=g.user.id, event="search", search_query=q[:160]))
        db.session.commit()
    return jsonify(catalog.search(q))


@bp.route("/live")
@login_required
def live():
    """Real-time prices: kind=restaurant (HungerStation) or grocery (Ninja)."""
    kind, q = request.args.get("kind"), request.args.get("q", "").strip()
    if kind not in ("restaurant", "grocery") or len(q) < 2:
        abort(400)
    res = live_search(kind, q)
    return jsonify({"items": [item_json(i) for i in res["items"][:60]], "runs": res["runs"], "sources": res["sources"]})


@bp.route("/live/runs")
@login_required
def live_runs():
    """Poll background runs; returns items when every run has finished."""
    ids = [int(x) for x in request.args.get("ids", "").split(",") if x.isdigit()][:5]
    q = request.args.get("q", "")
    runs = ScrapeRun.query.filter(ScrapeRun.id.in_(ids)).all()
    done = all(r.status != "running" for r in runs)
    out = {"done": done, "runs": [{"id": r.id, "source": r.source.name, "status": r.status, "pages_done": r.pages_done,
                                   "pages_total": r.pages_total, "records": r.records, "message": r.message} for r in runs]}
    if done:
        items = ScrapedItem.query.filter(ScrapedItem.run_id.in_(ids)).order_by(ScrapedItem.price).limit(60).all()
        out["items"] = [item_json(i) for i in items]
    _ = q
    return jsonify(out)


@bp.route("/orders/<number>/progress")
@login_required
def order_progress(number):
    o = Order.query.filter_by(number=number, user_id=g.user.id).first_or_404()
    p = sync_status(o)
    db.session.commit()
    return jsonify(p)


@bp.route("/assistant", methods=["POST"])
@login_required
def chat():
    text = (request.get_json(silent=True) or {}).get("text", "").strip()[:500]
    if not text:
        abort(400)
    r = assistant.reply(g.user, text)
    db.session.add(ChatMessage(user_id=g.user.id, role="user", content=text))
    db.session.add(ChatMessage(user_id=g.user.id, role="assistant", content=r["text"], payload={"list": r.get("list"), "actions": r.get("actions")}))
    db.session.commit()
    return jsonify(r)


@bp.route("/assistant/clear", methods=["POST"])
@login_required
def chat_clear():
    ChatMessage.query.filter_by(user_id=g.user.id).delete()
    db.session.commit()
    return jsonify({"ok": True})
