"""Generate a deterministic, clearly labeled synthetic job dataset for Phase 4.

All companies, descriptions, and URLs (`synthetic.example.com`) are fictional.
This dataset is intended solely for local development, testing, and benchmarking
and contains no real job postings or personal data.

Usage:
    python scripts/generate_synthetic_jobs.py
"""

from __future__ import annotations

import csv
import json
import random
from pathlib import Path

OUTPUT_PATH = Path("data/jobs_synthetic.csv")
TARGET_ROWS = 550
SEED = 42

TITLES_BY_TRACK: dict[str, list[tuple[str, list[str]]]] = {
    "backend": [
        ("Backend Engineer", ["Python", "FastAPI", "PostgreSQL", "Docker", "REST API"]),
        ("Senior Backend Developer", ["Python", "Django", "PostgreSQL", "Redis", "AWS"]),
        ("API Platform Engineer", ["Go", "PostgreSQL", "Kubernetes", "Docker", "Microservices"]),
        ("Java Backend Engineer", ["Java", "Spring Boot", "MySQL", "Kafka", "Docker"]),
        ("Distributed Systems Engineer", ["Rust", "Go", "PostgreSQL", "Linux", "Kubernetes"]),
    ],
    "data": [
        ("Data Engineer", ["Python", "SQL", "PostgreSQL", "Airflow", "ETL"]),
        ("Analytics Engineer", ["SQL", "Python", "PostgreSQL", "Power BI", "Data Analysis"]),
        ("Senior Data Platform Engineer", ["Scala", "Python", "Kafka", "AWS", "Docker"]),
        ("Database Reliability Engineer", ["PostgreSQL", "Linux", "Bash", "Terraform", "AWS"]),
        ("BI Developer", ["SQL", "Tableau", "Power BI", "Python", "Data Analysis"]),
    ],
    "ml": [
        ("Machine Learning Engineer", ["Python", "PyTorch", "Scikit-learn", "Docker", "SQL"]),
        ("NLP Engineer", ["Python", "PyTorch", "NLP", "FastAPI", "pgvector"]),
        ("Applied AI Engineer", ["Python", "LangChain", "FastAPI", "PostgreSQL", "pgvector"]),
        ("Computer Vision Engineer", ["Python", "TensorFlow", "Computer Vision", "Docker", "Linux"]),
        ("MLOps Engineer", ["Python", "Kubernetes", "Docker", "AWS", "CI/CD"]),
    ],
    "fullstack": [
        ("Full Stack Engineer", ["TypeScript", "React", "Python", "FastAPI", "PostgreSQL"]),
        ("Frontend Engineer", ["TypeScript", "React", "Next.js", "Tailwind CSS", "Git"]),
        ("Web Application Developer", ["JavaScript", "Node.js", "Express.js", "MongoDB", "Docker"]),
        ("Product Software Engineer", ["TypeScript", "Vue.js", "Python", "PostgreSQL", "REST API"]),
        ("Cloud Full Stack Developer", ["TypeScript", "Angular", "ASP.NET", "SQL Server", "Azure"]),
    ],
    "devops": [
        ("DevOps Engineer", ["Docker", "Kubernetes", "Terraform", "AWS", "CI/CD"]),
        ("Site Reliability Engineer", ["Linux", "Kubernetes", "Python", "Prometheus", "AWS"]),
        ("Cloud Infrastructure Engineer", ["Terraform", "GCP", "Docker", "GitHub Actions", "Linux"]),
        ("Platform Engineer", ["Kubernetes", "Helm", "Docker", "PostgreSQL", "GitLab"]),
        ("QA Automation Engineer", ["Python", "Pytest", "CI/CD", "Postman", "Git"]),
    ],
}

COMPANIES = [
    "Northstar Analytics",
    "Crestline Software",
    "BlueMesa Cloud",
    "Cobalt Data Labs",
    "Evergreen Systems",
    "Harborview Tech",
    "Ironwood Digital",
    "Kestrel AI",
    "Loomis Platforms",
    "Meridian Networks",
    "Oakridge Computing",
    "Pinecone Works",
    "Quarry Solutions",
    "Redwood Informatics",
    "Silverline Engineering",
    "Sunburst Robotics",
    "Timberline Security",
    "Upland Ventures Tech",
    "Vanguardia Labs",
    "Windmill Software",
    "Alderwood Fintech",
    "Brightpath Health Tech",
    "Clearwater Logistics",
    "Driftwood Media Tech",
    "Elmstreet Commerce",
]

LOCATIONS = [
    "Remote",
    "Bengaluru, India",
    "Hyderabad, India",
    "Pune, India",
    "Mumbai, India",
    "Chennai, India",
    "Delhi NCR, India",
    "San Francisco, CA",
    "New York, NY",
    "Seattle, WA",
    "Austin, TX",
    "London, UK",
    "Berlin, Germany",
    "Toronto, Canada",
    "Singapore",
]

EXPERIENCE_LEVELS = ["Entry", "Mid", "Senior", "Lead"]
JOB_TYPES = ["Full-time", "Contract", "Hybrid", "Remote"]
DOMAINS = [
    "developer productivity tooling",
    "scalable hiring and talent platforms",
    "cloud telemetry and observability",
    "financial risk analytics",
    "enterprise document processing",
    "real-time logistics optimization",
    "healthcare data interoperability",
    "e-commerce personalization",
]


def generate_rows(count: int = TARGET_ROWS, seed: int = SEED) -> list[dict[str, str]]:
    """Build deterministic unique synthetic job postings."""
    rng = random.Random(seed)
    all_title_specs = [
        (track, title, skills)
        for track, items in TITLES_BY_TRACK.items()
        for title, skills in items
    ]

    # Build distinct (title, company, location) combinations first.
    seen_keys: set[tuple[str, str, str]] = set()
    rows: list[dict[str, str]] = []
    attempt = 0

    while len(rows) < count:
        attempt += 1
        if attempt > count * 40:
            raise RuntimeError("Could not generate enough unique job combinations.")

        track, base_title, base_skills = rng.choice(all_title_specs)
        company = rng.choice(COMPANIES)
        location = rng.choice(LOCATIONS)
        exp_level = rng.choice(EXPERIENCE_LEVELS)
        job_type = rng.choice(JOB_TYPES)

        title = base_title if exp_level == "Mid" or base_title.startswith("Senior ") else f"{exp_level} {base_title}"
        dedup_key = (title.lower(), company.lower(), location.lower())
        if dedup_key in seen_keys:
            continue
        seen_keys.add(dedup_key)

        domain = rng.choice(DOMAINS)
        extra_pool = ["Git", "Unit Testing", "Agile", "System Design", "Linux", "SQL", "REST API"]
        skills = list(dict.fromkeys(base_skills + rng.sample(extra_pool, k=2)))
        job_num = len(rows) + 1

        description = (
            f"[SYNTHETIC DATASET] {company} is hiring a {title} ({job_type}) in {location} "
            f"to contribute to {domain}. Responsibilities include designing reliable {track} "
            f"services, collaborating in an agile engineering team, writing automated tests, "
            f"and mentoring peers. Required technical stack includes {', '.join(skills)}."
        )

        rows.append(
            {
                "title": title,
                "company_name": company,
                "location": location,
                "description": description,
                "required_skills": json.dumps(skills),
                "experience_level": exp_level,
                "job_type": job_type,
                "source_url": f"https://synthetic.example.com/jobs/{job_num}",
            }
        )

    return rows


def main() -> None:
    """Write the synthetic job dataset to CSV."""
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    rows = generate_rows()
    fieldnames = [
        "title",
        "company_name",
        "location",
        "description",
        "required_skills",
        "experience_level",
        "job_type",
        "source_url",
    ]
    with OUTPUT_PATH.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Generated {len(rows)} synthetic job records -> {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
