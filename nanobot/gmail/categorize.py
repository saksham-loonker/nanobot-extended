"""Simple email categorization helpers."""

from __future__ import annotations


CATEGORY_LABELS = {
    "CATEGORY_PRIMARY": "Primary",
    "CATEGORY_SOCIAL": "Social",
    "CATEGORY_PROMOTIONS": "Promotions",
    "CATEGORY_UPDATES": "Updates",
    "CATEGORY_FORUMS": "Forums",
}


SOCIAL_DOMAINS = {
    "facebook.com",
    "twitter.com",
    "x.com",
    "instagram.com",
    "linkedin.com",
    "tiktok.com",
    "snapchat.com",
    "reddit.com",
    "discord.com",
    "github.com",
}


def categorize(
    label_ids: list[str] | None,
    sender: str,
    subject: str,
    snippet: str,
) -> str:
    labels = set(label_ids or [])
    for label, category in CATEGORY_LABELS.items():
        if label in labels:
            return category

    sender_lower = (sender or "").lower()
    subject_lower = (subject or "").lower()
    snippet_lower = (snippet or "").lower()

    if "no-reply" in sender_lower or "noreply" in sender_lower:
        return "Updates"

    for domain in SOCIAL_DOMAINS:
        if domain in sender_lower:
            return "Social"

    promo_keywords = ["sale", "discount", "deal", "newsletter", "promotion", "offer"]
    if any(k in subject_lower for k in promo_keywords) or any(
        k in snippet_lower for k in promo_keywords
    ):
        return "Promotions"

    update_keywords = ["invoice", "receipt", "statement", "alert", "security", "update"]
    if any(k in subject_lower for k in update_keywords) or any(
        k in snippet_lower for k in update_keywords
    ):
        return "Updates"

    return "Primary"
