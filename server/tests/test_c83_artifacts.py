"""C83 source integrity and event-scope boundaries; no runtime changes."""
import json
from pathlib import Path

DOCS = Path(__file__).resolve().parents[2] / 'docs'
NAMES = '''WAR_SOURCE_PROVENANCE WAR_ROLE_DOCTRINE WAR_EVENT_TAXONOMY
WAR_START_EVENT_DOCTRINE WAR_START_PERFECTION_DOCTRINE
WAR_START_BLOCKER_PRECEDENCE WAR_DIRECTIONALITY_DOCTRINE
WAR_NEGATIVE_JUDGMENT_DOCTRINE WAR_TIMING_DOCTRINE WAR_DEADLINE_DOCTRINE
WAR_END_BOUNDARY C82_REAL_CHART_DOCTRINE_SIMULATION REMAINING_SOURCE_GAPS'''.split()
ALLOWED = {'CERTIFIED', 'PARTIALLY_CERTIFIED', 'SOURCE_CONFLICT',
           'SOURCE_SCOPE_INSUFFICIENT', 'DOCTRINE_UNRESOLVED'}


def read(name):
    return json.loads((DOCS / f'C83.{name}.json').read_text())


def test_all_required_artifacts_and_statuses():
    def check(value):
        if isinstance(value, dict):
            if 'STATUS' in value:
                assert value['STATUS'] in ALLOWED
            for child in value.values():
                check(child)
        elif isinstance(value, list):
            for child in value:
                check(child)
    for name in NAMES:
        data = read(name)
        assert data['PHASE'] == 'SOURCE_RESEARCH_ONLY'
        assert data['RUNTIME_APPROVED'] is False
        check(data)


def test_certification_has_primary_provenance_and_honest_counts():
    registry = read('WAR_SOURCE_PROVENANCE')
    ids = {s['SOURCE_ID'] for s in registry['SOURCES']}
    required = {'SOURCE', 'AUTHOR', 'WORK', 'EDITION', 'PAGE_OR_SECTION',
                'QUOTE_OR_PRECISE_PARAPHRASE', 'RULE_DERIVED', 'CONFIDENCE',
                'SCOPE', 'LIMITATIONS'}
    rules = registry['RULES']
    assert len({r['RULE_ID'] for r in rules}) == len(rules)
    for rule in rules:
        assert rule['SOURCE_ID'] in ids
        assert all(rule.get(k) for k in required)
        assert rule['SOURCE'].startswith('https://')
        assert rule['RUNTIME_APPROVED'] is False
    assert registry['COUNTS']['passage_records'] == len(rules)
    assert registry['COUNTS']['accepted_certified_passage_records'] == sum(
        r['STATUS'] == 'CERTIFIED' for r in rules)


def test_every_source_rule_reference_resolves():
    ids = {r['RULE_ID'] for r in read('WAR_SOURCE_PROVENANCE')['RULES']}
    def visit(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if key in {'SOURCE_RULES', 'REVIEWED_SOURCE_RULES'}:
                    assert set(child) <= ids
                if key == 'SOURCE_RULE':
                    assert child in ids
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)
    for name in NAMES:
        visit(read(name))


def test_no_scope_leak_into_war_start():
    event = read('WAR_START_EVENT_DOCTRINE')
    assert event['MINIMUM_SUFFICIENT_EVIDENCE'] is None
    assert event['DIRECTION_REQUIRED_FOR_NON_DIRECTIONAL_WAR_START'] is False
    for row in event['FEATURE_AUDIT']:
        assert not row['WAR_START_YES_AUTHORIZED']
        assert not row['WAR_START_NO_AUTHORIZED']
    for route in read('WAR_START_PERFECTION_DOCTRINE')['ROUTES']:
        assert not route['ROUTE_CERTIFIED']
        assert route['TERMINAL_POINT'] is None
    neg = read('WAR_NEGATIVE_JUDGMENT_DOCTRINE')
    assert not neg['NEGATIVE_JUDGMENT_CERTIFIED']
    assert all(not r['WAR_START_NO'] for r in neg['NARROW_NEGATIVE_RULES'])


def test_roles_and_event_taxonomy_preserve_distinctions():
    roles = read('WAR_ROLE_DOCTRINE')
    assert roles['H10_H7_STATUS'] == 'SOURCE_SCOPE_INSUFFICIENT'
    assert not roles['COUNTRY_HARDCODES']
    rows = read('WAR_EVENT_TAXONOMY')['EVENTS']
    assert {r['EVENT'] for r in rows} >= {'WAR_START', 'ARMED_CONTACT',
        'WAR_ESCALATION', 'WAR_CONTINUATION', 'WAR_OUTCOME', 'WAR_END', 'TREATY_OR_PEACE'}
    assert read('WAR_END_BOUNDARY')['NO_WAR_START_TO_WAR_END_INVERSION']


def test_event_timing_and_interval_are_separate():
    timing = read('WAR_TIMING_DOCTRINE')
    assert not timing['PROFILES_MERGED']
    assert timing['AUTOMATIC_UNIT_SELECTION'] == 'DOCTRINE_UNRESOLVED'
    mapping = read('WAR_DEADLINE_DOCTRINE')['MAPPING']
    assert mapping['EVENT_NOT_SHOWN'] == 'NO'
    assert mapping['EVENT_SHOWN_AND_CERTIFIED_TIMING_INSIDE'] == 'YES_IN_INTERVAL'
    assert mapping['EVENT_SHOWN_AND_CERTIFIED_TIMING_OUTSIDE'] == 'NO_FOR_INTERVAL_EVENT_SHOWN'
    assert mapping['EVENT_SHOWN_AND_TIMING_UNRESOLVED'] == 'EVENT_SHOWN_TIME_UNRESOLVED'
    assert mapping['EVENT_UNRESOLVED'] == 'CANNOT_DETERMINE'


def test_simulation_matches_c82_identity_without_manufacturing_negative():
    sim = read('C82_REAL_CHART_DOCTRINE_SIMULATION')
    old = json.loads((DOCS / 'C82.WAR_START_REAL_ACCEPTANCE.json').read_text())
    recorded = old['executed_runtime']['canonical_principals']
    for role in ('querent', 'quesited'):
        assert sim['EVIDENCE']['significators'][role]['planet'] == recorded[role]['planet']
        assert sim['EVIDENCE']['significators'][role]['radical_house'] == recorded[role]['radical_house']
    assert sim['EVIDENCE']['perfection_summary']['verified_count'] == 0
    assert sim['EVIDENCE']['moon_void_of_course']['is_void_of_course'] is True
    assert sim['SIMULATED_JUDGMENT'] == 'CANNOT_DETERMINE'
    assert sim['EVENT_STATUS'] == 'EVENT_UNRESOLVED'
    assert not sim['TIMING_ELIGIBILITY']
    assert sim['PREDICTED_EVENT_DATE'] is None
