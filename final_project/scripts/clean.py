"""Turn the cached API and Wikimon data into the CSV files Neo4j loads, plus the review lists.

Inputs
  data/raw/api/digimon/*.json        one record per Digimon (scripts/fetch_api.py)
  data/raw/wikimon/match.json        Digimon -> Wikimon page (scripts/fetch_wikimon.py)
  data/raw/wikimon/pages.json        Wikimon page text
  review/review_lists.xlsx           my reviewed copy: its "Your choice" columns are applied (optional)

Outputs
  import/*.csv                       nodes and relationships for LOAD CSV
  review/review_lists_new.xlsx       fresh lists to check, with my choices filled in
                                     (review_lists.xlsx is only read, never overwritten)
"""
import csv
import glob
import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW_API = ROOT / "data" / "raw" / "api" / "digimon"
RAW_WIKI = ROOT / "data" / "raw" / "wikimon"
IMPORT = ROOT / "import"
REVIEW = ROOT / "review" / "review_lists.xlsx"          # my reviewed copy (read only)
REVIEW_NEW = ROOT / "review" / "review_lists_new.xlsx"  # written on every run

# Japanese level name -> (English name, stage). Stage numbers the six main levels.
LEVELS = {
    "Baby I": ("Fresh", 1),
    "Baby II": ("In-Training", 2),
    "Child": ("Rookie", 3),
    "Adult": ("Champion", 4),
    "Perfect": ("Ultimate", 5),
    "Ultimate": ("Mega", 6),
    "Armor": ("Armor", None),
    "Hybrid": ("Hybrid", None),
    "Unknown": ("Unknown", None),
}
JUNK_SKILL = re.compile(r"^(\[N \d+\]|N/A|\?+)$")  # leftover wiki footnotes and placeholders, not skills
FOOTNOTE = re.compile(r"\s*\[(?:N )?\d+\]")  # wiki footnote markers left in API text: "[N 1]", "[2]"
ROMAN = re.compile(r"(?<=[A-Za-z])(?=[Ⅰ-ⅿ])")  # "LaserⅡ" -> "Laser Ⅱ" before NFKC
# API names that are also plain words ("Demon Lord", "Demon Man"): flagged, never swapped
PLAIN_WORDS = {"Demon"}
LEVEL_WORDS = re.compile(r"(?<![A-Za-z])(Baby I{1,2}|Child|Adult|Perfect|Ultimate)(?![A-Za-z])")


# ---------- text helpers ----------

def key(text):
    """Comparison key: ignores spaces, punctuation and capitals."""
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def split_paren(name):
    """'Agumon (Black)' -> ('Agumon', 'Black'); 'Lucemon: Falldown Mode' -> ('Lucemon', 'Falldown Mode')."""
    name = name.strip()
    m = re.match(r"^(.*?)\s*\(([^()]*)\)\s*$", name)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    m = re.match(r"^(.*?):\s+(.+)$", name)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return name, None


def _join_prefix(text):
    """'Were Garurumon' -> 'WereGarurumon'. Only the words up to the first '...mon' word are
    joined, so 'Apollomon Darkness Mode' and 'Chaos Lord' keep their spaces."""
    words = text.split()
    for i, w in enumerate(words):
        if w.lower().endswith("mon"):
            return " ".join(["".join(words[: i + 1])] + words[i + 1:])
    return " ".join(words)


def _space_parens(name, join_words):
    """One space before every '(...)' part; optionally join the name's prefix words."""
    out = []
    for part in re.split(r"(\([^()]*\))", name):
        if part.startswith("("):
            out.append(" " + part)
        elif part.strip():
            out.append(_join_prefix(part) if join_words else re.sub(r"\s+", " ", part.strip()))
    return "".join(out).strip()


def _tidy_parens(name):
    """'A(B (C))' -> 'A(B) (C)' and 'A: B (C)' -> 'A (B) (C)', so every extra part sits in
    its own parentheses at the end."""
    while True:
        new = re.sub(r"\(([^()]*?)\s*\(([^()]*)\)\)", r"(\1) (\2)", name)
        if new == name:
            break
        name = new
    m = re.match(r"^(.*?):\s*(.+)$", name)
    if m:
        rest = m.group(2)
        main, _, tail = rest.partition("(")
        name = f"{m.group(1).strip()} ({main.strip()})" + (f" ({tail}" if tail else "")
    return name


def format_japanese(api_name):
    """API names: prefix words joined, one space before each part in parentheses.
    'Black War Greymon(X-Antibody)' -> 'BlackWarGreymon (X-Antibody)'."""
    return _space_parens(_tidy_parens(api_name), join_words=True)


FULL_WIDTH = str.maketrans({"：": ": ", "（": " (", "）": ")"})


def format_english(name, wikimon_title=None, japanese=None):
    """Official English names keep their spelling; only the formatting is fixed.
    - 'Imperialdramon: Dragon Mode', or 'Imperialdramon Dragon Mode' on the page
      'Imperialdramon: Dragon Mode', becomes 'Imperialdramon (Dragon Mode)'.
    - Full-width '：（）' become ': ()', and 'X-Antibody' / 'X antibody' become 'X Antibody'.
    - A dub that only adds a reading, 'Shoutmon X2 (Shoutmon Times Two)', keeps the
      Japanese spelling, since the reading is not part of the name."""
    name = name.translate(FULL_WIDTH)
    if japanese and re.search(r"\(\s*\w+ Times ", name):
        return japanese
    name = re.sub(r"\bX[\s-]?antibody\b", "X Antibody", name, flags=re.I)
    if wikimon_title and ":" in wikimon_title and "(" not in name and ":" not in name:
        words = name.split()
        for i, w in enumerate(words[:-1]):
            if w.lower().endswith("mon"):
                name = " ".join(words[: i + 1]) + " (" + " ".join(words[i + 1:]) + ")"
                break
    return _space_parens(_tidy_parens(name), join_words=False)


def tidy_skill_english(name):
    """English skill names from Wikimon: drop a comment cut off by the field split, quotes and
    footnotes, and turn special characters into plain ones ('Nuclear LaserⅡ' -> 'Nuclear Laser II')."""
    t = re.sub(r"<!--.*", "", name)
    t = unicodedata.normalize("NFKC", ROMAN.sub(" ", t)).replace("ー", "-")  # Japanese long dash
    return FOOTNOTE.sub("", t).strip().strip('"').strip()


def names_pattern(names):
    """Regex for any of these names as whole words, longest first; None if there are none."""
    if not names:
        return None
    return re.compile(r"(?<![A-Za-z])(" + "|".join(
        re.escape(n) for n in sorted(names, key=len, reverse=True)) + r")(?![A-Za-z])")


def base_name(api_name):
    """Groups versions of one Digimon: 'Agumon (X-Antibody)' and 'Agumon (Black)' -> 'agumon'."""
    return key(api_name.split("(")[0])


KEEP_LAST_ARG = {"w", "at", "atk", "j2", "j", "w2"}


def wiki_clean(text):
    """Strip wiki markup from a short value and return plain text."""
    t = text or ""
    t = re.sub(r"<ref[^>]*/>", "", t)
    t = re.sub(r"<ref[^>]*>.*?</ref>", "", t, flags=re.S)
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    while True:  # innermost templates first
        new = re.sub(r"\{\{([^{}]*)\}\}", lambda m: _template_text(m.group(1)), t)
        if new == t:
            break
        t = new
    t = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", t)
    t = re.sub(r"<[^>]+>", "", t)
    t = t.replace("'''", "").replace("''", "")
    return re.sub(r"\s+", " ", t).strip(" ,;")


def _template_text(inner):
    parts = inner.split("|")
    return parts[-1] if parts[0].strip().lower() in KEEP_LAST_ARG and len(parts) > 1 else ""


def find_block(text, start_marker, open_at=None):
    """Return the inside of the first {{...}} template that starts at/after start_marker."""
    i = text.find(start_marker) if open_at is None else open_at
    if i < 0:
        return None
    i = text.find("{{", i)
    if i < 0:
        return None
    depth, j = 0, i
    while j < len(text) - 1:
        if text.startswith("{{", j):
            depth += 1
            j += 2
        elif text.startswith("}}", j):
            depth -= 1
            j += 2
            if depth == 0:
                return text[i + 2:j - 2]
        else:
            j += 1
    return None


def split_top(text, sep):
    """Split on sep only outside {{templates}}, [[links]] and <ref>...</ref>."""
    out, buf, depth, i = [], [], 0, 0
    while i < len(text):
        if text.startswith("{{", i) or text.startswith("[[", i):
            depth += 1
            buf.append(text[i:i + 2])
            i += 2
        elif (text.startswith("}}", i) or text.startswith("]]", i)) and depth > 0:
            depth -= 1
            buf.append(text[i:i + 2])
            i += 2
        elif text.startswith("<ref", i) and depth == 0:
            close = text.find(">", i)
            if close != -1 and text[close - 1] == "/":
                end = close + 1
            else:
                end = text.find("</ref>", i)
                end = len(text) if end == -1 else end + 6
            buf.append(text[i:end])
            i = end
        elif text[i] == sep and depth == 0:
            out.append("".join(buf))
            buf = []
            i += 1
        else:
            buf.append(text[i])
            i += 1
    out.append("".join(buf))
    return out


def template_params(block):
    params = {}
    for part in split_top(block, "|")[1:]:
        if "=" in part:
            k, v = part.split("=", 1)
            params[k.strip()] = v.strip()
    return params


def is_none_value(raw):
    c = wiki_clean(raw)
    return c in ("", "-", "--", "N/A") or raw.strip() in ("{{--}}", "{{N/A}}")


# ---------- Wikimon parsing ----------

def parse_page(text):
    """Return dub name, levels and attacks [(japanese name, [(english, source), ...]), ...]."""
    info = {"dub": None, "levels": [], "attacks": []}
    s2 = find_block(text, "{{S2")
    if s2:
        p = template_params(s2)
        if p.get("dub") and not is_none_value(p["dub"]):
            # Some pages list several dub names separated by <br>; the first is the main one.
            info["dub"] = wiki_clean(re.split(r"<br\s*/?>", p["dub"], flags=re.I)[0])
        for k in sorted((k for k in p if re.fullmatch(r"l\d+", k)), key=lambda k: int(k[1:])):
            lv = wiki_clean(p[k])
            if lv:
                info["levels"].append(lv)
    sec = text.find("=Attack Techniques=")
    if sec >= 0:
        end = text.find("\n=Evolution=", sec)
        t_block = find_block(text[sec:end if end > 0 else None], "{{T")
        if t_block:
            p = template_params(t_block)
            for k, v in p.items():
                m = re.fullmatch(r"name(\d*|l)", k)
                if not m:
                    continue
                suffix = m.group(1)
                names = []
                raw_d = p.get("d" + suffix, "")
                if raw_d and not is_none_value(raw_d):
                    for item in split_top(raw_d, ","):
                        english = wiki_clean(item)
                        if not english:
                            continue
                        if "{{DD" in item:
                            source = "Digimon Dictionary"
                        elif re.search(r"\{\{(rfe|S2Ep)\b", item):
                            source = "anime episode"
                        else:
                            source = "game/card"
                        names.append((english, source))
                info["attacks"].append((wiki_clean(v), names))
    return info


# ---------- review workbook ----------

def load_choices():
    """{(sheet, key): choice} from my reviewed copy of the lists."""
    choices = {}
    if not REVIEW.exists():
        return choices
    for sheet, df in pd.read_excel(REVIEW, sheet_name=None, dtype=str).items():
        if "Your choice" not in df.columns or "Key" not in df.columns:
            continue
        for _, row in df.iterrows():
            c = row.get("Your choice")
            if isinstance(c, str) and c.strip():
                choices[(sheet, str(row["Key"]))] = c.strip()
    return choices


def main():
    IMPORT.mkdir(exist_ok=True)
    REVIEW_NEW.parent.mkdir(exist_ok=True)
    choices = load_choices()
    review = defaultdict(list)

    recs = sorted((json.load(open(f, encoding="utf-8")) for f in glob.glob(str(RAW_API / "*.json"))),
                  key=lambda r: r["id"])
    ids = {r["id"] for r in recs}

    match = {}
    pages = {}
    if (RAW_WIKI / "match.json").exists():
        match = json.loads((RAW_WIKI / "match.json").read_text(encoding="utf-8"))
        pages = json.loads((RAW_WIKI / "pages.json").read_text(encoding="utf-8"))
    else:
        print("No Wikimon data yet: every name stays as the API wrote it.")
    parsed = {t: parse_page(txt) for t, txt in pages.items()}

    # ---- Digimon names ----
    digimon = {}
    for r in recs:
        api = r["name"]
        jp = format_japanese(api)
        m = match.get(api, {})
        page = parsed.get(m.get("title")) if m.get("title") else None
        if page and page["dub"]:
            english = format_english(page["dub"], m.get("title"), jp)
        else:  # no English name: keep the Japanese one, with a page's "Name: Mode" layout
            english = format_english(jp, m.get("title")) if ":" in (m.get("title") or "") else jp
        k = str(r["id"])
        auto = english  # before any choice, so collision rows (and their choices) stay listed
        if ("Name collisions", k) in choices:
            english = choices[("Name collisions", k)]
        if m.get("method") in ("spelling", "redirect"):
            review["Names auto-fixed"].append({
                "Key": k, "API name": api, "Wikimon page": m["title"], "English name used": english})
            if ("Names auto-fixed", k) in choices:
                english = choices[("Names auto-fixed", k)]
        elif match and not m.get("title"):
            review["Names unmatched"].append({"Key": k, "API name": api, "Name used": english})
            if ("Names unmatched", k) in choices:
                english = choices[("Names unmatched", k)]
        digimon[r["id"]] = {
            "number": r["id"],
            "name": english,
            "japaneseName": jp if key(jp) != key(english) else "",
            "autoName": auto,
            "autoJapanese": jp if key(jp) != key(auto) else "",
            "apiName": api,
            "baseName": base_name(api),
            "page": page,
        }

    # ---- name collisions ----
    by_english, by_japanese = defaultdict(list), defaultdict(list)
    for d in digimon.values():
        by_english[key(d["autoName"])].append(d)
        if d["autoJapanese"]:
            by_japanese[key(d["autoJapanese"])].append(d)
    for k_, group in by_english.items():
        jp_group = by_japanese.get(k_, [])
        if len(group) > 1 or jp_group:
            for d in group:
                review["Name collisions"].append({
                    "Key": str(d["number"]), "Name used": d["name"], "API name": d["apiName"],
                    "Same English name as": ", ".join(f"#{o['number']} {o['apiName']}"
                                                      for o in group if o is not d),
                    "Also the Japanese name of": ", ".join(f"#{o['number']} {o['name']}" for o in jp_group),
                })

    # ---- levels ----
    level_rows = [{"name": en, "japaneseName": jp if jp != en else "", "stage": st if st else ""}
                  for jp, (en, st) in LEVELS.items()]
    at_level = []
    for r in recs:
        api_levels = [x["level"] for x in r.get("levels") or [] if x["level"] in LEVELS]
        source = "API"
        if not api_levels:
            page = digimon[r["id"]]["page"]
            wiki_levels = [lv for lv in (page["levels"] if page else []) if lv in LEVELS]
            if wiki_levels:
                api_levels, source = wiki_levels, "Wikimon"
                review["Levels filled"].append({
                    "Key": str(r["id"]), "Digimon": digimon[r["id"]]["name"],
                    "Level (Japanese)": ", ".join(wiki_levels),
                    "Level (English)": ", ".join(LEVELS[x][0] for x in wiki_levels)})
            elif page:
                review["Levels still missing"].append({
                    "Key": str(r["id"]), "Digimon": digimon[r["id"]]["name"],
                    "Wikimon levels": ", ".join(page["levels"])})
        for lv in dict.fromkeys(api_levels):
            at_level.append({"number": r["id"], "level": LEVELS[lv][0], "source": source})

    # ---- skills ----
    skills = {}
    skill_users = defaultdict(list)
    candidates = defaultdict(lambda: defaultdict(set))  # skill id -> english -> {source}
    found_on_page = set()
    knows = []
    for r in recs:
        d = digimon[r["id"]]
        attacks = {}
        if d["page"]:
            for jp_name, names in d["page"]["attacks"]:
                attacks.setdefault(key(jp_name), names)
        listed = set()
        for s in r.get("skills") or []:
            if s["id"] in listed:  # the API repeats a few skills on the same Digimon
                continue
            listed.add(s["id"])
            if JUNK_SKILL.match(s["skill"].strip()):
                review["Removed junk"].append({
                    "Key": f"skill {s['id']}", "What": f"skill name {s['skill']!r}", "Where": d["name"],
                    "Why": "leftover wiki footnote" if s["skill"].startswith("[") else "placeholder name"})
                continue
            s["skill"] = FOOTNOTE.sub("", s["skill"]).strip()
            s["description"] = FOOTNOTE.sub("", s.get("description") or "")
            skills[s["id"]] = s
            skill_users[s["id"]].append(d["name"])
            knows.append({"number": r["id"], "skill": s["id"]})
            if key(s["skill"]) in attacks:
                found_on_page.add(s["id"])
                for english, source in attacks[key(s["skill"])]:
                    if source in ("Digimon Dictionary", "anime episode"):
                        candidates[s["id"]][tidy_skill_english(english)].add(source)

    skill_rows = []
    for sid, s in sorted(skills.items()):
        jp = s["skill"]
        cands = candidates.get(sid, {})
        distinct = {}
        for english in cands:
            distinct.setdefault(key(english), english)
        english = jp
        k = str(sid)
        if len(distinct) == 1:
            english = next(iter(distinct.values()))
        elif len(distinct) > 1:
            review["Skills messy"].append({
                "Key": k, "Japanese name": jp, "Used by": ", ".join(skill_users[sid][:6]),
                "English options": " | ".join(f"{e} ({', '.join(sorted(src))})" for e, src in cands.items()),
                "Name used": jp})
            if ("Skills messy", k) in choices:
                english = choices[("Skills messy", k)]
        skill_rows.append({"number": sid, "name": english,
                           "japaneseName": jp if key(jp) != key(english) else "",
                           "description": (s.get("description") or "").strip()})
    has_page = {d["name"] for d in digimon.values() if d["page"]}
    for sid in sorted(skills):
        if sid not in found_on_page and any(u in has_page for u in skill_users[sid]):
            review["Skills not found"].append({
                "Key": str(sid), "Skill": skills[sid]["skill"], "Used by": ", ".join(skill_users[sid][:6])})

    # ---- descriptions: swap Japanese Digimon names for English ones ----
    swap = {}        # API spelling -> English name, names ending in "mon" only
    word_names = {}  # the rest, and plain words like "Demon": flagged, not swapped
    for d in digimon.values():
        english = d["name"]
        if "(" not in d["apiName"]:  # prose wants 'MetalGreymon', not 'MetalGreymon (Vaccine)'
            english = re.sub(r"\s*\(.*\)$", "", english)
        if english == d["apiName"]:
            continue
        base = split_paren(d["apiName"])[0]
        is_name = base.lower().endswith("mon") and base not in PLAIN_WORDS
        (swap if is_name else word_names)[d["apiName"]] = english
    pattern, word_pattern = names_pattern(swap), names_pattern(word_names)

    def swap_digimon(text):
        return pattern.sub(lambda m: swap[m.group(1)], text) if pattern else text

    skill_english = {row["number"]: row["name"] for row in skill_rows}

    def swap_skills(text, skill_list):
        """Inside (...) only, e.g. '(Baby Flame)' -> '(Pepper Breath)', for this Digimon's skills."""
        names = {s["skill"]: skill_english[s["id"]] for s in skill_list
                 if s["id"] in skill_english and skill_english[s["id"]] != s["skill"]}
        pat = names_pattern(names)
        if not pat:
            return text
        # \x00...\x01 marks a swapped skill name so swap_names leaves it alone
        return re.sub(r"\(([^()]*)\)", lambda m: "(" + pat.sub(
            lambda x: "\x00" + names[x.group(1)] + "\x01", m.group(1)) + ")", text)

    def swap_names(text):
        """Japanese Digimon names -> English, outside the skill names swap_skills just put in."""
        parts = re.split(r"(\x00[^\x01]*\x01)", text)
        return "".join(p[1:-1] if p.startswith("\x00") else swap_digimon(p) for p in parts)

    digimon_rows = []
    for r in recs:
        d = digimon[r["id"]]
        en = [x["description"] for x in r.get("descriptions") or [] if x.get("language") == "en_us"]
        before = re.sub(r"\s+", " ", en[0]).strip() if en else ""
        # skills first: a skill like "V-mon Head" contains a Digimon name the name swap would change
        after = swap_names(swap_skills(before, r.get("skills") or []))
        k = str(r["id"])
        if after != before:
            review["Descriptions changed"].append({"Key": k, "Digimon": d["name"],
                                                   "Before": before, "After": after})
        reasons = []
        if word_pattern and word_pattern.search(after):
            reasons.append("mentions a name that is also a word: " + ", ".join(
                sorted({m.group(1) for m in word_pattern.finditer(after)})))
        if LEVEL_WORDS.search(after):
            reasons.append("mentions a Japanese level word: " + ", ".join(
                sorted({m.group(1) for m in LEVEL_WORDS.finditer(after)})))
        if reasons:
            review["Descriptions flagged"].append({"Key": k, "Digimon": d["name"],
                                                   "Why": "; ".join(reasons), "Description": after})
            if ("Descriptions flagged", k) in choices:
                after = choices[("Descriptions flagged", k)]
        images = r.get("images") or []
        year = str(r.get("releaseDate") or "")[:4]
        digimon_rows.append({
            "number": r["id"], "name": d["name"], "japaneseName": d["japaneseName"],
            "baseName": d["baseName"], "releaseYear": int(year) if year.isdigit() else "",
            "hasXAntibody": bool(r.get("xAntibody")), "description": after,
            "imageLink": images[0]["href"] if images else "",
        })

    # ---- traits and evolutions ----
    def trait_rows(field, label):
        rows, names = [], set()
        for r in recs:
            for x in r.get(field) or []:
                rows.append({"number": r["id"], "name": x[label]})
                names.add(x[label])
        return rows, [{"name": n} for n in sorted(names)]

    has_type, types = trait_rows("types", "type")
    has_attr, attrs = trait_rows("attributes", "attribute")
    belongs, fields = trait_rows("fields", "field")

    evolves = {}
    for r in recs:  # later-evolution lists already contain every link
        for e in r.get("nextEvolutions") or []:
            if e.get("id") in ids:
                # same name swap as the descriptions, so a route doesn't mix the two naming systems
                cond = re.sub(r"\s+", " ", (e.get("condition") or "").replace("}", "")).strip()
                evolves[(r["id"], e["id"])] = swap_digimon(cond)
    evo_rows = [{"from": a, "to": b, "condition": c} for (a, b), c in sorted(evolves.items())]

    # ---- write CSVs ----
    def write(name, rows, cols):
        with open(IMPORT / name, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)

    write("digimon.csv", digimon_rows, ["number", "name", "japaneseName", "baseName", "releaseYear",
                                        "hasXAntibody", "description", "imageLink"])
    write("levels.csv", level_rows, ["name", "japaneseName", "stage"])
    write("types.csv", types, ["name"])
    write("attributes.csv", attrs, ["name"])
    write("fields.csv", fields, ["name"])
    write("skills.csv", skill_rows, ["number", "name", "japaneseName", "description"])
    write("evolves_to.csv", evo_rows, ["from", "to", "condition"])
    write("at_level.csv", at_level, ["number", "level", "source"])
    write("has_type.csv", has_type, ["number", "name"])
    write("has_attribute.csv", has_attr, ["number", "name"])
    write("belongs_to.csv", belongs, ["number", "name"])
    write("knows_skill.csv", knows, ["number", "skill"])

    # ---- write review workbook ----
    order = ["Names auto-fixed", "Names unmatched", "Name collisions", "Skills messy", "Skills not found",
             "Levels filled", "Levels still missing", "Descriptions flagged", "Descriptions changed",
             "Removed junk"]
    editable = {"Names auto-fixed", "Names unmatched", "Name collisions", "Skills messy", "Descriptions flagged"}
    with pd.ExcelWriter(REVIEW_NEW, engine="openpyxl") as xl:
        for sheet in order:
            rows = review.get(sheet, [])
            df = pd.DataFrame(rows) if rows else pd.DataFrame({"Key": [], "Note": []})
            if sheet in editable:
                df["Your choice"] = [choices.get((sheet, str(k)), "") for k in df["Key"]]
            df.to_excel(xl, sheet_name=sheet, index=False)
            ws = xl.sheets[sheet]
            ws.freeze_panes = "A2"
            for col in ws.columns:
                width = max(len(str(c.value or "")) for c in col[:200])
                ws.column_dimensions[col[0].column_letter].width = min(max(10, width + 2), 70)

    print(f"Digimon {len(digimon_rows)}, skills {len(skill_rows)}, evolutions {len(evo_rows)}, "
          f"types {len(types)}, attributes {len(attrs)}, fields {len(fields)}")
    print(f"English names that differ from the API: {sum(1 for d in digimon.values() if d['japaneseName'])}; "
          f"English skill names: {sum(1 for s in skill_rows if s['japaneseName'])}")
    print("Review lists:", {s: len(review.get(s, [])) for s in order})


if __name__ == "__main__":
    main()
