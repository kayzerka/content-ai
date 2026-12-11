
"""Historical house-selection provenance, not a medical or lifespan prediction."""
SOURCES = {
    "WILLIAM_LILLY": {
        "work": "Christian Astrology (1647), book II",
        "house_reference": "General directions for judging questions",
        "life_reference": "Eighth-house questions: Of the death of the Querent",
        "url": "https://zodiac.stream/library/lilly/23-to-know-whether-a-thing-demanded-will-be-brought-to-perfection-yea-or/",
        "life_url": "https://zodiac.stream/library/lilly/69-if-the-absent-party-be-alive-or-dead/",
    },
    "JOHN_FRAWLEY": {
        "work": "The Horary Textbook (2005)",
        "house_reference": "House meanings and Turning the chart, pp. 27-28",
        "life_reference": "Sixth and Eighth House Questions, pp. 182-185",
        "url": "https://pdfcoffee.com/john-frawley-the-horary-textbook-3-pdf-free.html",
        "life_url": "https://www.scribd.com/document/994667970/John-Frawley-The-Horary-Textbook-text-3",
        "edition_note": "First-edition text checked via online reproduction; revised edition not verified.",
    },
}

def ruler_house_plan(role):
    """Use only the operator-selected relation, never infer nationality from name/location."""
    if role not in {"RULER","FOREIGN_RULER"}:
        return None
    def turned(base,relative):
        return (base+relative-2)%12+1
    base=6 if role=="FOREIGN_RULER" else 10
    return {
        "lilly":{"subject_house":10,"event_houses":[turned(10,8)],
                 "rule_id":"LILLY_BOOK_II_KING_TURNED_HOUSES",
                 "source":SOURCES["WILLIAM_LILLY"]},
        "frawley":{"subject_house":base,"event_houses":list(dict.fromkeys([turned(base,8),8])),
                   "rule_id":"FRAWLEY_2005_RULER_AND_BOTH_EIGHTH_HOUSES",
                   "source":SOURCES["JOHN_FRAWLEY"]},
        "authority":"HISTORICAL_HOUSE_RULE_ONLY",
        "event_interpretation_allowed":False,
        "prediction_certified":False,
    }

def method_scope(intent):
    # Source chapters distinguish general lifespan questions from questions
    # about a particular danger. Generic occurrence/perfection is not a
    # complete implementation of either historical method.
    return {
        "question_scope":"OPEN_ENDED" if intent in {"WHEN","TIME_UNTIL"} else "NOT_OPEN_ENDED",
        "lilly":"SPECIALIZED_LIFESPAN_CHAPTER_NOT_IMPLEMENTED",
        "frawley":"SPECIALIZED_LIFESPAN_CHAPTER_NOT_IMPLEMENTED",
        "generic_perfection_is_event_judgment":False,
        "event_timing_available":False,
    }
