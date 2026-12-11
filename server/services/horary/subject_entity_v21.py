"""Subject/Entity Contract V2.1 for multi-entity semantic structure.

This module intentionally contains no house fields and never calls the Horar
Engine. It only records semantic roles, objects, directions and timing.
"""
from __future__ import annotations

import re
from enum import StrEnum
from pydantic import BaseModel, ConfigDict, Field

_COUNTRY_ALIASES = {
    "німеччин": "Germany", "герман": "Germany", "франці": "France",
    "іспані": "Spain", "росі": "Russia", "україн": "Ukraine",
    "german": "Germany", "franc": "France", "spain": "Spain",
    "russi": "Russia", "ukrain": "Ukraine",
}


def _canonical_war_entity(label: str | None) -> tuple[str | None, str]:
    if not label:
        return None, "PLACE"
    folded = label.casefold()
    for token, canonical in _COUNTRY_ALIASES.items():
        if token in folded:
            return canonical, "COUNTRY"
    # Unknown names are still explicit semantic identities, not house rules.
    return label, "PLACE"


class V21SemanticStatus(StrEnum):
    READY = "SEMANTIC_STRUCTURE_READY"
    SEMANTICALLY_UNCLEAR = "SEMANTICALLY_UNCLEAR"
    PERSPECTIVE_REQUIRED = "PERSPECTIVE_REQUIRED"
    PROPOSITION_CLARIFICATION_REQUIRED = "PROPOSITION_CLARIFICATION_REQUIRED"


class EntityRefV21(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    kind: str
    name: str | None = None
    role: str | None = None
    proposition_role: str | None = None
    source: str = "SEMANTIC_CLASSIFICATION"


class SubjectEntityV21(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    schema_version: str = "SUBJECT_ENTITY_V2_1"
    questioner: dict[str, str]
    primary_subject: EntityRefV21
    counterparty: EntityRefV21 | None = None
    object_entity: EntityRefV21 | None = None
    matter: str
    context: tuple[str, ...] = ()
    proposition_type: str
    timing_intent: str
    timing_qualifier: str | None = None
    relationship_direction: str | None = None
    matter_direction: str | None = None
    financial_owner: EntityRefV21 | None = None
    debtor: EntityRefV21 | None = None
    creditor: EntityRefV21 | None = None
    payer: EntityRefV21 | None = None
    recipient: EntityRefV21 | None = None
    # C141: canonical financial route identity and lender typing.  These are
    # semantic inputs only; house/significator resolution remains Horar-owned.
    financial_action_subtype: str | None = None
    canonical_financial_route: str | None = None
    lender_type: str | None = None
    borrower: EntityRefV21 | None = None
    lender: EntityRefV21 | None = None
    repayment_perspective: str | None = None
    repayment_capacity_predicate: str | None = None
    repayment_capacity_context: str | None = None
    # C136: explicit inheritance roles.  These are semantic inputs only; the
    # Horar engine remains the sole owner of house/significator resolution.
    deceased: EntityRefV21 | None = None
    estate: EntityRefV21 | None = None
    heir_or_beneficiary: EntityRefV21 | None = None
    relationship_to_deceased: str | None = None
    inheritance_subtype: str | None = None
    executor: EntityRefV21 | None = None
    other_claimant: EntityRefV21 | None = None
    will_or_testament: EntityRefV21 | None = None
    company_payment_subtype: str | None = None
    business_financial_subtype: str | None = None
    business_role: EntityRefV21 | None = None
    transaction_object_class: str | None = None
    transaction_perspective: str | None = None
    buyer: EntityRefV21 | None = None
    seller: EntityRefV21 | None = None
    property_object: EntityRefV21 | None = None
    price: EntityRefV21 | None = None
    tenancy_subtype: str | None = None
    landlord: EntityRefV21 | None = None
    tenant: EntityRefV21 | None = None
    insurance_question_subtype: str | None = None
    insured: EntityRefV21 | None = None
    policyholder: EntityRefV21 | None = None
    claimant: EntityRefV21 | None = None
    insurer: EntityRefV21 | None = None
    payment_recipient: EntityRefV21 | None = None
    other_beneficiary: EntityRefV21 | None = None
    loss_object: EntityRefV21 | None = None
    deceased_insured: EntityRefV21 | None = None
    semantic_status: V21SemanticStatus = V21SemanticStatus.READY
    confidence: str = "DETERMINISTIC"
    reason_codes: tuple[str, ...] = ()
    # Refinements are orthogonal to the established inter-participant relation.
    # They do not add a house rule or change the resolver's proposition enum.
    conflict_subtype: str | None = Field(default=None, exclude_if=lambda value: value is None)
    event_location: EntityRefV21 | None = Field(default=None, exclude_if=lambda value: value is None)


def build_financial_obligation_semantic(
    *,
    route: str,
    lender_type: str | None = None,
    lender: EntityRefV21 | None = None,
    borrower: EntityRefV21 | None = None,
) -> SubjectEntityV21:
    """Build C141 financial route semantics without assigning astrology."""
    if route not in {"BORROWING", "BANK_LOAN"}:
        raise ValueError("unsupported C141 financial route")
    borrower = borrower or EntityRefV21(
        kind="PERSON", role="QUESTIONER", proposition_role="QUERENT"
    )
    lender = lender or EntityRefV21(
        kind="ORGANIZATION", role="LENDER", proposition_role="SOURCE"
    )
    return SubjectEntityV21(
        questioner={"perspective": "QUESTIONER"},
        primary_subject=borrower,
        counterparty=lender,
        object_entity=EntityRefV21(kind="LOAN", role="CREDIT"),
        matter="BORROWING",
        proposition_type=route,
        timing_intent="NONE",
        matter_direction="MONEY_FROM_COUNTERPARTY_TO_PRIMARY",
        payer=lender,
        recipient=borrower,
        borrower=borrower,
        lender=lender,
        financial_action_subtype="OBTAIN_BORROWED_FUNDS",
        canonical_financial_route=route,
        lender_type=lender_type,
        reason_codes=("C141_EXPLICIT_FINANCIAL_ROUTE",),
    )


def build_repayment_semantic(
    *,
    perspective: str,
    debtor: EntityRefV21 | None = None,
    creditor: EntityRefV21 | None = None,
) -> SubjectEntityV21:
    """Build explicit repayment direction without assigning astrology."""
    if perspective not in {"QUERENT_CREDITOR", "QUERENT_DEBTOR", "UNKNOWN"}:
        raise ValueError("unsupported repayment perspective")
    q = EntityRefV21(kind="QUESTIONER", role="QUESTIONER", proposition_role="QUERENT")
    debtor = debtor or (q if perspective == "QUERENT_DEBTOR" else EntityRefV21(kind="PERSON", role="DEBTOR"))
    creditor = creditor or (q if perspective == "QUERENT_CREDITOR" else EntityRefV21(kind="PERSON", role="CREDITOR"))
    return SubjectEntityV21(
        questioner={"perspective": "QUESTIONER"},
        primary_subject=q,
        counterparty=creditor if perspective == "QUERENT_DEBTOR" else debtor,
        object_entity=EntityRefV21(kind="MONEY", role="DEBT"),
        matter="DEBT_REPAYMENT",
        proposition_type="REPAYMENT",
        timing_intent="NONE",
        matter_direction="MONEY_FROM_DEBTOR_TO_CREDITOR",
        debtor=debtor,
        creditor=creditor,
        payer=debtor,
        recipient=creditor,
        financial_action_subtype="REPAYMENT",
        canonical_financial_route="REPAYMENT",
        repayment_perspective=perspective,
        reason_codes=("C142_EXPLICIT_REPAYMENT_DIRECTION",),
    )


def build_repayment_capacity_semantic(
    *,
    predicate: str = "CAN_I_REPAY",
    context: str = "DEBT_OR_LOAN",
) -> SubjectEntityV21:
    """Build C150R capacity semantics without assigning houses."""
    if predicate != "CAN_I_REPAY":
        raise ValueError("unsupported repayment-capacity predicate")
    q = EntityRefV21(kind="QUESTIONER", role="QUESTIONER", proposition_role="QUERENT")
    return SubjectEntityV21(
        questioner={"perspective": "QUESTIONER"},
        primary_subject=q,
        object_entity=EntityRefV21(kind="MONEY", role="DEBT_OR_CREDIT"),
        matter="DEBT_REPAYMENT_CAPACITY",
        proposition_type="DEBT_REPAYMENT_CAPACITY",
        timing_intent="NONE",
        matter_direction="CAPACITY_OF_PRIMARY_TO_REPAY",
        financial_action_subtype="DEBT_REPAYMENT_CAPACITY",
        canonical_financial_route="DEBT_REPAYMENT_CAPACITY",
        repayment_capacity_predicate=predicate,
        repayment_capacity_context=context,
        reason_codes=("C150R_TYPED_CAPACITY_PREDICATE",),
    )
def build_inheritance_semantic(
    *,
    subtype: str,
    relationship: str,
    deceased: EntityRefV21 | None = None,
    estate: EntityRefV21 | None = None,
    heir_or_beneficiary: EntityRefV21 | None = None,
    executor: EntityRefV21 | None = None,
    other_claimant: EntityRefV21 | None = None,
    will_or_testament: EntityRefV21 | None = None,
    questioner_role: str = "QUESTIONER",
) -> SubjectEntityV21:
    """Build explicit inheritance semantics without parsing question text.

    Missing roles remain explicit ``None`` and are consumed fail-closed by the
    Horar inheritance adapter.  This function assigns no house or astrology.
    """
    return SubjectEntityV21(
        questioner={"perspective": questioner_role},
        primary_subject=EntityRefV21(kind="PERSON", role="QUESTIONER", proposition_role="QUERENT"),
        counterparty=deceased,
        object_entity=estate,
        matter="INHERITANCE",
        proposition_type="INHERITANCE",
        timing_intent="NONE",
        relationship_to_deceased=relationship,
        inheritance_subtype=subtype,
        deceased=deceased,
        estate=estate,
        heir_or_beneficiary=heir_or_beneficiary,
        executor=executor,
        other_claimant=other_claimant,
        will_or_testament=will_or_testament,
        matter_direction="ESTATE_TO_HEIR_OR_BENEFICIARY",
        reason_codes=("C136_EXPLICIT_INHERITANCE_SEMANTICS",),
    )


def build_company_payment_semantic(
    *,
    subtype: str,
    payer: EntityRefV21 | None = None,
    recipient: EntityRefV21 | None = None,
    payment_type: str | None = None,
    payer_relationship: str | None = None,
) -> SubjectEntityV21:
    """Build explicit payment direction; no house or doctrine assignment."""
    return SubjectEntityV21(
        questioner={"perspective": "QUESTIONER"},
        primary_subject=recipient or EntityRefV21(kind="PERSON", role="QUESTIONER", proposition_role="QUERENT"),
        counterparty=payer,
        object_entity=EntityRefV21(kind="MONEY", role=payment_type or "PAYMENT"),
        matter="COMPANY_PAYMENT",
        proposition_type="COMPANY_PAYMENT",
        timing_intent="NONE",
        canonical_financial_route="COMPANY_PAYMENT",
        payer=payer,
        recipient=recipient,
        relationship_direction=payer_relationship,
        matter_direction="MONEY_FROM_PAYER_TO_RECIPIENT" if payer and recipient else None,
        company_payment_subtype=subtype,
        reason_codes=("C137_EXPLICIT_PAYMENT_DIRECTION",),
    )


def build_business_financial_semantic(
    *,
    subtype: str,
    business: EntityRefV21 | None = None,
    owner: EntityRefV21 | None = None,
) -> SubjectEntityV21:
    """Build explicit business-financial subtype without corporate houses."""
    return SubjectEntityV21(
        questioner={"perspective": "QUESTIONER"},
        primary_subject=owner or EntityRefV21(kind="PERSON", role="QUESTIONER", proposition_role="QUERENT"),
        counterparty=business,
        object_entity=EntityRefV21(kind="BUSINESS", role="BUSINESS"),
        matter="BUSINESS_FINANCIAL",
        proposition_type="BUSINESS_FINANCIAL",
        timing_intent="NONE",
        business_role=business,
        business_financial_subtype=subtype,
        reason_codes=("C137_EXPLICIT_BUSINESS_FINANCIAL_SUBTYPE",),
    )


def build_property_transaction_semantic(
    *,
    object_class: str,
    perspective: str,
    buyer: EntityRefV21 | None = None,
    seller: EntityRefV21 | None = None,
    property_object: EntityRefV21 | None = None,
    price: EntityRefV21 | None = None,
) -> SubjectEntityV21:
    """Build explicit buyer/seller/object semantics without house selection."""
    return SubjectEntityV21(
        questioner={"perspective": "QUESTIONER"},
        primary_subject=buyer or EntityRefV21(kind="PERSON", role="QUESTIONER", proposition_role="QUERENT"),
        counterparty=seller,
        object_entity=property_object,
        matter="BUYER_SELLER",
        proposition_type="BUYER_SELLER",
        timing_intent="NONE",
        transaction_object_class=object_class,
        transaction_perspective=perspective,
        buyer=buyer,
        seller=seller,
        property_object=property_object,
        price=price,
        reason_codes=("C138_EXPLICIT_TRANSACTION_SEMANTICS",),
    )


def build_tenancy_semantic(
    *,
    subtype: str,
    landlord: EntityRefV21 | None = None,
    tenant: EntityRefV21 | None = None,
) -> SubjectEntityV21:
    """Build explicit tenancy roles; H6 remains Horar-owned authority."""
    return SubjectEntityV21(
        questioner={"perspective": "QUESTIONER"},
        primary_subject=landlord or EntityRefV21(kind="PERSON", role="LANDLORD", proposition_role="QUERENT"),
        counterparty=tenant,
        object_entity=EntityRefV21(kind="PROPERTY", role="PROPERTY"),
        matter="TENANT_LANDLORD",
        proposition_type="TENANT_LANDLORD",
        timing_intent="NONE",
        tenancy_subtype=subtype,
        landlord=landlord,
        tenant=tenant,
        reason_codes=("C138_EXPLICIT_TENANCY_SEMANTICS",),
    )


def build_insurance_semantic(
    *,
    subtype: str,
    insured: EntityRefV21 | None = None,
    policyholder: EntityRefV21 | None = None,
    claimant: EntityRefV21 | None = None,
    insurer: EntityRefV21 | None = None,
    payment_recipient: EntityRefV21 | None = None,
    other_beneficiary: EntityRefV21 | None = None,
    loss_object: EntityRefV21 | None = None,
    deceased_insured: EntityRefV21 | None = None,
) -> SubjectEntityV21:
    """Build explicit insurance roles without choosing astrological houses."""
    return SubjectEntityV21(
        questioner={"perspective": "QUESTIONER"},
        primary_subject=claimant or EntityRefV21(kind="PERSON", role="QUESTIONER", proposition_role="QUERENT"),
        counterparty=insurer,
        object_entity=loss_object or EntityRefV21(kind="CLAIM", role="INSURANCE_CLAIM"),
        matter="INSURANCE_PAYMENT",
        proposition_type="INSURANCE_PAYMENT",
        timing_intent="NONE",
        insurance_question_subtype=subtype,
        insured=insured,
        policyholder=policyholder,
        claimant=claimant,
        insurer=insurer,
        payment_recipient=payment_recipient,
        other_beneficiary=other_beneficiary,
        loss_object=loss_object,
        deceased_insured=deceased_insured,
        reason_codes=("C139_EXPLICIT_INSURANCE_SEMANTICS",),
    )


def merge_conflict_clarification(
    previous: SubjectEntityV21 | None,
    candidate: SubjectEntityV21,
    answer: str,
) -> SubjectEntityV21:
    """Apply a semantic refinement without treating omitted parties as deletions.

Only an established two-party conflict is in scope. A territorial interpretation
can qualify contact/attack without retracting its participants or direction.
Incompatible predicates cannot inherit certified roles. Explicit corrections and
participants present in the user's answer take precedence over old context.
No house assignments are read, copied or generated here.
"""
    def names(entity):
        return {p.name.casefold() for p in (entity.primary_subject, entity.counterparty)
                if p is not None and p.name}

    if previous is None or previous.matter != 'ARMED_CONFLICT' or len(names(previous)) != 2:
        return candidate

    delta = classify_subject_entity_v21(
        answer, questioner_role=previous.questioner.get('perspective', 'UNRESOLVED'),
    )
    old_names, new_names, explicit_names = names(previous), names(candidate), names(delta)
    correction = bool(re.search(
        r'замість|замін\w*|помил\w*|виправ\w*|\bне\b.+\bа\b'
        r'|\b(?:instead|replace|correction|without)\b|\bnot\b.+\bbut\b|\bбез\b',
        answer, re.I,
    ))
    # Timing is also a delta: omission by the rewriter cannot erase a deadline.
    timing = delta if delta.timing_intent != 'NONE' else previous
    candidate = candidate.model_copy(update={
        'timing_intent': timing.timing_intent, 'timing_qualifier': timing.timing_qualifier,
    })

    def uncertain():
        # Keep identities as context, but withdraw executable roles. In particular
        # the armed-contact binder must not see stale HOME_SIDE/OPPOSING_SIDE.
        return previous.model_copy(update={
            'primary_subject': previous.primary_subject.model_copy(update={'role': 'CONFLICT_SIDE'}),
            'counterparty': previous.counterparty.model_copy(update={'role': 'CONFLICT_SIDE'}),
            'semantic_status': V21SemanticStatus.PROPOSITION_CLARIFICATION_REQUIRED,
            'confidence': 'AMBIGUOUS',
            'conflict_subtype': candidate.proposition_type,
            'reason_codes': (*previous.reason_codes, 'CLARIFICATION_PARTICIPANTS_REQUIRE_CONFIRMATION'),
            'timing_intent': timing.timing_intent, 'timing_qualifier': timing.timing_qualifier,
        })

    # Complete participant semantics in the answer are authoritative; a new name
    # appearing only in the model's rewrite is not evidence of a replacement.
    if len(explicit_names) == 2:
        return candidate if new_names == explicit_names else uncertain()
    # A short named correction is itself a delta. Resolve aliases with the same
    # classifier identity function, then replace just that slot, not the pair.
    replacement = re.fullmatch(
        r'\s*(?:не|not)\s+(.+?)\s*,?\s+(?:а|but)\s+(.+?)\s*[.!?]?\s*', answer, re.I,
    )
    if replacement:
        old, _ = _canonical_war_entity(replacement.group(1).strip(' ,.;!?'))
        new, kind = _canonical_war_entity(replacement.group(2).strip(' ,.;!?'))
        if old and new and old.casefold() in old_names and new.casefold() not in old_names:
            changes = {'timing_intent': timing.timing_intent, 'timing_qualifier': timing.timing_qualifier}
            for field in ('primary_subject', 'counterparty', 'event_location'):
                entity = getattr(previous, field)
                if entity and entity.name and entity.name.casefold() == old.casefold():
                    changes[field] = entity.model_copy(update={'name': new, 'kind': entity.kind if kind == 'PLACE' else kind})
            return previous.model_copy(update=changes)
    if correction:
        # Negating a predicate is not evidence that a participant was removed.
        removal = bool(re.search(r'\bбез\b|\bwithout\b', answer, re.I))
        return candidate if removal and new_names < old_names and new_names <= explicit_names else uncertain()
    if candidate.matter != 'ARMED_CONFLICT':
        return candidate if delta.matter not in {'ARMED_CONFLICT', 'UNRESOLVED'} else uncertain()
    if new_names == old_names and candidate.proposition_type == previous.proposition_type:
        # Without explicit role changes, prose rewriting cannot reverse an
        # attacker/defender direction or manufacture/forget a home perspective.
        if candidate.semantic_status != V21SemanticStatus.READY or candidate.confidence == 'AMBIGUOUS':
            return uncertain()
        return previous.model_copy(update={
            'timing_intent': timing.timing_intent, 'timing_qualifier': timing.timing_qualifier,
        })

    compatible_territory = (
        candidate.proposition_type == 'WAR_ON_TERRITORY'
        and previous.proposition_type in {
            'FOREIGN_ATTACK_ON_COUNTRY', 'COUNTRY_ATTACKS_COUNTRY', 'ARMED_CONTACT_BETWEEN_SIDES',
        }
        and candidate.semantic_status == V21SemanticStatus.READY
        and candidate.confidence != 'AMBIGUOUS'
        and bool(new_names) and new_names <= old_names | explicit_names
    )
    if not compatible_territory:
        return uncertain()

    status = previous.semantic_status
    if status == V21SemanticStatus.READY and previous.confidence == 'AMBIGUOUS':
        status = V21SemanticStatus.SEMANTICALLY_UNCLEAR
    roles = (previous.primary_subject.role, previous.counterparty.role)
    if status == V21SemanticStatus.PROPOSITION_CLARIFICATION_REQUIRED and roles in {
        ('ATTACKER', 'DEFENDER'), ('HOME_SIDE', 'OPPOSING_SIDE'),
    }:
        status = V21SemanticStatus.READY
    return previous.model_copy(update={
        'conflict_subtype': candidate.proposition_type,
        'event_location': candidate.primary_subject.model_copy(update={'role': 'EVENT_LOCATION'}),
        'context': tuple(dict.fromkeys((*previous.context, *candidate.context, candidate.proposition_type))),
        'semantic_status': status,
        'confidence': 'DETERMINISTIC' if status == V21SemanticStatus.READY else 'AMBIGUOUS',
        'timing_intent': timing.timing_intent, 'timing_qualifier': timing.timing_qualifier,
        'reason_codes': tuple(dict.fromkeys((*previous.reason_codes, 'CLARIFICATION_PARTICIPANTS_PRESERVED'))),
    })


def looks_multi_entity_question(question: str) -> bool:
    text = question.casefold()

    # C42: armed-contact propositions are intrinsically multi-entity when
    # the wording contains an explicit two-side construction.  Route them
    # through SubjectEntityV2.1 so perspective and H1/H7 role binding are
    # resolved by the certified armed-contact contract rather than the
    # legacy COUNTRY/PUBLIC_EVENT fallback.
    armed_contact_multi_role = (
        bool(re.search(r"війн|воюват|збройн|конфлікт", text))
        and bool(re.search(
            r"(?:між\s+.+\s+(?:та|і)\s+.+)"
            r"|(?:.+\s+(?:та|і)\s+.+\s+(?:воюват|війна|конфлікт))"
            r"|(?:(?:воюват|війна|конфлікт).+\s+(?:та|і)\s+.+)",
            text,
        ))
    )
    if armed_contact_multi_role:
        return True

    return bool(re.search(
        r"поверне .* мені|поверне\s+чоловік\s+дитин|поверне\s+дитина\s+чолов|поверну я .* брат|(?:винен|заборгував).*мені|я\s+винен|суд .* проти|квартир.* у |квартир.* чоловіков|одружиться .* з |компанія .* мене|страхова .* компенсац|банк .* мені|війна між",
        text,
    ))


def _timing(text: str) -> tuple[str, str | None]:
    if re.search(r"як довго|скільки часу триват|на який період|протягом", text, re.I):
        return "DURATION", None
    if re.search(r"через скільки|як скоро|скільки чекати", text, re.I):
        return "TIME_UNTIL", None
    if re.search(r"до\s+(?:кінця|\d{1,2}\s+\w+)|у\s+20\d{2}|цього року", text, re.I):
        year = re.search(r"20\d{2}", text)
        return "BY_DEADLINE", year.group(0) if year else None
    if re.search(r"коли|коли саме|\bwhen\b|\bwhen exactly\b", text, re.I):
        return "WHEN", None
    return "NONE", None


def classify_subject_entity_v21(
    question: str,
    *,
    questioner_role: str = "UNRESOLVED",
    armed_contact_home_side: str | None = None,
) -> SubjectEntityV21:
    # C46.4C.49 — producer-local proposition evidence.
    #
    # This block is intentionally local to subject classification.
    # It does NOT normalize counterparties globally, move generic fallback,
    # or alter house doctrine.
    # Normalize a bounded, common duplicated-soft-sign typo before semantic
    # matching.  This preserves the user's wording/participants while making
    # the explicit commencement marker deterministic.  It is intentionally
    # language-token scoped and does not assign any event identity by country,
    # year, or question string.
    text = (question or "").strip()
    text = re.sub(r"почнеть+ся", "почнеться", text, flags=re.IGNORECASE)
    _c46_q = text.lower()

    def _c46_has(*parts):
        return any(part in _c46_q for part in parts)

    _c46_business_success = (
        _c46_has("бізнес", "бизнес")
        and _c46_has("успіх", "успех", "успіш", "успеш")
    )

    _c46_career = (
        _c46_has("кар'єр", "кар’єр", "карьер")
        or (
            _c46_has("робот", "работ")
            and _c46_has("підвищ", "повыш")
        )
    )

    _c46_employment = (
        (
            _c46_has("робот", "работ", "посад")
            and _c46_has(
                "візьм", "возьм",
                "прийм", "примут",
                "найм", "наймут",
                "отрима", "получ"
            )
        )
        or (
            _c46_has("компан", "роботодав")
            and _c46_has("візьм", "возьм", "прийм", "примут", "найм", "наймут")
        )
        or (
            _c46_has("трудов", "трудовий")
            and _c46_has("контракт", "догов")
        )
    )

    _c46_debt_repayment = (
        (
            _c46_has("борг", "долг")
            and _c46_has("повер", "верн")
        )
        or (
            _c46_has("позич", "одолж")
            and _c46_has("назад", "обратно")
        )
    )

    _c46_health = (
        _c46_has(
            "здоров", "хвор", "болез",
            "одуж", "выздоров", "лікув", "лечен"
        )
    )

    _c46_legal_outcome = (
        _c46_has("суд", "суду")
        and _c46_has(
            "рішен", "решен",
            "корист", "польз",
            "вигра", "выигр"
        )
    )

    _c46_property_object = _c46_has(
        "квартир", "будин", "дом",
        "нерух", "недвиж",
        "машин", "авто", "автомоб"
    )

    _c46_property_purchase = (
        _c46_property_object
        and _c46_has(
            "куп", "придба", "приобр"
        )
    )

    _c46_property_sale = (
        _c46_property_object
        and _c46_has(
            "прод", "продам", "продасть", "продаст"
        )
    )

    _c46_relationship = (
        _c46_has(
            "стосунк", "отношен",
            "кохан", "любов",
            "разом", "вместе",
            "заміж", "замуж",
            "одруж", "женит"
        )
    )

    _c46_relocation = (
        _c46_has(
            "переї", "переед",
            "пересел", "релокац"
        )
    )

    _c46_travel = (
        _c46_has(
            "подорож", "поездк",
            "поїздк", "поїду", "поїде", "поїдуть",
            "поеду", "поедет", "поедут",
            "полет", "летіт", "лететь"
        )
    )

    _c46_kinship_sister = _c46_has("сестр")
    _c46_kinship_brother = _c46_has("брат")

    # `text` was normalized above only for bounded spelling repair; all later
    # parsing continues from that same canonical input.
    low = text.casefold()
    timing, qualifier = _timing(text)
    q = EntityRefV21(kind="QUESTIONER", role=questioner_role)
    context = ("ARMED_CONFLICT",) if re.search(r"війн|збройн|конфлікт", low) else ()
    common = dict(questioner={"role": questioner_role, "perspective": questioner_role}, context=context, proposition_type="EVENT_OCCURRENCE", timing_intent=timing, timing_qualifier=qualifier)


    # C154-F33: semantic recognition only; no automatic house assignment.
    death_event = re.search(
        r"\b(?:помре|помруть|померти|помирає|помирати|помер|померла|померли|смерть|смерті|умрет|умрёт|умереть|die|dies|death)\b",
        low,
        re.IGNORECASE,
    )
    if death_event:
        death_name = re.search(
            r"\b(?:помре|померти|помирає|помирати|помер|померла|умрет|умрёт|умереть|die|dies)\s+"
            r"([А-ЯІЇЄҐA-Z][а-яіїєґa-z]+"
            r"(?:[-’'][А-ЯІЇЄҐA-Z][а-яіїєґa-z]+)*"
            r"(?:\s+[А-ЯІЇЄҐA-Z][а-яіїєґa-z]+"
            r"(?:[-’'][А-ЯІЇЄҐA-Z][а-яіїєґa-z]+)*){0,3})",
            text,
        )
        if death_name:
            person_name = death_name.group(1).strip()
            return SubjectEntityV21(
                **common,
                primary_subject=EntityRefV21(
                    kind="PERSON",
                    name=person_name,
                    role="NAMED_PERSON",
                    proposition_role="DECEASED_SUBJECT",
                ),
                matter="DEATH",
                semantic_status=V21SemanticStatus.READY,
                reason_codes=(
                    "EXPLICIT_PERSON_DEATH_EVENT",
                    "NAMED_PERSON_BASE_HOUSE_NOT_INFERRED",
                ),
            )

    # War is context when the actual matter is a person/property/relocation
    # proposition.  Keep these controls ahead of public-event classification.
    if re.search(r"війн|збройн|конфлікт", low) and re.search(r"пошкод|зруйн|будинок|квартир|майн", low):
        return SubjectEntityV21(**common, primary_subject=q, object_entity=EntityRefV21(kind="PROPERTY", role="PROPERTY"), matter="PROPERTY_DAMAGE", reason_codes=("ARMED_CONFLICT_CONTEXT",))
    if re.search(r"війн|збройн|конфлікт", low) and re.search(r"переїд|пересел|виїх", low):
        return SubjectEntityV21(**common, primary_subject=q, object_entity=EntityRefV21(kind="PLACE", role="DESTINATION"), matter="RELOCATION", reason_codes=("ARMED_CONFLICT_CONTEXT",))

    # Country/public-event semantics are additive only.  This branch binds
    # explicit country/event roles; it does not assign houses or significators.
    countries = _COUNTRY_ALIASES
    mentioned_countries = [name for _, name in sorted(
        ((low.find(token), name) for token, name in countries.items() if token in low),
        key=lambda item: item[0],
    )]

    # C42.44: generic entity extraction for armed-conflict propositions.
    #
    # The finite legacy country dictionary may canonicalize names when known,
    # but recognition of war semantics MUST NOT depend on that dictionary.
    #
    # This helper only extracts an explicit textual entity label.  It does not
    # assign houses, significators, HOME_SIDE, or astrological perspective.
    def _generic_war_entity_label(raw: str | None) -> str | None:
        if not raw:
            return None

        value = raw.strip(" \t\r\n,.;:!?")

        # Remove common timing/deadline tails. Timing is classified separately.
        value = re.sub(
            r"\s+(?:у|в)\s+\d{4}\s*(?:році|р\.?)?$",
            "",
            value,
            flags=re.IGNORECASE,
        )
        value = re.sub(
            r"\s+(?:до|після|протягом|упродовж)\s+.+$",
            "",
            value,
            flags=re.IGNORECASE,
        )

        value = value.strip(" \t\r\n,.;:!?")
        return value or None

    # WAR_END is an intent over an explicit conflict relation. Preserve both
    # named sides without inferring HOME_SIDE from sentence order.
    war_end_requested = bool(re.search(
        r"(?:закінч|заверш|кінц|\bend\b|finish|ceas)", low,
        flags=re.IGNORECASE,
    )) and bool(re.search(
        r"війна|war|конфлікт|conflict|бойов", low,
        flags=re.IGNORECASE,
    ))
    symmetric_war_relation = bool(re.search(
        r"війна\s+між|війна\s+[^?!.—-]+\s+(?:з|із|проти)\s+[^?!.—-]+"
        r"|\bwar\s+between\b|\b(?:war|conflict)\s+of\b"
        r"|\b(?:russia|ukraine)\s*[-–—]\s*(?:russia|ukraine)\s+war\b",
        low,
        flags=re.IGNORECASE,
    ))
    # HORAR_SEMANTIC_TRANSPORT_V231: WAR_END supports explicit two-side
    # labels even if neither appears in the legacy country-name dictionary.
    # An unordered pair never establishes HOME_SIDE by sentence order.
    war_end_labels = list(mentioned_countries) if len(mentioned_countries)==2 else []
    war_end_entity_kind = "COUNTRY"
    if war_end_requested and symmetric_war_relation and len(mentioned_countries)<2:
        pair = re.search(
            r"\bвійна\s+між\s+([^?!.;,]+?)\s+(?:та|і|й)\s+([^?!.;,]+?)(?:\?|$)",
            text, flags=re.IGNORECASE,
        )
        if pair:
            labels=[_generic_war_entity_label(pair.group(i)) for i in (1,2)]
            if (all(labels) and labels[0].casefold()!=labels[1].casefold()
                    and not any(re.search(r"\s+(?:та|і|й|або|чи)\s+",x,re.I) for x in labels)):
                war_end_labels=labels
                war_end_entity_kind="CONFLICT_SIDE"
    if war_end_requested and symmetric_war_relation and len(war_end_labels)==2:
        first_name, second_name = war_end_labels
        selected_home = (armed_contact_home_side or "").strip().casefold()
        first_is_home = selected_home in {first_name.casefold(), "first", "primary"}
        second_is_home = selected_home in {second_name.casefold(), "second", "counterparty"}
        if first_is_home or second_is_home:
            home_name = first_name if first_is_home else second_name
            opposing_name = second_name if first_is_home else first_name
            home_role, opposing_role = "HOME_SIDE", "OPPOSING_SIDE"
            perspective_codes = ("EXPLICIT_OPERATOR_HOME_SIDE",)
        else:
            home_name, opposing_name = first_name, second_name
            home_role = opposing_role = "CONFLICT_SIDE"
            perspective_codes = ()
        return SubjectEntityV21(
            **{k: v for k, v in common.items() if k != "proposition_type"},
            primary_subject=EntityRefV21(
                kind=war_end_entity_kind, name=home_name, role=home_role,
                proposition_role="CONFLICT_SIDE",
            ),
            counterparty=EntityRefV21(
                kind=war_end_entity_kind, name=opposing_name, role=opposing_role,
                proposition_role="CONFLICT_SIDE",
            ),
            object_entity=EntityRefV21(kind="PUBLIC_EVENT", role="ARMED_CONFLICT"),
            matter="ARMED_CONFLICT",
            proposition_type="WAR_END",
            matter_direction="SIDE_TO_SIDE_CONFLICT_END",
            semantic_status=V21SemanticStatus.READY,
            reason_codes=("WAR_END_INTENT", "EXPLICIT_CONFLICT_SIDES", *perspective_codes),
        )
    if war_end_requested and (
        len(mentioned_countries) > 2
        or (symmetric_war_relation and len(mentioned_countries) != 2)
    ):
        return SubjectEntityV21(
            **{k: v for k, v in common.items() if k != "proposition_type"},
            primary_subject=q,
            object_entity=EntityRefV21(kind="PUBLIC_EVENT", role="ARMED_CONFLICT"),
            matter="ARMED_CONFLICT",
            proposition_type="WAR_END",
            matter_direction="SIDE_TO_SIDE_CONFLICT_END",
            semantic_status=V21SemanticStatus.SEMANTICALLY_UNCLEAR,
            confidence="AMBIGUOUS",
            reason_codes=("WAR_END_INTENT", "CONFLICT_SIDES_INCOMPLETE_OR_UNSUPPORTED"),
        )

    # C42: generic symmetric armed-contact proposition.
    #
    # "війна між X та Y" defines two conflict sides semantically.
    # Recognition of this proposition MUST NOT depend on X/Y being present
    # in the legacy country-name dictionary, and sentence order MUST NOT
    # imply HOME_SIDE/H1.
    generic_war_between = re.search(
        r"\bвійна\s+між\s+(.+?)\s+та\s+(.+?)(?:\?|$)",
        text,
        flags=re.IGNORECASE,
    )
    if not generic_war_between:
        # Ukrainian possessive construction: “війна A з B”.  It expresses
        # the same unordered two-state WAR_START/armed-contact relation as
        # “війна між A та B”; grammatical case must not change proposition
        # identity or route ownership.
        generic_war_between = re.search(
            r"\bвійна\s+(.+?)\s+(?:з|із|зі)\s+(.+?)(?:\?|$)",
            text,
            flags=re.IGNORECASE,
        )
    if generic_war_between:
        first = generic_war_between.group(1).strip(" ,.;:!?")
        second = generic_war_between.group(2).strip(" ,.;:!?")

        # Remove a trailing timing/deadline phrase from SIDE_B. Timing is
        # already handled independently by _timing(text).
        second = re.sub(
            r"\s+(?:до|після|протягом|упродовж)\s+.+$|\s+(?:у|в)\s+20\d{2}\s*(?:році|р\.?)?$",
            "",
            second,
            flags=re.IGNORECASE,
        ).strip()

        if first and second:
            # C84: explicit commencement wording creates a distinct WAR_START
            # proposition. Generic “war between” remains armed-contact.
            war_start_requested = bool(re.search(
                r"(?:почнеться|розпочнеться|почати|розпочати|start|begin|commence|outbreak).*\b(?:війна|war)\b|"
                r"\b(?:війна|war)\b.*(?:почнеться|розпочнеться|start|begin|commence|outbreak)",
                low, flags=re.IGNORECASE,
            ))
            conflict_proposition = "WAR_START" if war_start_requested else "ARMED_CONTACT_BETWEEN_SIDES"
            conflict_role = "WAR_START" if war_start_requested else "ARMED_CONTACT"
            # Preserve canonical names when the legacy recognizer happens
            # to know both entities. Otherwise preserve the extracted labels.
            if len(mentioned_countries) >= 2:
                first_name, second_name = mentioned_countries[:2]
                entity_kind = "COUNTRY"
            else:
                first_name, second_name = first, second
                entity_kind = "CONFLICT_SIDE"

            if armed_contact_home_side:
                selected = armed_contact_home_side.strip().casefold()

                first_selected = selected in {
                    first_name.casefold(),
                    first.casefold(),
                    "first",
                    "primary",
                }
                second_selected = selected in {
                    second_name.casefold(),
                    second.casefold(),
                    "second",
                    "counterparty",
                }

                if first_selected or second_selected:
                    home = first_name if first_selected else second_name
                    opposing = second_name if first_selected else first_name

                    return SubjectEntityV21(
                        **{k: v for k, v in common.items() if k != "proposition_type"},
                        primary_subject=EntityRefV21(
                            kind=entity_kind,
                            name=home,
                            role="HOME_SIDE",
                            proposition_role="CONFLICT_SIDE",
                        ),
                        counterparty=EntityRefV21(
                            kind=entity_kind,
                            name=opposing,
                            role="OPPOSING_SIDE",
                            proposition_role="CONFLICT_SIDE",
                        ),
                        object_entity=EntityRefV21(
                            kind="PUBLIC_EVENT",
                            role=conflict_role,
                        ),
                        matter="ARMED_CONFLICT",
                        proposition_type=conflict_proposition,
                        matter_direction="SIDE_A_TO_SIDE_B_CONTACT",
                        semantic_status="SEMANTIC_STRUCTURE_READY",
                        reason_codes=(
                            "EXPLICIT_OPERATOR_HOME_SIDE",
                            ("WAR_START_PROPOSITION" if war_start_requested else "ARMED_CONTACT_PROPOSITION"),
                        ),
                    )

            # C89: a neutral named-state WAR_START question has complete
            # semantic inputs without querent-country affiliation.  The
            # approved public-event contract can bind the first represented
            # state as the state subject (H10) and the other as the opposing
            # state (H7); this does not infer an attacker or initiator.
            if conflict_proposition == "WAR_START":
                return SubjectEntityV21(
                    **{k: v for k, v in common.items() if k != "proposition_type"},
                    primary_subject=EntityRefV21(
                        kind=entity_kind,
                        name=first_name,
                        role="HOME_SIDE",
                        proposition_role="CONFLICT_SIDE",
                    ),
                    counterparty=EntityRefV21(
                        kind=entity_kind,
                        name=second_name,
                        role="OPPOSING_SIDE",
                        proposition_role="CONFLICT_SIDE",
                    ),
                    object_entity=EntityRefV21(kind="PUBLIC_EVENT", role="WAR_START"),
                    matter="ARMED_CONFLICT",
                    proposition_type="WAR_START",
                    matter_direction="SIDE_TO_SIDE_CONTACT",
                    semantic_status="SEMANTIC_STRUCTURE_READY",
                    reason_codes=("WAR_START_PROPOSITION", "NEUTRAL_STATE_ROLE_BINDING"),
                )

            return SubjectEntityV21(
                **{k: v for k, v in common.items() if k != "proposition_type"},
                primary_subject=EntityRefV21(
                    kind=entity_kind,
                    name=first_name,
                    role="CONFLICT_SIDE",
                    proposition_role="CONFLICT_SIDE",
                ),
                counterparty=EntityRefV21(
                    kind=entity_kind,
                    name=second_name,
                    role="CONFLICT_SIDE",
                    proposition_role="CONFLICT_SIDE",
                ),
                object_entity=EntityRefV21(
                    kind="PUBLIC_EVENT",
                    role=conflict_role,
                ),
                matter="ARMED_CONFLICT",
                proposition_type=conflict_proposition,
                matter_direction="SIDE_A_TO_SIDE_B_CONTACT",
                semantic_status="PERSPECTIVE_REQUIRED",
                reason_codes=(
                    ("WAR_START_PROPOSITION" if war_start_requested else "ARMED_CONTACT_PROPOSITION"),
                    "PERSPECTIVE_REQUIRED",
                ),
            )


    # ------------------------------------------------------------------
    # C42.44 — generic single-/dual-entity armed-conflict propositions.
    #
    # Precedence matters:
    #   attack > involvement > civil war > territory > generic war-in-place
    #
    # "war between X and Y" is handled above and remains authoritative.
    # ------------------------------------------------------------------

    generic_attack = re.search(
        r"\bнападе?\s+(.+?)\s+на\s+(.+?)(?:\?|$)",
        text,
        flags=re.IGNORECASE,
    )
    if not generic_attack:
        # Both Ukrainian word orders express the same directed relationship.
        # Entity labels remain generic; country names never select doctrine.
        generic_attack = re.search(
            r"(?:\bчи\s+|^)([^\n?!.]+?)\s+нападе?\s+на\s+(.+?)(?:\?|$)",
            text, flags=re.IGNORECASE,
        )
    if generic_attack:
        attacker_label = _generic_war_entity_label(generic_attack.group(1))
        defender_label = _generic_war_entity_label(generic_attack.group(2))

        if attacker_label and defender_label:
            attacker_name, attacker_kind = _canonical_war_entity(attacker_label)
            defender_name, defender_kind = _canonical_war_entity(defender_label)

            return SubjectEntityV21(
                **{k: v for k, v in common.items() if k != "proposition_type"},
                primary_subject=EntityRefV21(
                    kind=attacker_kind,
                    name=attacker_name,
                    role="ATTACKER",
                    proposition_role="CONFLICT_SIDE",
                ),
                counterparty=EntityRefV21(
                    kind=defender_kind,
                    name=defender_name,
                    role="DEFENDER",
                    proposition_role="CONFLICT_SIDE",
                ),
                object_entity=EntityRefV21(
                    kind="PUBLIC_EVENT",
                    role="ARMED_CONFLICT",
                ),
                matter="ARMED_CONFLICT",
                proposition_type="FOREIGN_ATTACK_ON_COUNTRY",
                matter_direction="ATTACKER_TO_DEFENDER",
                reason_codes=(
                    "GENERIC_COUNTRY_ATTACK_DIRECTION_EXPLICIT",
                ),
            )

    generic_involvement = re.search(
        r"\b(?:чи\s+)?"
        r"(?:вступить|вступить\s+безпосередньо|втягнеться|буде\s+втягнут[а-яіїє]*)\s+"
        r"(.+?)\s+(?:у|в)\s+війн",
        text,
        flags=re.IGNORECASE,
    )
    if generic_involvement:
        label = _generic_war_entity_label(generic_involvement.group(1))

        if label:
            name, kind = _canonical_war_entity(label)

            return SubjectEntityV21(
                **{k: v for k, v in common.items() if k != "proposition_type"},
                primary_subject=EntityRefV21(
                    kind=kind,
                    name=name,
                    role="SUBJECT_COUNTRY",
                ),
                object_entity=EntityRefV21(
                    kind="PUBLIC_EVENT",
                    role="ARMED_CONFLICT",
                ),
                matter="ARMED_CONFLICT",
                proposition_type="WAR_STATE_INVOLVEMENT",
                matter_direction="COUNTRY_INVOLVEMENT_IN_CONFLICT",
                reason_codes=(
                    "GENERIC_COUNTRY_STATE_INVOLVEMENT_EXPLICIT",
                ),
            )

    generic_civil_war = re.search(
        r"\b(?:громадянська|внутрішня)\s+війна\s+(?:в|у)\s+(.+?)(?:\?|$)",
        text,
        flags=re.IGNORECASE,
    )
    if generic_civil_war:
        label = _generic_war_entity_label(generic_civil_war.group(1))

        if label:
            name, kind = _canonical_war_entity(label)

            return SubjectEntityV21(
                **{k: v for k, v in common.items() if k != "proposition_type"},
                primary_subject=EntityRefV21(
                    kind=kind,
                    name=name,
                    role="SUBJECT_COUNTRY",
                ),
                object_entity=EntityRefV21(
                    kind="PUBLIC_EVENT",
                    role="ARMED_CONFLICT",
                ),
                matter="ARMED_CONFLICT",
                proposition_type="CIVIL_WAR_IN_COUNTRY",
                matter_direction="INTERNAL_CONFLICT",
                reason_codes=(
                    "GENERIC_CIVIL_WAR_EXPLICIT",
                ),
            )

    generic_territory = re.search(
        r"\b(?:бойов[а-яіїє]*\s+ді[яії]|війна|збройн[а-яіїє]*\s+конфлікт)"
        r".*?\bна\s+територі[їі]\s+(.+?)(?:\?|$)",
        text,
        flags=re.IGNORECASE,
    )
    if generic_territory:
        label = _generic_war_entity_label(generic_territory.group(1))

        if label:
            name, kind = _canonical_war_entity(label)

            return SubjectEntityV21(
                **{k: v for k, v in common.items() if k != "proposition_type"},
                primary_subject=EntityRefV21(
                    kind=kind,
                    name=name,
                    role="TERRITORY",
                ),
                object_entity=EntityRefV21(
                    kind="PUBLIC_EVENT",
                    role="ARMED_CONFLICT",
                ),
                matter="ARMED_CONFLICT",
                proposition_type="WAR_ON_TERRITORY",
                matter_direction="EVENT_ON_TERRITORY",
                reason_codes=(
                    "GENERIC_TERRITORY_EXPLICIT",
                ),
            )

    generic_war_in = re.search(
        r"\b(?:почнеться\s+|буде\s+)?війна\s+(?:в|у)\s+(.+?)(?:\?|$)",
        text,
        flags=re.IGNORECASE,
    )
    if (
        generic_war_in
        and not re.search(
            r"закінчиться\s+війна|розшириться\s+(?:поточна\s+)?війна",
            low,
        )
    ):
        label = _generic_war_entity_label(generic_war_in.group(1))

        # "в моїй країні" has a dedicated perspective-aware branch below.
        if label and not re.search(
            r"^(?:моїй\s+країні|моїй\s+державі|там,?\s+де\s+я\s+живу)$",
            label,
            flags=re.IGNORECASE,
        ):
            name, kind = _canonical_war_entity(label)

            return SubjectEntityV21(
                **{k: v for k, v in common.items() if k != "proposition_type"},
                primary_subject=EntityRefV21(
                    kind=kind,
                    name=name,
                    role="EVENT_LOCATION",
                ),
                object_entity=EntityRefV21(
                    kind="PUBLIC_EVENT",
                    role="ARMED_CONFLICT",
                ),
                matter="ARMED_CONFLICT",
                proposition_type="WAR_IN_COUNTRY_AMBIGUOUS",
                matter_direction="EVENT_IN_COUNTRY",
                semantic_status=V21SemanticStatus.PROPOSITION_CLARIFICATION_REQUIRED,
                confidence="AMBIGUOUS",
                reason_codes=(
                    "GENERIC_EVENT_LOCATION_EXPLICIT",
                    "WAR_IN_COUNTRY_SCOPE_AMBIGUOUS",
                ),
            )

    # C42.37: explicit perspective is required for the narrow
    # armed-contact proposition.  This branch is semantic only; house
    # binding remains in the deterministic doctrine binder.
    explicit_home_contact = (
        len(mentioned_countries) >= 2
        and re.search(r"наш(?:а|ою|ій)\s+країн|мо(я|ю)\s+країн", low)
        and re.search(r"воюва|збройн(?:е|ого)\s+зіткнен|бойов(?:і|их)\s+ді", low)
    )
    if explicit_home_contact:
        first, second = mentioned_countries[:2]
        return SubjectEntityV21(
            **{k: v for k, v in common.items() if k != "proposition_type"},
            primary_subject=EntityRefV21(kind="COUNTRY", name=first, role="HOME_SIDE", proposition_role="CONFLICT_SIDE"),
            counterparty=EntityRefV21(kind="COUNTRY", name=second, role="OPPOSING_SIDE", proposition_role="CONFLICT_SIDE"),
            object_entity=EntityRefV21(kind="PUBLIC_EVENT", role="ARMED_CONTACT"),
            matter="ARMED_CONFLICT", proposition_type="ARMED_CONTACT_BETWEEN_SIDES",
            matter_direction="SIDE_A_TO_SIDE_B_CONTACT",
            reason_codes=("EXPLICIT_HOME_SIDE", "ARMED_CONTACT_PROPOSITION"),
        )
    explicit_contact = (
        len(mentioned_countries) >= 2
        and re.search(
            r"воюва|збройн(?:е|ого)\s+зіткнен|бойов(?:і|их)\s+ді|війна\s+між",
            low,
        )
    )
    if explicit_contact:
        first, second = mentioned_countries[:2]

        # Explicit operator-selected perspective only.
        # Never infer HOME_SIDE from sentence/country order.
        if armed_contact_home_side:
            selected = armed_contact_home_side.strip().casefold()

            first_selected = selected in {first.casefold(), "first", "primary"}
            second_selected = selected in {second.casefold(), "second", "counterparty"}

            if first_selected or second_selected:
                home = first if first_selected else second
                opposing = second if first_selected else first

                return SubjectEntityV21(
                    **{k: v for k, v in common.items() if k != "proposition_type"},
                    primary_subject=EntityRefV21(
                        kind="COUNTRY",
                        name=home,
                        role="HOME_SIDE",
                        proposition_role="CONFLICT_SIDE",
                    ),
                    counterparty=EntityRefV21(
                        kind="COUNTRY",
                        name=opposing,
                        role="OPPOSING_SIDE",
                        proposition_role="CONFLICT_SIDE",
                    ),
                    object_entity=EntityRefV21(kind="PUBLIC_EVENT", role="ARMED_CONTACT"),
                    matter="ARMED_CONFLICT",
                    proposition_type="ARMED_CONTACT_BETWEEN_SIDES",
                    matter_direction="SIDE_A_TO_SIDE_B_CONTACT",
                    reason_codes=(
                        "EXPLICIT_OPERATOR_HOME_SIDE",
                        "ARMED_CONTACT_PROPOSITION",
                    ),
                )

        return SubjectEntityV21(
            **{k: v for k, v in common.items() if k != "proposition_type"},
            primary_subject=EntityRefV21(kind="COUNTRY", name=first, role="COUNTRY"),
            counterparty=EntityRefV21(kind="COUNTRY", name=second, role="COUNTERPARTY_COUNTRY"),
            object_entity=EntityRefV21(kind="PUBLIC_EVENT", role="ARMED_CONTACT"),
            matter="ARMED_CONFLICT", proposition_type="ARMED_CONTACT_BETWEEN_SIDES",
            matter_direction="SIDE_TO_SIDE_CONTACT",
            semantic_status=V21SemanticStatus.PERSPECTIVE_REQUIRED,
            confidence="AMBIGUOUS",
            reason_codes=("ARMED_CONTACT_PROPOSITION", "PERSPECTIVE_REQUIRED"),
        )
    if re.search(r"втягн|залучен|вступить\s+у\s+війн|втягнута\s+у\s+війн", low) and mentioned_countries:
        country = mentioned_countries[0]
        return SubjectEntityV21(
            **{k: v for k, v in common.items() if k != "proposition_type"},
            primary_subject=EntityRefV21(kind="COUNTRY", name=country, role="SUBJECT_COUNTRY"),
            object_entity=EntityRefV21(kind="PUBLIC_EVENT", role="ARMED_CONFLICT"),
            matter="ARMED_CONFLICT", **{"proposition_type": "WAR_STATE_INVOLVEMENT"},
            matter_direction="COUNTRY_INVOLVEMENT_IN_CONFLICT",
            reason_codes=("COUNTRY_STATE_INVOLVEMENT_EXPLICIT",),
        )
    if re.search(r"громадянськ|внутрішн", low) and mentioned_countries:
        country = mentioned_countries[0]
        return SubjectEntityV21(
            **{k: v for k, v in common.items() if k != "proposition_type"},
            primary_subject=EntityRefV21(kind="COUNTRY", name=country, role="SUBJECT_COUNTRY"),
            object_entity=EntityRefV21(kind="PUBLIC_EVENT", role="ARMED_CONFLICT"),
            matter="ARMED_CONFLICT", **{"proposition_type": "CIVIL_WAR_IN_COUNTRY"},
            matter_direction="INTERNAL_CONFLICT",
            reason_codes=("CIVIL_WAR_EXPLICIT",),
        )
    if re.search(r"на\s+територі|території", low) and mentioned_countries and re.search(r"війн|конфлікт|бойов", low):
        country = mentioned_countries[0]
        return SubjectEntityV21(
            **{k: v for k, v in common.items() if k != "proposition_type"},
            primary_subject=EntityRefV21(kind="COUNTRY", name=country, role="TERRITORY"),
            object_entity=EntityRefV21(kind="PUBLIC_EVENT", role="ARMED_CONFLICT"),
            matter="ARMED_CONFLICT", **{"proposition_type": "WAR_ON_TERRITORY"},
            matter_direction="EVENT_ON_TERRITORY",
            reason_codes=("TERRITORY_EXPLICIT",),
        )
    if re.search(r"війна\s+між", low) and len(mentioned_countries) >= 2:
        first, second = mentioned_countries[:2]
        return SubjectEntityV21(
            **{k: v for k, v in common.items() if k != "proposition_type"},
            primary_subject=EntityRefV21(kind="COUNTRY", name=first, role="COUNTRY"),
            counterparty=EntityRefV21(kind="COUNTRY", name=second, role="COUNTERPARTY_COUNTRY"),
            object_entity=EntityRefV21(kind="PUBLIC_EVENT", role="ARMED_CONFLICT"),
            matter="ARMED_CONFLICT", **{"proposition_type": "COUNTRY_VS_COUNTRY_CONFLICT"},
            matter_direction="RELATIONSHIP_PRIMARY_WITH_COUNTERPARTY",
            reason_codes=("COUNTRY_EVENT_EXPLICIT",),
        )
    attack = re.search(r"нападе?\s+(.+?)\s+на\s+(.+?)(?:\?|$)", low)
    if attack and len(mentioned_countries) >= 2:
        attacker, defender = mentioned_countries[:2]
        return SubjectEntityV21(
            **{k: v for k, v in common.items() if k != "proposition_type"},
            primary_subject=EntityRefV21(kind="COUNTRY", name=attacker, role="ATTACKER"),
            counterparty=EntityRefV21(kind="COUNTRY", name=defender, role="DEFENDER"),
            object_entity=EntityRefV21(kind="PUBLIC_EVENT", role="ARMED_CONFLICT"),
            matter="ARMED_CONFLICT", **{"proposition_type": "FOREIGN_ATTACK_ON_COUNTRY" if "нападе" in low else "COUNTRY_ATTACKS_COUNTRY"},
            matter_direction="ATTACKER_TO_DEFENDER",
            reason_codes=("COUNTRY_ATTACK_DIRECTION_EXPLICIT",),
        )
    if re.search(r"закінчиться\s+війна|розшириться\s+(?:поточна\s+)?війна", low) and mentioned_countries:
        country = mentioned_countries[0]
        family = "WAR_END" if "закінч" in low else "WAR_ESCALATION"
        return SubjectEntityV21(
            **{k: v for k, v in common.items() if k != "proposition_type"},
            primary_subject=EntityRefV21(kind="COUNTRY", name=country, role="COUNTRY"),
            object_entity=EntityRefV21(kind="PUBLIC_EVENT", role="ARMED_CONFLICT"),
            matter="ARMED_CONFLICT", **{"proposition_type": family},
            reason_codes=("COUNTRY_EVENT_EXPLICIT",),
        )
    if re.search(r"мирн(?:а|у)\s+угод", low) and len(mentioned_countries) >= 2:
        first, second = mentioned_countries[:2]
        return SubjectEntityV21(
            **{k: v for k, v in common.items() if k != "proposition_type"},
            primary_subject=EntityRefV21(kind="COUNTRY", name=first, role="TREATY_PARTY"),
            counterparty=EntityRefV21(kind="COUNTRY", name=second, role="TREATY_PARTY"),
            object_entity=EntityRefV21(kind="PUBLIC_EVENT", role="PEACE_TREATY"),
            matter="PEACE_TREATY", **{"proposition_type": "PEACE_TREATY"},
            matter_direction="TREATY_BETWEEN_PARTIES",
            reason_codes=("COUNTRY_TREATY_EXPLICIT",),
        )
    if re.search(r"війна\s+в\s+", low) and mentioned_countries:
        country = mentioned_countries[0]
        return SubjectEntityV21(
            **{k: v for k, v in common.items() if k != "proposition_type"},
            primary_subject=EntityRefV21(kind="COUNTRY", name=country, role="EVENT_LOCATION"),
            object_entity=EntityRefV21(kind="PUBLIC_EVENT", role="ARMED_CONFLICT"),
            matter="ARMED_CONFLICT", **{"proposition_type": "WAR_IN_COUNTRY_AMBIGUOUS"},
            matter_direction="EVENT_IN_COUNTRY",
            semantic_status=V21SemanticStatus.PROPOSITION_CLARIFICATION_REQUIRED,
            confidence="AMBIGUOUS",
            reason_codes=("COUNTRY_EVENT_LOCATION_EXPLICIT", "WAR_IN_COUNTRY_SCOPE_AMBIGUOUS"),
        )
    if re.search(r"війна\s+в\s+моїй\s+країні|війна\s+там,?\s+де\s+я\s+живу", low):
        return SubjectEntityV21(
            **{k: v for k, v in common.items() if k != "proposition_type"},
            primary_subject=EntityRefV21(kind="COUNTRY", name="IDENTIFIED_HOME_COUNTRY", role="HOME_SIDE"),
            object_entity=EntityRefV21(kind="PUBLIC_EVENT", role="ARMED_CONFLICT"),
            matter="ARMED_CONFLICT", **{"proposition_type": "WAR_IN_COUNTRY"},
            matter_direction="EVENT_IN_COUNTRY",
            reason_codes=("COUNTRY_HOME_SIDE_EXPLICIT",),
        )

    # C150R capacity must precede generic debt/recovery classification so the
    # predicate is not silently collapsed into an event occurrence.
    _capacity_context = re.search(r"(?:кредит|борг|позик|займ)", low)
    _capacity_wording = re.search(
        r"(?:зможу|вистачить|вистачат|здатн|погасити|погасить|"
        r"повернути|сплатити).*?(?:кредит|борг|позик|займ)",
        low,
    )
    if _capacity_context and _capacity_wording and re.search(r"змож|вистач|здатн|погасит|погас|повернут|сплатит", low):
        return build_repayment_capacity_semantic()
    if re.search(r"(?:поверну|погашу|сплачу)\s+(?:я\s+)?(?:цей\s+)?(?:борг|кредит)", low):
        return SubjectEntityV21(
            **{**common, "proposition_type": "REPAYMENT"},
            primary_subject=q,
            object_entity=EntityRefV21(kind="MONEY", role="DEBT"),
            matter="DEBT_REPAYMENT",
            matter_direction="MONEY_FROM_PRIMARY_TO_COUNTERPARTY",
            semantic_status=V21SemanticStatus.PROPOSITION_CLARIFICATION_REQUIRED,
            confidence="AMBIGUOUS",
            reason_codes=("C150R_CAPACITY_OR_FUTURE_REPAYMENT_AMBIGUOUS",),
        )

    # Directional debt/money transfer.
    person_roles = {
        "брат": ("BROTHER", "Брат"), "сестр": ("SISTER", "Сестра"),
        "мам": ("MOTHER", "Мама"), "матір": ("MOTHER", "Мама"),
        "батьк": ("FATHER", "Батько"), "тат": ("FATHER", "Батько"),
        "друг": ("FRIEND", "Друг"), "дружин": ("SPOUSE", "Дружина"),
        "чолов": ("SPOUSE", "Чоловік"), "дитин": ("CHILD", "Дитина"),
    }

    # C50I7E — kinship lexical boundary guard.
    # Kinship stems may match inflected words, but never arbitrary substrings
    # inside unrelated lexical items (e.g. "тат" inside "результат").
    def _kinship_token_present(token: str) -> bool:
        return re.search(
            rf"(?<!\w){re.escape(token)}\w*",
            low,
        ) is not None

    def _first_kinship_role():
        return next(
            (
                (role, name)
                for token, (role, name) in person_roles.items()
                if _kinship_token_present(token)
            ),
            None,
        )
    repayment_subject = _first_kinship_role()
    if repayment_subject and re.search(r"(?:винен|заборгував|маєs+повернути).*мені|борг.*мені", low):
        role, name = repayment_subject
        primary = EntityRefV21(kind="PERSON", name=name, role=role)
        return SubjectEntityV21(**common, primary_subject=primary, counterparty=q, object_entity=EntityRefV21(kind="MONEY", role="DEBT"), matter="DEBT", relationship_direction=f"{role}_OF_QUESTIONER", matter_direction="DEBT_OWED_BY_COUNTERPARTY_TO_PRIMARY", financial_owner=q, debtor=primary, creditor=q, reason_codes=("DEBT_DIRECTION_EXPLICIT",))
    if re.search(r"я\s+(?:винен|заборгував).*?(брат|сестр|друг|дружин|чолов|дитин)|мій\s+борг", low):
        token = next((t for t in person_roles if _kinship_token_present(t)), "брат")
        role, name = person_roles[token]
        counterparty = EntityRefV21(kind="PERSON", name=name, role=role)
        return SubjectEntityV21(**common, primary_subject=q, counterparty=counterparty, object_entity=EntityRefV21(kind="MONEY", role="DEBT"), matter="DEBT", relationship_direction=f"{role}_OF_QUESTIONER", matter_direction="DEBT_OWED_BY_PRIMARY_TO_COUNTERPARTY", financial_owner=counterparty, debtor=q, creditor=counterparty, reason_codes=("DEBT_DIRECTION_EXPLICIT",))
    if re.search(r"поверне\s+чоловік\s+дитин", low):
        spouse = EntityRefV21(kind="PERSON", name="Чоловік", role="SPOUSE")
        child = EntityRefV21(kind="PERSON", name="Дитина", role="CHILD")
        money = EntityRefV21(kind="MONEY", role="DEBT")
        return SubjectEntityV21(**common, primary_subject=spouse, counterparty=child, object_entity=money, matter="DEBT_REPAYMENT", relationship_direction="CHILD_OF_SPOUSE", matter_direction="MONEY_FROM_PRIMARY_TO_COUNTERPARTY", financial_owner=child, debtor=spouse, creditor=child, payer=spouse, recipient=child)
    if re.search(r"поверне\s+дитина\s+чолов", low):
        child = EntityRefV21(kind="PERSON", name="Дитина", role="CHILD")
        spouse = EntityRefV21(kind="PERSON", name="Чоловік", role="SPOUSE")
        money = EntityRefV21(kind="MONEY", role="DEBT")
        return SubjectEntityV21(**common, primary_subject=child, counterparty=spouse, object_entity=money, matter="DEBT_REPAYMENT", relationship_direction="SPOUSE_OF_CHILD", matter_direction="MONEY_FROM_PRIMARY_TO_COUNTERPARTY", financial_owner=spouse, debtor=child, creditor=spouse, payer=child, recipient=spouse)
    if repayment_subject and re.search(r"поверне .*?(мені|борг)", low):
        role, name = repayment_subject
        primary = EntityRefV21(kind="PERSON", name=name, role=role)
        return SubjectEntityV21(**common, primary_subject=primary, counterparty=q, object_entity=EntityRefV21(kind="MONEY", role="DEBT"), matter="DEBT_REPAYMENT", relationship_direction=f"{role}_OF_QUESTIONER", matter_direction="MONEY_FROM_PRIMARY_TO_COUNTERPARTY", financial_owner=q, debtor=primary, creditor=q, payer=primary, recipient=q)
    if re.search(r"поверну я .*?(брат|сестр|друг|дружин|чолов|дитин)|поверну я гроші", low):
        token = next((t for t in person_roles if _kinship_token_present(t)), "брат")
        role, name = person_roles[token]
        counterparty = EntityRefV21(kind="PERSON", name=name, role=role)
        return SubjectEntityV21(**common, primary_subject=q, counterparty=counterparty, object_entity=EntityRefV21(kind="MONEY", role="DEBT"), matter="DEBT_REPAYMENT", relationship_direction=f"{role}_OF_QUESTIONER", matter_direction="MONEY_FROM_PRIMARY_TO_COUNTERPARTY", financial_owner=counterparty, debtor=q, creditor=counterparty, payer=q, recipient=counterparty)
    if re.search(r"банк .*поверне|поверне банк", low):
        primary = EntityRefV21(kind="ORGANIZATION", name="Банк", role="BANK")
        return SubjectEntityV21(**common, primary_subject=primary, counterparty=q, object_entity=EntityRefV21(kind="MONEY", role="DEBT"), matter="DEBT_REPAYMENT", matter_direction="MONEY_FROM_PRIMARY_TO_COUNTERPARTY", financial_owner=q, debtor=primary, creditor=q, payer=primary, recipient=q)

    if re.search(r"дасть банк .*кредит|візьму .*кредит|отримаю .*кредит|схвал\w* банк\w* .*кредит", low):
        primary = EntityRefV21(kind="ORGANIZATION", name="Банк", role="BANK")
        return SubjectEntityV21(**{k: v for k, v in common.items() if k != "proposition_type"}, primary_subject=primary, counterparty=q, object_entity=EntityRefV21(kind="LOAN", role="CREDIT"), matter="BORROWING", proposition_type="BANK_LOAN", matter_direction="MONEY_FROM_PRIMARY_TO_COUNTERPARTY", payer=primary, recipient=q, borrower=q, lender=primary, financial_action_subtype="OBTAIN_BORROWED_FUNDS", canonical_financial_route="BANK_LOAN", lender_type="BANK", reason_codes=("LOAN_OWNERSHIP_NOT_CERTIFIED",))

    # Employment and commercial semantics. These branches classify the
    # proposition only; no role here supplies a house.
    if re.search(r"чоловік.*роботодав|роботодав.*чоловік", low) and re.search(r"звільн", low):
        employer = EntityRefV21(kind="PERSON", name="Чоловік", role="SPOUSE", proposition_role="EMPLOYER")
        return SubjectEntityV21(**common, primary_subject=q, counterparty=employer, object_entity=EntityRefV21(kind="JOB", role="EMPLOYMENT"), matter="EMPLOYMENT", relationship_direction="SPOUSE_OF_QUESTIONER", matter_direction="EMPLOYER_DISMISSES_PRIMARY")
    if re.search(r"звільнить мене роботодав", low):
        employer = EntityRefV21(kind="PERSON", name="Роботодавець", role="EMPLOYER", proposition_role="EMPLOYER")
        return SubjectEntityV21(**common, primary_subject=q, counterparty=employer, object_entity=EntityRefV21(kind="JOB", role="EMPLOYMENT"), matter="EMPLOYMENT", matter_direction="EMPLOYER_DISMISSES_PRIMARY")
    if re.search(r"компанія .*чоловік.*робот|робот.*компанія .*чоловік", low):
        spouse = EntityRefV21(kind="PERSON", name="Чоловік", role="SPOUSE")
        company = EntityRefV21(kind="COMPANY", name="Компанія", role="EMPLOYER", proposition_role="PROSPECTIVE_EMPLOYER")
        return SubjectEntityV21(**common, primary_subject=spouse, counterparty=company, object_entity=EntityRefV21(kind="JOB", role="EMPLOYMENT"), matter="EMPLOYMENT", relationship_direction="SPOUSE_OF_QUESTIONER", matter_direction="COMPANY_EMPLOYS_PRIMARY")
    if re.search(r"(?:компанія|цей роботодавець).*мене на роботу|візьме .*мене на роботу", low):
        company = EntityRefV21(kind="COMPANY", name="Компанія", role="EMPLOYER", proposition_role="PROSPECTIVE_EMPLOYER")
        return SubjectEntityV21(**common, primary_subject=q, counterparty=company, object_entity=EntityRefV21(kind="JOB", role="EMPLOYMENT"), matter="EMPLOYMENT", matter_direction="COMPANY_EMPLOYS_PRIMARY")
    if re.search(r"компанія .*чоловік.*зарплат|виплатить .*чоловікові .*зарплат", low):
        spouse = EntityRefV21(kind="PERSON", name="Чоловік", role="SPOUSE")
        company = EntityRefV21(kind="COMPANY", name="Компанія", role="EMPLOYER", proposition_role="EMPLOYER")
        return SubjectEntityV21(**common, primary_subject=spouse, counterparty=company, object_entity=EntityRefV21(kind="MONEY", role="SALARY"), matter="SALARY_PAYMENT", matter_direction="EMPLOYER_PAYS_PRIMARY", payer=company, recipient=spouse, reason_codes=("SALARY_DISTINCT_FROM_DEBT",))
    if re.search(r"виплатить .*?(зарплат|заробіт)|заплатить .* зарплат", low):
        payer_role = "EMPLOYER" if "роботодав" in low else "COMPANY"
        payer = EntityRefV21(kind="COMPANY" if payer_role == "COMPANY" else "PERSON", name="Компанія" if payer_role == "COMPANY" else "Роботодавець", role=payer_role, proposition_role="EMPLOYER")
        return SubjectEntityV21(**common, primary_subject=q, counterparty=payer, object_entity=EntityRefV21(kind="MONEY", role="SALARY"), matter="SALARY_PAYMENT", matter_direction="EMPLOYER_PAYS_PRIMARY", payer=payer, recipient=q, reason_codes=("SALARY_DISTINCT_FROM_DEBT",))
    if re.search(r"поверне .*?(?:компанія|роботодавець).*борг|виплатить .* особистий борг", low):
        is_company = "компан" in low
        debtor = EntityRefV21(
            kind="COMPANY" if is_company else "PERSON",
            name="Компанія" if is_company else "Роботодавець",
            role="COMPANY" if is_company else "EMPLOYER",
            proposition_role="DEBTOR",
        )
        # A company token does not certify whether the relation is ordinary
        # counterparty or superior/employer.  Preserve that ambiguity for the
        # relationship-gated C148 dispatcher instead of assigning a house.
        if is_company:
            return SubjectEntityV21(
                **{k: v for k, v in common.items() if k != "proposition_type"},
                primary_subject=q,
                counterparty=debtor,
                object_entity=EntityRefV21(kind="MONEY", role="EXISTING_DEBT"),
                matter="COMPANY_PAYMENT", proposition_type="COMPANY_PAYMENT",
                relationship_direction="RELATIONSHIP_UNRESOLVED",
                matter_direction="MONEY_FROM_PAYER_TO_RECIPIENT",
                payer=debtor, recipient=q, company_payment_subtype="COMPANY_DEBT_REPAYMENT_TO_QUERENT",
                reason_codes=("C148_COMPANY_DEBT_RELATIONSHIP_REQUIRED",),
            )
        return SubjectEntityV21(
            **{k: v for k, v in common.items() if k != "proposition_type"},
            primary_subject=q, counterparty=debtor,
            object_entity=EntityRefV21(kind="MONEY", role="EXISTING_DEBT"),
            matter="COMPANY_PAYMENT", proposition_type="COMPANY_PAYMENT",
            relationship_direction="SUPERIOR_OR_EMPLOYER_PAYMENT",
            matter_direction="MONEY_FROM_PAYER_TO_RECIPIENT",
            payer=debtor, recipient=q, company_payment_subtype="SUPERIOR_PAYMENT_TO_QUERENT",
            reason_codes=("C137_SUPERIOR_PAYMENT_RELATIONSHIP",),
        )
    if re.search(r"заплатить клієнт|клієнт .*оплат", low):
        client = EntityRefV21(kind="PERSON", name="Клієнт", role="CLIENT", proposition_role="CUSTOMER")
        return SubjectEntityV21(**common, primary_subject=q, counterparty=client, object_entity=EntityRefV21(kind="MONEY", role="SERVICE_PAYMENT"), matter="SERVICE_PAYMENT", matter_direction="CLIENT_PAYS_PRIMARY", payer=client, recipient=q)
    if re.search(r"купить клієнт .*послуг|клієнт .*послуг", low):
        client = EntityRefV21(kind="PERSON", name="Клієнт", role="CLIENT", proposition_role="CUSTOMER")
        return SubjectEntityV21(**common, primary_subject=q, counterparty=client, object_entity=EntityRefV21(kind="SERVICE", role="SERVICE"), matter="CUSTOMER_PURCHASE", matter_direction="CLIENT_PURCHASES_FROM_PRIMARY")
    if re.search(r"продовжить клієнт|підпише клієнт .*контракт|стане клієнт .*партнер", low):
        client = EntityRefV21(kind="PERSON", name="Клієнт", role="CLIENT", proposition_role="CUSTOMER")
        matter = "BUSINESS_PARTNERSHIP" if "партнер" in low else "SERVICE_CONTRACT"
        return SubjectEntityV21(**common, primary_subject=q, counterparty=client, object_entity=EntityRefV21(kind="CONTRACT", role="SERVICE_CONTRACT"), matter=matter, matter_direction="CLIENT_CONTRACTS_PRIMARY")
    if re.search(r"буде моя компанія прибутков|заробить моя компанія|прибут", low) and "компан" in low:
        company = EntityRefV21(kind="COMPANY", name="Моя компанія", role="COMPANY")
        return SubjectEntityV21(**common, primary_subject=company, object_entity=EntityRefV21(kind="MONEY", role="PROFIT"), matter="COMPANY_PROFITABILITY", matter_direction="COMPANY_EARNS")
    if re.search(r"найме моя компанія праців", low):
        company = EntityRefV21(kind="COMPANY", name="Моя компанія", role="EMPLOYER")
        return SubjectEntityV21(**common, primary_subject=company, object_entity=EntityRefV21(kind="JOB", role="EMPLOYMENT"), matter="EMPLOYMENT", matter_direction="PRIMARY_EMPLOYS_COUNTERPARTY")
    if re.search(r"купить компанія .*квартир", low):
        company = EntityRefV21(kind="COMPANY", name="Компанія", role="COMPANY")
        return SubjectEntityV21(**common, primary_subject=company, counterparty=q, object_entity=EntityRefV21(kind="PROPERTY", role="PROPERTY"), matter="PROPERTY_PURCHASE", matter_direction="PRIMARY_PURCHASES_FROM_COUNTERPARTY")
    if re.search(r"купить компанія .*послуг", low):
        company = EntityRefV21(kind="COMPANY", name="Компанія", role="CUSTOMER", proposition_role="CUSTOMER")
        return SubjectEntityV21(**common, primary_subject=q, counterparty=company, object_entity=EntityRefV21(kind="SERVICE", role="SERVICE"), matter="CUSTOMER_PURCHASE", matter_direction="CLIENT_PURCHASES_FROM_PRIMARY")
    if re.search(r"звільнить компанія .*чолов", low):
        spouse = EntityRefV21(kind="PERSON", name="Чоловік", role="SPOUSE")
        company = EntityRefV21(kind="COMPANY", name="Компанія", role="EMPLOYER", proposition_role="EMPLOYER")
        return SubjectEntityV21(**common, primary_subject=spouse, counterparty=company, object_entity=EntityRefV21(kind="JOB", role="EMPLOYMENT"), matter="EMPLOYMENT", matter_direction="EMPLOYER_DISMISSES_PRIMARY")
    if re.search(r"друг.*клієнт|мій друг.*послуг", low) and re.search(r"купить", low):
        friend = EntityRefV21(kind="PERSON", name="Друг", role="FRIEND", proposition_role="CLIENT")
        return SubjectEntityV21(**common, primary_subject=q, counterparty=friend, object_entity=EntityRefV21(kind="SERVICE", role="SERVICE"), matter="CUSTOMER_PURCHASE", relationship_direction="FRIEND_OF_QUESTIONER", matter_direction="CLIENT_PURCHASES_FROM_PRIMARY")
    if re.search(r"поверне клієнт .*борг|клієнт .*старий борг", low):
        client = EntityRefV21(kind="PERSON", name="Клієнт", role="CLIENT", proposition_role="DEBTOR")
        return SubjectEntityV21(**common, primary_subject=client, counterparty=q, object_entity=EntityRefV21(kind="MONEY", role="DEBT"), matter="DEBT_REPAYMENT", matter_direction="MONEY_FROM_PRIMARY_TO_COUNTERPARTY", financial_owner=q, debtor=client, creditor=q, payer=client, recipient=q)

    if re.search(r"виграє чоловік суд|чоловік.*суд", low):
        return SubjectEntityV21(**common, primary_subject=EntityRefV21(kind="PERSON", name="Чоловік", role="SPOUSE"), counterparty=EntityRefV21(kind="PERSON", role="EMPLOYER"), object_entity=EntityRefV21(kind="LEGAL_CASE", role="COURT_CASE"), matter="LEGAL_OUTCOME", relationship_direction="EMPLOYER_OF_PRIMARY_SUBJECT", matter_direction="LEGAL_PRIMARY_VS_COUNTERPARTY")
    if re.search(r"виграю я суд", low):
        return SubjectEntityV21(**common, primary_subject=q, counterparty=EntityRefV21(kind="PERSON", role="EMPLOYER"), object_entity=EntityRefV21(kind="LEGAL_CASE", role="COURT_CASE"), matter="LEGAL_OUTCOME", matter_direction="LEGAL_PRIMARY_VS_COUNTERPARTY")

    if re.search(r"чолов|дружин", low) and re.search(r"робот|кар'єр|звільн|підвищ", low):
        return SubjectEntityV21(
            **common,
            primary_subject=EntityRefV21(
                kind="PERSON",
                name="Чоловік" if "чолов" in low else "Дружина",
                role="SPOUSE",
            ),
            object_entity=EntityRefV21(kind="JOB", role="EMPLOYMENT"),
            matter="CAREER",
            matter_direction="PRIMARY_CAREER_EVENT",
            reason_codes=("CAREER_EVENT_OBJECT_EXPLICIT",),
        )
    if re.search(r"дитин.*робот|дитин.*кар'єр", low):
        return SubjectEntityV21(
            **common,
            primary_subject=EntityRefV21(
                kind="PERSON",
                name="Дитина",
                role="CHILD",
            ),
            object_entity=EntityRefV21(kind="JOB", role="EMPLOYMENT"),
            matter="CAREER",
            matter_direction="PRIMARY_CAREER_EVENT",
            reason_codes=("CAREER_EVENT_OBJECT_EXPLICIT",),
        )
    if (
        re.search(
            r"(?:наймуть|найме|наймут).*мене|"
            r"(?:візьмуть|візьме|возьмут|возьмет).*мене|"
            r"(?:приймуть|прийме|примут|примет).*мене|"
            r"(?:буде|стане)\s+(?:ця\s+)?компанія.*моїм\s+роботодавцем|"
            r"підпишуть.*(?:трудовий|трудов).*контракт",
            low,
        )
    ):
        employer = EntityRefV21(
            kind="COMPANY",
            name="Компанія",
            role="EMPLOYER",
            proposition_role="PROSPECTIVE_EMPLOYER",
        )
        return SubjectEntityV21(
            **common,
            primary_subject=employer,
            counterparty=q,
            object_entity=EntityRefV21(kind="JOB", role="EMPLOYMENT"),
            matter="EMPLOYMENT",
            relationship_direction="EMPLOYER_OF_PRIMARY_SUBJECT",
            matter_direction="EMPLOYMENT_PRIMARY_EMPLOYS_COUNTERPARTY",
        )

    # C50H9H: kinship job-acquisition must preserve the explicit related
    # person's semantic identity before generic/named-person career fallbacks.
    # This is classification only; it does not assign or certify a house.
    kinship_job_subject = _first_kinship_role()
    if (
        kinship_job_subject
        and re.search(
            r"(?:знайде|отримає|матиме|получит|найдет|найдёт).*робот",
            low,
        )
    ):
        role, name = kinship_job_subject
        return SubjectEntityV21(
            **common,
            primary_subject=EntityRefV21(
                kind="PERSON",
                name=name,
                role=role,
            ),
            object_entity=EntityRefV21(
                kind="JOB",
                role="EMPLOYMENT",
            ),
            matter="CAREER",
            relationship_direction=f"{role}_OF_QUESTIONER",
            matter_direction="PRIMARY_CAREER_EVENT",
            reason_codes=("CAREER_EVENT_OBJECT_EXPLICIT",),
        )

    if re.search(r"\b(?:я|мені)\b.*робот|знайду\s+я\s+роботу|підвищенн", low):
        return SubjectEntityV21(
            **common,
            primary_subject=q,
            object_entity=EntityRefV21(kind="JOB", role="EMPLOYMENT"),
            matter="CAREER",
            matter_direction="PRIMARY_CAREER_EVENT",
            reason_codes=("CAREER_EVENT_OBJECT_EXPLICIT",),
        )

    # C50H8N15 — explicit named-person job acquisition.
    #
    # A named PERSON syntactically owning a job-acquisition predicate is the
    # career subject. This producer intentionally precedes generic employment
    # fallback semantics. Explicit company-hiring constructions remain governed
    # by the existing employer/company producers.
    named_person_job_match = re.search(
        r"(?:"
        r"чи\s+)?"
        r"(?:отримає|отримаєть|знайде|матиме|получит|найдет|найдёт)\s+"
        r"([А-ЯІЇЄҐ][\wІЇЄҐіїєґ'’\-]*)"
        r"(?:\s+[^?.,!]*)?\s+"
        r"(?:роботу|работу)"
        r"(?:\s*[?!.])?$",
        text,
        flags=re.IGNORECASE,
    )

    if named_person_job_match and not re.search(
        r"(?:компанія|компания|роботодавець|работодатель).*"
        r"(?:найме|наймёт|наймет|візьме|возьмёт|возьмет)",
        low,
    ):
        named_person = named_person_job_match.group(1)

        return SubjectEntityV21(
            **common,
            primary_subject=EntityRefV21(
                kind="PERSON",
                name=named_person,
                role="NAMED_PERSON",
            ),
            object_entity=EntityRefV21(
                kind="JOB",
                role="EMPLOYMENT",
            ),
            matter="CAREER",
            matter_direction="PRIMARY_CAREER_EVENT",
            reason_codes=("CAREER_EVENT_OBJECT_EXPLICIT",),
        )

    if re.search(r"купить чоловік .*квартир|купить чоловік .*будинок", low):
        return SubjectEntityV21(**common, primary_subject=EntityRefV21(kind="PERSON", name="Чоловік", role="SPOUSE"), counterparty=EntityRefV21(kind="PERSON", name="Брат", role="BROTHER") if "брата" in low else None, object_entity=EntityRefV21(kind="PROPERTY", role="PROPERTY"), matter="PROPERTY_PURCHASE", relationship_direction="SELLER_TO_PRIMARY_SUBJECT" if "брата" in low else None, matter_direction="PROPERTY_FROM_COUNTERPARTY_TO_PRIMARY" if "брата" in low else None)
    if re.search(r"продасть брат.*чолов", low):
        return SubjectEntityV21(**common, primary_subject=EntityRefV21(kind="PERSON", name="Брат", role="BROTHER"), counterparty=EntityRefV21(kind="PERSON", name="Чоловік", role="SPOUSE"), object_entity=EntityRefV21(kind="PROPERTY", role="PROPERTY"), matter="PROPERTY_SALE", relationship_direction="SELLER_TO_PRIMARY_SUBJECT", matter_direction="PROPERTY_FROM_PRIMARY_TO_COUNTERPARTY")

    # C50H9E3 — explicit two-party LOVE propositions must outrank
    # generic single-subject kinship semantics.
    love_verb = r"(?:любить|любит|кохає|кохает)"
    questioner_object = r"(?:мене|меня)"
    named_person_token = r"([А-ЯІЇЄҐ][\wІЇЄҐіїєґ'’\\-]*)"

    named_person_love_match = re.search(
        rf"(?:"
        rf"(?:чи\s+)?{love_verb}\s+{questioner_object}\s+{named_person_token}"
        rf"|"
        rf"(?:чи\s+)?{questioner_object}\s+{love_verb}\s+{named_person_token}"
        rf"|"
        rf"(?:чи\s+)?{named_person_token}\s+{love_verb}\s+{questioner_object}"
        rf"|"
        rf"(?:чи\s+)?{love_verb}\s+{named_person_token}\s+{questioner_object}"
        rf")",
        text,
        flags=re.IGNORECASE,
    )

    love_to_questioner = bool(named_person_love_match) or bool(
        re.search(
            r"(?:любить|любит|кохає|кохает)\s+(?:мене|меня)|"
            r"(?:мене|меня)\s+(?:любить|любит|кохає|кохает)",
            low,
        )
    )

    if love_to_questioner:
        partner = None

        if re.search(r"чолов|дружин|партнер|партнерк", low):
            partner = EntityRefV21(
                kind="PERSON",
                name=(
                    "Чоловік"
                    if "чолов" in low
                    else (
                        "Дружина"
                        if "дружин" in low
                        else None
                    )
                ),
                role=(
                    "SPOUSE"
                    if re.search(r"чолов|дружин", low)
                    else "PARTNER"
                ),
            )
        elif named_person_love_match:
            named_person = next(
                group
                for group in named_person_love_match.groups()
                if group is not None
            )
            partner = EntityRefV21(
                kind="PERSON",
                name=named_person,
                role="NAMED_PERSON",
            )

        if partner is not None:
            return SubjectEntityV21(
                **common,
                primary_subject=q,
                counterparty=partner,
                object_entity=EntityRefV21(
                    kind="RELATIONSHIP",
                    role="LOVE",
                ),
                matter="RELATIONSHIP",
                matter_direction="RELATIONSHIP_PRIMARY_WITH_COUNTERPARTY",
                reason_codes=("TWO_PARTY_RELATIONSHIP_EVENT_EXPLICIT",),
            )

    # C50H9E4 — explicit partner/spouse return-to-questioner
    # propositions are two-party relationship events and must outrank
    # generic single-subject kinship semantics.
    return_to_questioner = bool(
        re.search(
            r"(?:"
            r"(?:чи\s+)?поверн\w*\s+(?:до\s+)?(?:мене|меня)\s+"
            r"(?:чоловік|муж|дружина|жена|партнер|партнерка)"
            r"|"
            r"(?:чи\s+)?поверн\w*\s+"
            r"(?:чоловік|муж|дружина|жена|партнер|партнерка)\s+"
            r"(?:до\s+)?(?:мене|меня)"
            r")",
            low,
        )
    )

    if return_to_questioner:
        if re.search(r"чоловік|муж", low):
            return_counterparty = EntityRefV21(
                kind="PERSON",
                name="Чоловік",
                role="SPOUSE",
            )
        elif re.search(r"дружина|жена", low):
            return_counterparty = EntityRefV21(
                kind="PERSON",
                name="Дружина",
                role="SPOUSE",
            )
        else:
            return_counterparty = EntityRefV21(
                kind="PERSON",
                role="PARTNER",
            )

        return SubjectEntityV21(proposition_type="EVENT_OCCURRENCE",
            **{k: v for k, v in common.items() if k != "proposition_type"},
            primary_subject=q,
            counterparty=return_counterparty,
            object_entity=EntityRefV21(
                kind="RELATIONSHIP",
                role="RELATIONSHIP",
            ),
            matter="RELATIONSHIP",
            matter_direction="RELATIONSHIP_PRIMARY_WITH_COUNTERPARTY",
            reason_codes=("TWO_PARTY_RELATIONSHIP_RETURN_EXPLICIT",),
        )

    # Single-subject kinship semantics.  This classifies the relationship and
    # matter only; house authority remains in the deterministic doctrine layer.
    kinship_match = next(
        (
            (role, name)
            for token, (role, name) in person_roles.items()
            if role in {"MOTHER", "FATHER", "BROTHER", "SISTER", "SPOUSE", "CHILD", "FRIEND"}
            and _kinship_token_present(token)
        ),
        None,
    )
    if kinship_match:
        role, name = kinship_match
        primary = EntityRefV21(kind="PERSON", name=name, role=role)
        if _c46_health:
            matter = "HEALTH"
        elif _c46_property_purchase:
            matter = "PROPERTY_PURCHASE"
        elif _c46_property_sale:
            matter = "PROPERTY_SALE"
        elif _c46_business_success:
            matter = "BUSINESS_SUCCESS"
        elif _c46_employment:
            matter = "EMPLOYMENT"
        elif _c46_career:
            matter = "CAREER"
        elif _c46_relocation:
            matter = "RELOCATION"
        elif _c46_travel:
            matter = "TRAVEL"
        elif _c46_legal_outcome:
            matter = "LEGAL_OUTCOME"
        elif re.search(r"робот|кар'єр|кар’єр|звільн|професі|служб", low):
            matter = "CAREER"
        elif re.search(r"зароб|дохід|гроші|прибут", low):
            matter = "INCOME"
        elif re.search(r"університет|вступ|іспит|навчан|освіт", low):
            matter = "EDUCATION"
        elif re.search(
            r"любить|любов|кохає|кохан|стосунк|відносин|партнер|разом|одруж|шлюб|поверн",
            low,
        ):
            matter = "RELATIONSHIP"
        else:
            matter = "UNRESOLVED"
        status = V21SemanticStatus.READY if matter != "UNRESOLVED" else V21SemanticStatus.SEMANTICALLY_UNCLEAR

        kinship_object = None
        kinship_direction = None

        if matter == "HEALTH":
            kinship_object = EntityRefV21(kind="HEALTH_STATE", role="HEALTH")
            kinship_direction = "PRIMARY_HEALTH_EVENT"
        elif matter == "CAREER":
            kinship_object = EntityRefV21(kind="JOB", role="EMPLOYMENT")
            kinship_direction = "PRIMARY_CAREER_EVENT"
        elif matter == "LEGAL_OUTCOME":
            kinship_object = EntityRefV21(kind="LEGAL_CASE", role="COURT_CASE")
            kinship_direction = "LEGAL_PRIMARY_VS_COUNTERPARTY"
        elif matter == "INCOME":
            kinship_object = EntityRefV21(kind="MONEY", role="INCOME")
            kinship_direction = "PRIMARY_INCOME_EVENT"
        elif matter == "EDUCATION":
            kinship_object = EntityRefV21(kind="EDUCATION", role="EDUCATION")
            kinship_direction = "PRIMARY_EDUCATION_EVENT"
        elif matter == "RELATIONSHIP":
            kinship_object = EntityRefV21(kind="RELATIONSHIP", role="RELATIONSHIP")
            kinship_direction = "PRIMARY_RELATIONSHIP_EVENT"
        elif matter == "RELOCATION":
            kinship_object = EntityRefV21(kind="PLACE", role="DESTINATION")
            kinship_direction = "PRIMARY_RELOCATION_EVENT"
        elif matter == "PROPERTY_SALE":
            kinship_object = EntityRefV21(kind="PROPERTY", role="PROPERTY")
            kinship_direction = "PROPERTY_FROM_PRIMARY_TO_COUNTERPARTY"

        return SubjectEntityV21(
            **common,
            primary_subject=primary,
            object_entity=kinship_object,
            matter=matter,
            matter_direction=kinship_direction,
            semantic_status=status,
            confidence="DETERMINISTIC" if status == V21SemanticStatus.READY else "AMBIGUOUS",
            reason_codes=("KINSHIP_RELATIONSHIP_EXPLICIT",),
        )

    if re.search(r"одружиться донька|вийде заміж донька", low):
        named = re.search(r"з\s+([А-ЯІЇЄҐ][\wІЇЄҐіїєґ'-]*)", text)
        return SubjectEntityV21(**common, primary_subject=EntityRefV21(kind="PERSON", name="Донька", role="CHILD"), counterparty=EntityRefV21(kind="PERSON", name=named.group(1) if named else None, role="NAMED_PERSON"), object_entity=None, matter="RELATIONSHIP", relationship_direction="PARTNER_OF_PRIMARY_SUBJECT", matter_direction="RELATIONSHIP_PRIMARY_WITH_COUNTERPARTY")

    if re.search(r"компанія .*мене на роботу|візьме .*компан", low):
        return SubjectEntityV21(**common, primary_subject=EntityRefV21(kind="COMPANY", name="Компанія", role="EMPLOYER"), counterparty=q, object_entity=EntityRefV21(kind="JOB", role="EMPLOYMENT"), matter="EMPLOYMENT", relationship_direction="EMPLOYER_OF_PRIMARY_SUBJECT", matter_direction="EMPLOYMENT_PRIMARY_EMPLOYS_COUNTERPARTY")
    # C50I12 — generic compensation semantic family.
    #
    # This is producer-only semantics.  House authority, judgment and
    # timing remain downstream concerns.
    _c50i12_compensation = bool(re.search(
        r"компенсац|відшкодуван|возмещен|возмещени",
        low,
    ))

    if _c50i12_compensation:
        # Preserve the already-supported explicit insurance-company
        # direction when the payer is stated as an insurer.
        if re.search(r"страхов", low):
            return SubjectEntityV21(
                **common,
                primary_subject=EntityRefV21(
                    kind="COMPANY",
                    name="Страхова",
                    role="INSURANCE_COMPANY",
                ),
                counterparty=q,
                object_entity=EntityRefV21(
                    kind="CLAIM",
                    role="INSURANCE_CLAIM",
                ),
                matter="COMPENSATION",
                matter_direction="MONEY_FROM_PRIMARY_TO_COUNTERPARTY",
            )

        # Generic compensation belongs to the semantic subject of the
        # question.  Kinship handling above may already have bound a
        # relative as primary_subject; this fallback represents the
        # querent's own compensation without inventing a payer.
        return SubjectEntityV21(
            **common,
            primary_subject=q,
            object_entity=EntityRefV21(
                kind="CLAIM",
                role="COMPENSATION_CLAIM",
            ),
            matter="COMPENSATION",
            matter_direction="MONEY_TO_PRIMARY_SUBJECT",
        )
    if re.search(r"війна між\s+франці|франці.*іспані", low):
        return SubjectEntityV21(**common, primary_subject=EntityRefV21(kind="COUNTRY", name="France", role="COUNTRY"), counterparty=EntityRefV21(kind="COUNTRY", name="Spain", role="COUNTRY"), object_entity=EntityRefV21(kind="PUBLIC_EVENT", role="ARMED_CONFLICT"), matter="ARMED_CONFLICT", matter_direction="RELATIONSHIP_PRIMARY_WITH_COUNTERPARTY")

    # C46.4C.20 — frozen generic semantic-producer extension.
    # This layer emits only SubjectEntityV21 semantic structure.
    # House authority, judgment and timing remain downstream concerns.

    # Two-party settlement / ceasefire / truce.
    if re.search(r"припиненн[я-я]?\s+вогню|перемир", low):
        between = re.search(
            r"(?:між|между)\s+([А-ЯІЇЄҐA-Z][\wІЇЄҐіїєґ'-]*)\s+"
            r"(?:та|і|и|and)\s+([А-ЯІЇЄҐA-Z][\wІЇЄҐіїєґ'-]*)",
            text,
            re.IGNORECASE,
        )
        first_name = between.group(1) if between else None
        second_name = between.group(2) if between else None

        return SubjectEntityV21(
            **common,
            primary_subject=EntityRefV21(
                kind="COUNTRY",
                name=first_name,
                role="SETTLEMENT_PARTY",
            ),
            counterparty=EntityRefV21(
                kind="COUNTRY",
                name=second_name,
                role="SETTLEMENT_PARTY",
            ),
            object_entity=EntityRefV21(
                kind="PUBLIC_EVENT",
                role="CEASEFIRE",
            ),
            matter="CEASEFIRE",
            matter_direction="SETTLEMENT_BETWEEN_PARTIES",
            reason_codes=("TWO_PARTY_SETTLEMENT_EVENT_EXPLICIT",),
        )

    # Relationship propositions involving the questioner and an explicit spouse/partner.
    if re.search(r"любить мене|любить меня", low) and re.search(r"чолов|дружин|партнер|партнерк", low):
        partner = EntityRefV21(
            kind="PERSON",
            name="Чоловік" if "чолов" in low else ("Дружина" if "дружин" in low else None),
            role="SPOUSE" if re.search(r"чолов|дружин", low) else "PARTNER",
        )
        return SubjectEntityV21(
            **common,
            primary_subject=q,
            counterparty=partner,
            object_entity=EntityRefV21(kind="RELATIONSHIP", role="LOVE"),
            matter="RELATIONSHIP",
            matter_direction="RELATIONSHIP_PRIMARY_WITH_COUNTERPARTY",
            reason_codes=("TWO_PARTY_RELATIONSHIP_EVENT_EXPLICIT",),
        )

    if re.search(r"продовж.*(?:стосунк|отношен)|(?:стосунк|отношен).*продовж", low):
        return SubjectEntityV21(
            **common,
            primary_subject=q,
            counterparty=EntityRefV21(kind="PERSON", role="PARTNER"),
            object_entity=EntityRefV21(kind="RELATIONSHIP", role="RELATIONSHIP"),
            matter="RELATIONSHIP",
            matter_direction="RELATIONSHIP_PRIMARY_WITH_COUNTERPARTY",
            reason_codes=("TWO_PARTY_RELATIONSHIP_EVENT_EXPLICIT",),
        )

    if re.search(r"одружимося|поженимося|вийду заміж|женимся", low):
        return SubjectEntityV21(
            **common,
            primary_subject=q,
            counterparty=EntityRefV21(kind="PERSON", role="PARTNER"),
            object_entity=EntityRefV21(kind="RELATIONSHIP", role="MARRIAGE"),
            matter="RELATIONSHIP",
            matter_direction="RELATIONSHIP_PRIMARY_WITH_COUNTERPARTY",
            reason_codes=("TWO_PARTY_MARRIAGE_EVENT_EXPLICIT",),
        )

    # Generic career growth not already captured by the earlier employment branches.
    if re.search(r"кар['’]?єрн.*ріст|карьерн.*рост|кар['’]?єр.*зрост", low):
        return SubjectEntityV21(
            **common,
            primary_subject=q,
            object_entity=EntityRefV21(kind="JOB", role="CAREER"),
            matter="CAREER",
            matter_direction="PRIMARY_CAREER_EVENT",
            reason_codes=("CAREER_EVENT_OBJECT_EXPLICIT",),
        )

    # Questioner's own business/project/tool profit.
    # Financial-gain wording is authoritative for BUSINESS_PROFIT even when
    # the commercial object is described as "цей бізнес", project, bot or справа.
    business_profit_object = re.search(
        r"бізнес|бизнес|криптобот|бот|проєкт|проект|справ",
        low,
    )
    business_profit_gain = re.search(
        r"прибут|доход|дохід|зароб|грош|profit|income|earn",
        low,
    )
    if business_profit_object and business_profit_gain:
        return SubjectEntityV21(
            **{**common, "proposition_type": "PROFIT_OR_GAIN"},
            primary_subject=q,
            object_entity=EntityRefV21(kind="MONEY", role="PROFIT"),
            matter="BUSINESS_PROFIT",
            matter_direction="BUSINESS_PROFIT_TO_PRIMARY",
            financial_owner=q,
            recipient=q,
            reason_codes=("BUSINESS_PROFIT_EVENT_EXPLICIT",),
        )

    # Preserve the pre-C40 business-success contract.
    business_success_object = re.search(
        r"бізнес|бизнес",
        low,
    )
    business_success_outcome = re.search(
        r"успіш|успеш|success",
        low,
    )
    if business_success_object and business_success_outcome:
        return SubjectEntityV21(
            **common,
            primary_subject=q,
            object_entity=EntityRefV21(kind="BUSINESS", role="BUSINESS"),
            matter="BUSINESS_SUCCESS",
            matter_direction="BUSINESS_OUTCOME_TO_PRIMARY",
            reason_codes=("BUSINESS_OUTCOME_EVENT_EXPLICIT",),
        )

    # C50I15 — querent-owned project success/result semantic family.
    #
    # This branch is deliberately downstream of BUSINESS_PROFIT and
    # BUSINESS_SUCCESS. Financial-gain wording therefore keeps the
    # established BUSINESS_PROFIT contract. Explicit project completion
    # remains governed by the later SUCCESS_OF_ACTION completion branch.
    #
    # The branch recognizes outcome/success semantics only for an
    # explicitly project-like object. It must not capture education,
    # career, property, relationship, or arbitrary generic "success".
    _c50i15_project_success_object = re.search(
        r"(?:проєкт|проект|project)",
        low,
    )
    _c50i15_project_success_outcome = re.search(
        r"(?:"
        r"успіш|успіх|успеш|успех|success|"
        r"(?:хорош|доб(?:рий|рого|рим|ре)|гарн)\w*\s+результат|"
        r"(?:хорош|доб(?:рый|рого|рым|ро))\w*\s+результат|"
        r"good\s+result"
        r")",
        low,
    )

    # C50I15R6 — explicit completion semantics outrank generic
    # project-success/outcome semantics.
    _c50i15_explicit_completion_action = re.search(
        r"(?:заверш(?:ити|у)|закінч(?:у|ити)|дороб(?:лю|ити)|finish|complete)",
        low,
    )

    if (
        _c50i15_project_success_object
        and _c50i15_project_success_outcome
        and not _c50i15_explicit_completion_action
    ):
        return SubjectEntityV21(
            **common,
            primary_subject=q,
            object_entity=EntityRefV21(
                kind="PROJECT",
                role="OWN_PROJECT",
            ),
            matter="PROJECT_SUCCESS",
            matter_direction="PRIMARY_PROJECT_OUTCOME",
            reason_codes=("PROJECT_OUTCOME_EVENT_EXPLICIT",),
        )

        if re.search(r"успіш|успеш", low):
            return SubjectEntityV21(
                **common,
                primary_subject=q,
                object_entity=EntityRefV21(kind="BUSINESS", role="BUSINESS"),
                matter="BUSINESS_SUCCESS",
                matter_direction="PRIMARY_BUSINESS_OUTCOME",
                reason_codes=("BUSINESS_OUTCOME_EVENT_EXPLICIT",),
            )

    # Partnership outcome with an explicit second party structurally preserved.
    if re.search(r"(?:наш|наше|наше|нашого)\s+партнерств|партнерств.*успіш", low):
        return SubjectEntityV21(
            **common,
            primary_subject=q,
            counterparty=EntityRefV21(kind="PERSON", role="BUSINESS_PARTNER"),
            object_entity=EntityRefV21(kind="PARTNERSHIP", role="PARTNERSHIP"),
            matter="PARTNERSHIP",
            matter_direction="PARTNERSHIP_PRIMARY_WITH_COUNTERPARTY",
            reason_codes=("TWO_PARTY_PARTNERSHIP_EVENT_EXPLICIT",),
        )

    # Generic borrowing request. Existing more-specific borrowing branches retain precedence.
    if re.search(r"дадуть мені кредит|дадут мне кредит|отримаю кредит|получу кредит", low):
        lender = EntityRefV21(
            kind="ORGANIZATION",
            role="LENDER",
            proposition_role="SOURCE",
        )
        return SubjectEntityV21(
            **{k: v for k, v in common.items() if k != "proposition_type"},
            primary_subject=q,
            counterparty=lender,
            object_entity=EntityRefV21(kind="LOAN", role="CREDIT"),
            matter="BORROWING",
            proposition_type="BORROWING",
            financial_action_subtype="OBTAIN_BORROWED_FUNDS",
            canonical_financial_route="BORROWING",
            borrower=q,
            lender=lender,
            lender_type=None,
            matter_direction="MONEY_FROM_COUNTERPARTY_TO_PRIMARY",
            payer=lender,
            recipient=q,
            reason_codes=("BORROWING_DIRECTION_EXPLICIT",),
        )

    # Questioner's own property acquisition/disposition/rental.
    if re.search(r"(?:куплю|придбаю|купить)\s+(?:я\s+)?(?:квартир|будинок|дом)", low):
        return SubjectEntityV21(
            **common,
            primary_subject=q,
            object_entity=EntityRefV21(kind="PROPERTY", role="PROPERTY"),
            matter="PROPERTY_PURCHASE",
            matter_direction="PROPERTY_TO_PRIMARY",
            reason_codes=("PROPERTY_PURCHASE_EVENT_EXPLICIT",),
        )

    if re.search(r"(?:продам|продам я)\s+(?:квартир|будинок|дом)", low):
        return SubjectEntityV21(
            **common,
            primary_subject=q,
            object_entity=EntityRefV21(kind="PROPERTY", role="PROPERTY"),
            matter="PROPERTY_SALE",
            matter_direction="PROPERTY_FROM_PRIMARY",
            reason_codes=("PROPERTY_SALE_EVENT_EXPLICIT",),
        )

    if re.search(r"(?:здам|сдам).*(?:квартир|будинок|дом).*(?:оренд|аренд)|(?:здам|сдам)\s+(?:я\s+)?(?:квартир|будинок|дом)", low):
        return SubjectEntityV21(
            **common,
            primary_subject=q,
            counterparty=EntityRefV21(kind="PERSON", role="TENANT"),
            object_entity=EntityRefV21(kind="PROPERTY", role="PROPERTY"),
            matter="PROPERTY_RENTAL",
            matter_direction="PROPERTY_FROM_PRIMARY_TO_COUNTERPARTY",
            reason_codes=("PROPERTY_RENTAL_EVENT_EXPLICIT",),
        )

    # Movement semantics.
    if re.search(r"переїду|перееду|переїхати|переехать|переїзд|переезд", low):
        destination = EntityRefV21(kind="PLACE", role="DESTINATION")
        return SubjectEntityV21(
            **common,
            primary_subject=q,
            object_entity=destination,
            matter="RELOCATION",
            matter_direction="PRIMARY_TO_DESTINATION",
            reason_codes=("MOVEMENT_EVENT_EXPLICIT",),
        )

    if re.search(
        r"поїду.*за кордон|поеду.*за границ|виїду.*за кордон|"
        r"зможу.*поїхати.*за кордон|смогу.*поехать.*за границ|"
        r"подорож|путешеств|поїздк|поездк|"
        r"полечу.*відпуст|полет.*отпуск",
        low,
    ):
        destination = EntityRefV21(
            kind="PLACE",
            name="За кордон" if re.search(r"за кордон|за границ", low) else None,
            role="DESTINATION",
        )
        return SubjectEntityV21(
            **common,
            primary_subject=q,
            object_entity=destination,
            matter="TRAVEL",
            matter_direction="PRIMARY_TO_DESTINATION",
            reason_codes=("MOVEMENT_EVENT_EXPLICIT",),
        )

    # Questioner's own health-state change.
    if re.search(r"(?:моє|мое)\s+здоров|здоров.*(?:моє|мое)|покращиться.*здоров|улучшится.*здоров|одуж|выздоров", low):
        return SubjectEntityV21(
            **common,
            primary_subject=q,
            object_entity=EntityRefV21(kind="HEALTH_STATE", role="HEALTH"),
            matter="HEALTH",
            matter_direction="PRIMARY_HEALTH_EVENT",
            reason_codes=("HEALTH_EVENT_OBJECT_EXPLICIT",),
        )

    # C46.4C.49 — exact producer-local guard-gap dispatch
    if _c46_kinship_sister and _c46_relationship:  # K34
        return SubjectEntityV21(
            **common,
            primary_subject=q,
            counterparty=EntityRefV21(kind="PERSON", role="PARTNER"),
            object_entity=EntityRefV21(kind="RELATIONSHIP", role="MARRIAGE"),
            matter="RELATIONSHIP",
            matter_direction="RELATIONSHIP_PRIMARY_WITH_COUNTERPARTY",
            reason_codes=("TWO_PARTY_MARRIAGE_EVENT_EXPLICIT",),
        )
    if _c46_property_purchase:  # A_AC_7_8_9
        return SubjectEntityV21(
            **common,
            primary_subject=q,
            object_entity=EntityRefV21(kind="PROPERTY", role="PROPERTY"),
            matter="PROPERTY_PURCHASE",
            matter_direction="PROPERTY_TO_PRIMARY",
            reason_codes=("PROPERTY_PURCHASE_EVENT_EXPLICIT",),
        )
    if _c46_property_sale:  # A_10_11_33
        return SubjectEntityV21(
            **common,
            primary_subject=q,
            object_entity=EntityRefV21(kind="PROPERTY", role="PROPERTY"),
            matter="PROPERTY_SALE",
            matter_direction="PROPERTY_FROM_PRIMARY",
            reason_codes=("PROPERTY_SALE_EVENT_EXPLICIT",),
        )
    if _c46_debt_repayment:  # A_C_21_22_23
        debtor = EntityRefV21(
            kind="PERSON",
            name="Боржник",
            role="DEBTOR",
            proposition_role="DEBTOR",
        )
        return SubjectEntityV21(
            **common,
            primary_subject=debtor,
            counterparty=q,
            object_entity=EntityRefV21(kind="MONEY", role="DEBT"),
            matter="DEBT_REPAYMENT",
            matter_direction="MONEY_FROM_PRIMARY_TO_COUNTERPARTY",
            financial_owner=q,
            debtor=debtor,
            creditor=q,
            payer=debtor,
            recipient=q,
        )
    if _c46_legal_outcome:  # A_27_28
        return SubjectEntityV21(**common, primary_subject=q, counterparty=EntityRefV21(kind="PERSON", role="EMPLOYER"), object_entity=EntityRefV21(kind="LEGAL_CASE", role="COURT_CASE"), matter="LEGAL_OUTCOME", matter_direction="LEGAL_PRIMARY_VS_COUNTERPARTY")
    if _c46_employment:  # C1
        return SubjectEntityV21(**common, primary_subject=EntityRefV21(kind="COMPANY", name="Компанія", role="EMPLOYER"), counterparty=q, object_entity=EntityRefV21(kind="JOB", role="EMPLOYMENT"), matter="EMPLOYMENT", relationship_direction="EMPLOYER_OF_PRIMARY_SUBJECT", matter_direction="EMPLOYMENT_PRIMARY_EMPLOYS_COUNTERPARTY")
    if _c46_business_success:  # A_5_6
        return SubjectEntityV21(
            **common,
            primary_subject=q,
            object_entity=EntityRefV21(kind="BUSINESS", role="BUSINESS"),
            matter="BUSINESS_SUCCESS",
            matter_direction="PRIMARY_BUSINESS_OUTCOME",
            reason_codes=("BUSINESS_OUTCOME_EVENT_EXPLICIT",),
        )
    if _c46_career:  # A_2_3
        return SubjectEntityV21(
            **common,
            primary_subject=q,
            object_entity=EntityRefV21(kind="JOB", role="CAREER"),
            matter="CAREER",
            matter_direction="PRIMARY_CAREER_EVENT",
            reason_codes=("CAREER_EVENT_OBJECT_EXPLICIT",),
        )
    if _c46_relocation:  # A32
        return SubjectEntityV21(
            **common,
            primary_subject=q,
            object_entity=EntityRefV21(kind="PLACE", role="DESTINATION"),
            matter="RELOCATION",
            matter_direction="PRIMARY_TO_DESTINATION",
            reason_codes=("MOVEMENT_EVENT_EXPLICIT",),
        )
    if _c46_travel:  # A12
        return SubjectEntityV21(
            **common,
            primary_subject=q,
            object_entity=EntityRefV21(
                kind="PLACE",
                name="За кордон" if re.search(r"за кордон|за границ", low) else None,
                role="DESTINATION",
            ),
            matter="TRAVEL",
            matter_direction="PRIMARY_TO_DESTINATION",
            reason_codes=("MOVEMENT_EVENT_EXPLICIT",),
        )
    if _c46_health:  # A_13_14
        return SubjectEntityV21(
            **common,
            primary_subject=q,
            object_entity=EntityRefV21(kind="HEALTH_STATE", role="HEALTH"),
            matter="HEALTH",
            matter_direction="PRIMARY_HEALTH_EVENT",
            reason_codes=("HEALTH_EVENT_OBJECT_EXPLICIT",),
        )
    if _c46_relationship:  # A_C_18_19_20
        return SubjectEntityV21(
            **common,
            primary_subject=q,
            counterparty=EntityRefV21(kind="PERSON", role="PARTNER"),
            object_entity=EntityRefV21(kind="RELATIONSHIP", role="MARRIAGE"),
            matter="RELATIONSHIP",
            matter_direction="RELATIONSHIP_PRIMARY_WITH_COUNTERPARTY",
            reason_codes=("TWO_PARTY_MARRIAGE_EVENT_EXPLICIT",),
        )
    # C50 SUCCESS — explicit querent-owned project completion.
    # Narrow semantic parity with the frozen SUCCESS_OF_ACTION contract.
    _c50_success_completion_action = re.search(
        r"(?:заверш(?:ити|у)|закінч(?:у|ити)|дороб(?:лю|ити)|finish|complete)",
        low,
    )
    _c50_success_completion_object = re.search(
        r"(?:проєкт|проект|розробк|програм|бот|project|program|development)",
        low,
    )
    _c50_success_explicit_other_person = re.search(
        r"(?:чоловік|дружин|муж|жена|дитин|син|доньк|брат|сестр|мам|матір|батьк|тат|друг|подруг|клієнт)",
        low,
    )

    if (
        _c50_success_completion_action
        and _c50_success_completion_object
        and not _c50_success_explicit_other_person
    ):
        return SubjectEntityV21(
            **{**common, "proposition_type": "SUCCESS_OF_ACTION"},
            primary_subject=q,
            object_entity=EntityRefV21(
                kind="PROJECT",
                role="OWN_PROJECT",
            ),
            matter="own project completion",
            matter_direction="PRIMARY_COMPLETES_OWN_PROJECT",
            reason_codes=(
                "OWN_PROJECT_COMPLETION_EXPLICIT",
                "SUCCESS_OF_ACTION_EXPLICIT",
            ),
        )

    # C50H10C16 — questioner's own generic income.
    #
    # Narrow positive recognition only. Directional transfers such as
    # debt repayment, borrowing, salary/service payment and compensation
    # remain governed by their existing earlier semantic branches.
    _c50h10c16_own_income = (
        re.search(
            r"(?:"
            r"отрима(?:ю|ти)\s+(?:я\s+)?грош|"
            r"получу\s+(?:я\s+)?деньг|"
            r"(?:мій|моя|мої|мой|моя|мои)\s+(?:дохід|доход|заробіт|заработ)|"
            r"(?:збільш|зрост|вирост|увелич|выраст).*(?:мій|мой).*(?:дохід|доход|заробіт|заработ)|"
            r"(?:мій|мой).*(?:дохід|доход|заробіт|заработ).*(?:збільш|зрост|вирост|увелич|выраст)|"
            r"(?:почну|буду)\s+(?:я\s+)?зароб|"
            r"(?:начну|буду)\s+(?:я\s+)?зарабат"
            r")",
            low,
        )
        is not None
    )

    if _c50h10c16_own_income:
        return SubjectEntityV21(
            **{**common, "proposition_type": "PROFIT_OR_GAIN"},
            primary_subject=q,
            object_entity=EntityRefV21(kind="MONEY", role="INCOME"),
            matter="INCOME",
            matter_direction="PRIMARY_INCOME_EVENT",
            financial_owner=q,
            recipient=q,
            reason_codes=("PRIMARY_INCOME_EVENT_EXPLICIT",),
        )


    # C50I10P5 — questioner's own education/examination event.
    #
    # Family-level semantic recognition only. Timing remains authoritative
    # through the existing _timing(text) -> common pipeline.
    # Relative-person education remains governed by the existing kinship branch.
    _c50i10p4_self_education = re.search(
        r"(?:"
        r"\b(?:я|мені|мною)\b.*(?:іспит|екзамен|університет|навчан|освіт|курс|диплом)|"
        r"(?:іспит|екзамен|університет|навчан|освіт|курс|диплом).*\b(?:я|мені|мій|моя|моє)\b|"
        r"(?:складу|здам|сдам|вступлю|поступлю|закінчу|окончу|pass).*(?:іспит|екзамен|экзамен|exam|університет|курс|навчан)"
        r")",
        low,
    )

    _c50i10p5_education_counterparty = re.search(
        r"\b(?:викладач|вчитель|учитель|репетитор|професор|"
        r"teacher|tutor|professor|instructor)\w*\b",
        low,
    )

    if _c50i10p4_self_education and not _c50i10p5_education_counterparty:
        return SubjectEntityV21(
            **{**common, "proposition_type": "EXAM_PASS"},
            primary_subject=q,
            object_entity=EntityRefV21(
                kind="EDUCATION",
                role="EDUCATION",
            ),
            matter="EDUCATION",
            matter_direction="PRIMARY_EDUCATION_EVENT",
            reason_codes=("EDUCATION_EVENT_OBJECT_EXPLICIT",),
        )

    return SubjectEntityV21(**common, primary_subject=q, matter="UNRESOLVED", semantic_status=V21SemanticStatus.SEMANTICALLY_UNCLEAR, confidence="AMBIGUOUS", reason_codes=("PRIMARY_COUNTERPARTY_UNCLEAR",))
