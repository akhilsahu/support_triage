"""Category cues for the first layout, evidence search and section composition."""
from dataclasses import dataclass
from app.orchestra.ai.prompts.yullo.industry import INDUSTRIES, matches


@dataclass(frozen=True)
class CategoryBrief:
    preset: str
    section: str
    variant: str
    topic: str
    composition: str
    plot_cards: bool = False


_PROFILES = {
    "restaurant": CategoryBrief(
        "warm", "products", "list", "menu dishes prices specialties hours location",
        "Lead with menu highlights as products. Keep dish names, variants and prices together. Use a readable list."),
    "photography": CategoryBrief(
        "editorial", "portfolio", "grid_3col", "photographs collections films subjects captions",
        "Lead with a visual portfolio. Group distinct works and use their own captions and credits."),
    "real estate": CategoryBrief(
        "professional", "products", "grid_2col", "properties listings plots units site layout plot areas dimensions roads location prices amenities",
        "For a site plan lead with numbered plot cards as products, each citing its own area fact. Add a concise featured project overview and documented location. Preserve supplied units. Never imply approval, price or availability. For commercial developments, show documented unit types, dated base prices with units, payment stages and amenities in distinct sections. Keep payment account details off the landing page. Otherwise lead with documented listings or agency services. Keep each property's details together.", plot_cards=True),
    "science": CategoryBrief(
        "technical", "featured", "grid_2col", "missions projects discoveries instruments research imagery",
        "Lead with featured missions or research highlights. Associate imagery with its documented subject and credit."),
}


def category_brief(category: str | None, description: str | None, name: str | None = None) -> CategoryBrief | None:
    # A specific owner category outranks incidental subjects in the description.
    for value in (category, description, name):
        briefs = [brief for key, brief in _PROFILES.items() if matches(INDUSTRIES[key].category, value)]
        if len(briefs) == 1:
            return briefs[0]
        if briefs:
            break
    return None
