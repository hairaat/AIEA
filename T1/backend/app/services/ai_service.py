from __future__ import annotations

import json
import logging
from typing import Final, Iterable, Optional

from app.core.config import settings
from app.core.constants import EMAIL_CATEGORIES, IMPORTANT_EMAIL_CATEGORIES

logger = logging.getLogger(__name__)

_ALLOWED_CATEGORIES: Final[set[str]] = set(EMAIL_CATEGORIES)

_CLASSIFICATION_SYSTEM_PROMPT = """You are an inbox triage assistant for a back-office operations team. Your job is to classify each email into a single category.

Only respond with a JSON object of the form:
{
  "category": "<ONE OF: INVOICE, CUSTOMER_SUPPORT, LEAD, ADMIN, PERSONAL>",
  "confidence": <number between 0 and 1>,
  "reason": "<one-sentence explanation>"
}

Instructions:
- Choose the category that best describes the sender's intent.
- If unsure, pick the closest category but keep confidence low.
- NEVER invent categories. Use ONLY the allowed labels: INVOICE, CUSTOMER_SUPPORT, LEAD, ADMIN, PERSONAL.
- Respond with valid JSON and nothing else."""

_CLASSIFICATION_RETRY_MESSAGE = "You MUST respond with valid JSON matching the required schema."

_REPLY_SYSTEM_PROMPT = """You are an email assistant drafting operator-approved replies.
- You must stay factual and avoid inventing commitments.
- You must follow the requested tone exactly.
- Replies should be short, respectful, and aligned with the operator's instructions.
- Prefer plain text paragraphs over bullet lists unless explicitly requested."""

_SUMMARY_SYSTEM_PROMPT = """You are an assistant summarising email threads for an operations analyst.
- Provide 3-5 bullet points covering the conversation evolution, noting who said what.
- Highlight action items, decisions, or outstanding questions.
- Stay objective and omit greetings or signatures.
- Cap the summary at 120 words."""

ALLOWED_TONES: Final[dict[str, str]] = {
    "professional": "Use a confident, clear tone with respectful formality.",
    "friendly": "Be warm and approachable while remaining professional.",
    "casual": "Keep it relaxed and conversational without slang or emojis.",
    "brief": "Provide a terse confirmation with minimal pleasantries.",
}

_HEURISTIC_KEYWORDS = {
    "INVOICE": {"invoice", "receipt", "payment due", "billing", "statement", "overdue"},
    "CUSTOMER_SUPPORT": {"issue", "problem", "support", "bug", "error", "help"},
    "LEAD": {"proposal", "quote", "pricing", "demo", "opportunity", "partnership", "lead"},
    "PERSONAL": {"birthday", "dinner", "party", "catch up", "family", "coffee"},
}


class AIService:
    """Email classifier using LLM when available, with fallback to heuristics."""

    def __init__(self) -> None:
        self._use_llm = bool(settings.OPENAI_API_KEY)
        self._client: Optional[object] = None

        if self._use_llm:
            try:
                from openai import OpenAI

                self._client = OpenAI(api_key=settings.OPENAI_API_KEY)
                logger.info("AIService initialized with LLM (model: %s)", settings.AI_MODEL_NAME)
            except ImportError:
                logger.warning(
                    "openai package not installed; falling back to heuristics. "
                    "Install via: pip install openai"
                )
                self._use_llm = False
            except Exception as exc:
                logger.warning("Failed to initialize OpenAI client: %s; falling back to heuristics", exc)
                self._use_llm = False
        else:
            logger.info("OPENAI_API_KEY not configured; using heuristic classification")

    def classify_email(self, subject: str, body_text: str) -> str:
        """Classify email using LLM if available, otherwise use heuristics."""

        sanitized_subject = subject[:120] if subject else ""
        logger.info("Classifying email", extra={"subject": sanitized_subject})

        category: Optional[str] = None
        confidence: float = 0.0
        reason: str = ""

        if self._use_llm and self._client:
            result = self._classify_with_llm(subject, body_text)
            if result:
                category, confidence, reason = result
            else:
                logger.info("LLM classification failed; using heuristics")

        if not category:
            category, confidence, reason = self._classify_with_heuristics(subject, body_text)

        final_category = category
        if confidence < 0.5:
            logger.info(
                "Confidence below threshold; defaulting to ADMIN",
                extra={"initial_category": category, "confidence": confidence},
            )
            final_category = "ADMIN"

        logger.info(
            "Classification result",
            extra={
                "subject": sanitized_subject,
                "category": final_category,
                "confidence": round(confidence, 3),
            },
        )

        return final_category

    def generate_reply(
        self,
        subject: str,
        category: str,
        latest_message: str,
        thread_summary: str,
        tone: str,
        operator_instructions: str | None = None,
    ) -> Optional[str]:
        """Generate a draft reply with guardrails against hallucination."""

        if not (self._use_llm and self._client):
            logger.info("LLM unavailable for reply generation")
            return None

        tone_key = tone.lower()
        tone_instruction = ALLOWED_TONES.get(tone_key, ALLOWED_TONES["professional"])

        conversation = [
            {
                "role": "user",
                "content": self._build_reply_prompt(
                    subject=subject,
                    category=category,
                    latest_message=latest_message,
                    thread_summary=thread_summary,
                    tone_instruction=tone_instruction,
                    operator_instructions=operator_instructions,
                ),
            }
        ]

        try:
            response = self._client.messages.create(
                model=settings.AI_MODEL_NAME,
                max_tokens=320,
                temperature=0.2,
                system=_REPLY_SYSTEM_PROMPT,
                messages=conversation,
            )
            draft = response.content[0].text.strip()
            draft = self._post_process_reply(draft)
            logger.info("Draft generated", extra={"subject": subject[:120], "category": category})
            return draft if draft else None
        except Exception as exc:  # pragma: no cover - network errors
            logger.warning("Reply generation failed: %s", exc)
            return None

    def summarise_thread(self, thread_messages: Iterable[str]) -> Optional[str]:
        if not (self._use_llm and self._client):
            return None

        content = "\n\n---\n\n".join(msg[:2000] for msg in thread_messages if msg)
        if not content:
            return None

        try:
            response = self._client.messages.create(
                model=settings.AI_MODEL_NAME,
                max_tokens=220,
                temperature=0,
                system=_SUMMARY_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": content}],
            )
            summary = response.content[0].text.strip()
            return summary if summary else None
        except Exception as exc:  # pragma: no cover - best-effort
            logger.debug("Thread summarisation failed: %s", exc)
            return None

    def _classify_with_llm(self, subject: str, body_text: str) -> Optional[tuple[str, float, str]]:
        """Call OpenAI API for classification. Returns None on failure."""

        base_message = self._build_classification_message(subject, body_text)
        attempts = [base_message, f"{base_message}\n\n{_CLASSIFICATION_RETRY_MESSAGE}"]

        for attempt_num, message in enumerate(attempts, start=1):
            try:
                response = self._client.messages.create(
                    model=settings.AI_MODEL_NAME,
                    max_tokens=200,
                    temperature=0,
                    system=_CLASSIFICATION_SYSTEM_PROMPT,
                    messages=[{"role": "user", "content": message}],
                )

                raw = response.content[0].text.strip()
                parsed = json.loads(raw)

                category = str(parsed.get("category", "")).upper()
                confidence = float(parsed.get("confidence", 0.0))
                reason = str(parsed.get("reason", "")).strip()

                if category not in _ALLOWED_CATEGORIES:
                    raise ValueError(f"Invalid category '{category}' returned by LLM")

                confidence = max(0.0, min(1.0, confidence))

                logger.debug(
                    "LLM classification succeeded",
                    extra={"attempt": attempt_num, "category": category, "confidence": confidence},
                )

                return category, confidence, reason

            except json.JSONDecodeError as exc:
                logger.info(
                    "LLM returned non-JSON response; retrying" if attempt_num == 1 else "LLM JSON parse failed",
                    extra={"attempt": attempt_num, "error": str(exc)},
                )
                continue
            except Exception as exc:  # pragma: no cover - network/errors
                logger.warning("LLM classification failed on attempt %s: %s", attempt_num, exc)
                break

        return None

    def _classify_with_heuristics(self, subject: str, body_text: str) -> tuple[str, float, str]:
        """Fallback heuristic classification based on keyword matching."""

        text = f"{subject}\n{body_text}".lower()

        for category, keywords in _HEURISTIC_KEYWORDS.items():
            for keyword in keywords:
                if keyword in text:
                    logger.debug("Heuristic match", extra={"category": category, "keyword": keyword})
                    return category, 0.8, f"Matched keyword '{keyword}'"

        logger.debug("Heuristic defaulting to ADMIN")
        return "ADMIN", 0.4, "Default fallback"

    def _build_classification_message(self, subject: str, body_text: str) -> str:
        trimmed_body = body_text[:2000] if body_text else ""
        return f"Subject: {subject or '(no subject)'}\n\nBody:\n{trimmed_body}"

    def _build_reply_prompt(
        self,
        subject: str,
        category: str,
        latest_message: str,
        thread_summary: str,
        tone_instruction: str,
        operator_instructions: str | None,
    ) -> str:
        segments = [
            f"Subject: {subject or '(no subject)'}",
            f"Detected category: {category}",
            f"Desired tone: {tone_instruction}",
        ]

        if thread_summary:
            segments.extend([
                "--- Conversation Summary ---",
                thread_summary.strip(),
            ])

        segments.extend([
            "--- Latest Message ---",
            latest_message[:4000] if latest_message else "(no body)",
        ])

        if operator_instructions:
            segments.extend(["--- Operator Instructions ---", operator_instructions.strip()])

        segments.append(
            "Draft a reply that addresses the sender's key points, stays within the requested tone, and avoids making commitments you cannot keep. Return only the reply text."
        )

        return "\n".join(segments)

    def _post_process_reply(self, draft: str) -> str:
        reply = draft.strip()
        if len(reply) > 1200:
            reply = reply[:1200].rsplit(" ", 1)[0].strip()
        placeholders = ["[Name]", "<Name>", "[Recipient]", "<Recipient>"]
        for placeholder in placeholders:
            if placeholder in reply:
                reply = reply.replace(placeholder, "there")
        if "Dear [" in reply:
            reply = reply.replace("Dear [", "Hello ").replace("]", "")
        return reply


def _contains_any(text: str, keywords: set[str]) -> bool:
    """Check if any keyword appears in text."""
    return any(keyword in text for keyword in keywords)
