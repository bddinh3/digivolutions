"""Load the CSVs in import/ into Neo4j when the database is empty.

Run with --force to wipe the database and load again (after re-running scripts/clean.py).
"""
import sys
import time

from app.db import ensure_evolution_graph, run, statements


def main(force=False):
    count = run("MATCH (d:Digimon) RETURN count(d) AS n")[0]["n"]
    if count and not force:
        print(f"Neo4j already has {count} Digimon; skipping the load.")
    else:
        start = time.time()
        if force:
            run("MATCH (n) CALL (n) { DETACH DELETE n } IN TRANSACTIONS OF 5000 ROWS")
        for step in ("schema.cypher", "load.cypher", "gds.cypher"):
            for stmt in statements(step):
                run(stmt)
            print(f"  ran {step}", flush=True)
        # An in-memory copy from before the reload would point at deleted nodes, so drop it.
        run("CALL gds.graph.drop('evolutions', false) YIELD graphName RETURN graphName")
        print(f"Loaded in {time.time() - start:.0f} s")
    ensure_evolution_graph()
    counts = run("""
        CALL () { MATCH (n) RETURN count(n) AS nodes }
        CALL () { MATCH ()-[r]->() RETURN count(r) AS relationships }
        RETURN nodes, relationships""")[0]
    print(f"Graph: {counts['nodes']} nodes, {counts['relationships']} relationships")


if __name__ == "__main__":
    main(force="--force" in sys.argv)
