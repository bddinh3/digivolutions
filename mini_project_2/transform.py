"""
CareerHub data transformation (Task 2)
Reads the six relational CSV files in data/ and writes one JSON file per collection:

    json/jobs.json        one document per job, with its company, education, and skills filled in
    json/companies.json   one document per company, with a job card for each of its jobs
    json/industries.json  one document per industry, with a job card for each of its jobs

Each file has one document per line (JSON Lines), which is what mongoimport reads by default.
Dates are written as {"$date": "..."} so mongoimport stores them as real dates, not text.
Run it from the project folder with `python transform.py`.
"""

import csv
import json
from datetime import datetime
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
DATA_DIR = PROJECT_DIR / "data" # provided CSV files
OUT_DIR = PROJECT_DIR / "json" # where JSON files for mongoimport go


# HELPERS

def read_csv(file_name):
    """Return the rows of data/<file_name> as a list of dicts."""
    with open(DATA_DIR / file_name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def by_id(rows, id_column="id"):
    """Turn a list of CSV rows into a lookup table {id: row}, so joins are a single dict lookup."""
    return {int(row[id_column]): row for row in rows}


def to_date(text):
    """Turn "MM/DD/YYYY" into an Extended JSON date (midnight UTC) that mongoimport stores as a real date."""
    day = datetime.strptime(text, "%m/%d/%Y")
    return {"$date": day.strftime("%Y-%m-%dT00:00:00Z")}


def experience_level(years):
    """Label a year range like "3-5" by its lower bound: 0-2 Entry, 3-4 Mid, 5+ Senior."""
    lower = int(years.split("-")[0])
    if lower <= 2:
        return "Entry Level"
    if lower <= 4:
        return "Mid Level"
    return "Senior Level"


def job_card(job):
    """The short copy of a job that companies and industries keep in their jobs list."""
    return {
        "job_id": job["job_id"],
        "title": job["title"],
        "company_name": job["company"]["name"],
        "industry": job["company"]["industry"],
        "headquarters": job["company"]["headquarters"],
        "average_salary": job["average_salary"],
        "employment_type": job["employment_type"],
        "experience_level": job["experience_level"],
        "posting_date": job["posting_date"],
    }


# ONE BUILDER PER COLLECTION

def build_jobs(jobs, details, companies, industries, education, skills):
    """Join every job with its details, company, industry, education, and skills into one document."""
    docs = []
    for row in jobs:
        job_id = int(row["id"])
        detail = details[job_id]
        company = companies[int(row["company_id"])]
        industry = industries[int(company["industry_id"])]
        degree = education[int(row["education_id"])]
        # skills_requirement is a list written as text, e.g. "[14, 1, 2, 57, 4]"
        skill_ids = json.loads(row["skills_requirement"])

        docs.append({
            "job_id": job_id,
            "title": row["title"],
            "description": row["description"],
            "responsibilities": row["responsibilities"],
            # only the company fields jobs are searched by, the full profile lives in companies
            "company": {
                "company_id": int(company["id"]),
                "name": company["company_name"],
                "industry": industry["industry_name"],
                "headquarters": company["company_headquarters"],  # a job's location
            },
            "education": {"level": degree["level"], "field": degree["field"]},
            "skills": [skills[skill_id]["skill"] for skill_id in skill_ids],
            "years_of_experience": row["years_of_experience"],
            "experience_level": experience_level(row["years_of_experience"]),
            "average_salary": int(detail["average_salary"]),
            "employment_type": detail["employment_type"],
            "remote": detail["remote"] == "True",  # CSV has the words "True"/"False"
            "benefits": detail["benefits"].split(", "),
            "posting_date": to_date(detail["posting_date"]),
            "closing_date": to_date(detail["closing_date"]),
            "job_posting_url": detail["job_posting_url"],
        })
    return sorted(docs, key=lambda doc: doc["job_id"])


def build_companies(companies, industries, job_docs):
    """One document per company: its full profile plus a job card for each of its jobs."""
    cards = {}
    for job in job_docs:
        cards.setdefault(job["company"]["company_id"], []).append(job_card(job))

    docs = []
    for company_id, row in sorted(companies.items()):
        jobs = cards.get(company_id, [])
        docs.append({
            "company_id": company_id,
            "name": row["company_name"],
            "industry": industries[int(row["industry_id"])]["industry_name"],
            "headquarters": row["company_headquarters"],
            "size": row["company_size"],
            "type": row["company_type"],
            "website": row["company_website"],
            "description": row["company_description"],
            "job_count": len(jobs),
            "jobs": jobs,
        })
    return docs


def build_industries(industries, job_docs):
    """One document per industry: its profile plus a job card for each of its jobs."""
    cards = {}
    for job in job_docs:
        cards.setdefault(job["company"]["industry"], []).append(job_card(job))

    docs = []
    for industry_id, row in sorted(industries.items()):
        # an industry with no companies (Pharmaceuticals) still gets a document
        jobs = cards.get(row["industry_name"], [])
        docs.append({
            "industry_id": industry_id,
            "name": row["industry_name"],
            "industry_skills": row["industry_skills"].split(", "),
            "top_companies": row["top_companies"].split(", "),
            "trends": row["trends"].split(", "),
            "job_count": len(jobs),
            "jobs": jobs,
        })
    return docs


def write_json_lines(file_name, docs):
    """Save the documents to json/<file_name>, one document per line."""
    OUT_DIR.mkdir(exist_ok=True)
    with open(OUT_DIR / file_name, "w", encoding="utf-8", newline="\n") as f:
        for doc in docs:
            f.write(json.dumps(doc) + "\n")
    print(f"Wrote json/{file_name} ({len(docs)} documents)")


def main():
    """Read the CSVs, build the three collections, and write them out."""
    jobs = read_csv("jobs.csv")
    details = by_id(read_csv("jobs_detail.csv"), id_column="job_id")
    companies = by_id(read_csv("companies.csv"))
    industries = by_id(read_csv("industries.csv"))
    education = by_id(read_csv("education.csv"))
    skills = by_id(read_csv("skills.csv"))

    job_docs = build_jobs(jobs, details, companies, industries, education, skills)
    write_json_lines("jobs.json", job_docs)
    write_json_lines("companies.json", build_companies(companies, industries, job_docs))
    write_json_lines("industries.json", build_industries(industries, job_docs))


if __name__ == "__main__":
    main()
