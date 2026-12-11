"""Compose advisory role-house paths with the canonical engine only.

These are mathematical bindings, not author-specific doctrine or predictions.
"""
from horary_engine.houses import resolve_radical_house, resolve_turned_house

def compose_house_path(base_house, relative_steps):
    steps = tuple(relative_steps)
    if type(base_house) is not int or not 1 <= base_house <= 12:
        raise ValueError("Invalid base house")
    if not steps or len(steps) > 8 or any(type(h) is not int or not 1 <= h <= 12 for h in steps):
        raise ValueError("Invalid relative house path")
    current = resolve_radical_house(base_house).radical_house
    trace = []
    for h in steps:
        result = resolve_turned_house(current, h).radical_house
        trace.append({"base_house":current, "relative_house":h, "radical_house":result})
        current = result
    equivalent = next(h for h in range(1,13)
                      if resolve_turned_house(base_house,h).radical_house == current)
    return {"base_house":base_house, "steps":list(steps), "trace":trace,
            "resulting_radical_house":current, "equivalent_relative_house":equivalent,
            "authority":"ADVISORY_NOT_CERTIFIED"}

def compose_role_paths(base_house, paths):
    """Keep distinct role IDs even if their radical houses coincide."""
    if not isinstance(paths,dict) or not paths or any(not isinstance(k,str) or not k.strip() for k in paths):
        raise ValueError("Role IDs must be explicit")
    return {role:compose_house_path(base_house, steps) for role,steps in paths.items()}
