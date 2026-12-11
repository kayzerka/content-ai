"""Independent John Frawley house-selection boundary.

Only author-specific, source-certified rules may return READY.
Lilly recommendations must never be imported as Frawley evidence.
"""

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class FrawleyHouseDecision:
    doctrine: str
    status: str
    base_house: Optional[int]
    turned_house: Optional[int]
    resulting_radical_house: Optional[int]
    apply_allowed: bool
    reason_code: str
    provenance: tuple[str, ...]
    additional_death_houses: tuple[int, ...] = ()


def resolve_frawley_house(
    question: str,
    *,
    subject_role: str = "UNRESOLVED",
    proposition_type: str = "EVENT_OCCURRENCE",
    foreign_context: bool = False,
    matter_role: str | None = None,
) -> FrawleyHouseDecision:
    """Resolve the explicitly supplied foreign-ruler control route.

    ``foreign_context`` is deliberately explicit: a name or public office
    cannot infer it.  The source confirms the house rule, not event judgment.
    """
    # HORAR_SOURCE_DOCTRINE_V12
    if (subject_role == "FOREIGN_RULER" and foreign_context
            and proposition_type == "EVENT_OCCURRENCE"
            and matter_role in {None, "DEATH", "DEATH_MATTER_OF_PERSON"}):
        return FrawleyHouseDecision(
            doctrine="JOHN_FRAWLEY",
            status="SOURCE_RULE_CONFIRMED",
            base_house=6,
            turned_house=8,
            resulting_radical_house=1,
            apply_allowed=False,
            reason_code="FRAWLEY_2005_RULER_AND_BOTH_EIGHTH_HOUSES",
            provenance=("FRAWLEY_2005_HOUSE_MEANINGS_PP27_28","FRAWLEY_2005_EIGHTH_HOUSE_PP182_185"),
            additional_death_houses=(8,),
        )
    return FrawleyHouseDecision(
        doctrine="JOHN_FRAWLEY",
        status="HOUSE_DOCTRINE_UNRESOLVED",
        base_house=None,
        turned_house=None,
        resulting_radical_house=None,
        apply_allowed=False,
        reason_code="FRAWLEY_HOUSE_SELECTION_NOT_CERTIFIED",
        provenance=("FRAWLEY_INDEPENDENT_HOUSE_BOUNDARY_V1",),
    )
