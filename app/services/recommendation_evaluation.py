"""Offline evaluation metrics for semantic job recommendations.

Uses **manually labelled ground-truth relevance labels** supplied independently of
model cosine-similarity scores:
    relevance_label = 1  -> relevant job for the candidate resume
    relevance_label = 0  -> not relevant for the candidate resume

Never treats high cosine similarity as ground truth.
"""

from __future__ import annotations

import csv
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any


def precision_at_k(
    recommended_job_ids: Sequence[int],
    relevant_job_ids: set[int],
    k: int,
) -> float:
    """Compute Precision@K: fraction of top-K recommended jobs that are relevant."""
    if k <= 0:
        raise ValueError("k must be a positive integer.")
    top_k = list(recommended_job_ids[:k])
    if not top_k:
        return 0.0
    hits = sum(1 for job_id in top_k if job_id in relevant_job_ids)
    return hits / k


def recall_at_k(
    recommended_job_ids: Sequence[int],
    relevant_job_ids: set[int],
    k: int,
) -> float:
    """Compute Recall@K: fraction of all relevant jobs retrieved in the top-K list."""
    if k <= 0:
        raise ValueError("k must be a positive integer.")
    if not relevant_job_ids:
        return 0.0
    top_k = set(recommended_job_ids[:k])
    hits = len(top_k & relevant_job_ids)
    return hits / len(relevant_job_ids)


def reciprocal_rank(
    recommended_job_ids: Sequence[int],
    relevant_job_ids: set[int],
) -> float:
    """Compute Reciprocal Rank (1 / rank of the first relevant job, or 0.0)."""
    for rank, job_id in enumerate(recommended_job_ids, start=1):
        if job_id in relevant_job_ids:
            return 1.0 / rank
    return 0.0


def mean_reciprocal_rank(
    recommendations_by_resume: Mapping[int, Sequence[int]],
    relevant_by_resume: Mapping[int, set[int]],
) -> float:
    """Compute Mean Reciprocal Rank (MRR) across all labelled resumes."""
    resume_ids = [rid for rid, rel in relevant_by_resume.items() if rel]
    if not resume_ids:
        return 0.0
    total_rr = sum(
        reciprocal_rank(recommendations_by_resume.get(rid, ()), relevant_by_resume[rid])
        for rid in resume_ids
    )
    return total_rr / len(resume_ids)


def evaluate_recommendations(
    recommendations_by_resume: Mapping[int, Sequence[int]],
    relevant_by_resume: Mapping[int, set[int]],
    k: int = 10,
) -> dict[str, Any]:
    """Compute macro-averaged Precision@K, Recall@K, and MRR from manual relevance labels."""
    if k <= 0:
        raise ValueError("k must be a positive integer.")
    evaluated_ids = [rid for rid, rel in relevant_by_resume.items() if rel]
    if not evaluated_ids:
        return {
            "k": k,
            "resumes_evaluated": 0,
            "precision_at_k": 0.0,
            "recall_at_k": 0.0,
            "mrr": 0.0,
        }

    prec_sum = sum(
        precision_at_k(recommendations_by_resume.get(rid, ()), relevant_by_resume[rid], k)
        for rid in evaluated_ids
    )
    rec_sum = sum(
        recall_at_k(recommendations_by_resume.get(rid, ()), relevant_by_resume[rid], k)
        for rid in evaluated_ids
    )
    mrr = mean_reciprocal_rank(recommendations_by_resume, relevant_by_resume)

    count = len(evaluated_ids)
    return {
        "k": k,
        "resumes_evaluated": count,
        "precision_at_k": round(prec_sum / count, 4),
        "recall_at_k": round(rec_sum / count, 4),
        "mrr": round(mrr, 4),
    }


def load_relevance_labels_csv(csv_path: str | Path) -> dict[int, set[int]]:
    """Load manually labelled `resume_id,job_id,relevance_label` CSV ground truth.

    Rows with `relevance_label == 1` are included as relevant; `0` means not relevant.
    """
    path = Path(csv_path)
    required_cols = {"resume_id", "job_id", "relevance_label"}
    relevant_map: dict[int, set[int]] = {}

    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or not required_cols.issubset(
            {col.strip() for col in reader.fieldnames if col}
        ):
            raise ValueError(
                "Evaluation CSV must contain columns: resume_id, job_id, relevance_label."
            )

        for idx, row in enumerate(reader, start=2):
            resume_id = int(row["resume_id"].strip())
            job_id = int(row["job_id"].strip())
            label = int(row["relevance_label"].strip())
            if label not in (0, 1):
                raise ValueError(
                    f"Row {idx}: relevance_label must be 0 or 1, got {label}."
                )
            relevant_map.setdefault(resume_id, set())
            if label == 1:
                relevant_map[resume_id].add(job_id)

    return relevant_map
