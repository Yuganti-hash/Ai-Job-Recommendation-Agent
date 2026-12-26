"""Rule-based resume skill and section extraction service.

Uses a maintainable, configurable dictionary and deterministic regex matching.
Does not invent candidate information; returns empty lists when items are not found.
"""

from __future__ import annotations

import re
from copy import deepcopy
from typing import Optional

# Maintainable default dictionary of recognizable technical skills.
# Keys map directly to output categories.
DEFAULT_SKILLS_CONFIG: dict[str, list[str]] = {
    "programming_languages": [
        "Python",
        "Java",
        "JavaScript",
        "TypeScript",
        "C",
        "C++",
        "C#",
        "Go",
        "Rust",
        "Ruby",
        "PHP",
        "Kotlin",
        "Swift",
        "Scala",
        "R",
        "SQL",
        "Bash",
        "Shell",
        "HTML",
        "CSS",
    ],
    "frameworks": [
        "FastAPI",
        "Django",
        "Flask",
        "Spring Boot",
        "React",
        "Next.js",
        "Angular",
        "Vue.js",
        "Node.js",
        "Express.js",
        "ASP.NET",
        ".NET",
        "PyTorch",
        "TensorFlow",
        "Keras",
        "Scikit-learn",
        "Pandas",
        "NumPy",
        "SQLAlchemy",
        "Pydantic",
        "LangChain",
        "Tailwind CSS",
        "Bootstrap",
    ],
    "databases": [
        "PostgreSQL",
        "MySQL",
        "SQLite",
        "MongoDB",
        "Redis",
        "Elasticsearch",
        "Oracle",
        "SQL Server",
        "Cassandra",
        "DynamoDB",
        "Supabase",
        "Firebase",
        "pgvector",
    ],
    "tools": [
        "Git",
        "GitHub",
        "GitLab",
        "Docker",
        "Kubernetes",
        "AWS",
        "Azure",
        "GCP",
        "Terraform",
        "Jenkins",
        "GitHub Actions",
        "Linux",
        "Postman",
        "Jira",
        "Pytest",
        "Nginx",
        "RabbitMQ",
        "Apache Kafka",
        "Kafka",
        "Airflow",
        "Power BI",
        "Tableau",
        "VS Code",
        "Jupyter",
    ],
    "technical_concepts": [
        "REST API",
        "RESTful API",
        "GraphQL",
        "Microservices",
        "Machine Learning",
        "Deep Learning",
        "NLP",
        "Natural Language Processing",
        "Computer Vision",
        "CI/CD",
        "System Design",
        "Data Structures",
        "Algorithms",
        "ETL",
        "Unit Testing",
        "Agile",
        "Scrum",
        "OOP",
        "Object-Oriented Programming",
        "Cloud Computing",
        "Data Analysis",
        "Data Engineering",
        "DevOps",
        "API Development",
        "Web Development",
    ],
}

# Custom regex patterns for ambiguous tokens to prevent false-positive matches.
_SPECIAL_PATTERNS: dict[str, re.Pattern[str]] = {
    "Java": re.compile(r"(?<![A-Za-z0-9])Java(?!Script|script|\w)", re.IGNORECASE),
    "Git": re.compile(r"(?<![A-Za-z0-9])Git(?!Hub|Lab|\w)", re.IGNORECASE),
    "C": re.compile(r"(?:(?<=[\s,;/|(\[])|^)C(?=[\s,;/|)\]]|$)"),
    "R": re.compile(r"(?:(?<=[\s,;/|(\[])|^)R(?=[\s,;/|)\]]|$)"),
    "C++": re.compile(r"(?<![A-Za-z0-9])C\+\+(?![A-Za-z0-9+])", re.IGNORECASE),
    "C#": re.compile(r"(?<![A-Za-z0-9])C#(?![A-Za-z0-9#])", re.IGNORECASE),
    ".NET": re.compile(r"(?<![A-Za-z0-9])\.NET(?![A-Za-z0-9])", re.IGNORECASE),
    "Go": re.compile(r"(?:(?<=[\s,;/|(\[])|^)(?:Go|Golang)(?=[\s,;/|)\]]|$)"),
}

# Recognized resume section headings mapped to canonical section names.
_SECTION_HEADINGS: dict[str, re.Pattern[str]] = {
    "education": re.compile(
        r"^(?:education|academic background|academics|educational qualifications|qualifications)\s*:?$",
        re.IGNORECASE,
    ),
    "experience": re.compile(
        r"^(?:experience|work experience|professional experience|employment history|career history|internships)\s*:?$",
        re.IGNORECASE,
    ),
    "projects": re.compile(
        r"^(?:projects|key projects|personal projects|academic projects|selected projects|notable projects)\s*:?$",
        re.IGNORECASE,
    ),
    "other": re.compile(
        r"^(?:skills|technical skills|summary|professional summary|objective|certifications|certificates|awards|honors|publications|languages|interests|hobbies|references|achievements|volunteer|volunteering)\s*:?$",
        re.IGNORECASE,
    ),
}

_BULLET_PREFIX_RE = re.compile(r"^[\-\*\u2022\u2023\u25e6\u2043\u2219]+\s*")


def _compile_skill_pattern(skill: str) -> re.Pattern[str]:
    """Return a boundary-aware regex pattern for matching a skill token."""
    if skill in _SPECIAL_PATTERNS:
        return _SPECIAL_PATTERNS[skill]
    escaped = re.escape(skill)
    return re.compile(rf"(?<![A-Za-z0-9]){escaped}(?![A-Za-z0-9])", re.IGNORECASE)


def _match_skills(text: str, candidates: list[str]) -> list[str]:
    """Return sorted unique skills from `candidates` found in `text`."""
    found: list[str] = []
    seen: set[str] = set()
    for skill in candidates:
        key = skill.lower()
        if key in seen:
            continue
        if _compile_skill_pattern(skill).search(text):
            seen.add(key)
            found.append(skill)
    return sorted(found, key=str.lower)


def _extract_sections(text: str) -> dict[str, list[str]]:
    """Split resume text into education, experience, and projects line lists."""
    sections: dict[str, list[str]] = {
        "education": [],
        "experience": [],
        "projects": [],
    }
    current_section: Optional[str] = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        matched_heading: Optional[str] = None
        for section_name, pattern in _SECTION_HEADINGS.items():
            if pattern.match(line):
                matched_heading = section_name
                break

        if matched_heading is not None:
            current_section = matched_heading if matched_heading in sections else None
            continue

        if current_section is not None:
            cleaned_line = _BULLET_PREFIX_RE.sub("", line).strip()
            if cleaned_line:
                sections[current_section].append(cleaned_line)

    return sections


def get_default_skills_config() -> dict[str, list[str]]:
    """Return a copy of the default configurable skills dictionary."""
    return deepcopy(DEFAULT_SKILLS_CONFIG)


def extract_resume_info(
    text: str,
    skills_config: Optional[dict[str, list[str]]] = None,
) -> dict[str, list[str]]:
    """Extract structured skills, education, experience, and projects from resume text.

    Returns empty lists for any category or section that cannot be identified.
    """
    if not text or not text.strip():
        return {
            "technical_skills": [],
            "programming_languages": [],
            "frameworks": [],
            "databases": [],
            "tools": [],
            "education": [],
            "experience": [],
            "projects": [],
        }

    config = DEFAULT_SKILLS_CONFIG if skills_config is None else skills_config

    programming_languages = _match_skills(
        text, config.get("programming_languages", [])
    )
    frameworks = _match_skills(text, config.get("frameworks", []))
    databases = _match_skills(text, config.get("databases", []))
    tools = _match_skills(text, config.get("tools", []))
    concepts = _match_skills(text, config.get("technical_concepts", []))

    # Build deduplicated technical_skills union across all skill categories
    tech_seen: set[str] = set()
    technical_skills: list[str] = []
    for item in (*programming_languages, *frameworks, *databases, *tools, *concepts):
        key = item.lower()
        if key not in tech_seen:
            tech_seen.add(key)
            technical_skills.append(item)
    technical_skills.sort(key=str.lower)

    sections = _extract_sections(text)

    return {
        "technical_skills": technical_skills,
        "programming_languages": programming_languages,
        "frameworks": frameworks,
        "databases": databases,
        "tools": tools,
        "education": sections["education"],
        "experience": sections["experience"],
        "projects": sections["projects"],
    }
