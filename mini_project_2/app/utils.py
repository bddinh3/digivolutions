"""Helpers shared by the CareerHub routes: case-insensitive matching, reading and checking
request input, and keeping the companies and industries views in sync with jobs.

Anything the client gets wrong is raised as ApiError(400, ...) or ApiError(404, ...),
which errors.py turns into a JSON error response (Task 4.1).
"""

import re
from datetime import datetime

from flask import request

from app.db import companies, industries, jobs
from app.errors import ApiError

DEGREES = ["Bachelors", "Masters", "PhD", "Diploma", "Other"]
EXPERIENCE_LEVELS = ["Entry Level", "Mid Level", "Senior Level"]


# CASE-INSENSITIVE MATCHING

def ci(value):
    """Query condition matching the whole value, ignoring capitals ("consulting" finds "Consulting").

    re.escape keeps characters such as the + in "C++" and the . in "Node.js" literal, and the
    condition also works on lists: {"skills": ci("sql")} finds jobs whose skills include "SQL".
    """
    return {"$regex": f"^{re.escape(value.strip())}$", "$options": "i"}


def pick(value, allowed, name):
    """Return the entry of `allowed` that equals value ignoring capitals, or reply 400 listing the options."""
    for option in allowed:
        if option.lower() == value.strip().lower():
            return option
    raise ApiError(400, f"{name} must be one of: {', '.join(allowed)}")


# READING THE REQUEST

def required_arg(name):
    """Return a query parameter's value, or reply 400 if it is missing or empty."""
    value = request.args.get(name, "").strip()
    if not value:
        raise ApiError(400, f"Missing required query parameter: {name}")
    return value


def parse_job_id(text):
    """Turn the job_id from the URL into an int, or reply 400 if it is not a whole number."""
    try:
        return int(text)
    except ValueError:
        raise ApiError(400, "job_id must be a whole number") from None


def parse_number(name, text):
    """Turn a query parameter into a number, or reply 400."""
    try:
        return float(text)
    except ValueError:
        raise ApiError(400, f"{name} must be a number") from None


def parse_date(name, text):
    """Turn "YYYY-MM-DD" into a datetime, or reply 400 (this also rejects dates like 2025-02-30)."""
    try:
        return datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        raise ApiError(400, f"{name} must be a real date in YYYY-MM-DD format") from None


def json_body():
    """Return the request's JSON body, or reply 400 if it is missing, malformed, or not a JSON object."""
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise ApiError(400, "The request body must be a JSON object, sent with Content-Type: application/json")
    return body


# CHECKING JOB FIELDS (CREATE AND UPDATE)
# each checker takes a field's name and value from the request and returns the value to store

def text(name, value):
    """A non-empty string, with surrounding spaces trimmed."""
    if not isinstance(value, str) or not value.strip():
        raise ApiError(400, f"{name} must be a non-empty string")
    return value.strip()


def year_range(name, value):
    """A range of years such as "2-4"."""
    value = text(name, value)
    if not re.fullmatch(r"\d+-\d+", value):
        raise ApiError(400, f'{name} must be a range of years such as "2-4"')
    return value


def salary(name, value):
    """A non-negative number. JSON true/false is rejected, because Python treats bool as a kind of int."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise ApiError(400, f"{name} must be a non-negative number")
    return value


def boolean(name, value):
    """JSON true or false (not the text "true")."""
    if not isinstance(value, bool):
        raise ApiError(400, f"{name} must be true or false")
    return value


def text_list(name, value):
    """A list of non-empty strings."""
    if not isinstance(value, list):
        raise ApiError(400, f"{name} must be a list of strings")
    return [text(name, item) for item in value]


def date(name, value):
    """A "YYYY-MM-DD" string, stored as a real date."""
    if not isinstance(value, str):
        raise ApiError(400, f"{name} must be a date in YYYY-MM-DD format")
    return parse_date(name, value)


def education(name, value):
    """An object with a level (one of DEGREES) and an optional field of study."""
    if not isinstance(value, dict) or "level" not in value or set(value) - {"level", "field"}:
        raise ApiError(400, f'{name} must look like {{"level": "Masters", "field": "Computer Science"}}')
    result = {"level": pick(text(f"{name}.level", value["level"]), DEGREES, f"{name}.level")}
    if "field" in value:
        result["field"] = text(f"{name}.field", value["field"])
    return result


# 4.17: the updatable fields, each with the checker for its type (create accepts the same fields)
JOB_FIELDS = {
    "title": text,
    "description": text,
    "responsibilities": text,
    "years_of_experience": year_range,
    "average_salary": salary,
    "employment_type": text,
    "remote": boolean,
    "benefits": text_list,
    "posting_date": date,
    "closing_date": date,
    "job_posting_url": text,
    "education": education,
    "skills": text_list,
}


def experience_level(years):
    """Label a year range like "3-5" by its lower bound: 0-2 Entry, 3-4 Mid, 5+ Senior (same rule as transform.py)."""
    lower = int(years.split("-")[0])
    if lower <= 2:
        return "Entry Level"
    if lower <= 4:
        return "Mid Level"
    return "Senior Level"


def check_job_fields(body, extra=()):
    """Check every job field in a request body and return the values to store.

    Unknown fields are rejected with 400. `extra` names other keys the caller handles itself
    (such as company on create). experience_level is never sent; it is recalculated from years_of_experience.
    """
    allowed = list(JOB_FIELDS) + list(extra)
    unknown = [key for key in body if key not in allowed]
    if unknown:
        raise ApiError(400, f"Unknown field(s): {', '.join(unknown)}. Allowed fields: {', '.join(allowed)}")
    clean = {key: JOB_FIELDS[key](key, value) for key, value in body.items() if key in JOB_FIELDS}
    if "years_of_experience" in clean:
        clean["experience_level"] = experience_level(clean["years_of_experience"])
    return clean


def resolve_company(value):
    """Check the company part of a new job post and link it to its companies document.

    name, industry, and headquarters are all required, and the industry must be one of the CareerHub industries.
    If the company already exists (same name, ignoring capitals), the job joins it, so its industry and
    headquarters must match; a new company gets the next company_id.
    """
    if not isinstance(value, dict):
        raise ApiError(400, 'company is required and must look like '
                            '{"name": "...", "industry": "...", "headquarters": "..."}')
    unknown = [key for key in value if key not in ("name", "industry", "headquarters")]
    if unknown:
        raise ApiError(400, f"Unknown company field(s): {', '.join(unknown)}. Allowed: name, industry, headquarters")
    name = text("company.name", value.get("name"))
    industry_name = text("company.industry", value.get("industry"))
    headquarters = text("company.headquarters", value.get("headquarters"))

    industry = industries.find_one({"name": ci(industry_name)}, {"name": 1})
    if industry is None:
        names = sorted(doc["name"] for doc in industries.find({}, {"name": 1}))
        raise ApiError(400, f"company.industry must be one of: {', '.join(names)}")

    existing = companies.find_one({"name": ci(name)})
    if existing is None:
        top = companies.find_one(sort=[("company_id", -1)])
        return {"company_id": top["company_id"] + 1, "name": name,
                "industry": industry["name"], "headquarters": headquarters}
    if industry["name"] != existing["industry"] or headquarters.lower() != existing["headquarters"].lower():
        raise ApiError(400, f"{existing['name']} is a {existing['industry']} company headquartered in "
                            f"{existing['headquarters']}, so company.industry and company.headquarters must match")
    return {key: existing[key] for key in ("company_id", "name", "industry", "headquarters")}


def next_job_id():
    """Task 4.3 design decision: a new job gets the highest job_id so far + 1 (the first new job is 380)."""
    return jobs.find_one(sort=[("job_id", -1)])["job_id"] + 1


# KEEPING THE VIEWS IN SYNC

# the short job card kept in companies and industries (the same shape transform.py writes)
JOB_CARD = {
    "job_id": "$job_id",
    "title": "$title",
    "company_name": "$company.name",
    "industry": "$company.industry",
    "headquarters": "$company.headquarters",
    "average_salary": "$average_salary",
    "employment_type": "$employment_type",
    "experience_level": "$experience_level",
    "posting_date": "$posting_date",
}


def recount(view, view_filter, job_filter):
    """Rebuild one company or industry document's job_count and job cards from the jobs collection."""
    summary = list(jobs.aggregate([
        {"$match": job_filter},
        {"$sort": {"job_id": 1}},
        {"$group": {"_id": None, "job_count": {"$sum": 1}, "jobs": {"$push": JOB_CARD}}},
    ]))
    job_count, cards = (summary[0]["job_count"], summary[0]["jobs"]) if summary else (0, [])
    view.update_one(view_filter, {"$set": {"job_count": job_count, "jobs": cards}})


def refresh_views(company):
    """After a job is created, updated, or deleted, recount its company and its industry from jobs.

    `company` is the job's company object. A brand-new company gets its companies document here.
    """
    companies.update_one({"company_id": company["company_id"]}, {"$setOnInsert": company}, upsert=True)
    recount(companies, {"company_id": company["company_id"]}, {"company.company_id": company["company_id"]})
    recount(industries, {"name": company["industry"]}, {"company.industry": company["industry"]})
