# Digivolutions: Baby to Mega

DS 5760 NoSQL for Modern Data Science Applications, Final Project

## Project pitch

Digivolutions: Baby to Mega maps every Digimon evolution as a graph. The Digimon API lists only each Digimon's previous and next steps, so tracing how Punimon becomes Omnimon means opening record after record. I loaded 1,488 Digimon and 15,551 evolution links into Neo4j and built a web app with a route finder, a ranking of the Digimon most routes pass through, and a look-alike finder. The API only had Japanese names, so I matched English names from Wikimon. My biggest takeaway is how much simpler path questions are in a graph database, and how much of a data project is cleaning names!

![Route finder](screenshots/route_finder.png)
![Look-alikes](screenshots/look_alikes.png)

I agree to share this pitch with future DS 5760 students.

## What it does

| Tab | Query | What it answers |
|---|---|---|
| Search | 1 | Which Digimon match a name, level, type, attribute, and field? |
| Route finder | 5 | What is the shortest evolution route between two Digimon? |
| Connections | 6 | Which Digimon do the most shortest routes pass through? |
| | 2 | Which Digimon at a level can evolve into between X and Y others? |
| Stats | 3 | Which Digimon debuted in a range of years, and how many each year? |
| | 4 | How many Digimon belong to each field, split by attribute? |

Search opens on every Digimon, 60 at a time, with a "View more" button. Each query has a *DigiSecrets* button that reveals its Cypher. Clicking any Digimon opens its page: Japanese name, levels, traits, description, skills, what it evolves from and into, and its five look-alikes (query 7), with a link to the full look-alike search.

## How to run

You need Docker Desktop and an internet connection: Neo4j downloads the Graph Data Science plugin on the first start, and the pictures load from the Digimon API.

```bash
docker compose up --build
```

- Web app: http://localhost:5000
- Neo4j Browser: http://localhost:7474 (user `neo4j`, password `password`)

The first start loads the CSVs in `import/` into Neo4j; later starts skip this. `docker compose down` stops the containers, and `docker compose down -v` also deletes the database.

### Notebook and data scripts

These run outside Docker. The notebook needs the containers running.

```bash
pip install -r requirements.txt
jupyter notebook notebooks/query_demos.ipynb
```

The cleaned CSVs are already in `import/`. To rebuild them from the API and Wikimon:

```bash
python scripts/fetch_api.py        # about 2 minutes
python scripts/fetch_wikimon.py    # about 35 minutes
python scripts/clean.py
docker compose exec app python -m app.load_data --force
docker compose restart app
```

## Data

### Sources

- [Digimon API](https://digi-api.com) (JSON): 1,488 Digimon with their levels, types, attributes, fields, skills, first release years, descriptions, pictures, and evolutions.
- [Wikimon](https://wikimon.net): English names for Digimon and skills, plus levels for Digimon the API left without one. I read its pages through its wiki API, 50 pages per request and at least 60 seconds apart, as its robots.txt asks.

### Size

5,441 nodes (1,488 Digimon, 3,773 skills, and 180 level, type, attribute, and field nodes) and 26,523 relationships, plus 41,452 `SIMILAR` links from the Graph Data Science plugin. The Digimon alone are under 5,000 records, but the queries run on the relationships: 15,551 evolution links, through which Agumon can reach 1,046 other Digimon within three evolutions.

### Cleaning (`scripts/clean.py`)

- Evolutions are listed on both Digimon, so I read only the "next evolution" lists, after checking that they contain every link.
- I removed seven entries that aren't real skills: four leftover wiki footnotes, such as `[N 2]`, and three placeholders ("N/A", "???", and "??"). I also stripped footnote markers from other skill names and descriptions, and kept each skill once when the API lists it twice for the same Digimon.
- 141 Digimon had no level in the API. I filled 15 from Wikimon; the other 126 have none in either source (Wikimon lists most as "No Level"), so they don't appear in level filters or one-level-up routes.
- Digimon and skills use their English names, with the Japanese name stored as `japaneseName` when it differs by more than spacing, punctuation, or capitals. That applies to 420 Digimon and 515 skills.
- In Japanese names, words before the main "mon" word join onto it and words after it stay separate: `Were Garurumon` becomes `WereGarurumon`, and `Apollomon Darkness Mode` stays as it is. Every name has one space before a part in parentheses, and a mode after a colon moves into parentheses: `Imperialdramon: Dragon Mode` becomes `Imperialdramon (Dragon Mode)`. Official English spellings stay as they are, such as ChaosGallantmon Core.
- When Wikimon lists several English names, I use the first and drop pronunciation notes such as "(Shoutmon Times Two)".
- Skill English names come from Bandai's Digimon Dictionary or an English anime episode, as cited on Wikimon. Skills whose English names come only from games or cards keep their Japanese name.
- Descriptions and evolution conditions swap Japanese Digimon names (those ending in "mon") for English ones, and descriptions also swap skill names in parentheses, such as `(Baby Flame)` to `(Pepper Breath)`. Names that are also plain words, such as Demon, are flagged instead.

### Level names

The API uses Japanese level names; the app shows the English ones:

| Japanese | English | Stage |
|---|---|---|
| Baby I | Fresh | 1 |
| Baby II | In-Training | 2 |
| Child | Rookie | 3 |
| Adult | Champion | 4 |
| Perfect | Ultimate | 5 |
| Ultimate | Mega | 6 |
| Armor | Armor | – |
| Hybrid | Hybrid | – |
| Unknown | Unknown | – |

The title mixes the two on purpose: "Baby" is the Japanese first level and "Mega" is the English last one.

### Review lists

What the cleaning could not settle goes into `review/review_lists_new.xlsx`, one tab per list:

| Tab | Rows | What it holds |
|---|---|---|
| Names auto-fixed | 96 | Digimon matched to a Wikimon page after a spelling fix or a redirect, to spot-check |
| Names unmatched | 1 | Digimon with no Wikimon page (Great King Sukamon) |
| Name collisions | 30 | Digimon that share an English name, or whose English name is another Digimon's Japanese name |
| Skills messy | 29 | Skills with more than one Digimon Dictionary or anime name |
| Skills not found | 83 | Skills missing from their Digimon's Wikimon page (they keep their Japanese name) |
| Levels filled | 15 | Levels that came from Wikimon |
| Levels still missing | 126 | Digimon with no level in either source |
| Descriptions flagged | 250 | Descriptions that mention a name that is also a word (such as Demon) or a Japanese level word (such as Adult or Perfect) |
| Descriptions changed | 618 | Every description with a swapped name, before and after |
| Removed junk | 24 | The footnote and placeholder skills, once for each Digimon that listed them |

The three name tabs, Skills messy, and Descriptions flagged have a "Your choice" column. I review a copy saved as `review/review_lists.xlsx`: `scripts/clean.py` applies its "Your choice" values on the next run and never overwrites it.

## Why Neo4j

The data is mostly relationships: 15,551 evolution links among 1,488 Digimon, more than ten per Digimon on average, including 194 pairs that can evolve into each other. In MongoDB, each Digimon would be a document with an array of evolution references, so a route takes one lookup per step, and `$graphLookup` returns the Digimon it reaches, not the route between them. Cassandra and Redis are built for lookups by key, not for following links of unknown length. Neo4j returns the route itself, and its Graph Data Science plugin ranks Digimon by how many shortest routes pass through them and compares them by shared traits.

## Data model

```mermaid
graph LR
  D((Digimon)) -- EVOLVES_TO --> D
  D -. SIMILAR .-> D
  D -- AT_LEVEL --> L((Level))
  D -- HAS_TYPE --> T((Type))
  D -- HAS_ATTRIBUTE --> A((Attribute))
  D -- BELONGS_TO --> F((Field))
  D -- KNOWS_SKILL --> S((Skill))
```

| Node | Properties |
|---|---|
| Digimon | number, name, japaneseName, baseName, releaseYear, hasXAntibody, description, imageLink |
| Level | name, japaneseName, stage |
| Type, Attribute, Field | name |
| Skill | number, name, japaneseName, description |

| Relationship | Properties | Used by |
|---|---|---|
| EVOLVES_TO | condition, stepUp | queries 2, 5, 6 |
| AT_LEVEL | source (API or Wikimon) | queries 1, 2, 5, 6, 7 |
| HAS_ATTRIBUTE, BELONGS_TO | | queries 1, 4, 7 |
| HAS_TYPE | | queries 1, 7 |
| KNOWS_SKILL | | query 7 |
| SIMILAR | score | query 7 |

- Uniqueness constraints on Digimon number, Skill number, and the name of each Level, Type, Attribute, and Field. Indexes on Digimon name, Japanese name, and release year.
- `stepUp` marks evolutions that go up exactly one level (Fresh to In-Training, and so on), so one-level-up routes stay fast.
- `baseName` groups versions of one Digimon (Agumon, Agumon (Black), and Agumon (X Antibody)) so the look-alikes can hide them.

## Queries

The Cypher is in `app/queries.py`. Outputs are in `notebooks/query_demos.ipynb`, with a screenshot per query in `screenshots/` (`q1_search.png` to `q7_look_alikes.png`, plus `detail_page.png`).

| # | Query | Type |
|---|---|---|
| 1 | Find every Digimon that matches chosen traits (name in English or Japanese, level, type, attribute, field) | Search |
| 2 | Find Digimon with between 10 and 20 evolution options at a chosen level | Range |
| 3 | List the Digimon first released between 1997 and 1999, and count how many debuted each year | Time-based |
| 4 | For each field, count its Digimon and break that count down by attribute | Aggregation |
| 5 | Find the shortest evolution route between two Digimon, optionally one level up at a time | Graph traversal |
| 6 | Rank the Digimon that the shortest evolution routes pass through (betweenness centrality) | Ranking |
| 7 | Find the five Digimon most similar to a chosen one, based on shared skills, types, attributes, fields, and levels | Similarity search |

## Extension components

- **Web UI** (`app/`): Flask, connected to Neo4j through the Python driver. Each form passes its inputs to its query as Cypher parameters.
- **Similarity search** (`cypher/gds.cypher`): the Graph Data Science node similarity algorithm scores two Digimon by their shared traits divided by all their distinct traits, leaving out "Unknown" and "No Data". It runs once at load time and stores each Digimon's 30 closest matches as `SIMILAR` relationships, so look-alikes load instantly.
- **Web scraping** (`scripts/fetch_wikimon.py`): English names and missing levels from Wikimon.

## Project structure

```
docker-compose.yml     Neo4j (with GDS) + the Flask app
Dockerfile             app image
requirements*.txt      Python packages (the app only needs requirements-app.txt)
app/                   Flask app, queries, loader
cypher/                constraints, LOAD CSV script, similarity step
import/                cleaned CSV files that Neo4j loads
scripts/               API download, Wikimon download, cleaning
review/                lists from the cleaning step
notebooks/             query demonstrations
screenshots/           screenshots of each query
```

## Challenges and what I learned

- **Two naming systems.** The API only uses Japanese names, so I matched each Digimon to a Wikimon page: 1,391 by exact title, 96 after a spelling fix or a redirect (such as `Imperialdramon(Dragon Mode)` to `Imperialdramon: Dragon Mode`), and one, Great King Sukamon, not at all. Some names even swap meanings: the Japanese Gargomon is the English Gargoylemon, and the English Gargomon is the Japanese Galgomon.
- **Messy English skill names.** One skill can have an anime name, several game names, and a card name, so I kept only Digimon Dictionary and anime names.
- **A dense graph.** Open-ended path queries grow fast, so every path query has a step limit and uses shortest paths.
- **Versions crowd the results.** Agumon's three closest matches are other Agumon versions, so the look-alikes hide versions that share a base name by default.
- I learned how to project in-memory graphs for the Graph Data Science plugin, and that precomputing a simple flag (`stepUp`) keeps a filtered shortest-path search fast.

## Credits

Data comes from the [Digimon API](https://digi-api.com) and [Wikimon](https://wikimon.net). Digimon names, pictures, and descriptions belong to Bandai and Toei Animation.
