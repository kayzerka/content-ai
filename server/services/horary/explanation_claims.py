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
    "QUESITED": r"квезит\w*|квестит\w*|quesited",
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
                    "NOT_EVALUABLE": r"неможливо\s+(?:оцінити|визначити)|не\s+оцінюван\w*|недостатньо\s+даних|невизначен\w*",
                    "CONDITIONAL": r"умовн\w*",
                    "MIXED": r"змішан\w*",
                    "YES": r"позитивн\w*|[—:=]\s*так\b",
                    "NO": r"негативн\w*|[—:=]\s*ні\b",
                }.items():
                    if _has(words, conditional_text if code == "CONDITIONAL" else sentence):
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
                predicate_role_bindings = {}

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
                    predicate_identity = bool(predicate_planets) and _has(
                        r"^[\s]*(?:[—–=:]|\b(?:є|is|представля\w*|represented\b))",
                        sentence[role_end:next_start],
                    )


                    if predicate_identity:
                        predicate_role_bindings[role] = (
                            predicate_clause,
                            predicate_planets,
                        )


                if predicate_role_bindings:
                    for role, (clause, planets) in predicate_role_bindings.items():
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

            if _has(r"перфекц\w*|досконаліст\w*|perfection", sentence) and _has(_CERTIFICATION, sentence):
                positive = not _has(_NEGATION, sentence)
                status = payload.perfection_of_matter.get("status")
                require(status is not None and positive == (status == "CERTIFIED"),
                        scalar("POM:STATUS", status), sentence)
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
            for mechanism, words in _MECHANISMS.items():
                if not (_has(words, sentence) and _has(_CERTIFICATION, sentence)):
                    continue
                # The explicit assignment above has its own exact semantic
                # check; do not reinterpret ``verified`` as mechanism
                # certification for that same clause.
                if explicit_verified:
                    continue
                pom = payload.perfection_of_matter
                routes = [pom.get("direct")] if mechanism == "DIRECT" else pom.get("translations" if mechanism == "TRANSLATION" else "collections", [])
                routes = [r for r in routes if isinstance(r, dict)]
                positive = not _has(_NEGATION, sentence)
                matching = [r for r in routes if (r.get("status") == "CERTIFIED") == positive]
                # A negative family claim needs every route to be uncertified.
                valid = bool(matching) and (positive or len(matching) == len(routes))
                ids = {f"MECHANISM:{r.get('mechanism_id')}:STATUS": r.get("status") for r in matching}
                require(valid, lambda k, v: k in ids and ids[k] == v, sentence)

            house = payload.house_resolution
            derived = re.search(r"(\d{1,2})\s*(?:-?й|th)?\s*(?:дім|house)?\s*(?:від|from)\s*(?:H)?(\d{1,2})", sentence, re.I)
            if derived:
                relative, base = map(int, derived.groups())
                for key, value in (("source", "TURNED" if house.get("source") == "TURNED" else "DERIVED"), ("reference_house", base), ("turned_house_number", relative)):
                    require(house.get(key) == value, scalar(f"HOUSE:{key.upper()}", value), sentence)
            for match in re.finditer(r"\bH(\d{1,2})\b|\b(\d{1,2})\s*[-–]?(?:й|го|th)?\s*(?:радикальн\w*\s+)?(?:дім|дому|house)\b", sentence, re.I):
                if derived and derived.start() <= match.start() < derived.end():
                    continue
                number = int(match.group(1) or match.group(2))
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
                    for role_match in re.finditer(pattern, sentence, re.I):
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
            if _has(r"(?:обрано|використано|selected).*радикальн|радикальн\w*\s+дім", sentence) and not derived:
                source = house.get("source")
                require(source == "RADICAL", scalar("HOUSE:SOURCE", source), sentence)

            for system, aliases in (("LILLY", r"Ліллі|Лілли|Lilly"), ("FRAWLEY", r"Фроулі|Frawley")):
                if not (_has(aliases, sentence) and _has(_CERTIFICATION, sentence)):
                    continue
                records = (payload.timing_system_results or {}).get(system.lower(), [])
                positive = not _has(_NEGATION, sentence)
                certified = any(r.get("status") == f"{system}_TIMING_CERTIFIED" for r in records)
                require(bool(records) and certified == positive,
                        lambda k, v: k.startswith(f"TIMING_STATUS:{system}:") and k.endswith(":STATUS")
                        and (v == f"{system}_TIMING_CERTIFIED") == positive, sentence)
