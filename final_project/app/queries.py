"""The seven queries and the Digimon page. Every user input is passed as a Cypher parameter."""
from app.db import ensure_evolution_graph, run

def card(v):
    """Fields shown on a Digimon card."""
    return f"{v} {{.number, .name, .japaneseName, image: {v}.imageLink}}"


# 1. Search ---------------------------------------------------------------
SEARCH = f"""
MATCH (d:Digimon)
WHERE ($name IS NULL
       OR toLower(d.name) CONTAINS toLower($name)
       OR toLower(coalesce(d.japaneseName, '')) CONTAINS toLower($name))
  AND ($level IS NULL OR EXISTS {{ (d)-[:AT_LEVEL]->(:Level {{name: $level}}) }})
  AND ($type IS NULL OR EXISTS {{ (d)-[:HAS_TYPE]->(:Type {{name: $type}}) }})
  AND ($attribute IS NULL OR EXISTS {{ (d)-[:HAS_ATTRIBUTE]->(:Attribute {{name: $attribute}}) }})
  AND ($field IS NULL OR EXISTS {{ (d)-[:BELONGS_TO]->(:Field {{name: $field}}) }})
WITH d ORDER BY toLower(d.name) = toLower(coalesce($name, '')) DESC, d.name
WITH collect(d) AS matches
UNWIND matches[$skip..$skip + $limit] AS d
RETURN size(matches) AS total, {card('d')} AS digimon,
       COLLECT {{ MATCH (d)-[:AT_LEVEL]->(l:Level) RETURN l.name ORDER BY l.stage }} AS levels,
       COLLECT {{ MATCH (d)-[:HAS_ATTRIBUTE]->(a:Attribute) RETURN a.name }} AS attributes
"""

# 2. Range: Digimon at a level with between $min and $max evolution options ---
RANGE = f"""
MATCH (d:Digimon)-[:AT_LEVEL]->(:Level {{name: $level}})
WITH d, COUNT {{ (d)-[:EVOLVES_TO]->() }} AS options
WHERE options >= $min AND options <= $max
RETURN {card('d')} AS digimon, options
ORDER BY options DESC, d.name
"""

# 3. Time-based: debuts per year between $start and $end ---------------------
YEARS = f"""
MATCH (d:Digimon)
WHERE $start <= d.releaseYear <= $end
WITH d ORDER BY d.name
WITH d.releaseYear AS year, collect({card('d')}) AS digimon
RETURN year, size(digimon) AS debuts, digimon
ORDER BY year
"""

# 4. Aggregation: Digimon per field, split by attribute ----------------------
FIELDS = """
MATCH (f:Field)<-[:BELONGS_TO]-(d:Digimon)
OPTIONAL MATCH (d)-[:HAS_ATTRIBUTE]->(a:Attribute)
WITH f, coalesce(a.name, 'None listed') AS attribute, count(DISTINCT d) AS n
ORDER BY n DESC
WITH f, collect({attribute: attribute, count: n}) AS breakdown
RETURN f.name AS field, COUNT { (f)<-[:BELONGS_TO]-(:Digimon) } AS total, breakdown
ORDER BY total DESC
"""

# 5. Graph traversal: shortest evolution route ------------------------------
ROUTE = """
MATCH (a:Digimon {{number: $start}}), (b:Digimon {{number: $end}})
MATCH p = shortestPath((a)-[:EVOLVES_TO*..{max_steps}]->(b))
{step_filter}
RETURN [n IN nodes(p) | n {{.number, .name, .japaneseName, image: n.imageLink,
        level: COLLECT {{ MATCH (n)-[:AT_LEVEL]->(l:Level) RETURN l.name ORDER BY l.stage }}}}] AS steps,
       [r IN relationships(p) | r.condition] AS conditions
"""
STEP_UP_FILTER = "WHERE all(r IN relationships(p) WHERE r.stepUp)"

# 6. Ranking: Digimon that the most shortest routes pass through -------------
HUBS = f"""
CALL gds.betweenness.stream('evolutions') YIELD nodeId, score
WITH gds.util.asNode(nodeId) AS d, score
WHERE score > 0
  AND ($level IS NULL OR EXISTS {{ (d)-[:AT_LEVEL]->(:Level {{name: $level}}) }})
RETURN {card('d')} AS digimon, round(score, 1) AS score,
       COLLECT {{ MATCH (d)-[:AT_LEVEL]->(l:Level) RETURN l.name ORDER BY l.stage }} AS levels
ORDER BY score DESC
LIMIT $limit
"""

# 7. Similarity search: the five closest Digimon by shared traits ------------
SIMILAR = f"""
MATCH (d:Digimon {{number: $number}})-[s:SIMILAR]->(o:Digimon)
WHERE NOT $hide_versions OR o.baseName <> d.baseName
WITH d, o, s.score AS score
ORDER BY score DESC, o.name
LIMIT 5
RETURN {card('o')} AS digimon, round(score * 100) AS percent,
       COLLECT {{
         MATCH (d)-[:AT_LEVEL|HAS_TYPE|HAS_ATTRIBUTE|BELONGS_TO|KNOWS_SKILL]->(t)
               <-[:AT_LEVEL|HAS_TYPE|HAS_ATTRIBUTE|BELONGS_TO|KNOWS_SKILL]-(o)
         WHERE NOT t.name IN ['Unknown', 'No Data']
         RETURN DISTINCT t.name
       }} AS shared
"""

# The Digimon page --------------------------------------------------------------
DETAIL = """
MATCH (d:Digimon {number: $number})
RETURN d {.*} AS d,
  COLLECT { MATCH (d)-[:AT_LEVEL]->(l:Level) WITH l ORDER BY l.stage RETURN l {.name, .japaneseName} } AS levels,
  COLLECT { MATCH (d)-[:HAS_TYPE]->(t:Type) RETURN t.name } AS types,
  COLLECT { MATCH (d)-[:HAS_ATTRIBUTE]->(a:Attribute) RETURN a.name } AS attributes,
  COLLECT { MATCH (d)-[:BELONGS_TO]->(f:Field) RETURN f.name } AS fields,
  COLLECT { MATCH (d)-[:KNOWS_SKILL]->(s:Skill)
            WITH DISTINCT s ORDER BY s.number RETURN s {.name, .japaneseName, .description} } AS skills,
  COLLECT { MATCH (p:Digimon)-[e:EVOLVES_TO]->(d)
            RETURN {number: p.number, name: p.name, condition: e.condition} ORDER BY p.name } AS evolvesFrom,
  COLLECT { MATCH (d)-[e:EVOLVES_TO]->(n:Digimon)
            RETURN {number: n.number, name: n.name, condition: e.condition} ORDER BY n.name } AS evolvesTo
"""


def search(name=None, level=None, type=None, attribute=None, field=None, skip=0, limit=60):
    return run(SEARCH, name=name or None, level=level or None, type=type or None,
               attribute=attribute or None, field=field or None, skip=int(skip), limit=int(limit))


def evolution_range(level, min_options, max_options):
    return run(RANGE, level=level, min=int(min_options), max=int(max_options))


def release_years(start, end):
    return run(YEARS, start=int(start), end=int(end))


def fields():
    return run(FIELDS)


def route_query(max_steps=10, one_level_up=False):
    steps = max(1, min(int(max_steps), 15))  # the step limit can't be a parameter, so cap it here
    return ROUTE.format(max_steps=steps, step_filter=STEP_UP_FILTER if one_level_up else "")


def route(start, end, max_steps=10, one_level_up=False):
    rows = run(route_query(max_steps, one_level_up), start=int(start), end=int(end))
    return rows[0] if rows else None


def hubs(limit=10, level=None):
    ensure_evolution_graph()
    return run(HUBS, limit=int(limit), level=level or None)


def similar(number, hide_versions=True):
    return run(SIMILAR, number=int(number), hide_versions=bool(hide_versions))


def detail(number):
    rows = run(DETAIL, number=int(number))
    return rows[0] if rows else None


def digimon_card(number):
    rows = run(f"MATCH (d:Digimon {{number: $number}}) RETURN {card('d')} AS d", number=int(number))
    return rows[0]["d"] if rows else None


# Lists for the dropdowns and name boxes --------------------------------------
def options():
    return {
        "levels": [r["name"] for r in run(
            "MATCH (l:Level) RETURN l.name AS name ORDER BY coalesce(l.stage, 99), l.name")],
        "types": [r["name"] for r in run("MATCH (t:Type) RETURN t.name AS name ORDER BY name")],
        "attributes": [r["name"] for r in run("MATCH (a:Attribute) RETURN a.name AS name ORDER BY name")],
        "fields": [r["name"] for r in run("MATCH (f:Field) RETURN f.name AS name ORDER BY name")],
    }


def all_names():
    return run("MATCH (d:Digimon) RETURN d.number AS number, d.name AS name, "
               "d.japaneseName AS japaneseName ORDER BY d.name")
