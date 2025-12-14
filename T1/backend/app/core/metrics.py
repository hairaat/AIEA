from __future__ import annotations

from typing import Optional

from prometheus_client import Counter, Histogram

AI_INBOX_INGESTION_RUNS_TOTAL = Counter(
    "ai_inbox_ingestion_runs_total",
    "Total number of ingestion runs processed by the system.",
    labelnames=("run_source", "status"),
)

AI_INBOX_INGESTION_DURATION_MS = Histogram(
    "ai_inbox_ingestion_duration_ms_histogram",
    "Histogram of ingestion run durations measured in milliseconds.",
    buckets=(
        50,
        100,
        250,
        500,
        1_000,
        2_500,
        5_000,
        10_000,
        30_000,
        60_000,
    ),
)

AI_INBOX_GMAIL_ERRORS_TOTAL = Counter(
    "ai_inbox_gmail_errors_total",
    "Total Gmail API errors encountered while syncing mailboxes.",
    labelnames=("error_code",),
)

AI_INBOX_DRAFTS_GENERATED_TOTAL = Counter(
    "ai_inbox_drafts_generated_total",
    "Total AI-generated drafts produced for operators.",
)

AI_INBOX_REPLIES_SENT_TOTAL = Counter(
    "ai_inbox_replies_sent_total",
    "Total replies sent from operator drafts via Gmail.",
)


def record_ingestion_run(run_source: str, status: str, duration_ms: Optional[int]) -> None:
    """Record metrics for a completed ingestion run."""

    AI_INBOX_INGESTION_RUNS_TOTAL.labels(run_source=run_source, status=status).inc()
    if duration_ms is not None:
        AI_INBOX_INGESTION_DURATION_MS.observe(float(duration_ms))


def record_gmail_error(error_code: str) -> None:
    """Increment the Gmail error counter for the provided error code."""

    AI_INBOX_GMAIL_ERRORS_TOTAL.labels(error_code=error_code).inc()


def record_draft_generated() -> None:
    """Increment the counter for generated drafts."""

    AI_INBOX_DRAFTS_GENERATED_TOTAL.inc()


def record_reply_sent() -> None:
    """Increment the counter for replies sent."""

    AI_INBOX_REPLIES_SENT_TOTAL.inc()
