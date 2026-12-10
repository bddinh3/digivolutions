"""Flask web UI: four tabs for the seven queries, plus a page for each Digimon and its look-alikes."""
from collections import Counter

from flask import Flask, abort, render_template, request, url_for

from app import queries as q

app = Flask(__name__)

TABS = [
    ("search", "Search"),            # query 1
    ("route", "Route finder"),       # query 5
    ("connections", "Connections"),  # queries 6 and 2
    ("stats", "Stats"),              # queries 3 and 4
]
PAGE = 60  # Digimon per "View more"

# Attribute colors for the Fields chart (fixed order; small groups share "Other").
ATTRIBUTE_COLORS = [("Vaccine", "#257de0"), ("Data", "#f47230"), ("Virus", "#00b894"),
                    ("Free", "#f2a600"), ("Variable", "#ee7fac"), ("Other", "#aab4c3")]

_names = None


def names():
    """Name list for the name boxes. Shared English names get their number added."""
    global _names
    if _names is None:
        rows = q.all_names()
        counts = Counter(r["name"].lower() for r in rows)
        labels, by_label, by_japanese, label_of = [], {}, {}, {}
        for r in rows:
            label = r["name"] if counts[r["name"].lower()] == 1 else f"{r['name']} (#{r['number']})"
            labels.append({"label": label, "hint": r["japaneseName"] or ""})
            by_label[label.lower()] = r["number"]
            label_of[r["number"]] = label
            if r["japaneseName"]:
                by_japanese.setdefault(r["japaneseName"].lower(), r["number"])
        _names = {"labels": labels, "by_label": by_label, "by_japanese": by_japanese, "label_of": label_of}
    return _names


def resolve(text):
    """Typed name -> Digimon number. English names win over Japanese ones."""
    text = (text or "").strip().lower()
    if not text:
        return None
    idx = names()
    if text in idx["by_label"]:
        return idx["by_label"][text]
    return idx["by_japanese"].get(text)


def arg_int(name, default, low, high):
    """A whole-number URL argument, kept between low and high."""
    try:
        value = int(request.args.get(name, default))
    except ValueError:
        value = default
    return max(low, min(high, value))


@app.context_processor
def shared():
    return {"tabs": TABS, "active": request.endpoint}


@app.route("/")
@app.route("/search")
def search():
    form = {k: request.args.get(k, "").strip() for k in ("name", "level", "type", "attribute", "field")}
    skip = arg_int("skip", 0, 0, 100_000)
    results = q.search(**form, skip=skip, limit=PAGE)
    total = results[0]["total"] if results else 0
    more = (url_for("search", **{k: v for k, v in form.items() if v}, skip=skip + PAGE)
            if skip + PAGE < total else "")
    if skip:  # "View more" asks for the next cards only
        return render_template("_cards.html", results=results), {"X-More": more}
    return render_template("search.html", form=form, results=results, total=total, more=more,
                           opts=q.options(), cypher=q.SEARCH)


@app.route("/connections")
def connections():
    form = {"top": arg_int("top", 10, 5, 50), "hub_level": request.args.get("hub_level", ""),
            "level": request.args.get("level", "Champion"),
            "min": arg_int("min", 10, 0, 500), "max": arg_int("max", 20, 0, 500)}
    return render_template("connections.html", form=form, opts=q.options(),
                           hubs=q.hubs(form["top"], form["hub_level"]), hubs_cypher=q.HUBS,
                           options=q.evolution_range(form["level"], form["min"], form["max"]),
                           range_cypher=q.RANGE)


def field_rows():
    """Field totals plus the attribute segments for the stacked bar chart."""
    named = {name for name, _ in ATTRIBUTE_COLORS[:-1]}
    rows = []
    for r in q.fields():
        counts = Counter()
        for b in r["breakdown"]:
            counts[b["attribute"] if b["attribute"] in named else "Other"] += b["count"]
        segments = [{"name": n, "color": c, "count": counts[n]} for n, c in ATTRIBUTE_COLORS if counts[n]]
        rows.append({"field": r["field"], "total": r["total"], "segments": segments,
                     "segment_sum": sum(s["count"] for s in segments)})
    return rows


@app.route("/stats")
def stats():
    form = {"start": arg_int("start", 1997, 1990, 2100), "end": arg_int("end", 1999, 1990, 2100)}
    years = q.release_years(form["start"], form["end"])
    rows = field_rows()
    return render_template("stats.html", form=form, colors=ATTRIBUTE_COLORS,
                           years=years, peak=max((r["debuts"] for r in years), default=1), years_cypher=q.YEARS,
                           rows=rows, widest=max((r["segment_sum"] for r in rows), default=1),
                           fields_cypher=q.FIELDS)


@app.route("/route")
def route():
    form = {"start": request.args.get("start", "").strip(), "end": request.args.get("end", "").strip(),
            "steps": arg_int("steps", 10, 1, 15), "strict": request.args.get("strict") == "on"}
    result, message = None, None
    if form["start"] or form["end"]:
        a, b = resolve(form["start"]), resolve(form["end"])
        if a is None or b is None:
            missing = form["start"] if a is None else form["end"]
            message = f"I couldn't find a Digimon named “{missing}”. Try picking one from the list."
        elif a == b:
            message = "That's the same Digimon twice! Pick two different ones."
        else:
            result = q.route(a, b, form["steps"], form["strict"])
            if result is None:
                message = (f"No route found within {form['steps']} steps"
                           + (" going one level up at a time." if form["strict"] else "."))
    return render_template("route.html", form=form, result=result, message=message,
                           names=names()["labels"], cypher=q.route_query(form["steps"], form["strict"]))


@app.route("/similar")
def similar():
    submitted = "name" in request.args
    form = {"name": request.args.get("name", "").strip(),
            "hide": request.args.get("hide") == "on" if submitted else True}
    results, message, chosen = None, None, None
    if form["name"]:
        number = resolve(form["name"])
        if number is None:
            message = f"I couldn't find a Digimon named “{form['name']}”. Try picking one from the list."
        else:
            chosen = q.digimon_card(number)
            results = q.similar(number, form["hide"])
    return render_template("similar.html", form=form, results=results, message=message, chosen=chosen,
                           names=names()["labels"], cypher=q.SIMILAR)


@app.route("/digimon/<int:number>")
def detail(number):
    r = q.detail(number)
    if r is None:
        abort(404)
    return render_template("detail.html", r=r, similar=q.similar(number), label=names()["label_of"][number],
                           cypher=q.DETAIL)


@app.errorhandler(404)
def not_found(_):
    return render_template("base.html", error="That page doesn't exist."), 404


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
