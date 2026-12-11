"""Read-only MODERN_10 affetics for the exact existing preview epoch.

Do not modify the seven-planet legacy chart, traditional doctrine, or
judgment. All unknown modern dignity families remain unknown.
"""
from math import isfinite

def collect_modern_affetics(chart, event):
    try:
        from horary_engine.doctrine_profiles import MODERN_10, get_doctrine_profile
        from horary_engine.dual_chart import build_dual_chart
        from horary_engine.modern_primary_context import domicile_context
        from horary_engine.modern_doctrine_rules import EXALT
        from horary_engine.significator_condition import chart_sect  # HORAR_NATIVE_SECT_V4
        profile = get_doctrine_profile(MODERN_10)
        if len(profile.planets) != 10:
            raise ValueError("MODERN_AFFETICS_PROFILE_NOT_TEN")
        if set(chart.planets) == set(profile.planets):
            modern = chart
        else:
            # Use the Engine's own dual-chart constructor, not a second
            # hand-written ephemeris or a different zodiac/epoch.
            modern = build_dual_chart(event.utc_datetime, event.latitude,
                                      event.longitude)[MODERN_10]
            if (modern.jd_ut != chart.jd_ut or tuple(modern.cusps) != tuple(chart.cusps)
                    or modern.asc != chart.asc or modern.mc != chart.mc
                    or any(modern.planets.get(p) != x for p, x in chart.planets.items())):
                raise ValueError("MODERN_AFFETICS_PREVIEW_GEOMETRY_MISMATCH")
        conditions = domicile_context(modern)
        if set(conditions) != set(profile.planets):
            raise ValueError("MODERN_AFFETICS_CONDITIONS_NOT_TEN")
        rows = {}
        for planet in profile.planets:
            p = modern.planets[planet]
            c = conditions[planet]
            if not all(isfinite(x) for x in (p.longitude, p.speed_longitude)):
                raise ValueError("MODERN_AFFETICS_NONFINITE")
            rows[planet] = {
                "planet": planet, "longitude": p.longitude,
                "speed_longitude": p.speed_longitude,
                "sign": c["sign"], "occupied_house": c["occupied_house"],
                "house_class": c["house_class"], "motion": c["motion"],
                "dignity_context": c["dignity_context"],
                "dispositor": c["dispositor"],
                "solar_distance_deg": c.get("solar_distance_deg"),
                "combustion_within_8_5_deg": c.get("combustion_within_8_5_deg"),
            }
        return {"model": MODERN_10, "status": "READY", "jd_ut": modern.jd_ut,
                "cusps": list(modern.cusps), "rows": rows,
                "sect": chart_sect(modern),
                "point_variants": collect_point_variants(modern),
                "domicile_rulers": dict(profile.domicile_rulers),
                "exaltation_rulers": {sign: planet for planet, sign in EXALT.items()},
                "authority": "MODERN_REFERENCE_CONDITIONS_NOT_FULL_NUMERICAL_AFFETICS"}
    except Exception as exc:
        # Keep the independent seven-planet legacy preview functioning.
        # The new panel will display the actual reason, never seven as ten.
        return {"model": "MODERN_10", "status": "UNAVAILABLE",
                "reason": type(exc).__name__ + ": " + str(exc)[:240]}


def collect_point_variants(chart):
    """Chart-epoch display-only coordinates; no change to doctrine."""
    import swisseph as swe
    from horary_engine.ephemeris_runtime import configure_ephemeris, validate_ephemeris_flags
    result = {"epoch_jd": chart.jd_ut, "nodes": {}, "lilith": {},
              "authority": "DISPLAY_ONLY_NO_JUDGMENT"}
    try:
        configure_ephemeris()
    except Exception as exc:
        result["error"] = type(exc).__name__ + ": " + str(exc)[:240]
        return result
    for family, variant, body in (
        ("nodes", "MEAN", swe.MEAN_NODE),
        ("nodes", "TRUE", swe.TRUE_NODE),
        ("lilith", "MEAN", swe.MEAN_APOG),
        ("lilith", "OSCULATING", swe.OSCU_APOG),
    ):
        try:
            values, flags = swe.calc_ut(chart.jd_ut, body, swe.FLG_SWIEPH | swe.FLG_SPEED)
            validate_ephemeris_flags(family + "_" + variant, flags)
            if not (isfinite(values[0]) and isfinite(values[3])):
                raise ValueError("Nonfinite point coordinates")
            result[family][variant] = {
                "longitude": values[0] % 360, "speed_longitude": values[3],
                "source": "SWISS_EPHEMERIS", "status": "READY",
                "ephemeris_flags": int(flags),
            }
        except Exception as exc:
            result[family][variant] = {
                "status": "UNAVAILABLE",
                "reason": type(exc).__name__ + ": " + str(exc)[:240],
            }
    return result


# HORAR_NATIVE_AFFETICS_V5
# Transport the engine's actual degree rulers and conditions; no weighted scale.
_collect_modern_affetics_before_v5 = collect_modern_affetics

def collect_modern_affetics(chart, event):
    result = _collect_modern_affetics_before_v5(chart, event)
    if result.get("status") != "READY":
        return result
    from horary_engine.doctrine_profiles import MODERN_10, get_doctrine_profile
    from horary_engine.modern_doctrine_rules import EXALT, opposite
    from horary_engine.dignities import triplicity_rulers, term_ruler, face_ruler
    from horary_engine.zodiac import SIGNS
    profile = get_doctrine_profile(MODERN_10)
    ex = {s:p for p,s in EXALT.items()}
    sect = result.get("sect")
    def native(lon):
        s = SIGNS[int(lon // 30)]
        degree = lon % 30
        return {"longitude":lon, "rulers":{
            "domicile":profile.ruler_of(s),
            "exaltation":ex.get(s),
            "triplicity":triplicity_rulers(s).get(sect) if sect in ("DAY","NIGHT") else None,
            "term":term_ruler(s,degree),
            "face":face_ruler(s,degree),
            "detriment":profile.ruler_of(opposite(s)),
            "fall":ex.get(opposite(s)),
        }, "almuten":None,
        "ruler_sources":{"domicile":"MODERN_10","detriment":"MODERN_10",
          "exaltation":"modern_doctrine_rules.EXALT","fall":"modern_doctrine_rules.EXALT",
          "triplicity":"dignities.triplicity_rulers","term":"dignities.term_ruler",
          "face":"dignities.face_ruler"}}
    for row in result["rows"].values():
        row["native_affetics"] = native(row["longitude"])
    points = {}
    for family, variants in result.get("point_variants",{}).items():
        if family not in ("nodes","lilith"):continue
        for variant, v in variants.items():
            if v.get("status") != "READY":continue
            lon = v["longitude"]
            if family == "nodes":
                points["NORTH_NODE_"+variant] = native(lon)
                points["SOUTH_NODE_"+variant] = native((lon+180)%360)
            else:points["LILITH_"+variant] = native(lon)
    for name,i in (("ASC",0),("IC",3),("DSC",6),("MC",9)):
        points[name] = native(result["cusps"][i])
    result["native_point_affetics"] = points
    return result


# HORAR_AFFETICS_V6_TRANSPORT
_collect_affetics_v5 = collect_modern_affetics
def collect_modern_affetics(chart,event):
    result=_collect_affetics_v5(chart,event)
    if result.get("status")!="READY":return result
    from horary_engine.modern_affetics_v6 import degree_affetics,point_affetics
    sect=result.get("sect")
    for p,row in result["rows"].items():
        row["native_affetics"]=degree_affetics(row["longitude"],sect,p)
    variants={**result.get("point_variants",{}),"sect":sect}
    result["native_point_affetics"]=point_affetics(result["cusps"],variants)
    result["affetics_version"]="MODERN_10_AFFETICS_V6"
    # The existing helper already validates dual-chart identity. Verify
    # every common native body again against the actual input chart.
    from horary_engine.dual_chart import build_dual_chart
    from horary_engine.doctrine_profiles import MODERN_10
    from math import isclose
    native=chart if set(chart.planets)==set(result["rows"]) else build_dual_chart(event.utc_datetime,event.latitude,event.longitude)[MODERN_10]
    if (native.jd_ut!=chart.jd_ut or native.jd_ut!=result["jd_ut"]
            or tuple(native.cusps)!=tuple(chart.cusps) or tuple(native.cusps)!=tuple(result["cusps"])
            or set(native.planets)!=set(result["rows"])
            or any(native.planets.get(p)!=v for p,v in chart.planets.items())):
        raise ValueError("V6 R2 native binding geometry mismatch")
    rows={}
    for p,v in native.planets.items():
        row=result["rows"][p]
        if (abs((v.longitude-row["longitude"]+180)%360-180)>1e-7
                or not isclose(v.speed_longitude,row["speed_longitude"],rel_tol=0,abs_tol=1e-7)):
            raise ValueError("V6 R2 native binding planet mismatch "+p)
        rows[p]={"planet":p,"longitude":v.longitude,"speed_longitude":v.speed_longitude}
    result["native_chart_binding"]={"version":"MODERN_10_LIVE_BINDING_V6_R2","model":MODERN_10,
        "jd_ut":native.jd_ut,"cusps":list(native.cusps),"rows":rows}
    return result
