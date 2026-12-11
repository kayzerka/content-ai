"""Semantic guards for high-authority explanation claims; no astrology inference.

Natural Ukrainian/English identity and verdict clauses are checked against
canonical values AND the specific cited fact. Unsupported identity clauses
fail closed. Timing quantities/windows additionally use the existing timing
validator in explanation.py.
"""
from __future__ import annotations

import re


_PLANETS = {
    "Sun": r"сонц\w*|sun", "Moon": r"місяц\w*|moon",
    "Mercury": r"меркур\w*|mercury", "Venus": r"венер\w*|venus",
    "Mars": r"марс\w*|mars", "Jupiter": r"юпітер\w*|jupiter",
    "Saturn": r"сатурн\w*|saturn", "Uranus": r"уран\w*|uranus",
    "Neptune": r"нептун\w*|neptune", "Pluto": r"плутон\w*|pluto",
}
_SIGNS = {
    "Aries": r"овн\w*|aries",
    "Taurus": r"тельц\w*|taurus",
    "Gemini": r"близн\w*|gemini",
    "Cancer": r"рак\w*|cancer",
    "Leo": r"лев\w*|leo",
    "Virgo": r"дів\w*|virgo",
    "Libra": r"терез\w*|libra",
    "Scorpio": r"скорпіон\w*|scorpio",
    "Sagittarius": r"стрільц\w*|sagittarius",
    "Capricorn": r"козерог\w*|capricorn",
    "Aquarius": r"водол\w*|аквар\w*|aquarius",
    "Pisces": r"риб\w*|pisces",
}
_ROLES = {
    "QUERENT": r"кверент\w*|querent|ваш\w*\s+сигніфікатор\w*",
    "QUESITED": r"квезит\w*|квестит\w*|quesited|предмет(?:ом)?\s+питання(?=\s*(?:[—–=:]|є\b|визначен\w*|виступа\w*))",
    "MOON": r"місячн\w*\s+(?:роль|сигніфікатор\w*)|moon\s+(?:role|identity)",
}
_NEGATION = r"\bне\b|немає|відсутн|not\b|no\b|without\b"
_CERTIFICATION = r"сертифік\w*|підтвердж\w*|встановлен\w*|certified|verified|established"
_MECHANISMS = {
    "DIRECT": r"прям\w*\s+(?:перфекц\w*|аспект\w*|механізм\w*|шлях\w*)|direct\b",
    "TRANSLATION": r"передач\w*\s+світла|трансляц\w*|translation\b",
    "COLLECTION": r"колекц\w*|збиран\w*\s+світла|collection\b",
}


class SemanticClaimError(ValueError):
    pass


def _has(pattern, text):
    return re.search(pattern, text, re.I) is not None


def validate_final_judgment_claims(response, payload):
    """Validate canonical final-judgment claims before claim sanitization."""
    facts = {f.fact_id: f for f in (*payload.qualifying_evidence, *payload.decisive_evidence)}
    cited = {key: facts[key] for key in response.cited_fact_ids if key in facts}

    def require(condition, fact_test, claim):
        if not condition:
            import logging
            raise SemanticClaimError(f"Contradicts canonical evidence: {claim}")

        matched = [
            key
            for key, fact in cited.items()
            if fact_test(key, fact.value)
        ]
        if not matched:
            import logging
            raise SemanticClaimError(f"Specific supporting citation required: {claim}")

    def scalar(key, value):
        return lambda k, v: k == key and v == value

    values = response.model_dump(mode="python")
    texts = []
    for key, value in values.items():
        if key in {"cited_fact_ids", "unsupported_claims", "declared_status"}:
            continue
        texts.extend([value] if isinstance(value, str) else value if isinstance(value, list) else [])

    for text in texts:
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
            judgment_context = _has(
                r"(?:остаточн\w*|фінальн\w*|детермінован\w*)\s+"
                r"(?:суджен\w*|статус\w*|виснов\w*|відповід\w*)|"
                r"загальн\w*\s+(?:суджен\w*|виснов\w*|відповід\w*)|"
                r"final\s+(?:judgment|answer|status)|"
                r"статус\s+(?:Engine|двигуна)",
                sentence,
            )
            if not judgment_context:
                continue

            status = payload.final_judgment.get("status")

            judgment_clauses = [
                clause.strip()
                for clause in re.split(r"[,;]|\s+а\s+|\s+але\s+|\s+and\s+|\s+but\s+", sentence)
                if clause.strip()
            ]
            scoped_judgment_text = " ".join(
                clause for clause in judgment_clauses
                if _has(
                    r"(?:остаточн\w*|фінальн\w*|детермінован\w*)\s+"
                    r"(?:суджен\w*|статус\w*|виснов\w*|відповід\w*)|"
                    r"загальн\w*\s+(?:суджен\w*|виснов\w*|відповід\w*)|"
                    r"final\s+(?:judgment|answer|status)|"
                    r"статус\s+(?:Engine|двигуна)",
                    clause,
                )
            ) or sentence

            # A quoted label explicitly denied by the judgment is a negative
            # claim, not an affirmative CONDITIONAL verdict. Keep both the
            # canonical check and its specific citation requirement.
            negated_conditional = r'\bне\s+(?:"умовно"|«умовно»|“умовно”)'
            conditional_text = sentence
            if _has(negated_conditional, sentence):
                require(status is not None and status != "CONDITIONAL",
                        scalar("JUDGMENT:STATUS", status), sentence)
                conditional_text = re.sub(negated_conditional, "", sentence, flags=re.I)

            stated = re.findall(
                r"\b(?:INDETERMINATE|NOT_EVALUABLE|CONDITIONAL|MIXED|YES|NO)\b",
                scoped_judgment_text,
            )
            if not stated:
                for code, words in {
                    # HORAR_CLAIM_RECOVERY_V2: distinguish the two canonical statuses.
                    "NOT_EVALUABLE": r"неможливо\s+(?:оцінити|визначити)|не\s+оцінюван\w*|недостатньо\s+даних|не\s+оцінено",
                    "INDETERMINATE": r"невизначен\w*",
                    "CONDITIONAL": r"умовн\w*",
                    "MIXED": r"змішан\w*",
                    "YES": r"позитивн\w*|[—:=]\s*так\b",
                    "NO": r"негативн\w*|[—:=]\s*ні\b",
                }.items():
                    if _has(words, scoped_judgment_text if code != "CONDITIONAL" else conditional_text):
                        stated.append(code)

            for code in stated:
                # "cannot certify YES/NO" describes uncertainty, not two verdicts.
                if code in {"YES", "NO"} and _has(r"не\s+мож|cannot|не\s+сертиф", sentence):
                    continue
                require(
                    code == status,
                    scalar("JUDGMENT:STATUS", status),
                    sentence,
                )



# HORAR_MECHANISM_AUTHORITY_V4
def _mechanism_claims(sentence, payload, require, scalar, explicit_verified=False):
    """Check certification per clause, without confusing a route with POM."""
    pom=payload.perfection_of_matter
    all_routes={}
    for family, field in (("DIRECT","direct"),("TRANSLATION","translations"),("COLLECTION","collections")):
        raw=[pom.get(field)] if family=="DIRECT" else (pom.get(field) or [])
        all_routes[family]=[r for r in raw if isinstance(r,dict)]
    routes_by_id={str(r["mechanism_id"]):f for f,rs in all_routes.items()
                  for r in rs if r.get("mechanism_id")}
    def families(value):
        if not isinstance(value,(list,tuple)):return None
        found=set()
        for x in value:
            if not isinstance(x,str):return None
            family=x.upper() if x.upper() in all_routes else routes_by_id.get(x)
            if family is None:return None
            found.add(family)
        return found
    # In a compound statement, an unrelated "no obstacles" or "no reception"
    # cannot negate certified perfection in the preceding clause.
    # HORAR_NEGATION_GRAMMAR_V15: split only the observed anaphoric contrast.
    clauses=[c.strip() for c in re.split(r"[,;]|\s+(?:а|але|and|but)\s+|\s+[—–]\s+(?=вони\b)",sentence,flags=re.I) if c.strip()]
    certification=_CERTIFICATION+r"|верифікован\w*"

    # HORAR_VALIDATOR_SCOPE_V13: blocked is distinct from not certified.
    # This grammar accepts only explicit family-wide statements, never
    # arbitrary negation or an assertion about a particular planet/route.
    subjects={
        "DIRECT":r"прям(?:ий\s+механізм|а\s+перфекція|і\s+механізми)",
        "TRANSLATION":r"трансляці(?:я|ї)|передач(?:а|і)\s+світла",
        "COLLECTION":r"колекці(?:я|ї)|збирання\s+світла",
    }
    subject_pattern="(?:"+"|".join(subjects.values())+")"
    negated_block_pattern=(r"(?P<families>"+subject_pattern+
        r"(?:\s+(?:і|й|та)\s+"+subject_pattern+r")*)"
        r"\s+не\s+(?:є\s+)?заблокован(?:і|ий|а|ими|им|ою|о)[.!?]?")
    previous_negative_families=()

    def require_family_states(family, accepted, catalogue_field, catalogue_key, catalogue_status):
        routes=all_routes[family]
        require(bool(routes) and all(r.get("status") in accepted for r in routes),
                lambda k,v: (
                    k==catalogue_key and v==pom.get(catalogue_field)
                    and families(v)=={f for f,rs in all_routes.items()
                                       if any(r.get("status")==catalogue_status for r in rs)}
                    and ((family in families(v))==(catalogue_status in accepted))
                ) or any(
                    k==f"MECHANISM:{r.get('mechanism_id')}:STATUS"
                    and r.get("mechanism_id") and v==r.get("status")
                    for r in routes
                ),clause)
        # One cited route alone cannot prove a statement about every route.
        # Either each route has exact evidence, or the complete canonical
        # family catalogue supports the assertion for the whole family.
        for r in routes:
            require(True,lambda k,v: (
                k==catalogue_key and v==pom.get(catalogue_field)
                and families(v)=={f for f,rs in all_routes.items()
                                  if any(x.get("status")==catalogue_status for x in rs)}
                and ((family in families(v))==(catalogue_status in accepted))
            ) or (bool(r.get("mechanism_id")) and
                  k==f"MECHANISM:{r.get('mechanism_id')}:STATUS" and v==r.get("status")),clause)

    for index, clause in enumerate(clauses):
        negative=re.fullmatch(negated_block_pattern,clause,flags=re.I)
        if negative:
            selected=tuple(f for f,p in subjects.items()
                           if _has(p,negative.group("families")))
            for family in selected:
                require_family_states(family,{"CERTIFIED","NOT_EVALUABLE"},
                    "blocked_mechanisms","POM:BLOCKED_MECHANISMS","BLOCKED")
            previous_negative_families=selected
            continue
        # HORAR_STATUS_PREDICATE_V18
        # HORAR_STATUS_GRAMMAR_V17: bind a status predicate to the exact preceding
        # family set. Negated BLOCKED never implies CERTIFIED or NOT_EVALUABLE.
        if previous_negative_families and re.match(r"вони\b",clause,re.I):
            explicit=re.fullmatch(
                r"вони\s+(?:(?:мають|мають\s+однаковий|залишаються\s+зі|перебувають\s+у)\s+статус(?:ом|і)?\s*[:—–]?\s*|залишаються\s+|[—–]\s*)(?P<code>[A-Z_]+)[.!?]?",
                clause,flags=re.I)
            unresolved=re.fullmatch(
                r"вони\s+(?:залишаються\s+(?:невирішеними|нерозв[’ʼ']язаними)|не\s+оцінені)(?:\s+\(NOT_EVALUABLE\))?[.!?]?",
                clause,flags=re.I)
            status=explicit.group("code").upper() if explicit else "NOT_EVALUABLE" if unresolved else None
            if status is not None:
                mapping={"NOT_EVALUABLE":("unresolved_mechanisms","POM:UNRESOLVED_MECHANISMS"),
                         "CERTIFIED":("certified_mechanisms","POM:CERTIFIED_MECHANISMS"),
                         "BLOCKED":("blocked_mechanisms","POM:BLOCKED_MECHANISMS")}
                if status not in mapping:
                    require(False,lambda k,v:False,clause)
                field,fact=mapping[status]
                for family in previous_negative_families:
                    require_family_states(family,{status},field,fact,status)
                previous_negative_families=()
                continue
            if re.search(r"\b(?:статус\w*|NOT_EVALUABLE|BLOCKED|CERTIFIED)\b",clause,re.I):
                require(False,lambda k,v:False,clause)
        previous_negative_families=()
        blocked=_has(r"заблокован\w*|\bBLOCKED\b",clause) and not _has(r"\bне\s+заблокован\w*|\bnot\s+blocked\b",clause)
        if not _has(certification,clause) and not blocked:continue
        mentions=[(family,re.search(words+(r"|переведен\w*\s+світла|перенесен\w*\s+світла" if family=="TRANSLATION" else ""),clause,re.I)) for family,words in _MECHANISMS.items()]
        mentions=[(family,m) for family,m in mentions if m]
        perfection=re.search(r"перфекц\w*|досконаліст\w*|perfection",clause,re.I)
        # "These factors do not cancel certified perfection" is affirmative
        # about perfection; the negation modifies cancellation, not certification.
        polarity=re.sub(r"\bне\s+скасову\w*|\bdo(?:es)?\s+not\s+cancel\b","",clause,flags=re.I)
        positive=not _has(_NEGATION,polarity)
        # "Absence of [mutual] reception does not cancel certified perfection"
        # is two distinct assertions. Check the actual reception scalar and
        # its cited panel row, then check positive POM below. Never strip a
        # generic negation or permit a fabricated affirmative outcome.
        if re.fullmatch(
            r"відсутність\s+(?:взаємної\s+)?рецепції(?:\s+тут)?\s+не\s+скасовує\s+(?:підтвердженої|сертифікованої)\s+перфекції[.!?]?",
            clause, flags=re.I
        ):
            reception=payload.reception_evidence or {}
            mutual=reception.get("mutual",reception.get("mutual_reception"))
            require(mutual is False, lambda k,v:
                k=="PARAM:RECEPTION" and isinstance(v,dict)
                and v.get("value")=="Ні" and v.get("authority")=="engine",clause)
            positive=True
        # A pronoun referring to explicitly blocked collection routes does
        # not negate overall POM. Validate both the antecedent and its scope.
        if index and re.fullmatch(
            r"(?:і\s+)?вони\s+не\s+є\s+частиною\s+підтвердженого\s+шляху\s+перфекції[.!?]?",
            clause, flags=re.I
        ) and re.fullmatch(
            r"заблокован\w*\s+є\s+(?:лише\s+)?механізм\w*\s+колекц\w*",
            clauses[index-1], flags=re.I
        ):
            routes=all_routes["COLLECTION"]
            require(bool(routes) and all(r.get("status")=="BLOCKED" for r in routes)
                    and pom.get("status")=="CERTIFIED",
                    scalar("POM:STATUS","CERTIFIED"),clause)
            # The previous clause was already checked against the exact
            # collection mechanism/family citation. Check POM as affirmative.
            positive=True
        # A named route may be explicitly uncertified while overall POM is certified.
        # General POM certification is checked independently when it is the subject.
        if perfection and _has(certification,clause) and (
            not mentions or perfection.start()<=min(m.start() for _,m in mentions)
        ):
            status=pom.get("status")
            # In expert mode a missing canonical POM is distinct from a
            # canonical NOT_EVALUABLE or BLOCKED result. Permit only a
            # clearly scoped absence claim, with the explicit absence fact.
            # Do not let a general negation certify an event or route.
            absent_scope = re.fullmatch(
                r"(?:ці\s+дані\s+|дані\s+|вони\s+)?не\s+містять\s+"
                r"(?:остаточного\s+судження\s+(?:чи|або|і)\s+)?"
                r"підтвердженого\s+механізму\s+перфекції[.!?]?"
                r"|(?:канонічну|сертифіковану|підтверджену)\s+перфекцію\s+не\s+встановлено[.!?]?",
                clause, flags=re.I)
            # A diagnostic-status preamble is not a claim about a route.
            # Accept only the explicit missing-judgment/POM assertion, never
            # arbitrary negation elsewhere in a sentence.
            combined_absence = re.fullmatch(
                r"(?:у\s+збережених\s+даних\s+карта\s+має\s+діагностичний\s+характер:\s*)?"
                r"канонічного\s+судження\s+(?:та|і|й)\s+перфекції\s+не\s+встановлено[.!?]?",
                clause,flags=re.I)
            if not payload.final_judgment and not pom and not payload.certified_mechanisms and (absent_scope or combined_absence):
                require(True, scalar("INTERPRETATION:CANONICAL_POM_ABSENT", True), clause)
                if combined_absence or _has(r"остаточного\s+судження",clause):
                    require(True, scalar("INTERPRETATION:JUDGMENT_ABSENT",True),clause)
            else:
                require(status is not None and positive==(status=="CERTIFIED"),
                        scalar("POM:STATUS",status),clause)
        if explicit_verified:continue
        for family,_ in mentions:
            if not _has(certification,clause) and not blocked:continue
            routes=all_routes[family]
            claim_positive=positive and not blocked
            matching=[r for r in routes if (r.get("status")=="CERTIFIED")==claim_positive]
            valid=bool(matching) and (claim_positive or len(matching)==len(routes))
            # Explicit BLOCKED is stronger than merely not certified.
            # Do not let a negated "not blocked" be mistaken for an assertion.
            explicit_block=blocked
            if explicit_block:
                valid=valid and all(r.get("status")=="BLOCKED" for r in routes)
            ids={f"MECHANISM:{r.get('mechanism_id')}:STATUS":r.get("status") for r in matching if r.get("mechanism_id")}
            certified_families={f for f,rs in all_routes.items() if any(r.get("status")=="CERTIFIED" for r in rs)}
            def evidence(k,v):
                if k in ids and ids[k]==v:return True
                # A complete, consistent canonical family catalogue is equivalent
                # evidence for a family claim. It cannot certify a specific route.
                # Explicit route IDs in prose still require that route's exact fact.
                if any(route_id in clause for route_id in routes_by_id):return False
                if k=="POM:CERTIFIED_MECHANISMS" and not explicit_block:
                    found=families(v)
                    return (v==pom.get("certified_mechanisms") and found is not None
                            and found==certified_families and (family in found)==claim_positive)
                if k=="POM:BLOCKED_MECHANISMS" and explicit_block:
                    found=families(v)
                    return (v==pom.get("blocked_mechanisms") and found is not None and family in found)
                if family=="DIRECT" and not explicit_block and k=="DIRECT:DIRECT_PERFECTION_VERIFIED":
                    return type(v) is bool and v is claim_positive and (payload.direct_perfection or {}).get("direct_perfection_verified") is v
                return False
            require(valid,evidence,clause)



# HORAR_DERIVED_HOUSE_TIMING_V7
_HOUSE_ORDINALS = (
    (1,r"перш(?:ий|ого|ому|им|ім)"),
    (2,r"друг(?:ий|ого|ому|им|ім)"),
    (3,r"трет(?:ій|ього|ьому|ім)"),
    (4,r"четверт(?:ий|ого|ому|им|ім)"),
    (5,r"п[’ʼ']ят(?:ий|ого|ому|им|ім)"),
    (6,r"шост(?:ий|ого|ому|им|ім)"),
    (7,r"сьом(?:ий|ого|ому|им|ім)"),
    (8,r"восьм(?:ий|ого|ому|им|ім)"),
    (9,r"дев[’ʼ']ят(?:ий|ого|ому|им|ім)"),
    (10,r"десят(?:ий|ого|ому|им|ім)"),
    (11,r"одинадцят(?:ий|ого|ому|им|ім)"),
    (12,r"дванадцят(?:ий|ого|ому|им|ім)"),
)

def _normalize_house_ordinals(text):
    # Local normalization only: never replace planet, timing or judgment text.
    for number, ordinal in _HOUSE_ORDINALS:
        text=re.sub(r"\b(?:"+ordinal+r")\b(?=\s+(?:радикальн\w*\s+)?(?:дім|дому|домі|домом)\b)",
                    str(number),text,flags=re.I)
    return text

def _validate_timing_request_claim(sentence,payload,require,scalar):
    # HORAR_TIMING_CLAIM_COMPAT_V372
    status=(getattr(payload,"timing_answer",None) or {}).get("status")
    intent=getattr(payload,"timing_intent",None) or (getattr(payload,"timing_answer",None) or {}).get("intent")

    # HORAR_VALIDATOR_SCOPE_V13: a status identifier is an evidence claim,
    # not a duration, and must agree with the exact canonical source.
    generic_codes=re.findall(
        r"(?<!\w)TIMING_(?:NOT_ELIGIBLE|NOT_REQUESTED|CERTIFIED|INTENT_NOT_IMPLEMENTED|INTENT_AMBIGUOUS)(?!\w)",
        sentence)
    for code in generic_codes:
        shown="Строк не запитувався" if code=="TIMING_NOT_REQUESTED" else code
        require(status==code,lambda k,v:k=="PARAM:TIMING_STATUS" and isinstance(v,dict)
                and v.get("value")==shown and v.get("authority")=="engine",sentence)
    for system,code in re.findall(r"(?<!\w)((LILLY|FRAWLEY)_TIMING_[A-Z_]+)(?!\w)",sentence):
        # re.findall captures the full code first and the system second.
        full_code,system_name=system,code
        records=(payload.timing_system_results or {}).get(system_name.lower(),[]) or []
        require(any(isinstance(r,dict) and r.get("status")==full_code for r in records),
                lambda k,v:k.startswith(f"TIMING_STATUS:{system_name}:")
                and k.endswith(":STATUS") and v==full_code,sentence)
    not_requested=_has(r"(?:строк\w*|час\w*|таймінг\w*)\s+не\s+(?:запитув\w*|запрошув\w*|запитан\w*)|(?:питання|запит)\s+не\s+стосує\w*\s+(?:строк\w*|час\w*)|а\s+не\s+(?:строк\w*|таймінг\w*)",sentence)
    if not_requested and status is None:
        require(False,scalar("PARAM:TIMING_STATUS",None),sentence)
        return
    if not_requested and (intent not in (None,"NONE") or status=="TIMING_NOT_ELIGIBLE"):
        require(False,scalar("PARAM:TIMING_STATUS",None),sentence)
    if not_requested and status=="TIMING_NOT_REQUESTED" and "PARAM:TIMING_STATUS" in payload.fact_ids:
        require(True,lambda k,v:k=="PARAM:TIMING_STATUS" and isinstance(v,dict)
                and v.get("value")=="Строк не запитувався",sentence)


def validate_authority_claims(response, payload):
    facts = {f.fact_id: f for f in (*payload.qualifying_evidence, *payload.decisive_evidence)}
    cited = {key: facts[key] for key in response.cited_fact_ids if key in facts}

    def require(condition, fact_test, claim):
        if not condition:
            import logging
            raise SemanticClaimError(f"Contradicts canonical evidence: {claim}")

        matched = [
            key
            for key, fact in cited.items()
            if fact_test(key, fact.value)
        ]
        if not matched:
            import logging
            raise SemanticClaimError(f"Specific supporting citation required: {claim}")

    def scalar(key, value):
        return lambda k, v: k == key and v == value

    values = response.model_dump(mode="python")
    texts = []
    for key, value in values.items():
        if key in {"cited_fact_ids", "unsupported_claims", "declared_status"}:
            continue
        texts.extend([value] if isinstance(value, str) else value if isinstance(value, list) else [])
    for text in texts:
        # Keep a sentence together for status qualification; identity clauses
        # additionally split comma/semicolon-separated subjects.
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
            role_matches = []
            for role, alias in _ROLES.items():
                for match in re.finditer(alias, sentence, re.I):
                    role_matches.append((match.start(), match.end(), role))

            role_matches.sort()

            if len(role_matches) > 1:
                # C55-G13:
                # Compound identity statements occur in two supported directions:
                #
                #   PLANET (ROLE)
                #       Saturn (querent) and Jupiter (quesited)
                #
                #   ROLE -> PLANET
                #       Quesited — Jupiter, and querent — Saturn.
                #
                # The existing binder below is intentionally preserved for the
                # PLANET (ROLE) grammar. Predicate ROLE -> PLANET grammar needs
                # the opposite local window: text after the current role and
                # before the next role.
                predicate_role_bindings = []  # HORAR_ROLE_GRAMMAR_V5

                import logging

                for index, (role_start, role_end, role) in enumerate(role_matches):
                    next_start = (
                        role_matches[index + 1][0]
                        if index + 1 < len(role_matches)
                        else len(sentence)
                    )

                    predicate_clause = sentence[role_end:next_start]

                    predicate_clause = re.sub(
                        r"^\s*(?:[—–=:,-]\s*)?(?:а\s+|and\s+)?",
                        "",
                        predicate_clause,
                        flags=re.I,
                    )
                    predicate_clause = re.sub(
                        r"\s*(?:[,;]\s*)?(?:а|and)?\s*$",
                        "",
                        predicate_clause,
                        flags=re.I,
                    )

                    predicate_planets = [
                        planet
                        for planet, pattern in _PLANETS.items()
                        if _has(r"\b(?:" + pattern + r")\b", predicate_clause)
                    ]

                    # Treat this as ROLE -> PLANET only when the post-role
                    # clause has explicit predicate/assignment grammar.
                    predicate_text = sentence[role_end:next_start]
                    # A parenthetical synonym belongs to the same role, not
                    # the preceding planet. Only accept this exact gloss.
                    if role == "QUESITED":
                        predicate_text = re.sub(
                            r"^\s*\(\s*предмет\s+питання\s*\)\s*", "", predicate_text, flags=re.I
                        )
                    # HORAR_CLAIM_SCOPE_V6: explicit instrumental apposition,
                    # e.g. "кверентом Юпітером і квезитом Марсом".
                    instrumental = re.fullmatch(
                        r"кверентом|квезитом|квеститом",
                        sentence[role_start:role_end], flags=re.I
                    )
                    adjacent_planet = instrumental and any(
                        _has(r"^\s+(?:" + pattern + r")\b", predicate_text)
                        for pattern in _PLANETS.values()
                    )
                    predicate_identity = bool(predicate_planets) and (
                        adjacent_planet or _has(
                            r"^[\s]*(?:[—–=:]|\b(?:є|is|представля\w*|represented\b|виступа\w*|визначен\w*|як\b))",
                            predicate_text,
                        )
                    )


                    if predicate_identity:
                        predicate_role_bindings.append((
                            role, predicate_clause, predicate_planets,
                        ))


                if predicate_role_bindings:
                    for role, clause, planets in predicate_role_bindings:
                        expected = (getattr(payload, role.lower()) or {}).get("planet")
                        negated = _has(
                            r"не\s+(?:є|представля)|is\s+not",
                            clause,
                        )


                        require(
                            len(planets) == 1
                            and expected is not None
                            and (
                                planets[0].casefold() != str(expected).casefold()
                                if negated
                                else planets[0].casefold() == str(expected).casefold()
                            ),
                            scalar(f"ROLE:{role}:PLANET", expected),
                            clause,
                        )
                else:
                    for index, (role_start, role_end, role) in enumerate(role_matches):
                        previous_end = role_matches[index - 1][1] if index else 0

                        # Compound identity grammar is PLANET (ROLE).
                    # Bind each role only to the textual span ending at that
                        # role, not to the start of the next role.  Looking ahead
                        # to the next role incorrectly captures the next role's
                        # planet as well:
                        #
                        #   Saturn (querent) and Jupiter (quesited)
                        #
                        # QUERENT must see Saturn only; QUESITED must see Jupiter only.
                        local_start = previous_end
                        local_end = role_end
                        clause = sentence[local_start:local_end]

                        planets = [
                            planet
                            for planet, pattern in _PLANETS.items()
                            if _has(r"\b(?:" + pattern + r")\b", clause)
                        ]

                        identity = bool(planets) or _has(
                            r"сигніфікатор|significator|представля|represented|identity",
                            clause,
                        )
                        if not identity:
                            continue

                        if not planets and not _has(
                            r"[—=:]|\bє\b|представля|represented|\bis\b",
                            clause,
                        ):
                            continue

                        expected = (getattr(payload, role.lower()) or {}).get("planet")
                        negated = _has(r"не\s+(?:є|представля)|is\s+not", clause)

                        require(
                            len(planets) == 1
                            and expected is not None
                            and (
                                planets[0].casefold() != str(expected).casefold()
                                if negated
                                else planets[0].casefold() == str(expected).casefold()
                            ),
                            scalar(f"ROLE:{role}:PLANET", expected),
                            clause,
                        )
            else:
                for clause in re.split(r"[,;]|\s+а\s+|\s+and\s+", sentence):
                    for role, alias in _ROLES.items():
                        match = re.search(alias, clause, re.I)
                        if not match:
                            continue
                        planets = [planet for planet, pattern in _PLANETS.items() if _has(r"\b(?:" + pattern + r")\b", clause)]
                        identity = bool(planets) or _has(r"сигніфікатор|significator|представля|represented|identity", clause)
                        if not identity:
                            continue
                        # References to the role's condition are not a new identity
                        # claim unless a planet is explicitly named.
                        if not planets and not _has(r"[—=:]|\bє\b|представля|represented|\bis\b", clause):
                            continue
                        expected = (getattr(payload, role.lower()) or {}).get("planet")
                        negated = _has(r"не\s+(?:є|представля)|is\s+not", clause)
                        require(len(planets) == 1 and expected is not None and
                                ((planets[0].casefold() != str(expected).casefold()) if negated else
                                 (planets[0].casefold() == str(expected).casefold())),
                                scalar(f"ROLE:{role}:PLANET", expected), clause)

            # C55-G27: a role's cusp sign is an atomic role-local claim. It
            # must be checked against the role's own fact and citation; a
            # sign belonging to another role or namespace cannot satisfy it.
            for index, (role_start, role_end, role) in enumerate(role_matches):
                next_start = role_matches[index + 1][0] if index + 1 < len(role_matches) else len(sentence)
                # Cusp-sign wording belongs to the text after this role
                # mention in both supported grammars (ROLE -> PLANET and
                # PLANET (ROLE)); using the previous role's end would merge
                # two roles' signs in a compound sentence.
                role_clause = sentence[role_end:next_start]
                if not _has(r"куспід\w*|cusp", role_clause):
                    continue
                signs = [sign for sign, pattern in _SIGNS.items() if _has(r"\b(?:" + pattern + r")\b", role_clause)]
                expected_sign = (getattr(payload, role.lower()) or {}).get("cusp_sign")
                if expected_sign is None:
                    continue
                require(
                    len(signs) == 1 and signs[0].casefold() == str(expected_sign).casefold(),
                    scalar(f"ROLE:{role}:CUSP_SIGN", expected_sign),
                    role_clause,
                )

            # Explicit boolean evidence assignments are metadata claims, not
            # natural-language certification assertions. Validate their exact
            # canonical fact and citation before the mechanism branch below.
            explicit_verified = re.findall(
                r"\b(translation|chronology|motion)_verified\s*=\s*(true|false)\b",
                sentence,
                re.I,
            )
            for field, lexical in explicit_verified:
                field_name = field.upper() + "_VERIFIED"
                expected = lexical.casefold() == "true"
                canonical = [
                    fact.value
                    for key, fact in facts.items()
                    if key.endswith(":" + field_name)
                ]
                require(
                    bool(canonical) and any(value is expected for value in canonical),
                    lambda key, value, field_name=field_name, expected=expected:
                        key.endswith(":" + field_name) and value is expected,
                    sentence,
                )
            _mechanism_claims(sentence,payload,require,scalar,explicit_verified=bool(explicit_verified))

            house = payload.house_resolution
            house_sentence = _normalize_house_ordinals(sentence)
            derived = re.search(
                r"(?<!\w)H?(\d{1,2})\s*(?:[-–]?(?:й|го|th))?\s*"
                r"(?:(?:радикальн\w*|radical)\s+)?(?:дім|дому|house)?\s*"
                r"(?:від|from)\s*(?:(?:радикальн\w*|radical)\s+)?H?(\d{1,2})(?!\d)"
                r"(?:\s*[-–]?(?:й|го|th))?"
                r"(?:\s+(?:(?:радикальн\w*|radical)\s+)?(?:дім|дому|house))?",
                house_sentence,re.I,
            )
            if derived:
                relative, base = map(int, derived.groups())
                for key, value in (("source", "TURNED" if house.get("source") == "TURNED" else "DERIVED"), ("reference_house", base), ("turned_house_number", relative)):
                    require(house.get(key) == value, scalar(f"HOUSE:{key.upper()}", value), sentence)
            for match in re.finditer(r"\bH(\d{1,2})\b|\b(\d{1,2})\s*[-–]?(?:й|го|th)?\s*(?:радикальн\w*\s+)?(?:дім|дому|house)\b", house_sentence, re.I):
                if derived and derived.start() <= match.start() < derived.end():
                    continue
                number = int(match.group(1) or match.group(2))
                # HORAR_V71 shared physical occupancy is not a role-house claim.
                prefix=house_sentence[:match.start()]
                if re.search(r"\bобидва\s+фізично\s+(?:в|у)\s*$",prefix,re.I):
                    q=(payload.querent or {}).get("planet")
                    t=(payload.quesited or {}).get("planet")
                    graph_id="PARAM:V34:RELATIONSHIP_GRAPH"
                    def physical_graph(k,value):
                        if k!=graph_id or not isinstance(value,dict):return False
                        graph=value.get("value") or {}
                        nodes=graph.get("nodes") or {}
                        return bool(q and t and q!=t and all(
                            (nodes.get(p) or {}).get("physical_house")==number for p in (q,t)))
                    fact=facts.get(graph_id)
                    require(fact is not None and physical_graph(graph_id,fact.value),physical_graph,sentence)
                    continue
                # A parenthesized question-subject gloss precedes its role
                # house and a named significator. Validate both explicitly.
                if re.search(r"\bпредмет\s+питання\s*\([^()]*$",prefix,re.I):
                    suffix=house_sentence[match.end():]
                    named=re.match(r"\s*\)\s*[—–=:]\s*([^;,]+)",suffix,re.I)
                    if named:
                        role_data=payload.quesited or {}
                        expected=role_data.get("radical_house")
                        names=[p for p,pattern in _PLANETS.items() if _has(r"\b(?:"+pattern+r")\b",named.group(1))]
                        require(number==expected,scalar("ROLE:QUESITED:RADICAL_HOUSE",expected),sentence)
                        require(names==[role_data.get("planet")],scalar("ROLE:QUESITED:PLANET",role_data.get("planet")),sentence)
                        continue

                # C55-G6D: bind a house claim to the role local to that
                # house mention, not to the first role anywhere in the sentence.
                #
                # Example:
                #   Saturn (querent) and Jupiter (quesited, 10th house)
                #
                # The 10th-house claim belongs to QUESITED. Searching the whole
                # sentence returns QUERENT first and falsely compares H10 with
                # the querent's radical house.
                role_candidates = []
                for candidate_role, pattern in _ROLES.items():
                    for role_match in re.finditer(pattern, house_sentence, re.I):
                        # Prefer the nearest role whose textual occurrence ends
                        # before the house mention. This matches the canonical
                        # grammar PLANET (ROLE, HOUSE).
                        if role_match.end() <= match.start():
                            distance = match.start() - role_match.end()
                            role_candidates.append(
                                (distance, role_match.start(), candidate_role)
                            )

                role = (
                    min(role_candidates, key=lambda item: (item[0], -item[1]))[2]
                    if role_candidates
                    else None
                )

                if role:
                    role_data = getattr(payload, role.lower()) or {}
                    expected = role_data.get("radical_house")
                    key = f"ROLE:{role}:RADICAL_HOUSE"
                    house_fact_test = scalar(key, expected)

                    # C55-G26F:
                    # Some canonical role assignments do not materialize a
                    # ROLE:*:RADICAL_HOUSE scalar, while ROLE:*:BASIS explicitly
                    # records the radical house from which the significator was
                    # resolved.  Use that role-local canonical evidence only
                    # when the explicit role-house scalar is absent.
                    #
                    # Do NOT fall back to HOUSE:RADICAL_HOUSE here: that fact
                    # describes the resolved quesited house and must not certify
                    # an unrelated querent-house claim.
                    if key not in cited:
                        basis_key = f"ROLE:{role}:BASIS"
                        basis_fact = facts.get(basis_key)
                        basis_value = (
                            basis_fact.value
                            if basis_fact is not None
                            else None
                        )

                        if isinstance(basis_value, str):
                            basis_match = re.search(
                                r"\b(?:resolved\s+)?radical\s+house\s+(\d{1,2})\b",
                                basis_value,
                                re.I,
                            )
                        else:
                            basis_match = None

                        if basis_match:
                            expected = int(basis_match.group(1))
                            key = basis_key
                            house_fact_test = lambda fact_id, value, basis_key=basis_key, expected=expected: (
                                fact_id == basis_key
                                and isinstance(value, str)
                                and re.search(
                                    r"\b(?:resolved\s+)?radical\s+house\s+" + str(expected) + r"\b",
                                    value,
                                    re.I,
                                ) is not None
                            )
                else:
                    expected = house.get(
                        "radical_house",
                        house.get("resolved_house"),
                    )
                    key = (
                        "HOUSE:RADICAL_HOUSE"
                        if "radical_house" in house
                        else "HOUSE:RESOLVED_HOUSE"
                    )
                    house_fact_test = scalar(key, expected)

                require(
                    number == expected,
                    house_fact_test,
                    sentence,
                )
            if _has(r"(?:обрано|використано|selected).*радикальн|радикальн\w*\s+дім", house_sentence) and not derived:
                source = house.get("source")
                require(source == "RADICAL", scalar("HOUSE:SOURCE", source), sentence)

            _validate_timing_request_claim(sentence,payload,require,scalar)

            for system, aliases in (("LILLY", r"Ліллі|Лілли|Lilly"), ("FRAWLEY", r"Фроулі|Frawley")):
                if not (_has(aliases, sentence) and _has(_CERTIFICATION, sentence)):
                    continue
                records = (payload.timing_system_results or {}).get(system.lower(), [])
                positive = not _has(_NEGATION, sentence)
                certified = any(r.get("status") == f"{system}_TIMING_CERTIFIED" for r in records)
                # A negative availability statement is grounded by the explicit
                # no-timing-request status even if no per-system records exist.
                if (not positive and not certified and
                    (payload.timing_answer or {}).get("status")=="TIMING_NOT_REQUESTED" and
                    not any(k.startswith("TIMING:") and k.endswith((":DURATION",":WINDOW")) for k in facts)):
                    require(True, lambda k,v: k=="PARAM:TIMING_STATUS" and
                            isinstance(v,dict) and v.get("value")=="Строк не запитувався", sentence)
                    continue
                require(bool(records) and certified == positive,
                        lambda k, v: k.startswith(f"TIMING_STATUS:{system}:") and k.endswith(":STATUS")
                        and (v == f"{system}_TIMING_CERTIFIED") == positive, sentence)
