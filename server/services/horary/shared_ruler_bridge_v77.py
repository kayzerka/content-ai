"""V77 source-scoped shared-ruler integration for accepted single-target events."""
from collections.abc import Mapping
from horary_engine.shared_ruler_v77 import select,evaluate,VERSION
from .serialization import serialize_structure
import logging
log=logging.getLogger(__name__)
MATTERS={"MONEY","BUSINESS_NET_PROFIT","CAREER","PROPERTY","SHORT_TRAVEL_OR_MESSAGE",
         "LONG_TRAVEL_OR_FOREIGN_LEARNING","FRIEND_OR_ALLY","RELATIONSHIP"}
def d(x):return x if isinstance(x,Mapping) else {}

def build_shared(chart,contract,include,sig):
    c=d(contract)
    if not include or c.get("intent")!="EVENT" or c.get("matter_code") not in MATTERS or c.get("source")!="RECOMPUTED_TYPED_GRAPH":
        return None
    if c.get("status") not in ("BOUND_SINGLE_TARGET","DERIVED_OWNER_SYMBOLIC_ONLY"):return None
    base,target=c["subject_house"],c["matter_house"]
    q=d(d(sig).get("querent" if base==1 else "matter_owner"))
    m=d(d(sig).get("quesited"))
    if (q.get("radical_house"),m.get("radical_house"))!=(base,target) or base==target:return None
    if not q.get("planet") or q["planet"]!=m.get("planet"):return None
    candidate=select(chart,base,target)
    if candidate["primary_pair"]!=[q["planet"],m["planet"]]:return None
    try:
        return serialize_structure(evaluate(chart,base,target))
    except Exception as exc:
        # Keep the canonical chart; expose a real author-calculation failure
        # separately rather than presenting it as an astrological verdict.
        log.exception("V77 alternative route calculation failed")
        return {**candidate,"status":"ALTERNATIVE_CALCULATION_ERROR","reason":type(exc).__name__}

def add_section(r,a):
    row=d(d(a.get("doctrine_comparison")).get("shared_ruler_v77"))
    if not row:return
    if (row.get("version")!=VERSION or row.get("epoch_jd")!=d(a.get("chart")).get("jd_ut")
            or row.get("subject_house")!=r["subject_house"] or row.get("matter_house")!=r["matter_house"]
            or row.get("primary_pair")!=[r["subject_planet"],r["matter_planet"]]):
        raise ValueError("V77 alternative archive identity mismatch")
    r["frawley_shared_ruler"]=dict(row)
    from .universal_bridge_v73 import name
    p=["Початковий управитель обох ролей: "+name(row["primary_pair"][0])+". Канонічна пара і оцінка Ліллі не змінюються."]
    if row.get("selected_pair"):
        method={"NEXT_SIGN_RULER":"управитель наступного знака на куспіді предмета",
                "UNIQUE_SAME_SIGN_CUSP_PLANET":"єдина планета біля куспіда в тому самому знаку"}.get(row.get("method"),"альтернативне правило")
        p.append("Окрема пара Фроулі: "+name(row["selected_pair"][0])+" / "+name(row["selected_pair"][1])+"; "+method+".")
        if row.get("moon_role")=="PRIMARY_QUESITED":p.append("Місяць представляє предмет за правилом альтернативного управителя, а не власника.")
        elif row.get("moon_role")=="QUERENT_ONLY_NOT_THIRD_PARTY_SUBJECT":p.append("Місяць не переноситься на стороннього власника.")
    if row["status"]=="ALTERNATIVE_ROUTE_EVALUATED":
        p.append("Допущених авторських маршрутів: "+str(len(row["admitted_routes"]))+".")
        if row.get("unresolved"):p.append("Невирішені допуски: "+", ".join(row["unresolved"])+".")
        p.append("Підсумок події не встановлено цим правилом: окрема авторська політика для типу питання все ще потрібна.")
    elif row["status"]=="ALTERNATIVE_CALCULATION_ERROR":
        p.append("Технічна помилка авторського розрахунку: "+str(row["reason"])+".")
    else:p.append("Однозначний альтернативний управитель не встановлений; не вибираємо планету за бажаним результатом.")
    r["sections"].append({"title":"Фроулі — альтернативний сигніфікатор при спільному управителі",
         "paragraphs":p,"authority":"SOURCE_SCOPED_HISTORICAL_ROUTE_ONLY"})
