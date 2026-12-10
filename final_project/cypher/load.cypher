// Nodes (LOAD CSV reads an empty field as null, so blank values set no property) ---

LOAD CSV WITH HEADERS FROM 'file:///digimon.csv' AS row
MERGE (d:Digimon {number: toInteger(row.number)})
SET d.name = row.name,
    d.japaneseName = row.japaneseName,
    d.baseName = row.baseName,
    d.releaseYear = toInteger(row.releaseYear),
    d.hasXAntibody = row.hasXAntibody = 'True',
    d.description = row.description,
    d.imageLink = row.imageLink;

LOAD CSV WITH HEADERS FROM 'file:///levels.csv' AS row
MERGE (l:Level {name: row.name})
SET l.japaneseName = row.japaneseName,
    l.stage = toInteger(row.stage);

LOAD CSV WITH HEADERS FROM 'file:///types.csv' AS row
MERGE (:Type {name: row.name});

LOAD CSV WITH HEADERS FROM 'file:///attributes.csv' AS row
MERGE (:Attribute {name: row.name});

LOAD CSV WITH HEADERS FROM 'file:///fields.csv' AS row
MERGE (:Field {name: row.name});

LOAD CSV WITH HEADERS FROM 'file:///skills.csv' AS row
MERGE (s:Skill {number: toInteger(row.number)})
SET s.name = row.name,
    s.japaneseName = row.japaneseName,
    s.description = row.description;

// Relationships ----------------------------------------------------------

LOAD CSV WITH HEADERS FROM 'file:///evolves_to.csv' AS row
MATCH (a:Digimon {number: toInteger(row.from)})
MATCH (b:Digimon {number: toInteger(row.to)})
MERGE (a)-[e:EVOLVES_TO]->(b)
SET e.condition = row.condition;

LOAD CSV WITH HEADERS FROM 'file:///at_level.csv' AS row
MATCH (d:Digimon {number: toInteger(row.number)})
MATCH (l:Level {name: row.level})
MERGE (d)-[r:AT_LEVEL]->(l)
SET r.source = row.source;

LOAD CSV WITH HEADERS FROM 'file:///has_type.csv' AS row
MATCH (d:Digimon {number: toInteger(row.number)})
MATCH (t:Type {name: row.name})
MERGE (d)-[:HAS_TYPE]->(t);

LOAD CSV WITH HEADERS FROM 'file:///has_attribute.csv' AS row
MATCH (d:Digimon {number: toInteger(row.number)})
MATCH (a:Attribute {name: row.name})
MERGE (d)-[:HAS_ATTRIBUTE]->(a);

LOAD CSV WITH HEADERS FROM 'file:///belongs_to.csv' AS row
MATCH (d:Digimon {number: toInteger(row.number)})
MATCH (f:Field {name: row.name})
MERGE (d)-[:BELONGS_TO]->(f);

LOAD CSV WITH HEADERS FROM 'file:///knows_skill.csv' AS row
MATCH (d:Digimon {number: toInteger(row.number)})
MATCH (s:Skill {number: toInteger(row.skill)})
MERGE (d)-[:KNOWS_SKILL]->(s);

// Mark evolutions that go up exactly one main level (Fresh -> In-Training -> ... -> Mega),
// so the route finder can stay on those with a simple property check.
MATCH (a:Digimon)-[r:EVOLVES_TO]->(b:Digimon)
SET r.stepUp = EXISTS {
  MATCH (a)-[:AT_LEVEL]->(l1:Level), (b)-[:AT_LEVEL]->(l2:Level)
  WHERE l2.stage = l1.stage + 1
};
