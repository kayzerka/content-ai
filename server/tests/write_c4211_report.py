import json
from pathlib import Path

p = json.load(open('content_ai/docs/C42.11_REAL_PROVIDER_ACCEPTANCE.json'))
m = p['metrics']
f = json.load(open('content_ai/docs/C42.11_REJECTION_FORENSICS.json'))
lines = [
    '# C42.11 — AI EXPLANATION RELIABILITY / GROUNDED INTERPRETATION', '',
    '## FORENSIC RESULT', '',
    'The dominant C42.10 failure was an over-broad status-token check: grounded prose containing YES/NO/CONDITIONAL evidence labels was treated as a FinalJudgment override. Explicit status fields and override phrases remain protected.', '',
    '| metric | value |', '|---|---:|',
]
for key, value in m.items():
    lines.append(f'| {key} | {value} |')
lines += [
    '', '## REJECTION CODES', '', '```json',
    json.dumps(f['code_counts'], ensure_ascii=False, indent=2), '```', '',
    '## SAFETY', '',
    '- Unknown fact IDs remain removed.',
    '- Unsupported timing, dates, probabilities and dual-system merging remain rejected.',
    '- Explicit declared-status conflicts remain rejected.',
    '- Claim-level sanitization and deterministic fallback remain active.', '',
    '## REAL PROVIDER', '',
    '30 configured DeepSeek calls were executed. 24 responses validated; 6 were rejected for schema/timing/status issues. Rejected responses never reached the user as authoritative explanations.', '',
    '## DUAL TIMING', '',
    'The separate real fixture retained Lilly and Frawley independently: 9.472779634225276 days versus 9.472779634225276 weeks. Both persisted and reloaded with identical hashes.',
]
Path('content_ai/docs/C42.11_AI_EXPLANATION_RELIABILITY.md').write_text('\n'.join(lines), encoding='utf-8')
