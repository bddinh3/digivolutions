// Similarity (query 7): Digimon are compared by the traits they point to.
// "Unknown" and "No Data" values are left out so they don't count as shared traits.
CALL gds.graph.drop('traits', false) YIELD graphName RETURN graphName;

MATCH (d:Digimon)-[:AT_LEVEL|HAS_TYPE|HAS_ATTRIBUTE|BELONGS_TO|KNOWS_SKILL]->(t)
WHERE NOT t.name IN ['Unknown', 'No Data']
WITH gds.graph.project('traits', d, t) AS g
RETURN g.nodeCount AS nodes, g.relationshipCount AS relationships;

// Node similarity scores two Digimon by shared traits / all distinct traits they have
// (Jaccard). Keep each Digimon's 30 closest matches as SIMILAR relationships.
MATCH ()-[s:SIMILAR]->() DELETE s;

CALL gds.nodeSimilarity.write('traits', {
  topK: 30,
  writeRelationshipType: 'SIMILAR',
  writeProperty: 'score'
}) YIELD nodesCompared, relationshipsWritten
RETURN nodesCompared, relationshipsWritten;

CALL gds.graph.drop('traits', false) YIELD graphName RETURN graphName;
