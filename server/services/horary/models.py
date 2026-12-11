"""Strict integration contracts; engine blocks remain structurally lossless."""

from datetime import datetime as DateTime, timezone as Timezone
from enum import Enum
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    AwareDatetime, BaseModel, ConfigDict, Field, JsonValue, PrivateAttr,
    field_validator, model_validator, model_serializer,
)

from .serialization import freeze_json, serialize_structure
from .subject_entity_v2 import SubjectEntityV2
from .subject_entity_v21 import SubjectEntityV21


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


HouseNumber = Annotated[int, Field(strict=True, ge=1, le=12)]
NonemptyText = Annotated[str, Field(min_length=1)]


class EventRequest(StrictModel):
    datetime: AwareDatetime
    timezone: NonemptyText
    latitude: Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
    longitude: Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]
    location_name: str | None = None

    @field_validator("datetime", mode="before")
    @classmethod
    def parse_explicit_datetime(cls, value):
        # Accept ISO timestamps in Python dictionaries as well as JSON. Numeric
        # epoch coercion and naive timestamps are deliberately unsupported.
        if isinstance(value, str):
            return DateTime.fromisoformat(value.replace("Z", "+00:00"))
        if not isinstance(value, DateTime):
            raise ValueError("datetime must be an offset-aware ISO timestamp")
        return value

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value):
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("Invalid IANA timezone") from exc
        return value

    @model_validator(mode="after")
    def consistent_civil_time(self):
        localized = self.datetime.astimezone(Timezone.utc).astimezone(ZoneInfo(self.timezone))
        if (
            localized.replace(tzinfo=None) != self.datetime.replace(tzinfo=None)
            or localized.utcoffset() != self.datetime.utcoffset()
        ):
            raise ValueError("Local datetime/offset is inconsistent with timezone or nonexistent")
        return self


class RadicalHouseRequest(StrictModel):
    mode: Literal["RADICAL"]
    radical_house: HouseNumber


class TurnedHouseRequest(StrictModel):
    mode: Literal["TURNED"]
    reference_house: HouseNumber
    turned_house_number: HouseNumber


class NaturalScaleDecisionInput(StrictModel):
    scale: Literal["VERY_SHORT", "SHORT", "MEDIUM", "LONG", "VERY_LONG"]
    source: Literal[
        "EXPLICIT_ASTROLOGER_SELECTION",
        "DETERMINISTIC_PROPOSITION_POLICY",
        "ACCEPTED_AI_RECOMMENDATION",
    ]
    accepted: bool
    reason: str = ""

    @model_validator(mode="after")
    def accepted_source_is_explicit(self):
        if not self.accepted and self.source == "ACCEPTED_AI_RECOMMENDATION":
            raise ValueError("unaccepted AI recommendations cannot use accepted source")
        return self


class TimingIntent(str, Enum):
    WHEN = "WHEN"
    TIME_UNTIL = "TIME_UNTIL"
    BY_DEADLINE = "BY_DEADLINE"
    WITHIN_PERIOD = "WITHIN_PERIOD"
    DURATION = "DURATION"
    REMAINING_DURATION = "REMAINING_DURATION"
    WHEN_DID_IT_HAPPEN = "WHEN_DID_IT_HAPPEN"
    TIME_SINCE = "TIME_SINCE"
    NONE = "NONE"
    AMBIGUOUS = "AMBIGUOUS"


class EventSemantics(str, Enum):
    BEGIN = "BEGIN"
    COMPLETE = "COMPLETE"
    END = "END"
    RESUME = "RESUME"
    OCCUR = "OCCUR"
    STATE_DURATION = "STATE_DURATION"
    UNKNOWN = "UNKNOWN"


class QuestionerPerspective(str, Enum):
    CLIENT_IS_QUERENT = "CLIENT_IS_QUERENT"
    ASTROLOGER_IS_QUERENT = "ASTROLOGER_IS_QUERENT"
    THIRD_PERSON_SUBJECT = "THIRD_PERSON_SUBJECT"
    UNRESOLVED = "UNRESOLVED"


class SubjectPerspective(StrictModel):
    """Explicit operator identity, independent of chart location and data entry."""
    schema_version: Literal["SUBJECT_PERSPECTIVE_V1"] = "SUBJECT_PERSPECTIVE_V1"
    questioner_perspective: Literal["CLIENT_IS_QUERENT", "ASTROLOGER_IS_QUERENT", "THIRD_PERSON_SUBJECT", "UNRESOLVED"]
    querent_role: Literal["CLIENT", "ASTROLOGER", "UNRESOLVED"]
    querent_name: str | None = None
    querent_base_house: Literal[1] = 1
    subject_name: str | None = None
    relationship: Literal["SPOUSE", "CHILD", "PARENT", "MOTHER", "FATHER", "SIBLING", "BROTHER", "SISTER", "FRIEND", "BUSINESS_PARTNER", "EMPLOYEE", "EMPLOYER", "OTHER"] | None = None
    subject_base_house: HouseNumber | None = None
    base_house_source: Literal["RELATIONSHIP_POLICY", "EXPLICIT_BASE_HOUSE"] | None = None
    source: Literal["EXPLICIT_ASTROLOGER_SELECTION", "EXPLICIT_QUESTION_RELATIONSHIP", "QUESTIONER_PERSPECTIVE"] = "EXPLICIT_ASTROLOGER_SELECTION"
    accepted: bool = False
    # Semantic continuation may resolve who the named subject is without
    # authorizing a house.  House doctrine remains a separate resolver step.
    perspective_resolved: bool = False
    explicit: bool = True
    reason: str = ""
    provenance: str = "HORARY_ENGINE_DOCTRINE_V2_SECTION_17"
    subject_city: str | None = None
    subject_country: str | None = None

    @model_validator(mode="after")
    def ownership(self):
        from horary_engine.subject_perspective import resolve_subject_base
        expected = {"CLIENT_IS_QUERENT": "CLIENT", "ASTROLOGER_IS_QUERENT": "ASTROLOGER"}.get(self.questioner_perspective)
        if expected and self.querent_role != expected:
            raise ValueError("querent role conflicts with questioner perspective")
        base = resolve_subject_base(self.relationship, self.subject_base_house)
        if self.perspective_resolved:
            if not self.explicit or self.querent_role == "UNRESOLVED" or self.questioner_perspective == "UNRESOLVED":
                raise ValueError("resolved perspective requires explicit questioner ownership")
            if not self.subject_name:
                raise ValueError("resolved perspective requires a subject name")
        if self.accepted:
            is_explicit_self = (
                self.source == "QUESTIONER_PERSPECTIVE"
                and self.relationship is None
                and base == 1
            )
            if not is_explicit_self and not self.subject_name:
                raise ValueError("accepted other subject requires a subject name")
            if not self.explicit or self.querent_role == "UNRESOLVED" or self.questioner_perspective == "UNRESOLVED" or base is None:
                raise ValueError("accepted subject requires explicit querent and base house")
            if not self.reason.strip():
                raise ValueError("accepted subject requires provenance reason")
            if self.base_house_source is None:
                object.__setattr__(self, "base_house_source", "EXPLICIT_BASE_HOUSE" if self.subject_base_house is not None else "RELATIONSHIP_POLICY")
            object.__setattr__(self, "subject_base_house", base)
        return self


class TimingJudgmentSource(str, Enum):
    ASTROLOGER_JUDGMENT = "ASTROLOGER_JUDGMENT"
    DETERMINISTIC_PROPOSITION_POLICY = "DETERMINISTIC_PROPOSITION_POLICY"
    AI_RECOMMENDATION = "AI_RECOMMENDATION"


class TimingUnit(str, Enum):
    MINUTES = "MINUTES"
    HOURS = "HOURS"
    DAYS = "DAYS"
    WEEKS = "WEEKS"
    MONTHS = "MONTHS"
    YEARS = "YEARS"


class TimingVolition(str, Enum):
    UNKNOWN = "UNKNOWN"
    NATURAL_PROCESS = "NATURAL_PROCESS"
    HAS_POWER_AND_WILL = "HAS_POWER_AND_WILL"
    LACKS_POWER_TO_ACT = "LACKS_POWER_TO_ACT"
    CONFLICTING = "CONFLICTING"


class LillyTimingInputRequest(StrictModel):
    route_id: NonemptyText
    matter_scale: NonemptyText | None = None
    selected_unit: TimingUnit | None = None
    selected_range: tuple[TimingUnit, ...] = ()
    mixed_indicator_judgment: str | None = None
    source: TimingJudgmentSource = TimingJudgmentSource.ASTROLOGER_JUDGMENT
    accepted: bool = False
    reason: str = ""
    doctrine_version: Literal["HORAR_LILLY_TIMING_DOCTRINE_V1"] = "HORAR_LILLY_TIMING_DOCTRINE_V1"

    @field_validator("selected_unit", "source", mode="before")
    @classmethod
    def parse_json_enums(cls, value, info):
        enum_type = TimingUnit if info.field_name == "selected_unit" else TimingJudgmentSource
        return enum_type(value) if isinstance(value, str) else value

    @field_validator("selected_range", mode="before")
    @classmethod
    def tuple_range(cls, value):
        return tuple(value) if isinstance(value, list) else value

    @model_validator(mode="after")
    def authority(self):
        if self.accepted and self.source is TimingJudgmentSource.AI_RECOMMENDATION:
            raise ValueError("AI recommendations cannot be accepted as Lilly judgment")
        if self.accepted and self.selected_unit is None and not self.selected_range:
            raise ValueError("accepted Lilly judgment requires a unit or range")
        return self


class FrawleyUnitRangeRequest(StrictModel):
    short_unit: TimingUnit
    middle_unit: TimingUnit
    long_unit: TimingUnit
    source: TimingJudgmentSource = TimingJudgmentSource.ASTROLOGER_JUDGMENT
    accepted: bool = False
    reason: str = ""
    doctrine_version: Literal["HORAR_FRAWLEY_TIMING_DOCTRINE_V1"] = "HORAR_FRAWLEY_TIMING_DOCTRINE_V1"

    @field_validator("short_unit", "middle_unit", "long_unit", "source", mode="before")
    @classmethod
    def parse_json_enums(cls, value, info):
        enum_type = TimingUnit if info.field_name in {"short_unit", "middle_unit", "long_unit"} else TimingJudgmentSource
        return enum_type(value) if isinstance(value, str) else value

    @model_validator(mode="after")
    def consecutive(self):
        order = {unit: index for index, unit in enumerate(TimingUnit)}
        values = (order[self.short_unit], order[self.middle_unit], order[self.long_unit])
        if not (values[1] == values[0] + 1 and values[2] == values[1] + 1):
            raise ValueError("Frawley candidate units must be consecutive and ordered")
        if self.accepted and self.source is TimingJudgmentSource.AI_RECOMMENDATION:
            raise ValueError("AI recommendations cannot be accepted as Frawley units")
        return self


class FrawleyVolitionRequest(StrictModel):
    state: TimingVolition = TimingVolition.UNKNOWN
    source: TimingJudgmentSource = TimingJudgmentSource.ASTROLOGER_JUDGMENT
    accepted: bool = False
    reason: str = ""
    reception_evidence: tuple[NonemptyText, ...] = ()

    @field_validator("state", "source", mode="before")
    @classmethod
    def parse_json_enums(cls, value, info):
        enum_type = TimingVolition if info.field_name == "state" else TimingJudgmentSource
        return enum_type(value) if isinstance(value, str) else value

    @field_validator("reception_evidence", mode="before")
    @classmethod
    def tuple_evidence(cls, value):
        return tuple(value) if isinstance(value, list) else value

    @model_validator(mode="after")
    def authority(self):
        if self.accepted and self.source is TimingJudgmentSource.AI_RECOMMENDATION:
            raise ValueError("AI recommendations cannot be accepted as volition")
        if self.accepted and self.state is TimingVolition.UNKNOWN:
            raise ValueError("UNKNOWN volition cannot be accepted")
        return self


class FrawleyTimingInputRequest(StrictModel):
    route_id: NonemptyText
    applying_planet: NonemptyText | None = None
    applying_planet_source: TimingJudgmentSource = TimingJudgmentSource.ASTROLOGER_JUDGMENT
    applying_planet_accepted: bool = False
    applying_planet_reason: str = ""
    candidate_unit_range: FrawleyUnitRangeRequest | None = None
    volition: FrawleyVolitionRequest | None = None

    @field_validator("applying_planet_source", mode="before")
    @classmethod
    def parse_json_source(cls, value):
        return TimingJudgmentSource(value) if isinstance(value, str) else value

    @model_validator(mode="after")
    def authority(self):
        if self.applying_planet_accepted and self.applying_planet_source is TimingJudgmentSource.AI_RECOMMENDATION:
            raise ValueError("AI recommendations cannot be accepted as applying planet")
        if self.applying_planet_accepted and self.applying_planet is None:
            raise ValueError("accepted applying planet is required")
        return self


class DurationMatterType(str, Enum):
    RELATIONSHIP = "RELATIONSHIP"
    EMPLOYMENT = "EMPLOYMENT"
    BUSINESS_PROJECT = "BUSINESS_PROJECT"
    ILLNESS = "ILLNESS"
    CONFLICT = "CONFLICT"
    LEGAL_MATTER = "LEGAL_MATTER"
    JOURNEY_ABSENCE = "JOURNEY_ABSENCE"
    PROPERTY_RESIDENCE = "PROPERTY_RESIDENCE"
    PREGNANCY = "PREGNANCY"
    OTHER = "OTHER"
    UNRESOLVED = "UNRESOLVED"


class DurationSubtype(str, Enum):
    REMAINING_DURATION = "REMAINING_DURATION"
    TOTAL_DURATION = "TOTAL_DURATION"
    POST_EVENT_DURATION = "POST_EVENT_DURATION"
    PERSISTENCE = "PERSISTENCE"
    UNRESOLVED = "UNRESOLVED"


class DurationStartAnchorType(str, Enum):
    CHART_EPOCH_EXISTING_STATE = "CHART_EPOCH_EXISTING_STATE"
    KNOWN_HISTORICAL_START = "KNOWN_HISTORICAL_START"
    CERTIFIED_PERFECTION_START = "CERTIFIED_PERFECTION_START"
    MATTER_SPECIFIC_START = "MATTER_SPECIFIC_START"
    UNRESOLVED = "UNRESOLVED"


class DurationEndAnchorType(str, Enum):
    CERTIFIED_TERMINATING_EVENT = "CERTIFIED_TERMINATING_EVENT"
    SIGN_INGRESS = "SIGN_INGRESS"
    CERTIFIED_ASPECT_EVENT = "CERTIFIED_ASPECT_EVENT"
    MATTER_SPECIFIC_END = "MATTER_SPECIFIC_END"
    KNOWN_HISTORICAL_OR_FUTURE_BOUNDARY = "KNOWN_HISTORICAL_OR_FUTURE_BOUNDARY"
    UNRESOLVED = "UNRESOLVED"


class DurationClassificationSource(str, Enum):
    EXPLICIT_ASTROLOGER_SELECTION = "EXPLICIT_ASTROLOGER_SELECTION"
    DETERMINISTIC_PROPOSITION_POLICY = "DETERMINISTIC_PROPOSITION_POLICY"
    ACCEPTED_AI_RECOMMENDATION = "ACCEPTED_AI_RECOMMENDATION"
    AI_RECOMMENDATION_ONLY = "AI_RECOMMENDATION_ONLY"
    UNRESOLVED = "UNRESOLVED"


class DurationRequestInput(StrictModel):
    """Validated semantic input; it does not calculate duration."""

    timing_intent: Literal["DURATION"] = "DURATION"
    matter_type: DurationMatterType
    duration_subtype: DurationSubtype
    matter_policy_id: NonemptyText | None = None
    start_anchor_selection: DurationStartAnchorType
    end_anchor_policy: DurationEndAnchorType
    classification_source: DurationClassificationSource
    accepted: bool
    reason: str = ""
    provenance: tuple[NonemptyText, ...] = ()

    @field_validator(
        "matter_type", "duration_subtype", "start_anchor_selection",
        "end_anchor_policy", "classification_source", mode="before",
    )
    @classmethod
    def parse_duration_enums(cls, value, info):
        enum_types = {
            "matter_type": DurationMatterType,
            "duration_subtype": DurationSubtype,
            "start_anchor_selection": DurationStartAnchorType,
            "end_anchor_policy": DurationEndAnchorType,
            "classification_source": DurationClassificationSource,
        }
        enum_type = enum_types[info.field_name]
        if isinstance(value, str):
            try:
                return enum_type(value)
            except ValueError as exc:
                raise ValueError(f"invalid {info.field_name}") from exc
        return value

    @model_validator(mode="after")
    def validate_authority(self):
        accepted_sources = {
            DurationClassificationSource.EXPLICIT_ASTROLOGER_SELECTION,
            DurationClassificationSource.DETERMINISTIC_PROPOSITION_POLICY,
            DurationClassificationSource.ACCEPTED_AI_RECOMMENDATION,
        }
        if self.accepted != (self.classification_source in accepted_sources):
            raise ValueError("accepted must match the classification source authority")
        if self.accepted and (
            self.matter_type in {DurationMatterType.OTHER, DurationMatterType.UNRESOLVED}
            or self.duration_subtype is DurationSubtype.UNRESOLVED
            or self.start_anchor_selection is DurationStartAnchorType.UNRESOLVED
            or self.end_anchor_policy is DurationEndAnchorType.UNRESOLVED
        ):
            raise ValueError("accepted duration input requires resolved typed selections")
        return self


# HORAR_AUTHOR_TERMINAL_V63
class AuthorMediatorContextV63(StrictModel):
    radical_house: HouseNumber
    role: Literal["INTERMEDIARY","COLLECTOR"]
    reason: Annotated[str, Field(min_length=1,max_length=500)]
    @field_validator("reason")
    @classmethod
    def nonblank_reason(cls,v):
        if not v.strip():raise ValueError("mediator context reason required")
        return v

class AuthorEventContextV63(StrictModel):
    source: Literal["EXPLICIT_ASTROLOGER_SELECTION"]
    subject_house: HouseNumber
    matter_house: HouseNumber
    matter: Literal["OWN_MONEY","JOB_OR_CAREER","JOB_WAGES","CUSTOMER_OR_COUNTERPARTY","COUNTERPARTY_MONEY","MARRIAGE"]
    reason: Annotated[str, Field(min_length=1,max_length=500)]
    # HORAR_FINAL_V64
    marriage_intended: bool = Field(default=False, strict=True, exclude_if=lambda v:not v)
    mediators: Annotated[list[AuthorMediatorContextV63],Field(max_length=5)] = Field(default_factory=list)
    @field_validator("reason")
    @classmethod
    def nonblank_reason(cls,v):
        if not v.strip():raise ValueError("event context reason required")
        return v

class HoraryAnalysisRequest(StrictModel):
    author_event_context_v63: AuthorEventContextV63 | None = Field(default=None, exclude_if=lambda v:v is None)

    # HORAR_THREE_HOUSE_BRIDGE_V1
    include_house_system_comparison: bool = Field(default=False, exclude_if=lambda v: not v)
    include_doctrine_comparison: bool = Field(default=False, exclude_if=lambda v: not v)
    question: NonemptyText
    event: EventRequest
    house: Annotated[RadicalHouseRequest | TurnedHouseRequest, Field(discriminator="mode")]
    proposition_type: Literal[
        "EVENT_OCCURRENCE", "ACQUISITION", "PROFIT_OR_GAIN",
        "LOSS_OR_DAMAGE", "RELATIONSHIP_UNION", "RECOVERY",
        "SUCCESS_OF_ACTION",
        "EXAM_PASS",
        "WAR_STATE_INVOLVEMENT",
        "FOREIGN_ATTACK_ON_COUNTRY",
        "COUNTRY_ATTACKS_COUNTRY",
        "WAR_ON_TERRITORY",
        "CIVIL_WAR_IN_COUNTRY",
        "WAR_START",
        "ARMED_CONTACT_BETWEEN_SIDES",
        "WAR_END",
    ] | None = None
    # Canonical semantic route identity.  This is supplied by the semantic
    # layer; Horar consumes it and never infers it from question text.
    semantic_route: Literal["OFFICE_DIGNITY_PREFERMENT"] | None = None
    semantic_subroute: Literal["OBTAIN_OFFICE", "CONTINUE_IN_OFFICE"] | None = None
    timing_requested: bool | None = None
    timing_intent: TimingIntent | None = None
    event_semantics: EventSemantics = EventSemantics.UNKNOWN
    # C101 structured event context. These are product inputs, not astrology
    # calculations; omission is explicitly UNKNOWN.
    existing_conflict_state: Literal[
        "NO_KNOWN_EXISTING_CONFLICT", "KNOWN_EXISTING_CONFLICT", "UNKNOWN"
    ] = "UNKNOWN"
    negotiation_context: Literal[
        "NEGOTIATION_PRESENT", "NEGOTIATION_ABSENT", "UNKNOWN"
    ] = "UNKNOWN"
    event_context_scope: dict[str, JsonValue] | None = Field(default=None, exclude_if=lambda value: value is None)
    # C147B product identity inputs. These are certified semantic metadata;
    # they never select houses or perform astrology.
    matter_target_context: dict[str, JsonValue] | None = Field(default=None, exclude_if=lambda value: value is None)
    matter_identity_choice: Literal[
        "SAME_UNCHANGED_MATTER", "CHANGED_CIRCUMSTANCES", "DIFFERENT_EXAM", "NOT_SURE"
    ] | None = Field(default=None, exclude_if=lambda value: value is None)
    questioner_perspective: QuestionerPerspective = QuestionerPerspective.UNRESOLVED
    subject_mode: Literal["SELF", "OTHER_PERSON", "OTHER"] = Field(default="SELF", exclude_if=lambda value: value == "SELF")
    subject_perspective: SubjectPerspective | None = Field(default=None, exclude_if=lambda value: value is None)
    # C42.14: optional V2 semantic contract.  Omitted on legacy requests and
    # snapshots; when present it records structured WHO/WHAT and matter
    # semantics without changing Engine arithmetic.
    subject_entity_v2: "SubjectEntityV2 | None" = Field(default=None, exclude_if=lambda value: value is None)
    subject_entity_v2_1: "SubjectEntityV21 | None" = Field(default=None, exclude_if=lambda value: value is None)
    # C42.18: optional semantic multi-role proposition; houses/planets are
    # bound by the Engine after validation and never supplied by AI.
    proposition: dict[str, JsonValue] | None = Field(default=None, exclude_if=lambda value: value is None)
    duration_request: DurationRequestInput | None = None
    natural_scale_decision: NaturalScaleDecisionInput | None = None
    # Explicit doctrine-specific timing inputs.  These are transport only;
    # the Horar Engine remains the sole authority for calculation.
    lilly_timing_inputs: tuple[LillyTimingInputRequest, ...] = ()
    frawley_timing_inputs: tuple[FrawleyTimingInputRequest, ...] = ()
    # C40 pre-calculation provenance; these fields record operator input but
    # never alter deterministic chart calculations.
    house_selection_source: Literal["MANUAL", "AI_RECOMMENDED_ACCEPTED", "AI_RECOMMENDED_MODIFIED"] = Field(
        default="MANUAL", exclude_if=lambda value: value == "MANUAL"
    )
    house_assistant_version: str | None = Field(default=None, exclude_if=lambda value: value is None)
    house_recommendation_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$", exclude_if=lambda value: value is None)
    # Case/provenance metadata is carried alongside the calculation request;
    # it does not alter the chart engine's event contract.
    client_id: str | None = None
    client_name: str | None = None
    client_city: str | None = None
    client_country: str | None = None
    client_email: str | None = None
    client_phone: str | None = None
    question_channel: Literal["EMAIL", "TELEGRAM", "INSTAGRAM", "WHATSAPP", "PHONE", "IN_PERSON", "OTHER"] = "OTHER"
    message_sent_at: AwareDatetime | None = None
    question_first_seen_at: AwareDatetime | None = None
    question_understood_at: AwareDatetime | None = None
    chart_time_source: Literal["SERVER_NOW", "MANUAL"] = "MANUAL"
    clarified_question: str | None = None
    trigger_event_at: AwareDatetime | None = None
    client_learned_event_at: AwareDatetime | None = None
    is_first_asking_this_question: Literal["YES", "NO", "UNKNOWN"] = "UNKNOWN"
    previous_question_reference: str | None = None
    chart_origin_policy: Literal["FRAWLEY_ASTROLOGER_UNDERSTANDING"] = "FRAWLEY_ASTROLOGER_UNDERSTANDING"
    chart_input_country: str | None = None
    chart_input_place: str | None = None
    horizon_mode: Literal["NONE", "RELATIVE", "DEADLINE"] = "NONE"
    horizon_amount: float | None = None
    horizon_unit: Literal["MINUTE", "HOUR", "DAY", "WEEK"] | None = None
    horizon_deadline: AwareDatetime | None = None

    @model_validator(mode="after")
    def consistent_subject(self):
        subject = self.subject_perspective
        if self.subject_mode == "OTHER" and subject is not None:
            raise ValueError("OTHER subject mode cannot carry a person subject perspective")
        if subject and subject.questioner_perspective != self.questioner_perspective.value:
            raise ValueError("subject perspective conflicts with request")
        if subject and subject.accepted and isinstance(self.house, TurnedHouseRequest):
            if self.house.reference_house != subject.subject_base_house:
                raise ValueError("turned reference must match explicit subject base")
        return self

    @field_validator("lilly_timing_inputs", "frawley_timing_inputs", mode="before")
    @classmethod
    def tuple_timing_inputs(cls, value):
        return tuple(value) if isinstance(value, list) else value

    @field_validator("timing_intent", "event_semantics", "questioner_perspective", mode="before")
    @classmethod
    def parse_semantic_enums(cls, value, info):
        enum_type = {
            "timing_intent": TimingIntent,
            "event_semantics": EventSemantics,
            "questioner_perspective": QuestionerPerspective,
        }[info.field_name]
        if isinstance(value, str):
            return enum_type(value)
        return value

    @field_validator(
        "message_sent_at", "question_first_seen_at", "question_understood_at",
        "trigger_event_at", "client_learned_event_at", "horizon_deadline",
        mode="before",
    )
    @classmethod
    def parse_provenance_datetime(cls, value):
        if value is None or isinstance(value, DateTime):
            return value
        if isinstance(value, str):
            return DateTime.fromisoformat(value.replace("Z", "+00:00"))
        raise ValueError("provenance timestamps must be offset-aware ISO timestamps")

    @field_validator("question")
    @classmethod
    def nonblank_question(cls, value):
        if not value.strip():
            raise ValueError("question must not be blank")
        return value


SEMANTIC_INPUT_FIELDS = frozenset({
    "proposition_type", "timing_requested", "timing_intent", "event_semantics",
    "questioner_perspective", "subject_mode", "subject_perspective",
    "subject_entity_v2", "subject_entity_v2_1", "proposition", "duration_request",
    "natural_scale_decision", "lilly_timing_inputs", "frawley_timing_inputs",
    "armed_contact_home_side", "semantic_status",
    "matter_target_context", "matter_identity_choice",
    "author_event_context_v63", # HORAR_FINAL_V64
})


class ChartCalculationRequest(HoraryAnalysisRequest):
    """Strict chart/case inputs; semantic JSON is quarantined, never doctrine.

    The analysis contract remains unchanged. Only its optional semantic fields
    are moved out before validation, then independently validated by calculation.
    Unknown top-level fields and invalid event/house/case fields still fail.
    """
    calculation_contract: Literal["CHART_CALCULATION_V1"] = "CHART_CALCULATION_V1"
    semantic_metadata: dict[str, JsonValue] = Field(default_factory=dict)

    @model_serializer(mode="wrap")
    def serialize_calculation(self, handler):
        return {key: value for key, value in handler(self).items() if key not in SEMANTIC_INPUT_FIELDS}

    @model_validator(mode="before")
    @classmethod
    def isolate_semantics(cls, value):
        if not isinstance(value, dict):
            return value
        value = dict(value)
        metadata = value.get("semantic_metadata", {})
        if not isinstance(metadata, dict):
            raise ValueError("semantic_metadata must be an object")
        metadata = dict(metadata)
        # Persisted calculation requests also contain inherited neutral defaults.
        # The quarantined values remain authoritative metadata on round trip.
        for key in SEMANTIC_INPUT_FIELDS:
            if key in value:
                metadata.setdefault(key, value.pop(key))
        value["semantic_metadata"] = metadata
        return value


def parse_stored_request(encoded: str):
    import json
    raw = json.loads(encoded)
    model = ChartCalculationRequest if raw.get("calculation_contract") == "CHART_CALCULATION_V1" else HoraryAnalysisRequest
    return model.model_validate_json(encoded)


class EngineIdentity(StrictModel):
    package_name: Literal["horar-engine"]
    package_version: NonemptyText
    python_version: NonemptyText
    pyswisseph_version: NonemptyText
    integration_schema_version: Literal["1.0"]
    source_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    source_digest_algorithm: Literal["sha256-sorted-python-manifest-v1"]
    entry_point: Literal["horary_engine.chart_perfection.evaluate_chart_perfection"]


class Capabilities(StrictModel):
    chart: Literal[True] = True
    significators: bool = True
    perfection_analysis: bool = True
    final_judgment: bool = False
    # Timing is a supported Engine capability; availability for an individual
    # chart is represented by timing_answer/timing_candidates.
    outcome_timing: bool = True

    @field_validator("*", mode="before")
    @classmethod
    def boolean_only(cls, value):
        if type(value) is not bool:
            raise ValueError("Capabilities must be booleans")
        return value


class MechanismDoctrineProvenance(StrictModel):
    """Immutable provenance for one perfection mechanism family."""

    evaluated: bool
    orb_policy_version: str | None = None
    source: NonemptyText = "horary_engine.horary_orb"


class AnalysisDoctrineProvenance(StrictModel):
    """Analysis-level doctrine provenance; absent on legacy snapshots."""

    schema_version: Literal["1.0"] = "1.0"
    orb_policy_version: Literal["LILLY_PLANETARY_MOIETY_V1"]
    direct: MechanismDoctrineProvenance
    translation: MechanismDoctrineProvenance
    collection: MechanismDoctrineProvenance

    @model_validator(mode="after")
    def policy_matches_evaluated_mechanisms(self):
        for mechanism in (self.direct, self.translation, self.collection):
            if mechanism.evaluated and mechanism.orb_policy_version != self.orb_policy_version:
                raise ValueError("evaluated mechanism policy must match analysis policy")
        return self


class HoraryAnalysisPayloadV1(StrictModel):
    # HORAR_THREE_HOUSE_BRIDGE_V1
    house_system_comparison: dict[str, JsonValue] | None = Field(default=None, exclude_if=lambda v: v is None)
    # Set only by the repository after raw canonical/hash and schema checks.
    # Current calculations retain their existing serialization unchanged.
    _historical_omissions: frozenset[tuple[str, ...]] = PrivateAttr(default=frozenset())

    @model_serializer(mode="wrap")
    def serialize_snapshot(self, handler):
        from .snapshot_compatibility import preserve_payload_omissions
        return preserve_payload_omissions(handler(self), self._historical_omissions)

    schema_version: Literal["1.0"] = "1.0"
    analysis_kind: Literal["PERFECTION_ANALYSIS"] = "PERFECTION_ANALYSIS"
    engine: EngineIdentity
    chart_calculation: Literal["SUCCESS"] | None = Field(default=None, exclude_if=lambda value: value is None)
    doctrine_status: Literal["EVALUATED", "UNRESOLVED", "ERROR"] | None = Field(default=None, exclude_if=lambda value: value is None)
    semantic_metadata: dict[str, JsonValue] | None = Field(default=None, exclude_if=lambda value: value is None)
    doctrine_provenance: AnalysisDoctrineProvenance | None = None
    question: NonemptyText
    timing_requested: bool | None = None
    timing_intent: TimingIntent | None = Field(default=None, exclude_if=lambda value: value is None)
    event_semantics: EventSemantics = EventSemantics.UNKNOWN
    questioner_perspective: QuestionerPerspective = QuestionerPerspective.UNRESOLVED
    subject_mode: Literal["SELF", "OTHER_PERSON", "OTHER"] = Field(default="SELF", exclude_if=lambda value: value == "SELF")
    subject_perspective: SubjectPerspective | None = Field(default=None, exclude_if=lambda value: value is None)
    subject_entity_v2: "SubjectEntityV2 | None" = Field(default=None, exclude_if=lambda value: value is None)
    subject_entity_v2_1: "SubjectEntityV21 | None" = Field(default=None, exclude_if=lambda value: value is None)
    proposition: dict[str, JsonValue] | None = Field(default=None, exclude_if=lambda value: value is None)
    duration_request: dict[str, JsonValue] | None = Field(default=None, exclude_if=lambda value: value is None)
    natural_scale_decision: dict[str, JsonValue] | None = Field(default=None, exclude_if=lambda value: value is None)
    proposition_type: str | None = Field(default=None, exclude_if=lambda value: value is None)
    event: dict[str, JsonValue]
    house_resolution: dict[str, JsonValue]
    chart: dict[str, JsonValue]
    significators: dict[str, JsonValue]
    perfection: dict[str, JsonValue]
    perfection_summary: dict[str, JsonValue]
    # Added in C33.  ``None`` preserves loading of pre-C33 immutable
    # snapshots that never contained reception evidence.
    reception: dict[str, JsonValue] | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    # Optional for legacy snapshots; C34 stores certified basic essential
    # condition facts keyed by application role.
    essential_conditions: dict[str, JsonValue] | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    motion_conditions: dict[str, JsonValue] | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    moon_chronology: dict[str, JsonValue] | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    moon_void_of_course: dict[str, JsonValue] | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    next_moon_contact_evidence: dict[str, JsonValue] | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    symbolic_timing: dict[str, JsonValue] | None = Field(default=None, exclude_if=lambda value: value is None)
    calendar_projection: dict[str, JsonValue] | None = Field(default=None, exclude_if=lambda value: value is None)
    timing_candidates: list[dict[str, JsonValue]] | None = Field(default=None, exclude_if=lambda value: value is None)
    # C42.5A: optional route-preserving Lilly/Frawley prediction snapshot.
    timing_system_results: dict[str, JsonValue] | None = Field(default=None, exclude_if=lambda value: value is None)
    timing_comparison: dict[str, JsonValue] | None = Field(default=None, exclude_if=lambda value: value is None)
    doctrine_engine_results: dict[str, JsonValue] | None = Field(default=None, exclude_if=lambda value: value is None)
    lilly: dict[str, JsonValue] | None = Field(default=None, exclude_if=lambda value: value is None)
    frawley: dict[str, JsonValue] | None = Field(default=None, exclude_if=lambda value: value is None)
    doctrine_comparison: dict[str, JsonValue] | None = Field(default=None, exclude_if=lambda value: value is None)
    timing_answer: dict[str, JsonValue] | None = Field(default=None, exclude_if=lambda value: value is None)
    # C67 canonical proposition event transport. Optional for legacy snapshots.
    event_contract: dict[str, JsonValue] | None = Field(default=None, exclude_if=lambda value: value is None)
    house_selection_provenance: dict[str, JsonValue] | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    capabilities: Capabilities = Field(default_factory=Capabilities)
    limitations: tuple[str, ...]
    final_judgment: dict[str, JsonValue] | None = None
    dual_engine_diagnostics: dict[str, JsonValue] | None = None
    outcome_timing: None = None

    @field_validator(
        "event", "house_resolution", "chart", "significators", "proposition",
        "perfection", "perfection_summary", "house_selection_provenance", "semantic_metadata", "doctrine_engine_results", "lilly", "frawley", "doctrine_comparison",
        "duration_request", "natural_scale_decision", "symbolic_timing", "calendar_projection", "timing_candidates", "timing_system_results", "timing_answer", "timing_comparison", "event_contract", mode="before",
    )
    @classmethod
    def finite_structural_json(cls, value):
        return serialize_structure(value)

    @model_validator(mode="after")
    def freeze_engine_blocks(self):
        # Pydantic frozen=True protects attributes, not nested dicts/lists.
        for name in ("event", "house_resolution", "chart", "significators", "proposition",
                     "perfection", "perfection_summary", "house_selection_provenance", "duration_request", "calendar_projection", "timing_candidates", "timing_system_results", "timing_answer", "timing_comparison", "semantic_metadata", "event_contract", "doctrine_engine_results", "lilly", "frawley", "doctrine_comparison"):
            object.__setattr__(self, name, freeze_json(getattr(self, name)))
        if self.reception is not None:
            object.__setattr__(self, "reception", freeze_json(self.reception))
        if self.essential_conditions is not None:
            object.__setattr__(
                self, "essential_conditions", freeze_json(self.essential_conditions)
            )
        if self.motion_conditions is not None:
            object.__setattr__(self, "motion_conditions", freeze_json(self.motion_conditions))
        if self.moon_chronology is not None:
            object.__setattr__(self, "moon_chronology", freeze_json(self.moon_chronology))
        if self.moon_void_of_course is not None:
            object.__setattr__(self, "moon_void_of_course", freeze_json(self.moon_void_of_course))
        if self.next_moon_contact_evidence is not None:
            object.__setattr__(self, "next_moon_contact_evidence", freeze_json(self.next_moon_contact_evidence))
        if self.natural_scale_decision is not None:
            object.__setattr__(self, "natural_scale_decision", freeze_json(self.natural_scale_decision))
        if self.duration_request is not None:
            object.__setattr__(self, "duration_request", freeze_json(self.duration_request))
        if self.symbolic_timing is not None:
            object.__setattr__(self, "symbolic_timing", freeze_json(self.symbolic_timing))
        if self.timing_candidates is not None:
            object.__setattr__(self, "timing_candidates", freeze_json(self.timing_candidates))
        if self.timing_system_results is not None:
            object.__setattr__(self, "timing_system_results", freeze_json(self.timing_system_results))
        if self.timing_answer is not None:
            object.__setattr__(self, "timing_answer", freeze_json(self.timing_answer))
        if self.timing_comparison is not None:
            object.__setattr__(self, "timing_comparison", freeze_json(self.timing_comparison))
        if self.event_contract is not None:
            object.__setattr__(self, "event_contract", freeze_json(self.event_contract))
        if self.house_selection_provenance is not None:
            object.__setattr__(self, "house_selection_provenance", freeze_json(self.house_selection_provenance))
        if self.house_system_comparison is not None:
            object.__setattr__(self, "house_system_comparison", freeze_json(self.house_system_comparison))
        if self.final_judgment is not None:
            object.__setattr__(self, "final_judgment", freeze_json(self.final_judgment))
        return self


class IntegrationError(StrictModel):
    code: Literal[
        "HORAR_PIPELINE_UNSUPPORTED_CANDIDATE_STATE", "HORAR_UNEXPECTED_ENGINE_FAILURE"
    ]
    stage: str
    engine_candidate_status: str | None = None
    exception_type: str
    message: str


class CompletedAnalysis(StrictModel):
    status: Literal["COMPLETED_ANALYSIS"] = "COMPLETED_ANALYSIS"
    analysis: HoraryAnalysisPayloadV1
    analysis_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    # Envelope metadata is deliberately outside the immutable analysis hash.
    analysis_authority: dict[str, JsonValue] | None = None
    # Derived envelope metadata only; never included in the analysis SHA.
    # Omit for historical snapshots to preserve their serialization contract.
    primary_result: dict[str, JsonValue] | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def verify_hash(self):
        from .serialization import analysis_sha256
        if self.analysis_sha256 != analysis_sha256(self.analysis):
            raise ValueError("Analysis hash mismatch")
        from horary_engine.doctrine_profiles import project_primary_result
        # HORAR_WORKER_PROJECTION_WIRE_V83
        # The transport contract is JSON. Normalize native tuples/containers
        # before comparing against an independently parsed JSON envelope.
        # Do not discard any field or change the strict primary matcher.
        from .serialization import serialize_structure
        projection = serialize_structure(project_primary_result(self.analysis))
        primary = None if projection["historical"] else projection
        from horary_engine.doctrine_profiles import primary_projection_matches  # HORAR_PRIMARY_ADVISABILITY_PROJECTION_V1
        if self.primary_result is not None and not primary_projection_matches(self.analysis,self.primary_result,primary):
            raise ValueError("Primary result does not match immutable analysis")
        object.__setattr__(self, "primary_result", freeze_json(primary))
        if self.analysis_authority is None:
            object.__setattr__(self, "analysis_authority", freeze_json({
                "type": "CURRENT_RECALCULATION",
                "analysis_timestamp": DateTime.now(Timezone.utc).isoformat(),
                "timestamp_basis": "CALCULATION_COMPLETED_AT",
                "analysis_sha256": self.analysis_sha256,
                "engine": self.analysis.engine.model_dump(mode="json"),
            }))
        else:
            authority = self.analysis_authority
            if (authority.get("type") not in {"CURRENT_RECALCULATION", "SAVED_ANALYSIS_SNAPSHOT"}
                    or authority.get("analysis_sha256") != self.analysis_sha256
                    or authority.get("engine") != self.analysis.engine.model_dump(mode="json")):
                raise ValueError("Analysis authority does not match snapshot")
            object.__setattr__(self, "analysis_authority", freeze_json(authority))
        return self


class UnsupportedEngineState(StrictModel):
    status: Literal["KNOWN_UNSUPPORTED_ENGINE_STATE"] = "KNOWN_UNSUPPORTED_ENGINE_STATE"
    error: IntegrationError
    analysis: None = None
    analysis_sha256: None = None


class UnexpectedEngineFailure(StrictModel):
    status: Literal["UNEXPECTED_ENGINE_FAILURE"] = "UNEXPECTED_ENGINE_FAILURE"
    error: IntegrationError
    analysis: None = None
    analysis_sha256: None = None


HoraryAnalysisResult = Annotated[
    CompletedAnalysis | UnsupportedEngineState | UnexpectedEngineFailure,
    Field(discriminator="status"),
]
