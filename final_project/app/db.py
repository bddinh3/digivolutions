"""Neo4j connection shared by the loader and the web app."""
import os
import time
from pathlib import Path

from neo4j import GraphDatabase

URI = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
AUTH = (os.environ.get("NEO4J_USER", "neo4j"), os.environ.get("NEO4J_PASSWORD", "password"))
CYPHER_DIR = Path(__file__).resolve().parent.parent / "cypher"

_driver = None


def driver():
    global _driver
    if _driver is None:
        _driver = GraphDatabase.driver(URI, auth=AUTH, notifications_min_severity="OFF")
        for _ in range(30):  # wait for Neo4j to accept connections
            try:
                _driver.verify_connectivity()
                break
            except Exception:
                time.sleep(2)
    return _driver


def run(query, **params):
    """Run one read or write statement and return the rows as dictionaries."""
    with driver().session() as session:
        return [record.data() for record in session.run(query, **params)]


def statements(filename):
    """Split a .cypher file into statements (ends with ';', '//' comments removed)."""
    text = (CYPHER_DIR / filename).read_text(encoding="utf-8")
    lines = [ln for ln in text.splitlines() if not ln.strip().startswith("//")]
    return [s.strip() for s in "\n".join(lines).split(";") if s.strip()]


def ensure_evolution_graph():
    """The ranking query runs GDS on an in-memory copy of the evolution graph.
    In-memory graphs disappear when Neo4j restarts, so recreate it when needed."""
    exists = run("CALL gds.graph.exists('evolutions') YIELD exists RETURN exists")[0]["exists"]
    if not exists:
        run("CALL gds.graph.project('evolutions', 'Digimon', 'EVOLVES_TO')")
