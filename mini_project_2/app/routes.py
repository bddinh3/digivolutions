"""CareerHub API routes, one per task in section 4 of the assignment.

Each route is labelled with the task number it satisfies. Lookups ignore capitals (see utils.ci).
Errors are raised as ApiError and sent as JSON by errors.py (Task 4.1); every failed request
returns {"status": ..., "error": ..., "message": ...}. Besides the errors listed for each route,
any route can return 503 if MongoDB is unreachable, or 500 on an unexpected fault.
"""

from flask import jsonify, request

from app import app
from app.db import companies, industries, jobs
from app.errors import ApiError
from app.utils import (DEGREES, EXPERIENCE_LEVELS, JOB_FIELDS, check_job_fields, ci, json_body,
                       next_job_id, parse_date, parse_job_id, parse_number, pick, refresh_views,
                       required_arg, resolve_company)

NO_ID = {"_id": 0}  # projection that leaves out MongoDB's internal _id

# field order for a new job document, matching the imported documents
JOB_ORDER = ["job_id", "title", "description", "responsibilities", "company", "education", "skills",
             "years_of_experience", "experience_level", "average_salary", "employment_type", "remote",
             "benefits", "posting_date", "closing_date", "job_posting_url"]


def job_list(query):
    """Find the jobs matching a query, in job_id order, and reply {"count": n, "jobs": [...]}."""
    found = list(jobs.find(query, NO_ID).sort("job_id", 1))
    return jsonify({"count": len(found), "jobs": found})


# Task 4.2 - Homepage
@app.route("/", methods=["GET"])
def home():
    """Welcome the user at the root URL.

    Parameters: none
    Responses:  200 with a JSON welcome message
    """
    return jsonify({"message": "Welcome to CareerHub, a mini job portal API!"}), 200


# Task 4.3 - Create a Job Post
@app.route("/create/jobPost", methods=["POST"])
def create_job_post():
    """Create a job post from a JSON body and store it in the jobs collection.

    Body (JSON object):
        required: title, company.name, company.industry (one of the CareerHub industries), company.headquarters
        optional: description, responsibilities, years_of_experience ("2-4"),
                  average_salary, employment_type, remote, benefits, posting_date and closing_date
                  ("YYYY-MM-DD"), job_posting_url, education {"level", "field"}, skills
        job_id is assigned by the server (highest job_id + 1); a job_id in the body is ignored.
    Responses:
        201 {"message", "job_id"}: the job was created, and its company and industry were recounted
        400 the body is not a JSON object, title or a company field is missing or empty, a field has the
            wrong type, the industry is unknown, the company details disagree with an existing company,
            or the body has an unknown field
    """
    body = json_body()
    body.pop("job_id", None)  # the server assigns job_id
    fields = check_job_fields(body, extra=("company",))
    if "title" not in fields:
        raise ApiError(400, "title is required")
    company = resolve_company(body.get("company"))

    values = {"job_id": next_job_id(), "company": company, **fields}
    job = {key: values[key] for key in JOB_ORDER if key in values}
    jobs.insert_one(job)
    refresh_views(company)
    return jsonify({"message": "Job post created successfully", "job_id": job["job_id"]}), 201


# Task 4.4 - View Job Details by ID
@app.route("/jobs/<job_id>", methods=["GET"])
def get_job(job_id):
    """Return the full details of one job.

    Parameters: job_id (path, whole number)
    Responses:  200 the job document
                400 job_id is not a whole number
                404 no job has this job_id
    """
    job = jobs.find_one({"job_id": parse_job_id(job_id)}, NO_ID)
    if job is None:
        raise ApiError(404, f"No job with job_id {job_id}")
    return jsonify(job)


# Task 4.5 - Industry Query
@app.route("/industries/<industry_name>/jobs", methods=["GET"])
def jobs_by_industry(industry_name):
    """Return the jobs in one industry, read from that industry's document in the industries collection.

    Parameters: industry_name (path, ignores capitals)
    Responses:  200 {"industry", "count", "jobs": [job cards]}; an industry with no jobs has count 0
                404 there is no industry with this name
    """
    doc = industries.find_one({"name": ci(industry_name)}, {"_id": 0, "name": 1, "job_count": 1, "jobs": 1})
    if doc is None:
        raise ApiError(404, f"No industry named {industry_name!r}")
    return jsonify({"industry": doc["name"], "count": doc["job_count"], "jobs": doc["jobs"]})


# Task 4.6 - Salary Range Query
@app.route("/jobs/salary", methods=["GET"])
def jobs_by_salary():
    """Return the jobs whose average_salary is within a range (both ends included).

    Parameters: min_salary and/or max_salary (query, numbers); at least one is required
    Responses:  200 {"count", "jobs"}
                400 neither parameter is given, one is not a number, or min_salary > max_salary
    """
    min_text = request.args.get("min_salary", "").strip()
    max_text = request.args.get("max_salary", "").strip()
    if not min_text and not max_text:
        raise ApiError(400, "Missing required query parameter: give min_salary, max_salary, or both")
    salary_range = {}
    if min_text:
        salary_range["$gte"] = parse_number("min_salary", min_text)
    if max_text:
        salary_range["$lte"] = parse_number("max_salary", max_text)
    if min_text and max_text and salary_range["$gte"] > salary_range["$lte"]:
        raise ApiError(400, "min_salary cannot be greater than max_salary")
    return job_list({"average_salary": salary_range})


# Task 4.7 - Posting Date Range Query
@app.route("/jobs/posted", methods=["GET"])
def jobs_by_posting_date():
    """Return the jobs posted between two dates, inclusive on both ends.

    Parameters: start_date and end_date (query, "YYYY-MM-DD", both required)
    Responses:  200 {"count", "jobs"}
                400 a date is missing or is not a real date, or start_date is after end_date
                    (design decision: a backwards range is the client's mistake, so it is rejected)
    """
    start = parse_date("start_date", required_arg("start_date"))
    end = parse_date("end_date", required_arg("end_date"))
    if start > end:
        raise ApiError(400, "start_date must be on or before end_date")
    # posting_date is a real date at midnight, so this compares dates, not text
    return job_list({"posting_date": {"$gte": start, "$lte": end}})


# Task 4.8 - Location Query
@app.route("/jobs/location/<location>", methods=["GET"])
def jobs_by_location(location):
    """Return the jobs in a location, which is the headquarters of the company that posted them.

    Parameters: location (path, the full headquarters text such as "New York, USA", ignores capitals;
                encode spaces as %20)
    Responses:  200 {"count", "jobs"}; a location with no jobs has count 0
    """
    return job_list({"company.headquarters": ci(location)})


# Task 4.9 - Skill Requirement Query 1: Single Value
@app.route("/jobs/skill", methods=["GET"])
def jobs_by_skill():
    """Return the jobs that require one skill. A query parameter is used because skills like CI/CD contain a slash.

    Parameters: skill_name (query, required, ignores capitals; encode & as %26 and + as %2B)
    Responses:  200 {"count", "jobs"}; a skill no job needs has count 0
                400 skill_name is missing
    """
    return job_list({"skills": ci(required_arg("skill_name"))})


# Task 4.10 - Skill Requirement Query 2: Multiple Values
@app.route("/jobs/skills", methods=["GET"])
def jobs_by_all_skills():
    """Return the jobs that require every one of several skills.

    Parameters: skills (query, required, comma-separated such as "English,Excel", ignores capitals)
    Responses:  200 {"count", "jobs"}
                400 skills is missing or lists no skill names
    """
    names = [name.strip() for name in required_arg("skills").split(",") if name.strip()]
    if not names:
        raise ApiError(400, "skills must list at least one skill name, separated by commas")
    # one array-membership condition per skill, all of which must hold
    return job_list({"$and": [{"skills": ci(name)} for name in names]})


# Task 4.11 - Employer Name Query
@app.route("/companies/<company_name>/jobs", methods=["GET"])
def jobs_by_company(company_name):
    """Return the jobs posted by one company, read from that company's document in the companies collection.

    Parameters: company_name (path, exact name ignoring capitals; encode spaces as %20)
    Responses:  200 {"company", "count", "jobs": [job cards]}
                404 there is no company with this name
    """
    doc = companies.find_one({"name": ci(company_name)}, {"_id": 0, "name": 1, "job_count": 1, "jobs": 1})
    if doc is None:
        raise ApiError(404, f"No company named {company_name!r}")
    return jsonify({"company": doc["name"], "count": doc["job_count"], "jobs": doc["jobs"]})


# Task 4.12 - Count Jobs per Industry
@app.route("/industries/job-counts", methods=["GET"])
def job_counts_by_industry():
    """Return every industry with its number of jobs, most jobs first (ties in alphabetical order).

    The counts are stored on each industry document and kept up to date after every create, update, and delete.
    Parameters: none
    Responses:  200 {"count", "industries": [{"industry", "job_count"}]}
    """
    docs = industries.find({}, {"_id": 0, "name": 1, "job_count": 1}).sort([("job_count", -1), ("name", 1)])
    counts = [{"industry": doc["name"], "job_count": doc["job_count"]} for doc in docs]
    return jsonify({"count": len(counts), "industries": counts})


# Task 4.13 - Top 5 Highest-Paying Jobs
@app.route("/jobs/top-salaries", methods=["GET"])
def top_paying_jobs():
    """Return the 5 jobs with the highest average_salary; ties go to the lower job_id (compared as numbers).

    Parameters: none
    Responses:  200 {"count", "jobs"}
    """
    top = list(jobs.find({}, NO_ID).sort([("average_salary", -1), ("job_id", 1)]).limit(5))
    return jsonify({"count": len(top), "jobs": top})


# Task 4.14 - List All Companies Hiring
@app.route("/companies/hiring", methods=["GET"])
def companies_hiring():
    """Return the companies that have at least one job posting, in alphabetical order.

    Parameters: none
    Responses:  200 {"count", "companies": [names]}
    """
    names = [doc["name"] for doc in companies.find({"job_count": {"$gt": 0}}, {"_id": 0, "name": 1})]
    names.sort(key=str.lower)  # alphabetical, ignoring capitals
    return jsonify({"count": len(names), "companies": names})


# Task 4.15 - Degree Requirement Query
@app.route("/jobs/degree/<degree_name>", methods=["GET"])
def jobs_by_degree(degree_name):
    """Return the jobs that require a degree level.

    Parameters: degree_name (path): Bachelors, Masters, PhD, Diploma, or Other, ignoring capitals
    Responses:  200 {"count", "jobs"}
                400 degree_name is not one of the five levels
    """
    return job_list({"education.level": pick(degree_name, DEGREES, "degree_name")})


# Task 4.16 - Job Experience Level Query
@app.route("/jobs/experience", methods=["GET"])
def jobs_by_experience():
    """Return the jobs at an experience level (worked out from the lower bound of years_of_experience).

    Parameters: experience_level (query, required): Entry Level, Mid Level, or Senior Level, ignoring capitals
    Responses:  200 {"count", "jobs"}
                400 experience_level is missing or is not one of the three levels
    """
    level = pick(required_arg("experience_level"), EXPERIENCE_LEVELS, "experience_level")
    return job_list({"experience_level": level})


# Task 4.17 - Update a Job Posting
@app.route("/jobs/<job_id>", methods=["PATCH"])
def update_job(job_id):
    """Partially update a job: only the fields in the body change.

    Parameters: job_id (path, whole number)
    Body (JSON object): any of the updatable fields in utils.JOB_FIELDS. job_id in the body is ignored
        (it never changes); company and experience_level cannot be set (experience_level follows
        years_of_experience).
    Responses:  200 {"message", "job_id", "updated_fields"}
                400 job_id is not a whole number, the body is not a JSON object, it has no updatable
                    fields, a field has the wrong type, or it has an unknown field
                404 no job has this job_id
    """
    job_id = parse_job_id(job_id)
    job = jobs.find_one({"job_id": job_id}, {"company": 1})
    if job is None:
        raise ApiError(404, f"No job with job_id {job_id}")
    body = json_body()
    body.pop("job_id", None)  # job_id never changes
    updates = check_job_fields(body)
    if not updates:
        raise ApiError(400, f"Send at least one field to update. Updatable fields: {', '.join(JOB_FIELDS)}")

    jobs.update_one({"job_id": job_id}, {"$set": updates})
    refresh_views(job["company"])  # the job card in its company and industry may have changed
    return jsonify({"message": f"Job {job_id} updated", "job_id": job_id, "updated_fields": list(updates)}), 200


# Task 4.18 - Delete a Job Posting
@app.route("/jobs/<job_id>", methods=["DELETE"])
def delete_job(job_id):
    """Delete one job, then recount its company and industry.

    Parameters: job_id (path, whole number)
    Responses:  200 {"message", "job_id"}
                400 job_id is not a whole number
                404 no job has this job_id
    """
    job_id = parse_job_id(job_id)
    job = jobs.find_one({"job_id": job_id}, {"company": 1})
    if job is None:
        raise ApiError(404, f"No job with job_id {job_id}")
    jobs.delete_one({"job_id": job_id})
    refresh_views(job["company"])
    return jsonify({"message": f"Job {job_id} deleted", "job_id": job_id}), 200


# Extra (not a graded task) - Web interface
@app.route("/ui", methods=["GET"])
def web_interface():
    """Serve the one-page web interface (app/static/index.html). It only calls the routes above.

    Parameters: none
    Responses:  200 the HTML page
    """
    return app.send_static_file("index.html")
