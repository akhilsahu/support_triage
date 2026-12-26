"""Static task guidance. Space and source text can select rules but never supply them."""
from dataclasses import dataclass
import re
from typing import Literal

from app.config import settings


@dataclass(frozen=True)
class Industry:
    category: str
    evidence: str
    guidance: str
    visual: str


INDUSTRIES = {
    "restaurant": Industry(
        r"restaurant|cafe|café|bistro|kitchen|dining|dineout|eatery|bakery|catering|bar(?! association\b| exam\b| council\b)|pub|brewpub|brasserie|tavern|taproom",
        r"food menu|dinner menu|menu items|appetizers|main course|desserts|dish prices",
        "Keep each dish with its variant, portion, currency and price. Only state dietary or "
        "allergen information explicitly documented for that dish. Never infer allergy safety.",
        "Match the dish row to the correct size and price column. Check legends before reading dietary symbols.",
    ),
    "photography": Industry(
        r"photography|photographer|photographic|videography|videographer",
        r"photo shoot|photoshoot|wedding films|portrait session|photo package|photo gallery",
        "Keep works, credits and captions together. Distinguish portfolio examples from package "
        "deliverables, usage rights and confirmed booking availability.",
        "Distinguish visible features from captions. Do not infer authorship, licensing or identity from appearance.",
    ),
    "real estate": Industry(
        r"real estate|realty|realtor|brokerage|property listings",
        r"site plan|plot area|saleable area|carpet area|built up area|floor plan|basic sale price|bsp per",
        "Match project, unit, floor and area basis. Preserve units, rate dates and payment conditions. "
        "Distinguish base price from total cost. A listing or plan alone cannot establish availability or approval.",
        "Match property markers to the right plot or unit. Distinguish frontage from nearby roads and "
        "schematic positions from measured distances or verified access.",
    ),
    "science": Industry(
        r"science|scientific|aerospace|astronomy|space exploration|nasa|space agency",
        r"mission profile|orbital period|space telescope",
        "Keep results with their mission, instrument, units, observation date and stated uncertainty.",
        "Read axes, units, legends and scale. Distinguish illustrations from observations.",
    ),
}

STYLES = {
    "concise": "Prefer a short direct answer while keeping material conditions and citations.",
    "detailed": "Explain relevant steps and assumptions clearly, keeping the answer first.",
    "friendly": "Use a warm conversational tone and plain language.",
}


def matches(pattern: str, value: str | None) -> bool:
    if not isinstance(value, str):
        return False
    normalized = re.sub(r"[^\w]+|_", " ", value.casefold())
    return bool(re.search(rf"\b(?:{pattern})\b", normalized))


def industry_keys(category=None, description=None, name=None, evidence=None):
    # A specific category takes precedence over incidental mentions in other fields.
    for value in (category, description, name):
        keys = [key for key, rule in INDUSTRIES.items() if matches(rule.category, value)]
        if keys:
            return keys if len(keys) <= 2 else []
    sample = (evidence or "")[:4000]
    keys = [key for key, rule in INDUSTRIES.items() if matches(rule.evidence, sample)]
    return keys if len(keys) <= 2 else []


def with_guidance(base: str, task: Literal["chat", "extract", "appearance", "visual"], *,
                  category=None, description=None, name=None, evidence=None, tone=None) -> str:
    if settings.YULLO_GUIDANCE_VERSION == "v1":
        return base
    parts = [base]
    for key in industry_keys(category, description, name, evidence):
        rule = INDUSTRIES[key]
        parts.append(f"Where relevant to {key}, use these checks only with supported evidence. "
                     + (rule.visual if task == "visual" else rule.guidance))
    if task in ("chat", "visual") and tone in STYLES:
        parts.append(STYLES[tone])
    return "\n\n".join(parts)


def extraction_prompt(base: str, name: str, batch: str) -> str:
    return with_guidance(base, "extract", name=name, evidence=batch)
