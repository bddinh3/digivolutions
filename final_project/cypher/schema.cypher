// Uniqueness constraints (each also creates an index used by MERGE and lookups)
CREATE CONSTRAINT digimon_number IF NOT EXISTS FOR (d:Digimon) REQUIRE d.number IS UNIQUE;
CREATE CONSTRAINT skill_number IF NOT EXISTS FOR (s:Skill) REQUIRE s.number IS UNIQUE;
CREATE CONSTRAINT level_name IF NOT EXISTS FOR (l:Level) REQUIRE l.name IS UNIQUE;
CREATE CONSTRAINT type_name IF NOT EXISTS FOR (t:Type) REQUIRE t.name IS UNIQUE;
CREATE CONSTRAINT attribute_name IF NOT EXISTS FOR (a:Attribute) REQUIRE a.name IS UNIQUE;
CREATE CONSTRAINT field_name IF NOT EXISTS FOR (f:Field) REQUIRE f.name IS UNIQUE;

// Name lookups for search and the route finder
CREATE INDEX digimon_name IF NOT EXISTS FOR (d:Digimon) ON (d.name);
CREATE INDEX digimon_japanese_name IF NOT EXISTS FOR (d:Digimon) ON (d.japaneseName);
CREATE INDEX digimon_release_year IF NOT EXISTS FOR (d:Digimon) ON (d.releaseYear);
