"""Provider-independent coverage guard for explicit employment and income questions.

Only correct a validated, single-owner career/money graph when the original
wording supplies the missing financial dimension. Existing typed house
registry and mixed-role evaluator remain the calculation authority.
No amount, growth prediction or comparison against an unknown salary is
inferred from a resource condition or receipt contact.
"""
import re
import json

VERSION="EMPLOYMENT_INCOME_COVERAGE_V1"
JOB=re.compile(r"\b(?:робот(?:у|и|а|і|ою)|працевлаштуван\w*|посад\w*|работ(?:у|а|ы|е)|трудоустройств\w*|job|employment|position|arbeit(?:sstelle|splatz)?|stelle)\b",re.I)
ACQUIRE=re.compile(r"\b(?:знайд\w*|знаход\w*|отрима\w*|влашту\w*|працевлашту\w*|найд\w*|получ\w*|устро\w*|find|land|get|secure|finden|bekommen|erhalten)\b",re.I)
PAY=re.compile(r"\b(?:високооплачуван\w*|высокооплачиваем\w*|(?:добре|краще|високо)\s+оплачуван\w*|хорошо\s+оплачиваем\w*|зарплат\w*|заробітн\w*\s+плат\w*|оплат\w*\s+прац\w*|оплат\w*\s+труд\w*|salary|wages?|well[- ]paid|high[- ]paying|higher[- ]paid|higher[- ]paying|better[- ]paid|better[- ]paying|pay\s+level|gehalt|lohn|gut\s+bezahlt\w*|hochbezahlt\w*)\b",re.I)
INCOME=re.compile(r"\b(?:доход\w*|дохід\w*|заробітк\w*|заробіток|заробля\w*|заработ\w*|income|earnings?|earn|einkommen|verdienst|verdien\w*)\b",re.I)
GROWTH=re.compile(r"\b(?:збільш\w*|зрост\w*|вирост\w*|підвищ\w*|більш\w*|вищ\w*|увелич\w*|возраст\w*|выраст\w*|повыс\w*|больше|выше|increas\w*|grow\w*|higher|more|rise|steig\w*|erhöh\w*|mehr|höher\w*)\b",re.I)
EXCLUDED=re.compile(r"\b(?:борг\w*|заборг\w*|задолж\w*|невиплачен\w*|невыплачен\w*|arrears|unpaid|outstanding|ausstehend\w*|кредит\w*|позик\w*|спадщин\w*|долг\w*|кредит\w*|прибуток\s+(?:бізнесу|підприємства)|чистий\s+прибуток|debt|loan|inheritance|net\s+profit|schulden|kredit|erbschaft|unternehmensgewinn)\b",re.I)
COMPARISON=re.compile(r"\b(?:чи\s+варто|чи\s+краще|який\s+з|яка\s+з|або|стоит\s+ли|или|which|whether\s+to|should|or|oder|lohnt\s+sich)\b",re.I)

def dimensions(question):
    q=" ".join(question.casefold().split())
    if EXCLUDED.search(q) or COMPARISON.search(q):return None
    # Receipt verbs alone do not turn salary payment at an existing job
    # into job acquisition. Only explicit search/acquisition phrasing.
    finding=re.search(r"\b(?:знайд\w*|знаход\w*|влашту\w*|працевлашту\w*|найд\w*|устро\w*|find|land|secure|finden)\b",q,re.I)
    obtaining=re.search(r"\b(?:отрима\w*|получ\w*|get|bekommen|erhalten)\s+(?:(?:\w+[- ]?){0,3})?(?:роботу|посаду|работу|должность|job|position|stelle|arbeit)\b",q,re.I)
    job=bool(JOB.search(q) and (finding or obtaining))
    pay=bool(PAY.search(q))
    income=bool(INCOME.search(q))
    growth=bool(GROWTH.search(q) and (income or pay))
    if job and (pay or growth):
        return {"employment":True,"salary":pay,"income":income,"growth":growth}
    # A payment/receipt of an existing salary is not its level or growth.
    if not job and (growth or (pay and not ACQUIRE.search(q))):
        return {"employment":False,"salary":pay,"income":income,"growth":growth}
    return None

def _simple_owned_graph(graph,request):
    if (graph.ambiguity or graph.matter_code not in {"CAREER","MONEY"}
        or graph.question_intent not in {"EVENT","QUALITY","STATE"}
        or graph.event_kind in {"TRANSFER","SEND","SELL"}
        or graph.advisory_house_path is not None or graph.advisory_matter_house is not None
        or graph.complex_logic is not None or graph.complex_clauses is not None
        or graph.complex_order is not None or graph.complex_axis is not None):
        return None
    if graph.subject_scope=="SELF":
        if request.subject_mode!="SELF" or graph.subject_relationship is not None:return None
    elif graph.subject_scope in {"RELATED_PERSON","UNRELATED_PERSON"}:
        form=request.subject_perspective
        if not (request.subject_mode=="OTHER_PERSON" and form and form.accepted and form.explicit
            and form.subject_base_house and form.subject_name and
            form.subject_name.casefold().strip()==graph.subject_label.casefold().strip()
            and form.relationship==graph.subject_relationship):return None
    else:return None
    if not graph.entities and not graph.relations and not graph.knowledge_path:
        # A provider may omit redundant leaf entities for a direct matter.
        # The already verified person identity still supplies the root.
        return {"entity_id":"root","label":graph.subject_label,"kind":"PERSON","role":"SUBJECT"}
    roots=[x for x in graph.entities if x.kind=="PERSON" and x.role.upper()=="SUBJECT"]
    if len(roots)!=1 or roots[0].label.casefold().strip()!=graph.subject_label.casefold().strip():return None
    root=roots[0]
    leaves=[x for x in graph.entities if x.role.upper()=="MATTER" and x.kind!="PERSON"]
    if not 1<=len(leaves)<=2 or len(graph.entities)!=1+len(leaves):return None
    expected={(root.entity_id,x.entity_id) for x in leaves}
    links={(x.source_id,x.target_id) for x in graph.relations if x.relation.upper()=="HAS_MATTER"}
    if links!=expected or len(graph.relations)!=len(expected):return None
    steps=graph.knowledge_path or []
    if steps and (len(steps)!=len(expected) or {(x.owner_id,x.target_id) for x in steps}!=expected
        or any(x.topic not in {"CAREER_OFFICE","OWN_RESOURCES"} for x in steps)):return None
    return root.model_dump(mode="json")

def normalize(graph,request):
    scope=dimensions(request.question)
    if scope is None:return graph
    root=_simple_owned_graph(graph,request)
    if root is None:return graph
    if scope["employment"] and graph.question_intent!="EVENT":return graph
    if not scope["employment"] and graph.event_kind=="RECEIVE" and not scope["growth"]:return graph
    # Retain exact question, explicit subject and all existing time qualifiers.
    # Income growth is a requested comparison to current earnings, not a
    # certified RECEIPT event. Use QUALITY for its symbolic resource context.
    label=("Рівень оплати праці та збільшення особистого доходу" if scope["salary"] and scope["growth"] else
        "Збільшення особистого доходу" if scope["growth"] else
        "Рівень оплати праці" if scope["salary"] else "Особистий дохід")
    raw=graph.model_dump(mode="json")
    qualifier=VERSION+":" + ("EMPLOYMENT_AND_INCOME" if scope["employment"] else "INCOME_CONTEXT")
    qualifiers=list(dict.fromkeys([*raw["qualifiers"],qualifier,
        "INCOME_GROWTH_REQUESTED_NOT_CERTIFIED" if scope["growth"] else "PAY_LEVEL_NOT_AMOUNT",
        "FINANCIAL_QUALITY_NOT_RECEIPT_OR_SALARY_FORECAST"]))
    if len(qualifiers)>24:return graph
    if not scope["employment"] and graph.question_intent=="EVENT":
        qualifiers.append("REQUESTED_INTENT:EVENT")
    if len(qualifiers)>24:return graph
    raw["qualifiers"]=qualifiers
    raw["decision_criterion"]=("Зростання доходу відносно теперішнього рівня; окреме порівняння суми не сертифіковане."
        if scope["growth"] else "Рівень оплати; конкретна сума не визначається.")
    # Use distinct IDs and existing typed edges. No numerical house from AI.
    leaves=[]
    if scope["employment"]:leaves.append(("employment","Працевлаштування","CAREER_OFFICE","EVENT","OCCUR"))
    leaves.append(("personal_income",label,"OWN_RESOURCES","QUALITY","STATE"))
    root_id=root["entity_id"]
    if root_id in {x[0] for x in leaves}:return graph
    raw.update(entities=[root]+[
            {"entity_id":i,"label":name,"kind":"OTHER","role":"MATTER"} for i,name,*_ in leaves],
        relations=[{"source_id":root_id,"target_id":i,"relation":"HAS_MATTER"} for i,*_ in leaves],
        knowledge_path=[{"topic":topic,"owner_id":root_id,"target_id":i} for i,_,topic,*_ in leaves])
    if scope["employment"]:
        raw.update(matter_code="CAREER",matter_description="Працевлаштування та "+label.lower(),
            question_intent="OTHER",event_kind="OCCUR",complex_logic="INDEPENDENT",
            complex_clauses=[{"target_id":i,"intent":intent,"event_kind":event} for i,_,_,intent,event in leaves])
    else:
        raw.update(matter_code="MONEY",matter_description=label,question_intent="QUALITY",event_kind="STATE")
    return type(graph).model_validate_json(json.dumps(raw,ensure_ascii=False))
