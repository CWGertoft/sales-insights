"""Normalize source roles into dataset-supported analytical profiles."""

import unicodedata
from dataclasses import dataclass
from typing import Literal

BusinessRole = Literal[
    "product_manager",
    "key_account_manager",
    "brand_manager",
    "sales_manager",
    "generic",
]


@dataclass(frozen=True)
class RoleProfile:
    role: BusinessRole
    label: str
    priorities: str
    fallback_impact: str


ROLE_PROFILES: dict[BusinessRole, RoleProfile] = {
    "product_manager": RoleProfile(
        role="product_manager",
        label="Product Manager",
        priorities=(
            "Prioritize product performance, product mix, product revenue changes, "
            "and measurable product opportunities when they answer the question."
        ),
        fallback_impact=(
            "This finding can help a product manager decide which product results "
            "deserve closer review while keeping the wider sales context visible."
        ),
    ),
    "key_account_manager": RoleProfile(
        role="key_account_manager",
        label="Key Account Manager",
        priorities=(
            "The dataset has no customer or account entity. Prioritize recorded store "
            "and overall sales performance when relevant, but never describe stores as "
            "customers or claim account-level findings."
        ),
        fallback_impact=(
            "This finding can guide follow-up on recorded store and sales performance; "
            "account-level impact cannot be measured with the available data."
        ),
    ),
    "brand_manager": RoleProfile(
        role="brand_manager",
        label="Brand Manager",
        priorities=(
            "Prioritize brand contribution, brand revenue trends, and relevant product "
            "performance. Do not claim category findings because category analytics "
            "are not present in the verified result."
        ),
        fallback_impact=(
            "This finding can help a brand manager focus brand and product review on "
            "the recorded contribution to sales performance."
        ),
    ),
    "sales_manager": RoleProfile(
        role="sales_manager",
        label="Sales Manager",
        priorities=(
            "Prioritize overall revenue development, store performance, major "
            "deviations, and measurable business-wide opportunities."
        ),
        fallback_impact=(
            "This finding can help a sales manager prioritize the largest verified "
            "performance movement for management attention."
        ),
    ),
    "generic": RoleProfile(
        role="generic",
        label="Business User",
        priorities=(
            "Prioritize the most material verified finding that directly answers the "
            "question."
        ),
        fallback_impact=(
            "This finding identifies a measurable area for business review without "
            "assuming commercial effects that the dataset cannot establish."
        ),
    ),
}


def _role_key(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value.strip().lower())
    without_marks = "".join(
        character for character in normalized if not unicodedata.combining(character)
    )
    return " ".join(without_marks.split())


def role_profile(source_role: str) -> RoleProfile:
    normalized = _role_key(source_role)
    aliases: dict[str, BusinessRole] = {
        "produktchef": "product_manager",
        "product manager": "product_manager",
        "key account manager": "key_account_manager",
        "brand manager": "brand_manager",
        "forsaljningschef": "sales_manager",
        "sales manager": "sales_manager",
    }
    return ROLE_PROFILES[aliases.get(normalized, "generic")]
