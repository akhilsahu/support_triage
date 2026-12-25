"""First-preview guidance for a single payment card with documented terms."""
import re

CARD_LAYOUT = {
    "featured": "Rewards and limits",
    "products": "Fees and exceptions",
    "services": "Eligibility",
}
GUIDANCE = (
    "Start with the identified payment card. Use featured for rewards with caps and exclusions, "
    "products for fees with their units and conditions, and services for eligibility. "
    "Omit unsupported sections. Preserve complete table rows and distinguish debit from credit."
)


def _product_tokens(text):
    return set(re.findall(r"[a-z0-9]+", text.casefold().replace("cash back", "cashback"))) - {
        "card", "credit", "debit", "the", "new", "my", "space", "untitled"}


def matches_product(name, facts):
    # An issuer or payment-acceptance mention does not identify a card product.
    tokens = set(re.findall(r"[a-z0-9]+", (name or "").lower()))
    unnamed = not (tokens - {"my", "new", "space", "untitled"})
    if ("card" not in tokens and not unnamed) or tokens & {"cards", "comparison", "compare"}:
        return False
    subjects = {str(f.get("subject", "")).casefold() for f in facts}
    card_subjects = {s for s in subjects if re.search(r"\bcard\b", s)}
    if not card_subjects:
        return False
    named = _product_tokens(name or "")
    if unnamed and len({frozenset(_product_tokens(s)) for s in card_subjects}) != 1:
        return False
    if not unnamed and (not named or not any(_product_tokens(s) == named for s in card_subjects)):
        return False
    names = card_subjects if unnamed else {s for s in card_subjects if _product_tokens(s) == named}
    return any(re.search(r"cashback|eligib|waiver|surcharge|rewards?|fee|payment|instal+ment|credit limit|chip",
                         str(f.get("label", "")), re.I) for f in facts if str(f.get("subject", "")).casefold() in names)


def sections_from_facts(name, facts):
    """Use approved fact values intact when the content model returns no sections."""
    from app.yullo.schemas.appearance_preview import AppearancePreviewSection

    if not matches_product(name, facts):
        return []
    groups = {kind: [] for kind in CARD_LAYOUT}
    features = []
    signatures = set()
    product = _product_tokens(name or "")
    for fact in facts:
        subject, label = str(fact["subject"]), str(fact["label"])
        if not re.search(r"\bcard\b", subject, re.I) or (product and _product_tokens(subject) != product):
            continue
        if re.search(r"waiver|cashback|rewards?|benefits?", label, re.I):
            items = groups["featured"]
        elif re.search(r"fee|charge|penalty|interest", label, re.I):
            items = groups["products"]
        elif re.search(r"eligib|qualif", label, re.I):
            items = groups["services"]
        elif re.search(r"payment|chip|security|contactless|feature", label, re.I):
            items = features
        else:
            continue
        value = " · ".join(str(v) for v in (fact["value"], fact.get("note")) if v)
        key = (label.casefold(), value.casefold())
        if not value or not 0 < len(label) <= 120 or len(value) > 240 or key in signatures or len(items) >= 4:
            continue
        signatures.add(key)
        items.append(dict(key="fact:" + fact["id"], title=label, description=value,
                          source="grounded", sourceFactIds=[fact["id"]]))
    headings = dict(CARD_LAYOUT)
    if not groups["featured"]:
        groups["featured"] = features
        headings["featured"] = "Card features"
    return [AppearancePreviewSection.model_validate(dict(type=kind, heading=headings[kind], items=items))
            for kind, items in groups.items() if items]
