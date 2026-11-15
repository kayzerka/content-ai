"""Read-only compatibility for audited schema-1 historical snapshot omissions.

Only documented, neutral defaults may be omitted. Never project arbitrary
model changes onto historical bytes or accept coercion of stored values.
"""

import json

from .serialization import canonical_json


_ENTITY_DEFAULTS = (
    "borrower", "business_financial_subtype", "business_role", "buyer",
    "canonical_financial_route", "claimant", "company_payment_subtype",
    "deceased", "deceased_insured", "estate", "executor",
    "financial_action_subtype", "heir_or_beneficiary", "inheritance_subtype",
    "insurance_question_subtype", "insured", "insurer", "landlord", "lender",
    "lender_type", "loss_object", "other_beneficiary", "other_claimant",
    "payment_recipient", "policyholder", "price", "property_object",
    "relationship_to_deceased", "repayment_capacity_context",
    "repayment_capacity_predicate", "repayment_perspective", "seller",
    "tenancy_subtype", "tenant", "transaction_object_class",
    "transaction_perspective", "will_or_testament",
)
PAYLOAD_DEFAULTS = {
    **{("subject_entity_v2_1", name): None for name in _ENTITY_DEFAULTS},
    ("subject_perspective", "perspective_resolved"): False,
}
REQUEST_DEFAULTS = {
    ("existing_conflict_state",): "UNKNOWN",
    ("negotiation_context",): "UNKNOWN",
    ("semantic_route",): None,
    ("semantic_subroute",): None,
    ("subject_perspective", "perspective_resolved"): False,
}


def canonical_stored_object(encoded):
    value = json.loads(encoded)
    # Equality also rejects duplicate keys, whitespace, alternate number and
    # Unicode encodings, and noncanonical ordering. Nonfinite values fail.
    if not isinstance(value, dict) or canonical_json(value) != encoded:
        raise ValueError("Stored JSON is not a canonical object")
    return value


def historical_omissions(original, current, allowed, path=()):
    """Validate every difference; return only explicitly allowed omissions."""
    omitted = set()
    if isinstance(original, dict) and isinstance(current, dict):
        if original.keys() - current.keys():
            raise ValueError("Stored field disappeared during validation")
        for name, value in current.items():
            location = path + (name,)
            if name not in original:
                if location not in allowed or canonical_json(value) != canonical_json(allowed[location]):
                    raise ValueError("Unapproved historical default")
                omitted.add(location)
            else:
                omitted.update(historical_omissions(original[name], value, allowed, location))
    elif canonical_json(original) != canonical_json(current):
        raise ValueError("Stored value changed during validation")
    return frozenset(omitted)


def preserve_payload_omissions(serialized, omitted):
    for path in omitted:
        parent = serialized
        for key in path[:-1]:
            parent = parent.get(key) if isinstance(parent, dict) else None
        if isinstance(parent, dict) and path[-1] in parent:
            # A subsequently changed value must remain visible to hash checks.
            if canonical_json(parent[path[-1]]) == canonical_json(PAYLOAD_DEFAULTS[path]):
                del parent[path[-1]]
    return serialized
