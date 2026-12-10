# CareerHub

A mini job portal API built with MongoDB, Flask, and Docker. CareerHub reshapes six relational CSV files of 380 job postings into MongoDB documents and serves them through a Flask API and a small web interface.

![The three collections in the careerhub database](schema_diagram.png)

## Features

- **Job search:** find jobs by industry, salary range, posting dates, location, company, degree, or experience level, or by skills
- **Quick overviews:** the five highest-paying jobs, how many jobs each industry has, and every company that's hiring
- **Posting and editing:** add a new job, or change or remove an existing one
- **Web interface:** a one-page site at `/ui` that makes everything visually easier and more appealing :3
- **One-command setup** with Docker Compose

## Getting Started

### Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (includes Docker Compose)

That's the only thing to install, since the API and the database both run in containers.

### 1. Start the containers

From the project folder:

```bash
docker compose up -d
```

| Service | Image | Host port | What it does |
|---|---|---|---|
| `mongodb` | `mongo:8.0.32` | `27017` | The MongoDB server with the `careerhub` database |
| `app` | `python:3.12.15-slim` | **`5001`** | Installs `requirements.txt`, then runs the Flask API |

### 2. Load the data

```bash
docker compose exec mongodb mongoimport --db careerhub --collection jobs --file /data/import/jobs.json --drop
docker compose exec mongodb mongoimport --db careerhub --collection companies --file /data/import/companies.json --drop
docker compose exec mongodb mongoimport --db careerhub --collection industries --file /data/import/industries.json --drop
```

- `/data/import` is the project's `json/` folder, mounted into the MongoDB container by `docker-compose.yml`.
- `--drop` empties each collection before importing, so running the commands again resets the data to prevent duplicates.
- The three commands should report 380, 100, and 20 documents imported, with 0 failed.

### 3. Try it

The API is published on **port 5001**. Open <http://localhost:5001/> for the welcome message, then try any route from the [API reference](#api-reference), or open <http://localhost:5001/ui> for the [web interface](#web-interface).

In [Postman](https://www.postman.com/), put query parameters in the **Params** tab, and send JSON bodies with **Body → raw → JSON**.

### Stop everything

```bash
docker compose down
```

The database is kept in the `mongo-data` volume, so the data is still there next time.

### Transforming the CSVs

`transform.py` turns the six CSV files in `data/` into the three JSON files in `json/`. The JSON files are already included, so this is only needed if the CSVs change:

```bash
docker compose run --rm app python transform.py
```

## Web Interface

Open <http://localhost:5001/ui> for a one-page site that uses the same API routes, so everything can be tried without Postman.

![The Top paying tab, showing the five highest-paying jobs](screenshots/ui_top_paying.png)

| Tab | What you can do | Routes it calls |
|---|---|---|
| **Search jobs** | Search by industry, salary range, posting dates, location, skills (one, or several separated by commas), company, degree, or experience level | 4.5–4.11, 4.15, 4.16 |
| **Top paying** | See the five highest-paying jobs | 4.13 |
| **Companies** | Filter the list of hiring companies, then open one to see its jobs | 4.14, 4.11 |
| **Industries** | See how many jobs each industry has, then open one to see its jobs | 4.12, 4.5 |
| **Post a job** | Fill in a form to create a job post | 4.3 |

Each job card has **Details** (4.4), an edit button (4.17), and a delete button that asks to confirm first (4.18). Results can be sorted by salary or posting date, and errors show the API's message.

![The Industries tab, with a bar for each industry's job count](screenshots/ui_industries.png)

## API Reference

All routes are at `http://localhost:5001`, and all lookup values are case-insensitive. Searches return `{"count": n, "jobs": [...]}` with full job documents, except 4.5 and 4.11, which return short [job cards](#mongodb-data-model). Use 4.4 for a job's full details.

### Routes

| Task | Method | Route | Parameters | Example request |
|---|---|---|---|---|
| 4.2 | GET | `/` | none | `GET http://localhost:5001/` |
| 4.3 | POST | `/create/jobPost` | JSON body ([below](#creating-a-job-post)) | `POST http://localhost:5001/create/jobPost` |
| 4.4 | GET | `/jobs/<job_id>` | `job_id` (path, whole number) | `GET http://localhost:5001/jobs/0` |
| 4.5 | GET | `/industries/<industry_name>/jobs` | `industry_name` (path) | `GET http://localhost:5001/industries/consulting/jobs` |
| 4.6 | GET | `/jobs/salary` | `min_salary`, `max_salary` (query, numbers; give one or both) | `GET http://localhost:5001/jobs/salary?min_salary=60000&max_salary=80000` |
| 4.7 | GET | `/jobs/posted` | `start_date`, `end_date` (query, `YYYY-MM-DD`, both required, inclusive) | `GET http://localhost:5001/jobs/posted?start_date=2025-03-01&end_date=2025-03-31` |
| 4.8 | GET | `/jobs/location/<location>` | `location` (path, the full headquarters text) | `GET http://localhost:5001/jobs/location/New%20York,%20USA` |
| 4.9 | GET | `/jobs/skill` | `skill_name` (query) | `GET http://localhost:5001/jobs/skill?skill_name=CI/CD` |
| 4.10 | GET | `/jobs/skills` | `skills` (query, comma-separated; a job must need all of them) | `GET http://localhost:5001/jobs/skills?skills=Communication,Problem%20Solving` |
| 4.11 | GET | `/companies/<company_name>/jobs` | `company_name` (path, exact name) | `GET http://localhost:5001/companies/Quantum%20Finance%20Group/jobs` |
| 4.12 | GET | `/industries/job-counts` | none | `GET http://localhost:5001/industries/job-counts` |
| 4.13 | GET | `/jobs/top-salaries` | none | `GET http://localhost:5001/jobs/top-salaries` |
| 4.14 | GET | `/companies/hiring` | none | `GET http://localhost:5001/companies/hiring` |
| 4.15 | GET | `/jobs/degree/<degree_name>` | `degree_name` (path: Bachelors, Masters, PhD, Diploma, or Other) | `GET http://localhost:5001/jobs/degree/phd` |
| 4.16 | GET | `/jobs/experience` | `experience_level` (query: Entry Level, Mid Level, or Senior Level) | `GET http://localhost:5001/jobs/experience?experience_level=Entry%20Level` |
| 4.17 | PATCH | `/jobs/<job_id>` | `job_id` (path) and a JSON body with the fields to change ([below](#updating-a-job)) | `PATCH http://localhost:5001/jobs/380` |
| 4.18 | DELETE | `/jobs/<job_id>` | `job_id` (path) | `DELETE http://localhost:5001/jobs/380` |
| Extra (not a task) | GET | `/ui` | none | `GET http://localhost:5001/ui` |

In a query string, write `&` as `%26` and `+` as `%2B`, for example `?skill_name=R%26D` or `?skill_name=C%2B%2B`.

### Creating a job post

`title` and the three `company` fields are required (marked with an asterisk in the web form); every other field is optional.

```json
{
  "title": "Data Engineer",
  "company": {"name": "Quantum Finance Group", "industry": "Finance", "headquarters": "New York, USA"},
  "description": "Build and maintain data pipelines.",
  "years_of_experience": "3-5",
  "average_salary": 98000,
  "employment_type": "Full-time",
  "remote": true,
  "benefits": ["Health insurance", "Dental insurance"],
  "posting_date": "2025-11-15",
  "closing_date": "2025-12-15",
  "education": {"level": "Masters", "field": "Computer Science"},
  "skills": ["Python", "SQL"]
}
```

- `company.industry` must be one of the 20 CareerHub industries.
- If the company already exists, the job joins it, so its industry and headquarters must match. Otherwise, a new company is added to `companies`.
- `experience_level` isn't sent since it's worked out from `years_of_experience`, and a `job_id` in the body is ignored because the server assigns one.

### Updating a job

Send any of the [updatable fields](#design-decisions); only those change:

```json
{"title": "Senior Data Engineer", "average_salary": 120000}
```

### Examples

Run the tested examples below in order, since 4.17 and 4.18 use the job 4.3 creates (380). Searches that return full job documents only show the fields they search by.

<details>
<summary><b>4.2</b> Homepage: <code>GET /</code></summary>

Response `200`:

```jsonc
{"message": "Welcome to CareerHub, a mini job portal API!"}
```

</details>

<details>
<summary><b>4.3</b> Create a job post: <code>POST /create/jobPost</code></summary>

Body:

```json
{
  "title": "Data Engineer",
  "company": {"name": "Quantum Finance Group", "industry": "Finance", "headquarters": "New York, USA"},
  "description": "Build and maintain data pipelines.",
  "years_of_experience": "3-5",
  "average_salary": 98000,
  "employment_type": "Full-time",
  "remote": true,
  "benefits": ["Health insurance", "Dental insurance"],
  "posting_date": "2025-11-15",
  "closing_date": "2025-12-15",
  "education": {"level": "Masters", "field": "Computer Science"},
  "skills": ["Python", "SQL"]
}
```

Response `201`:

```jsonc
{"message": "Job post created successfully", "job_id": 380}
```

</details>

<details>
<summary><b>4.4</b> Job details: <code>GET /jobs/0</code></summary>

Response `200`:

```jsonc
{
  "job_id": 0,
  "title": "Data Analyst",
  "description": "Analyze financial data to identify trends and provide actionable insights.",
  "responsibilities": "Collect and analyze financial data, create reports, collaborate with financial teams.",
  "company": {"company_id": 0, "name": "Quantum Finance Group", "industry": "Finance", "headquarters": "New York, USA"},
  "education": {"level": "Bachelors", "field": "Finance or related field"},
  "skills": ["Data Analysis", "Excel", "Financial Modeling", "SQL", "Communication"],
  "years_of_experience": "2-4",
  "experience_level": "Entry Level",
  "average_salary": 75499,
  "employment_type": "Full-time",
  "remote": true,
  "benefits": ["Gym membership", "Health insurance", "Vision insurance"],
  "posting_date": "2025-03-01",
  "closing_date": "2025-03-22",
  "job_posting_url": "http://hines-white.com/"
}
```

</details>

<details>
<summary><b>4.5</b> Jobs in an industry: <code>GET /industries/consulting/jobs</code></summary>

Response `200`:

```jsonc
{
  "industry": "Consulting",
  "count": 30,
  "jobs": [
    {
      "job_id": 24,
      "title": "Software Developer",
      "company_name": "Insight Consulting",
      "industry": "Consulting",
      "headquarters": "Toronto, Canada",
      "average_salary": 104860,
      "employment_type": "Contract",
      "experience_level": "Mid Level",
      "posting_date": "2025-04-01"
    },
    {
      "job_id": 25,
      "title": "Full Stack Developer",
      "company_name": "Insight Consulting",
      "industry": "Consulting",
      "headquarters": "Toronto, Canada",
      "average_salary": 62724,
      "employment_type": "Part-time",
      "experience_level": "Mid Level",
      "posting_date": "2025-11-06"
    }
    // ... 28 more job cards
  ]
}
```

</details>

<details>
<summary><b>4.6</b> Salary range: <code>GET /jobs/salary?min_salary=60000&amp;max_salary=80000</code></summary>

Response `200`:

```jsonc
{
  "count": 64,
  "jobs": [
    {"job_id": 0, "title": "Data Analyst", "average_salary": 75499},
    {"job_id": 4, "title": "Corporate Sustainability Specialist", "average_salary": 77611},
    {"job_id": 25, "title": "Full Stack Developer", "average_salary": 62724}
    // ... 61 more jobs
  ]
}
```

</details>

<details>
<summary><b>4.7</b> Posting date range: <code>GET /jobs/posted?start_date=2025-03-01&amp;end_date=2025-03-31</code></summary>

Response `200`:

```jsonc
{
  "count": 43,
  "jobs": [
    {"job_id": 0, "title": "Data Analyst", "posting_date": "2025-03-01"},
    {"job_id": 29, "title": "Product Manager", "posting_date": "2025-03-27"},
    {"job_id": 34, "title": "AI Engineer", "posting_date": "2025-03-22"}
    // ... 40 more jobs
  ]
}
```

</details>

<details>
<summary><b>4.8</b> Location: <code>GET /jobs/location/New%20York,%20USA</code></summary>

Response `200`:

```jsonc
{
  "count": 25,
  "jobs": [
    {
      "job_id": 0,
      "title": "Data Analyst",
      "company": {
        "company_id": 0,
        "name": "Quantum Finance Group",
        "industry": "Finance",
        "headquarters": "New York, USA"
      }
    },
    {
      "job_id": 1,
      "title": "Quantitative Researcher",
      "company": {
        "company_id": 0,
        "name": "Quantum Finance Group",
        "industry": "Finance",
        "headquarters": "New York, USA"
      }
    },
    {
      "job_id": 2,
      "title": "Investment Analyst",
      "company": {
        "company_id": 0,
        "name": "Quantum Finance Group",
        "industry": "Finance",
        "headquarters": "New York, USA"
      }
    }
    // ... 22 more jobs
  ]
}
```

</details>

<details>
<summary><b>4.9</b> One skill: <code>GET /jobs/skill?skill_name=CI/CD</code></summary>

Response `200`:

```jsonc
{
  "count": 22,
  "jobs": [
    {
      "job_id": 20,
      "title": "DevOps Engineer",
      "skills": ["DevOps", "CI/CD", "Cloud Platforms", "Automation", "Communication"]
    },
    {
      "job_id": 26,
      "title": "DevOps Engineer",
      "skills": ["DevOps", "Cloud Platforms", "CI/CD", "Scripting", "Problem Solving"]
    },
    {
      "job_id": 38,
      "title": "DevOps Engineer",
      "skills": ["DevOps", "CI/CD", "Cloud Platforms", "Automation", "Communication"]
    }
    // ... 19 more jobs
  ]
}
```

</details>

<details>
<summary><b>4.10</b> Several skills: <code>GET /jobs/skills?skills=Communication,Problem%20Solving</code></summary>

Response `200`:

```jsonc
{
  "count": 90,
  "jobs": [
    {
      "job_id": 17,
      "title": "Business Analyst",
      "skills": ["Data Analysis", "Reporting", "Communication", "Problem Solving", "Excel"]
    },
    {
      "job_id": 21,
      "title": "Cloud Security Engineer",
      "skills": ["Cloud Platforms", "Security", "Threat Analysis", "Problem Solving", "Communication"]
    },
    {
      "job_id": 24,
      "title": "Software Developer",
      "skills": ["Python", "Java", "Agile Development", "Problem Solving", "Communication"]
    }
    // ... 87 more jobs
  ]
}
```

</details>

<details>
<summary><b>4.11</b> Jobs at a company: <code>GET /companies/Quantum%20Finance%20Group/jobs</code></summary>

Response `200`:

```jsonc
{
  "company": "Quantum Finance Group",
  "count": 3,
  "jobs": [
    {
      "job_id": 0,
      "title": "Data Analyst",
      "company_name": "Quantum Finance Group",
      "industry": "Finance",
      "headquarters": "New York, USA",
      "average_salary": 75499,
      "employment_type": "Full-time",
      "experience_level": "Entry Level",
      "posting_date": "2025-03-01"
    }
    // ... 2 more job cards
  ]
}
```

</details>

<details>
<summary><b>4.12</b> Jobs per industry: <code>GET /industries/job-counts</code></summary>

Response `200`:

```jsonc
{
  "count": 20,
  "industries": [
    {"industry": "Healthcare", "job_count": 34},
    {"industry": "Consulting", "job_count": 30},
    {"industry": "Education", "job_count": 27},
    {"industry": "Aerospace", "job_count": 24},
    {"industry": "Agriculture", "job_count": 24},
    {"industry": "E-commerce", "job_count": 24},
    {"industry": "Automotive", "job_count": 23},
    {"industry": "Real Estate", "job_count": 23},
    {"industry": "Energy", "job_count": 21},
    {"industry": "Tech", "job_count": 20},
    {"industry": "Legal", "job_count": 19},
    {"industry": "Construction", "job_count": 17},
    {"industry": "Manufacturing", "job_count": 16},
    {"industry": "Transport", "job_count": 16},
    {"industry": "Retail", "job_count": 15},
    {"industry": "Entertainment", "job_count": 14},
    {"industry": "Tourism", "job_count": 14},
    {"industry": "Telecommunication", "job_count": 13},
    {"industry": "Finance", "job_count": 6},
    {"industry": "Pharmaceuticals", "job_count": 0}
  ]
}
```

</details>

<details>
<summary><b>4.13</b> Top 5 salaries: <code>GET /jobs/top-salaries</code></summary>

Response `200`:

```jsonc
{
  "count": 5,
  "jobs": [
    {"job_id": 78, "title": "Cloud Architect", "average_salary": 149842},
    {"job_id": 58, "title": "Frontend Developer", "average_salary": 149573},
    {"job_id": 140, "title": "SEO Specialist", "average_salary": 148859},
    {"job_id": 309, "title": "Lab Technician", "average_salary": 148750},
    {"job_id": 23, "title": "UI/UX Designer", "average_salary": 148354}
  ]
}
```

</details>

<details>
<summary><b>4.14</b> Companies hiring: <code>GET /companies/hiring</code></summary>

Response `200`:

```jsonc
{
  "count": 100,
  "companies": [
    "AccuStrategy Group",
    "AeroFleet",
    "AeroMax Solutions",
    "AgroFarm Ltd",
    "AutoFusion",
    "AutoNext"
    // ... 94 more companies
  ]
}
```

</details>

<details>
<summary><b>4.15</b> Degree: <code>GET /jobs/degree/phd</code></summary>

Response `200`:

```jsonc
{
  "count": 12,
  "jobs": [
    {
      "job_id": 8,
      "title": "Research Scientist - Aerospace",
      "education": {"level": "PhD", "field": "Aerospace or Mechanical Engineering"}
    },
    {
      "job_id": 18,
      "title": "Machine Learning Researcher",
      "education": {"level": "PhD", "field": "Machine Learning"}
    },
    {
      "job_id": 61,
      "title": "AI Researcher",
      "education": {"level": "PhD", "field": "AI or related field"}
    }
    // ... 9 more jobs
  ]
}
```

</details>

<details>
<summary><b>4.16</b> Experience level: <code>GET /jobs/experience?experience_level=Entry%20Level</code></summary>

Response `200`:

```jsonc
{
  "count": 80,
  "jobs": [
    {
      "job_id": 0,
      "title": "Data Analyst",
      "years_of_experience": "2-4",
      "experience_level": "Entry Level"
    },
    {
      "job_id": 2,
      "title": "Investment Analyst",
      "years_of_experience": "1-3",
      "experience_level": "Entry Level"
    },
    {
      "job_id": 3,
      "title": "Renewable Energy Consultant",
      "years_of_experience": "2-4",
      "experience_level": "Entry Level"
    }
    // ... 77 more jobs
  ]
}
```

</details>

<details>
<summary><b>4.17</b> Update a job: <code>PATCH /jobs/380</code></summary>

Body:

```json
{"title": "Senior Data Engineer", "average_salary": 120000}
```

Response `200`:

```jsonc
{"message": "Job 380 updated", "job_id": 380, "updated_fields": ["title", "average_salary"]}
```

</details>

<details>
<summary><b>4.18</b> Delete a job: <code>DELETE /jobs/380</code></summary>

Response `200`:

```jsonc
{"message": "Job 380 deleted", "job_id": 380}
```

</details>

### Status codes

Every error has the same JSON shape: `{"status": ..., "error": ..., "message": ...}`.

| Code | When |
|---|---|
| 200 OK | The request worked! A search that matches nothing is still 200, with `count` 0. |
| 201 Created | A job post was created (4.3). |
| 400 Bad Request | The request has a mistake, such as a missing parameter, an incorrect value type, an unknown field, or a backwards range. |
| 404 Not Found | The job, industry, or company in the URL doesn't exist, or there is no such route. |
| 405 Method Not Allowed | The route exists, but not for that HTTP method. |
| 500 Internal Server Error | An unexpected error in the server's code. |
| 503 Service Unavailable | MongoDB can't be reached. |

For example:

`GET /jobs/999` → `404`

```json
{"status": 404, "error": "Not Found", "message": "No job with job_id 999"}
```

`GET /jobs/posted?start_date=2025-12-31&end_date=2025-03-01` → `400`

```json
{"status": 400, "error": "Bad Request", "message": "start_date must be on or before end_date"}
```

### Design decisions

- **`job_id` on create:** the highest `job_id` plus 1, so the first new job is 380.
- **Where new job postings go:** `jobs`. Creates, updates, and deletes only write to `jobs`, and the job's company and industry documents are then [rebuilt from it](#keeping-the-views-in-sync).
- **Updatable fields (4.17):** `title`, `description`, `responsibilities`, `years_of_experience`, `average_salary`, `employment_type`, `remote`, `benefits`, `posting_date`, `closing_date`, `job_posting_url`, `education`, and `skills`. Anything else returns 400. A `job_id` in the body is ignored, the company can't be changed, and `experience_level` updates with `years_of_experience`.
- **`start_date` after `end_date` (4.7):** returns 400 Bad Request, since a backwards range is a client mistake.

## How It Works

### Architecture

```
            you (browser, Postman)
                      │  http://localhost:5001
                      ▼
┌──────────────────────────────┐                  ┌──────────────────────────────┐
│  app                         │ ───────────────> │  mongodb                     │
│  python:3.12.15-slim         │  host "mongodb"  │  mongo:8.0.32                │
│  Flask API (run.py + app/)   │    port 27017    │  careerhub database          │
│  port 5000, published 5001   │                  │  json/ mounted for import    │
└──────────────────────────────┘                  └──────────────────────────────┘
```

The API reaches MongoDB by its service name, `mongodb`, since `localhost` inside a container means that container itself. The project folder is mounted into `app`, so `docker compose restart app` picks up code changes.

### From CSV tables to documents

`transform.py` resolves every link between the CSV files ahead of time, so no endpoint has to join collections.

| In the CSV files | In MongoDB |
|---|---|
| `jobs.id` and `jobs_detail.job_id` | One `jobs` document per job, keyed by `job_id` |
| `jobs.company_id` | A `company` object on the job, plus the full profile in `companies` |
| `company_id` → `companies.industry_id` → `industries.industry_name` | `company.industry` |
| `companies.company_headquarters` (a job's location) | `company.headquarters`, kept whole since not all locations were formatted the same |
| Skill ids as text: `"[14, 1, 2, 57, 4]"` | `skills`, a list of names |
| `jobs.education_id` | `education`, with `level` and `field` |
| Dates as `MM/DD/YYYY` | Dates, written as `{"$date": ...}` so `mongoimport` stores them as dates |
| Experience as a range: `"2-4"` | Kept as is, plus `experience_level` from the lower bound (0–2 Entry, 3–4 Mid, 5+ Senior) |
| `remote` as "True"/"False", and comma-separated lists | A boolean and real lists |

### MongoDB data model

| Collection | Point of view | Documents | What it holds | Tasks it answers |
|---|---|---|---|---|
| `jobs` | Job-centric (source of truth) | 380 | Every job's full details | 4.3, 4.4, 4.6–4.10, 4.13, 4.15–4.18 |
| `companies` | Company-centric | 100 | Each company's profile, its `job_count`, and a job card for each of its jobs | 4.11, 4.14 |
| `industries` | Industry-centric | 20 | Each industry's skills, top companies, and trends, its `job_count`, and a job card for each of its jobs | 4.5, 4.12 |

- **Points of view:** each collection looks at the same jobs from a different angle, so every query reads one collection.
- **Only searched fields are copied:** a job keeps the four company fields it's searched by, and the rest of the profile lives in `companies`.
- **Job cards** are the short copies of a job in `companies` and `industries`: `job_id`, `title`, `company_name`, `industry`, `headquarters`, `average_salary`, `employment_type`, `experience_level`, and `posting_date`.
- **Why three collections:** a skills view would repeat 1,900 job cards for one task the `skills` array already answers, and locations and degree levels have no data of their own.

### Keeping the views in sync

After every create, update, and delete, `refresh_views` in `app/utils.py` rebuilds the job's company and industry documents from `jobs` with one aggregation:

```python
jobs.aggregate([
    {"$match": {"company.company_id": 0}}, # this company's jobs
    {"$sort": {"job_id": 1}},
    {"$group": {"_id": None, "job_count": {"$sum": 1}, "jobs": {"$push": JOB_CARD}}},
])
```

## Known Limitations

- **Locations must match the full headquarters text**, so "Seattle, USA" and "Seattle, WA" are separate.
- **`job_id`s can repeat.** Deleting the newest job frees its id for the next one, and two posts created at the same instant could potentially get the same id.
- **There are no accounts**, so anyone who can reach port 5001 can create, update, or delete jobs.
- **The `app` container installs its packages on every start**, so it needs internet and a few seconds before the first request.
- **The web interface searches by one filter at a time**, since each search uses one API route.
- **New jobs must use one of the 20 existing industries**, which blocks typos but means no new industries can be added.

## Project Structure

```
├── app/
│   ├── static/
│   │   └── index.html     # web interface
│   ├── __init__.py        # creates Flask app and JSON settings
│   ├── db.py              # MongoDB connection (host from MONGO_HOST)
│   ├── errors.py          # Task 4.1
│   ├── routes.py          # Tasks 4.2–4.18
│   └── utils.py           # input checks, case-insensitive matching, keeping views in sync
├── data/                  # six CSV files project starts with
├── json/                  # transform.py's output, loaded with mongoimport
├── screenshots/           # images used in this README
├── transform.py           # Task 2
├── run.py                 # starts the Flask server
├── docker-compose.yml     # MongoDB and Flask services
├── requirements.txt       # Flask and PyMongo
├── schema_diagram.drawio  # Task 1: schema sketch in draw.io
├── schema_diagram.png     # Task 1: schema sketch image exported from draw.io
└── README.md
```

## AI Disclosure

I used generative AI (Claude) to help audit the code in `transform.py` and `index.html`, mainly for debugging and consolidation. Claude provided the idea to create function helpers to reduce redundant code. Most of `index.html` existed from a prior personal project on webpage development, but Claude aided in how to credit where icons originated from and how to implement some more complex elements. Lastly, Claude helped me in creating an outline for the README.md and proofread it for grammar mistakes.

## Acknowledgments

- This project began as an assignment for a graduate NoSQL databases course at Vanderbilt University, which provided the dataset.
- Built with [MongoDB](https://www.mongodb.com/), [Flask](https://flask.palletsprojects.com/), [PyMongo](https://pymongo.readthedocs.io/), and [Docker](https://www.docker.com/).
- The web interface's icons are from [Lucide](https://lucide.dev/) (ISC License). The search, plus, and trash icons first came from [Feather](https://feathericons.com/) (MIT License).
