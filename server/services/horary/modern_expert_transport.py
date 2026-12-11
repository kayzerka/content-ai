"""Modern Expert transport: required comparison rows are server-owned.

The existing V71 clause/evidence validator remains authoritative.
DeepSeek may return the two-field compact contract; no missing facts,
invalid citations, unsupported claims or unknown comparison IDs are repaired.
"""
def generate_modern_checked(previous, provider, prompt, payload, validate, *, catalogue, grounding, sections_for):
    value=grounding(payload)
    if not value or value.get("primary_model")!="MODERN_10":
        return previous(provider,prompt,payload,validate)
    rows=catalogue(payload)
    required=[r["id"] for r in rows if r["required"]]
    if not required:raise ValueError("Modern comparison catalogue empty")
    # VOC STOP is an operator policy, not a provider failure or an adverse
    # event judgment. Return the archived stop statement with no AI call.
    stops=[r for r in value["rows"] if r.get("id")=="MODERN_VOC_STOP"]
    if stops:
        from .comparison_context_v71 import _complex_clauses,V78_FACT_ID
        text=_complex_clauses(value)["MODERN_VOC_STOP"]
        if V78_FACT_ID not in payload.fact_ids:raise ValueError("VOC STOP citation missing")
        return text,[V78_FACT_ID],sections_for(rows,required)
    server_selected=False
    class ServerComparisonProvider:
        model=getattr(provider,"model","configured")
        def generate(self,*,system_prompt,payload):
            nonlocal server_selected
            server_selected=False
            system_prompt += (
                "\nFINAL MODERN TRANSPORT CONTRACT: Return exactly JSON object "
                '{"text":"one allowed primary clause verbatim","cited_fact_ids":["PARAM:V78:CONTEXTUAL_JUDGMENT"]}. '
                "The server, not the model, includes all required comparison rows. "
                "Do not return comparison_ids. Do not invent, paraphrase or combine claims.")
            raw=provider.generate(system_prompt=system_prompt,payload=payload)
            if isinstance(raw,dict) and set(raw)=={"text","cited_fact_ids"}:
                server_selected=True
                return {**raw,"comparison_ids":required.copy()}
            if isinstance(raw,dict) and set(raw)=={"text","cited_fact_ids","comparison_ids"}:
                # Reject invalid explicit selections rather than normalize them.
                sections_for(rows,raw["comparison_ids"])
                return {**raw,"comparison_ids":required.copy()}
            return raw
    text,ids,sections=previous(ServerComparisonProvider(),prompt,payload,validate)
    if server_selected:
        sections=[{**section,"authority":"ARCHIVE_GROUNDED_SERVER"} for section in sections]
    return text,ids,sections
