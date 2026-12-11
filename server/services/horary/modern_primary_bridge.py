"""Bind the native modern branch to the existing V78 archive boundary.

No new chart calculation: V31 already provides the ten-planet view. Share
one chronology across all house systems and question branches. Historical
archives are never modified. The legacy terminal output is not modern.
"""
from dataclasses import replace
from math import isfinite
import logging
from horary_engine.chart import PlanetPosition
from horary_engine.doctrine_profiles import MODERN_10, get_doctrine_profile
from horary_engine.dual_aspect_evidence import doctrine_contact_inventory, evaluate_modern_primary
from horary_engine.universal_symbolic_v73 import restore_chart

PROFILE=get_doctrine_profile(MODERN_10)


def chart_views(a):
    traditional=restore_chart(a['chart'])
    profiles=a['doctrine_comparison']['profile_evidence_v31']['systems']
    views={};primary=None
    for system in ('REGIOMONTANUS','PLACIDUS','WHOLE_SIGN'):
        if system not in profiles:continue
        row=profiles[system];facts=row['planet_facts'];positions={}
        if set(facts)!=set(PROFILE.planets):raise ValueError('MODERN_PLANET_SCOPE')
        for p,f in facts.items():
            if f['planet']!=p or f['doctrine_id']!=MODERN_10 or f['jd_ut']!=traditional.jd_ut:
                raise ValueError('MODERN_PLANET_IDENTITY')
            values=[f[k] for k in ('longitude','latitude','distance','speed_longitude')]
            if not all(isfinite(x) for x in values) or not 0<=values[0]<360 or values[2]<=0:
                raise ValueError('MODERN_PLANET_COORDINATES')
            positions[p]=PlanetPosition(p,*values)
            if p in traditional.planets and positions[p]!=traditional.planets[p]:raise ValueError('MODERN_COMMON_ASTRONOMY')
        cusps=tuple(row['cusps'])
        if len(cusps)!=12 or not all(isfinite(x) and 0<=x<360 for x in cusps):raise ValueError('MODERN_CUSPS')
        ch=replace(traditional,planets=positions,cusps=cusps,asc=row['asc'],mc=row['mc'])
        if system=='REGIOMONTANUS':
            if (ch.cusps,ch.asc,ch.mc)!=(traditional.cusps,traditional.asc,traditional.mc):raise ValueError('MODERN_PRIMARY_CUSPS')
            primary=ch
        elif primary is None or primary.planets!=ch.planets:raise ValueError('MODERN_SYSTEM_ASTRONOMY')
        views[system]=ch
    if primary is None:raise ValueError('MODERN_PRIMARY_CHART_MISSING')
    return views


def _modern_event_state(m):
    # A difficult aspect is not evidence that the event is blocked.
    return {"SUPPORTING":"SUPPORT","CONDITIONAL":"CONDITIONAL",
            "CONFLICTING":"CONFLICT"}.get(m.get("symbolic_testimony"),"UNRESOLVED")


def synthesize(rows,plan,epoch):
    """Use the existing graph reducer for *contact testimony*, not outcomes.
    Geometry-only indirect routes never become admitted terminal testimony.
    """
    from .complex_synthesis_v78 import aggregate_event,compare_options
    from horary_engine.modern_primary_context import pair_reception
    branches=plan["branches"]
    if set(rows)!={b["id"] for b in branches}:raise ValueError("MODERN_SYNTHESIS_ROLE_SCOPE")
    event=[];options=[]
    for b in branches:
        m=rows[b["id"]];a,p=m["binding"]["pair"];x=m["conditions"][p]
        if m["intent"]=="EVENT":
            contacts=[{"route_id":"DIRECT","contact_ids":[v["event"]["event_id"]],"completion_jd":v["jd_ut"]}
                      for v in m["direct"] if v["testimony"] in ("SUPPORT","CONDITIONAL") and not v["intervening_context"]]
            event.append({"id":b["id"],"model":{**m,"pair":[a,p]},"contacts":contacts})
        else:
            # Essential dignity and reception ranking are not established in
            # this modern profile. Keep the known motion/house dimensions.
            options.append({"id":b["id"],"planet":p,"essential_band":"UNAVAILABLE",
                "positive_families":[],"negative_families":[],"unevaluated_families":x["unevaluated_dignities"],
                "house_class":x["house_class"],"occupied_house":x["occupied_house"],"motion":x["motion"],
                "owner_reception":m["reception"],"dispositor":x["dispositor"],"own_domicile":x["own_domicile"]})
    out={"authority":"SOURCE_BOUNDED_CONTACT_AND_CONDITION_EVIDENCE","event":None,"comparison":None,
         "influence":None,"terminal_authority":False,"judgment":None,"real_event_date":None}
    if event:
        # Mixed intents cannot establish a combined event for the whole graph.
        logic=plan["logic"] if len(event)==len(branches) else "INDEPENDENT"
        order=plan["order"] if logic in ("SEQUENCE","DEPENDENCY") else []
        out["event"]=aggregate_event(event,logic,order,epoch,state_resolver=_modern_event_state)
        out["event"]["authority"]="CONTACT_TESTIMONY_ONLY_NOT_TERMINAL"
    if len(options)>=2:
        byid={x["id"]:x for x in options}
        if plan.get("intent")=="COMPARISON":
            axis=plan.get("axis")
            # Do not silently substitute geometric position for a different criterion.
            selected=compare_options(options,axis,"MODERN_10") if axis in ("GEOMETRIC_POSITION","MOTION") else None
            out["comparison"]={"axis":axis,"selected":selected,"values":options,
                "status":"DESCRIPTIVE_AXIS_ONLY" if selected else "DOCTRINE_UNRESOLVED","real_world_winner":None}
            from horary_engine.modern_point_timing import compare_shared_employee_cusps
            cusp=compare_shared_employee_cusps(rows,plan)
            if cusp is not None:out["comparison"]["source_cusp_comparison"]=cusp
        if plan.get("intent")=="BENEFIT_HARM" and plan.get("direction"):
            d=plan["direction"];a=byid[d["source_id"]]["planet"];b=byid[d["affected_id"]]["planet"]
            rec=pair_reception(rows[d["source_id"]]["conditions"],a,b)
            out["influence"]={"direction":d,"source_planet":a,"affected_planet":b,"reception":rec,
                "status":"DOMICILE_RELATION_ONLY","causal_direction_certified":False,"real_world_effect":None}
    return out


def build(a,report):
    result={'primary_model':MODERN_10,'legacy_model':'TRADITIONAL_7_LEGACY_ENGINE',
        'alternative_models':['LILLY','FRAWLEY'],'status':'DOCTRINE_UNRESOLVED',
        'terminal_authority':False,'judgment':None,'systems':{}}
    if report.get('complex'):
        if report.get('status')!='COMPLEX_SYMBOLIC_ASSESSED':return result
        branches=[dict(id=b['id'],owner=b['subject_house'],matter=b['matter_house'],intent=b['intent'],bound=True,matter_code=b.get('matter_code'),proposition=b.get('proposition'))
                  for b in report['plan']['branches']]
    elif report.get('status')=='EVALUATED_WITH_EXPLICIT_SCOPE':
        branches=[dict(id='PRIMARY',owner=report['owner'],matter=report['target'],intent=report['intent'],
                       bound=report['binding']=='VERIFIED',matter_code=report.get('matter'),proposition=report.get('proposition'))]
    else:return result
    views=chart_views(a)
    # HORAR_ARCHIVE_LILITH_V1
    from .modern_lilith_context_v1 import snapshot as lilith_snapshot
    lilith=lilith_snapshot(views['REGIOMONTANUS'].jd_ut)
    if set(views)!=set(report['systems']):raise ValueError('MODERN_HOUSE_SYSTEM_SCOPE')
    # Medical/mortality branches remain descriptive, not event testimony.
    if str(report.get('scope','')).startswith('MEDICAL_'):
        branches=[{**b,'intent':'STATE'} for b in branches]
    needs_events=any(b['bound'] and b['intent']=='EVENT' for b in branches)
    data=doctrine_contact_inventory(MODERN_10,views['REGIOMONTANUS']) if needs_events else None
    # HORAR_MODERN_VOC_STOP_V1
    from .modern_voc_gate import safe_chart_gate
    result['consultation_gate']=safe_chart_gate(views['REGIOMONTANUS'],data)
    if not needs_events and views['REGIOMONTANUS'].latitude is not None and views['REGIOMONTANUS'].longitude is not None:
        from horary_engine.modern_point_timing import node_snapshot
        try:data={'chart_nodes':node_snapshot(views['REGIOMONTANUS'])}
        except (RuntimeError,ValueError) as exc:data={'chart_nodes_error':str(exc)}
    for name,ch in views.items():
        rows={}
        for b in branches:
            # Proposition and actual role composition must agree; never infer
            # direction from the sign of an aspect or from wording alone.
            relative=(b['matter']-b['owner'])%12+1
            key=(b.get('matter_code'),b.get('proposition'),relative)
            scope={('CAREER','SUCCESS_OF_ACTION',10):'CAREER_APPOINTMENT',
                   ('PROPERTY','ACQUISITION',4):'PROPERTY_ACQUISITION',
                   ('RELATIONSHIP','RELATIONSHIP_UNION',7):'RELATIONSHIP_UNION',
                   ('PARTNER','RELATIONSHIP_UNION',7):'RELATIONSHIP_UNION'}.get(key)
            if key==('OWNED_MOVABLE','RECOVERY',2) and (b['owner'],b['matter'])==(1,2):scope='LOST_PROPERTY_RECOVERY' 
            # MODERN_RELATIONSHIP_CLIENT_V1
            from . import modern_relationship_client_v1 as relationship_client
            event_context=relationship_client.context(a,report,b)
            scope=relationship_client.native_scope(scope,event_context)
            rows[b['id']]=evaluate_modern_primary(ch,b['owner'],b['matter'],bound=b['bound'],intent=b['intent'],shared_inventory=data,scope=scope)
            if event_context:rows[b['id']]['relationship_event_context']=event_context
            branch=rows[b['id']]
            # One chart epoch, identical longitudes for all geometries.
            point_context=dict(branch.get('point_context') or {})
            point_context['lilith']=lilith
            branch['point_context']=point_context
            consultation=branch.get('consultation_judgment')
            if consultation is not None:
                branch['strict_audit_judgment']=branch.get('judgment')
                branch['judgment']=consultation
        result['systems'][name]=rows
    if report.get('complex') and 'logic' in report['plan']:
        result['synthesis']={name:synthesize(rows,report['plan'],views[name].jd_ut)
                             for name,rows in result['systems'].items()}
        from .relocation_comparison_v1 import attach as attach_relocation
        result=attach_relocation(a,result,report['plan'])
    result['status']='MODERN_SOURCE_BOUNDED_EVIDENCE'
    result['combined_judgment']=None
    if not report.get('complex'):
        result['judgment']=result['systems']['REGIOMONTANUS']['PRIMARY'].get('judgment')
        if result['judgment'] is not None:
            result['status']='MODERN_SOURCE_BOUNDED_JUDGMENT'
    # HORAR_MODERN_COMPLEX_ROLE_NETWORK_V1
    if report.get("complex") and "logic" in report["plan"]:
        from horary_engine.modern_complex_role_network import build_network
        network_inventory=data if isinstance(data,dict) and data.get("contract")=="BOUNDED_CHRONOLOGY_V45" else doctrine_contact_inventory(MODERN_10,views["REGIOMONTANUS"])
        result["complex_role_network"]={name:build_network(views[name],report["plan"],rows,network_inventory)
            for name,rows in result["systems"].items()}
    # HORAR_COMPLEX_SYMBOLIC_JUDGMENT_V1
    if "complex_role_network" in result:
        from horary_engine.modern_complex_symbolic_judgment import assess
        result["complex_symbolic_judgments"]={name:assess(network,result["synthesis"][name])
            for name,network in result["complex_role_network"].items()}
    return result


def build_from_analysis(a,request):
    """Modern input comes from the accepted semantic contract, not a legacy verdict."""
    from .contextual_bridge_v78 import select_binding
    from .judgment_readiness_v72 import _semantic_graph
    from horary_engine.contextual_judgment_v78 import SENSITIVE_MATTERS as SENSITIVE
    md=a.get('semantic_metadata') or {};c=md.get('semantic_contract_v75') or {};g=_semantic_graph(a)
    systems={'REGIOMONTANUS':{}}
    if request.include_house_system_comparison:systems.update(PLACIDUS={},WHOLE_SIGN={})
    if c.get('status') in ('COMPLEX_ROLE_GRAPH_SYMBOLIC','COMPLEX_BINDING_UNRESOLVED'):
        accepted=(c.get('status')=='COMPLEX_ROLE_GRAPH_SYMBOLIC' and c.get('source')=='OPERATOR_ACCEPTED_RECOMPUTED_GRAPH')
        if not accepted:return build(a,{'complex':True,'status':'INPUT_UNRESOLVED'})
        plan=c['plan']
        if any(b.get('matter_code') in SENSITIVE and b['intent']=='EVENT' for b in plan['branches']):
            return build(a,{'complex':True,'status':'INPUT_UNRESOLVED'})
        return build(a,{'complex':True,'status':'COMPLEX_SYMBOLIC_ASSESSED','plan':plan,'systems':systems})
    try:owner,target,bound=select_binding(a)
    except ValueError:return build(a,{'status':'INPUT_UNRESOLVED'})
    intent=g.get('question_intent')
    hypothesis=(c.get('status')=='NON_EVENT_SYMBOLIC_ONLY' and c.get('source')=='INTEGRITY_CHECKED_HOUSE_HYPOTHESIS' and intent!='EVENT')
    if intent not in ('EVENT','STATE','QUALITY','ADVISABILITY','BENEFIT_HARM','COMPARISON','OTHER') or not (bound or hypothesis):
        return build(a,{'status':'INPUT_UNRESOLVED'})
    if (a.get('proposition') or {}).get('role_bindings'):
        return build(a,{'status':'INPUT_UNRESOLVED'})
    matter=g.get('matter_code');prop=c.get('proposition') or a.get('proposition_type')
    if c.get('intent')!=intent or (c.get('matter_code') is not None and c['matter_code']!=matter):
        return build(a,{'status':'INPUT_UNRESOLVED'})
    if matter in SENSITIVE and intent=='EVENT':intent='STATE'
    return build(a,{'status':'EVALUATED_WITH_EXPLICIT_SCOPE','owner':owner,'target':target,'binding':'VERIFIED' if bound else 'HYPOTHESIS',
        'intent':intent,'matter':matter,'proposition':prop,'systems':systems})


def _ensure_voc_gate(a,result):
    if 'consultation_gate' not in result:
        from .modern_voc_gate import safe_chart_gate,gate
        try:result['consultation_gate']=safe_chart_gate(chart_views(a)['REGIOMONTANUS'])
        except Exception as exc:result['consultation_gate']=gate('UNKNOWN','MODERN_CHART_UNAVAILABLE',error_type=type(exc).__name__)
    return result


def safe_build_from_analysis(a,request):
    try:return _ensure_voc_gate(a,build_from_analysis(a,request))
    except Exception as exc:
        logging.getLogger(__name__).exception('Independent modern primary evidence unavailable')
        return {'primary_model':MODERN_10,'legacy_model':'TRADITIONAL_7_LEGACY_ENGINE',
            'status':'CALCULATION_ERROR','reason':type(exc).__name__+': '+str(exc)[:200],
            'judgment':None,'terminal_authority':False,'systems':{}}


def safe_build(a,report):
    try:return _ensure_voc_gate(a,build(a,report))
    except Exception as exc:
        logging.getLogger(__name__).exception('Modern primary evidence unavailable')
        return {'primary_model':MODERN_10,'legacy_model':'TRADITIONAL_7_LEGACY_ENGINE',
            'status':'CALCULATION_ERROR','reason':type(exc).__name__+': '+str(exc)[:200],
            'judgment':None,'terminal_authority':False,'systems':{}}



def primary_projection(analysis):
    from horary_engine.doctrine_profiles import project_primary_result
    return project_primary_result(analysis)



def consultation_text(r,j,name):
    a,b=r['binding']['pair']
    verdict={'YES':'Символічні свідчення підтримують здійснення.',
        'NO':'Символічні свідчення проти здійснення.',
        'CONDITIONAL':'Є сприятливі свідчення, але реалізація залежить від контексту.',
        'OBSTRUCTIVE':'Виявлено свідчення перешкод; це не категорична відмова.',
        'CONFLICTING':'Є суперечливі свідчення; однозначне судження не обґрунтоване.',
        'INDETERMINATE':'Напрямок події за наявними свідченнями не визначено.'}
    aspects={'TRINE':'трин','SEXTILE':'секстиль','SQUARE':'квадрат',
             'OPPOSITION':'опозиція','CONJUNCTION':'з’єднання'}
    conditions={'MOTION_REQUIRES_REVIEW':'потребує оцінки рух сигніфікатора',
                'SOLAR_CONDITION_REQUIRES_REVIEW':'потрібно врахувати близькість до Сонця',
                'SIGN_OR_MOTION_CHANGE_BEFORE_CONTACT':'зміна знака або руху до контакту',
                'INTERVENING_CONTACT_NEEDS_CONTEXT':'проміжний контакт потребує оцінки'}
    reasons={'NO_ROLE_RELEVANT_DIRECTIONAL_TESTIMONY':'немає виявленого спрямованого контакту між релевантними ролями',
             'SHARED_RULER_REQUIRES_INDEPENDENT_ROLE_EVIDENCE':'спільний управитель не утворює незалежного контакту двох ролей',
             'RELEVANT_INVENTORY_TRUNCATED':'пошук релевантних контактів неповний',
             'REQUIRED_CONTACT_INVENTORY_UNAVAILABLE':'хронологія контактів недоступна',
             'PRINCIPAL_CONTACT_POLARITY_REQUIRES_CONTEXT':'характер основного контакту потребує оцінки',
             'INDIRECT_GEOMETRY_WITHOUT_ADMITTED_OUTCOME':'непрямий контакт є кандидатом, а не підтвердженим механізмом'}
    parts=[verdict[j['status']], 'Основні сигніфікатори: '+name(a)+' та '+name(b)+'.']
    for bucket,label in (('support','Сприятливі'),('obstacles','Перешкоди')):
        evidence=[]
        for row in j[bucket]:
            bodies=row.get('bodies') or []
            if len(bodies)==2 and all(bodies):
                tier='основний' if row['rule'].startswith('PRIMARY_') else 'додатковий'
                evidence.append(name(bodies[0])+' — '+name(bodies[1])+', '+aspects[row['aspect']]+' ('+tier+')')
        if evidence:parts.append(label+': '+'; '.join(dict.fromkeys(evidence[:4]))+'.')
    if j['reason'] in reasons:parts.append('Підстава: '+reasons[j['reason']]+'.')
    if r['reception'].get('mutual_domicile') is True:parts.append('Є взаємна рецепція за обителлю.')
    cs=list(dict.fromkeys(conditions[x['code']] for x in j['conditions'] if x.get('code') in conditions))
    if cs:parts.append('Умови: '+'; '.join(cs)+'.')
    parts.append('Символічна оцінка за інженерною політикою MODERN_10, не підтверджений прогноз.')
    return ' '.join(parts)


def summary_rows(report):
    modern=report.get('modern_primary')
    if not modern:return []
    consultation_gate=modern.get('consultation_gate') or {}
    if consultation_gate.get('blocked') is True:
        return [{'id':'MODERN_VOC_STOP','title':'Місяць без курсу — STOP',
            'authority':'OPERATOR_CONSULTATION_POLICY','text':consultation_gate['warning']}]
    rows=[{'id':'MODERN_PRIMARY_SCOPE','title':'MODERN_10 — основна модель','authority':'SOURCE_BOUNDED_MODERN_TESTIMONY',
        'text':'Основна модель за конфігурацією — десятипланетна. Старий ENGINE є традиційним, не модерновим. '
        'Повна термінальна доктрина не сертифікована; статус: '+modern['status']+'.'}]
    from .universal_bridge_v73 import name
    labels={b['id']:b['label'] for b in report.get('plan',{}).get('branches',[])}
    directions={'SUPPORTING':'сприятливе контактне свідчення','OBSTRUCTIVE':'несприятливе контактне свідчення',
        'CONDITIONAL':'умовне контактне свідчення','CONTEXT_REQUIRED':'потрібна оцінка контексту контактів',
        'CONFLICTING':'суперечливі контактні свідчення','UNRESOLVED':'контактне судження не визначено'}
    for system,branches in modern.get('systems',{}).items():
        for i,(bid,r) in enumerate(branches.items()):
            a,b=r['binding']['pair'];rec=r['reception'];conditions=r['conditions']
            text='Суб’єкт '+name(a)+' (H'+str(conditions[a]['occupied_house'])+'); предмет '+name(b)+' (H'+str(conditions[b]['occupied_house'])+'). '
            text+='Диспозитори: '+name(conditions[a]['dispositor'])+' / '+name(conditions[b]['dispositor'])+'. '
            text+='Взаємне прийняття за обителлю: '+('так' if rec['mutual_domicile'] is True else 'ні' if rec['mutual_domicile'] is False else 'не визначено')+'. '
            text+='Результат: '+directions[r['symbolic_testimony']]+'. '
            for contact in r['direct']:
                text+=contact['event']['aspect']+' '+format(contact['orb_deg'],'.3f')+'°; '+contact['testimony']+'. '
            indirect=r.get('indirect') or {}
            for route in indirect.get('routes',[]):
                mechanism='Передача' if route['kind'].startswith('TRANSLATION') else 'Збирання'
                text+=mechanism+' світла: '+name(route['third'])+'; '+route['status']+'. Геометричний кандидат, не перфекція. '
            timing=r.get('contact_timing') or {}
            if timing.get('contacts'):
                text+='Астрономічні контакти (днів від карти): '+', '.join(format(t['days_from_chart'],'.4f') for t in timing['contacts'])+'. Символічна одиниця часу не визначена. '
            symbolic=r.get('symbolic_timing_context') or {}
            if symbolic.get('symbolic_quantity') is not None:
                text+='Символічна величина для пошуку речі: '+format(symbolic['symbolic_quantity'],'.4f')+'; '+symbolic['status']+'. Одиницю і дату не підтверджено. '
            lunar=r.get('lunar')
            if lunar is not None:
                last=', '.join(x['event']['aspect']+' '+name(x['event']['body_1'] if x['event']['body_2']=='Moon' else x['event']['body_2']) for x in lunar['last'])
                text+='Останні планетні контакти Місяця до зміни знака: '+(last or 'не виявлено')+'. '
            judgment=r.get('judgment')
            if judgment is not None:
                dispositions={'YES':'підтримано','NO':'несприятливі свідчення','CONDITIONAL':'умовно підтримано',
                    'CONFLICTING':'суперечливі свідчення','INDETERMINATE':'не визначено'}
                dispositions.update(SUPPORTING='сприятливі свідчення',OBSTRUCTIVE='несприятливі свідчення')
                subject='повернення речі' if judgment['scope']=='LOST_PROPERTY_RECOVERY' else 'типізованого предмета'
                text+='Судження в межах правил '+subject+': '+dispositions[judgment['status']]+'. '
                if judgment['status']=='CONDITIONAL':
                    text+='Є сприятливі свідчення, але реалізація залежить від контексту. '
                text+='Підстава: '+judgment['reason']+'. '
                rules=judgment['support']+judgment['obstacles']
                if rules:text+='Правила: '+', '.join(dict.fromkeys(x['rule'] for x in rules))+'. '
                condition_labels={'QUERENT_CHOICE_OR_EFFORT':'вибір або зусилля кверента',
                    'DELAY_AND_THOROUGH_SEARCH':'затримка та ретельний пошук'}
                if judgment['conditions']:
                    text+='Умови: '+', '.join(dict.fromkeys(condition_labels.get(c.get('code'),'потрібна додаткова оцінка') for c in judgment['conditions']))+'. '
                text+='Судження обмежене підтвердженим набором правил. '
            elif r.get('contact_synthesis'):
                v=r['contact_synthesis'];text+='Синтез рольових контактів: '+v['status']+'; '+v['reason']+'. '
            extra=r.get('radicality_context')
            if extra and (extra['early'] or extra['late']):
                text+='Асцендент: '+('ранній' if extra['early'] else 'пізній')+'; за Лавуа це не автоматична відмова. '
            role_data=r.get('co_significator_context',{}).get('roles',{})
            for role,info in role_data.items():
                if info['intercepted_rulers']:
                    text+='Додаткові управителі перехоплених знаків '+role+': '+', '.join(name(p) for p in info['intercepted_rulers'])+'. '
            for p in dict.fromkeys((a,b)):
                dc=conditions[p].get('dignity_context') or {}
                if dc.get('source_disagreement'):
                    text+='Для '+name(p)+' джерела щодо вигнання розходяться. '
                elif dc.get('detriment'):
                    text+=name(p)+': вигнання за модерновою таблицею. '
            if rec.get('symbolic_exchange'):
                text+='Символічний обмін позиціями не змінює астрономічну карту. '
            history=(lunar or {}).get('history') or {}
            if history.get('planetary_void_candidate'):
                past=', '.join(x['event']['aspect']+' '+name(x['event']['body_1'] if x['event']['body_2']=='Moon' else x['event']['body_2']) for x in history['last_past'])
                text+='Майбутнього мажорного планетарного контакту Місяця до виходу зі знака не знайдено; останній минулий: '+(past or 'не встановлено')+'. '
            rt=r.get('role_timing_context') or {}
            if rt.get('candidate_units'):
                text+='Символічна величина за модальністю: '+format(rt['quantity'],'.4f')+'; дні — кандидат, не підтверджена дата. '
            if judgment and judgment.get('priority_exception'):
                text+='Авторський виняток: послідовність сприятливих контактів Місяця до завершальної перешкоди. '
            points=r.get('point_context') or {}
            if points.get('status') in ('BOUNDED_FIXED_POINT_CHRONOLOGY','PARTIAL_FIXED_POINT_CHRONOLOGY'):
                text+='Кути, куспіди та доступні лоти/вузли: окремі контакти з фіксованими координатами карти. '
                if points.get('status')=='PARTIAL_FIXED_POINT_CHRONOLOGY':text+='Хронологія точок часткова; невідомі компоненти не замінено. '
                pt=(judgment or {}).get('point_testimony') or {}
                if pt:text+='Узгодженість вузлових варіантів: '+pt['status']+'. '
            elif points:
                text+='Кути та доступні точки: геометрія карти; повна хронологія точок не перевірена. '
            text+='Джерело: Лавуа; символічна оцінка, не прогноз реальної події.'
            if judgment and judgment.get('source')=='MODERN_CONSULTATION_V1':
                # One concise, grounded consultation clause. Do not let the
                # explanatory model replace it with an older audit verdict.
                text=consultation_text(r,judgment,name)
            rows.append({'id':system+'_MODERN_PRIMARY_'+str(i),'title':system+' · '+labels.get(bid,'предмет')+' · MODERN_10',
                'text':text,'authority':'SOURCE_BOUNDED_MODERN_TESTIMONY'})
            if points.get('status') in ('BOUNDED_FIXED_POINT_CHRONOLOGY','PARTIAL_FIXED_POINT_CHRONOLOGY'):
                parts=[]
                for variant,v in points['lunar_variants'].items():
                    parts.append(variant+': '+(', '.join(x['aspect']+' '+str(x.get('point') or x.get('body')) for x in v['last']) or 'немає'))
                profile=r.get('timing_profile') or {};transit=r.get('transit_timing_context') or {}
                timing_text='Останні контакти за варіантами: '+'; '.join(parts)+'. '
                timing_text+='Модальність: '+str(profile.get('modality_speed'))+'; кутовість: '+str(profile.get('house_speed'))+'. '
                timing_text+='Таблиця 3×3 є історичним довідковим методом, а не формулою Лавуа. '
                domain=profile.get('symbolic_unit_domain') or {}
                if domain.get('units'):timing_text+='Можливі одиниці: '+', '.join(domain['units'])+'; одиницю не обрано. '
                if transit:timing_text+='Перевірка транзитних кандидатів: '+', '.join(x['unit']+' '+x['status'] for x in transit['candidates'])+'. '
                timing_text+='Фіксована точка не є рухомою планетою; дату події не визначено.'
                rows.append({'id':system+'_MODERN_POINT_TIMING_'+str(i),'title':system+' · MODERN_10 · точки й таймінг',
                    'text':timing_text,'authority':'SOURCE_BOUNDED_MODERN_TESTIMONY'})
    for system,synthesis in modern.get('synthesis',{}).items():
        if synthesis['event'] is not None:
            v=synthesis['event'];text='Складене питання: '+v['logic']+'; '+v['status']+'. Контактний порядок: '+v['timing']['status']+'. Не висновок про реальні події.'
        elif synthesis['comparison'] is not None:
            v=synthesis['comparison'];text='Критерій: '+str(v['axis'])+'; '+v['status']+'. Практичний вибір не визначено.'
            cusp=v.get('source_cusp_comparison')
            if cusp:text+=' Окрема авторська оцінка аспектів до куспідів двох кандидатів: '+cusp['status']+'.' 
        elif synthesis['influence'] is not None:
            v=synthesis['influence'];text='Напрямок: '+name(v['source_planet'])+' → '+name(v['affected_planet'])+'. Оцінено зв’язок за обителлю; причинний вплив не встановлено.'
        else:continue
        rows.append({'id':system+'_MODERN_SYNTHESIS','title':system+' · MODERN_10 · синтез',
                     'text':text,'authority':'SOURCE_BOUNDED_MODERN_TESTIMONY'})
    return rows


# MODERN_MANUAL_HOUSE_CONTEXT_V1
_previous_manual_build_from_analysis=build_from_analysis
MANUAL_CONTEXT_VERSION="MODERN_MANUAL_HOUSE_CONTEXT_V1"
def _manual_house_context(a,request):
    """Only explicit validated request roles, never a failed AI graph's owner."""
    from .models import SubjectPerspective
    from horary_engine.houses import resolve_radical_house,resolve_turned_house
    md=getattr(request,"semantic_metadata",None) or {}
    archived=a.get("semantic_metadata") or {}
    contract=archived.get("semantic_contract_v75") or {}
    if getattr(request,"house_selection_source",None) not in ("MANUAL","AI_RECOMMENDED_MODIFIED") or getattr(request,"question",a.get("question"))!=a.get("question"):return None
    if contract.get("status") in ("COMPLEX_ROLE_GRAPH_SYMBOLIC","COMPLEX_BINDING_UNRESOLVED","MEDICAL_SYMBOLIC_ONLY"):return None
    if (a.get("proposition") or {}).get("role_bindings") or (md.get("proposition") or {}).get("role_bindings"):return None
    rec=md.get("house_assistant") or {}
    if any(rec.get(k) for k in ("role_bindings","evidence_role_bindings","supporting_role_bindings")):return None
    g=(rec.get("semantic_graph") or {}).get("graph") or {}
    if g.get("complex_logic") or g.get("complex_clauses") or g.get("complex_axis") or g.get("question_intent")=="COMPARISON":return None
    mode=md.get("subject_mode",request.subject_mode)
    perspective=md.get("questioner_perspective",request.questioner_perspective)
    perspective=getattr(perspective,"value",perspective)
    if perspective not in ("CLIENT_IS_QUERENT","ASTROLOGER_IS_QUERENT"):return None
    raw_form=md.get("subject_perspective") or request.subject_perspective
    form=SubjectPerspective.model_validate(raw_form) if raw_form is not None else None
    if form is not None and form.questioner_perspective!=perspective:return None
    if mode=="SELF":
        if form is not None and (not form.accepted or not form.explicit or form.relationship is not None or form.subject_base_house not in (None,1)):return None
        owner=1
    elif mode=="OTHER_PERSON":
        if form is None or not form.accepted or not form.explicit or not form.subject_name or not form.subject_base_house:return None
        owner=form.subject_base_house
    else:return None
    if request.house.mode=="RADICAL":
        resolved=resolve_radical_house(request.house.radical_house)
    elif request.house.mode=="TURNED":
        resolved=resolve_turned_house(request.house.reference_house,request.house.turned_house_number)
    else:return None
    target=resolved.radical_house
    if target!=(a.get("house_resolution") or {}).get("radical_house"):return None
    if type(owner) is not int or not 1<=owner<=12 or type(target) is not int or not 1<=target<=12:return None
    return {"version":MANUAL_CONTEXT_VERSION,"source":"OPERATOR_SELECTED_HOUSES",
            "subject_house":owner,"matter_house":target,"subject_mode":mode,
            "questioner_perspective":perspective,
            "house_mode":request.house.mode,"selection_source":request.house_selection_source,
            "purpose":"SYMBOLIC_CONDITIONS_AND_PAIR_CONTACTS_ONLY",
            "semantic_intent_verified":False,"event_judgment_authorized":False}

def build_from_analysis(a,request):
    original=_previous_manual_build_from_analysis(a,request)
    # A working accepted graph, a specialist or a complex route is never
    # overwritten. Only unresolved ordinary manual charts use the new path.
    if original.get("systems") or request.house_selection_source not in ("MANUAL","AI_RECOMMENDED_MODIFIED"):return original
    m=_manual_house_context(a,request)
    if m is None:return original
    views=(a.get("doctrine_comparison") or {}).get("profile_evidence_v31",{}).get("systems",{})
    systems={"REGIOMONTANUS":{}}
    if request.include_house_system_comparison:systems.update(PLACIDUS={},WHOLE_SIGN={})
    if set(views)!=set(systems):return {**original,"reason":"MANUAL_HOUSE_PROFILE_GEOMETRY_UNAVAILABLE"}
    # EVENT here requests a contact inventory for the selected pair, not
    # semantic classification of the question. No domain-specific event rule
    # is admitted, and the final adopted judgment is deliberately absent.
    report={"status":"EVALUATED_WITH_EXPLICIT_SCOPE","owner":m["subject_house"],
            "target":m["matter_house"],"binding":"VERIFIED","intent":"EVENT",
            "matter":None,"proposition":None,"systems":systems}
    out=build(a,report)
    for rows in out["systems"].values():
        for branch in rows.values():
            branch["manual_role_context"]=dict(m)
    out.update(status="MODERN_OPERATOR_SELECTED_SYMBOLIC_CONTEXT",judgment=None,
               combined_judgment=None,terminal_authority=False,manual_role_context=m)
    return out


# HORAR_MANUAL_PROFILE_FALLBACK_V1
_build_before_manual_profile_v1 = build_from_analysis

def _sensitive_manual_matter_v1(a, request):
    from horary_engine.contextual_judgment_v78 import SENSITIVE_MATTERS
    codes = set()
    for md in (request.semantic_metadata or {}, a.get("semantic_metadata") or {}):
        rec = md.get("house_assistant") or {}
        graph = (rec.get("semantic_graph") or {}).get("graph") or {}
        for value in (graph.get("matter_code"),
                      (md.get("subject_entity_v2") or {}).get("matter"),
                      (md.get("subject_entity_v2_1") or {}).get("matter"),
                      (md.get("semantic_contract_v75") or {}).get("matter_code")):
            if isinstance(value, str) and value.upper() in SENSITIVE_MATTERS:
                codes.add(value.upper())
    return sorted(codes)

def build_from_analysis(a, request):
    # The manual fallback is a generic EVENT contact search. Do not route a
    # sensitive medical question through it just because geometry is repaired.
    manual = _manual_house_context(a, request)
    sensitive = _sensitive_manual_matter_v1(a, request)
    if manual is not None and sensitive:
        from .modern_voc_gate import safe_chart_gate, gate
        result = {
            "primary_model": "MODERN_10",
            "legacy_model": "TRADITIONAL_7_LEGACY_ENGINE",
            "alternative_models": ["LILLY", "FRAWLEY"],
            "status": "MODERN_MEDICAL_SYMBOLIC_GEOMETRY",
            "reason": "MEDICAL_OR_MORTALITY_NO_EVENT_PREDICTION",
            "terminal_authority": False, "event_prediction_certified": False,
            "judgment": None, "combined_judgment": None, "systems": {},
            "real_event_date": None,
            "diagnostic_role_context": {
                **manual, "matter_codes": sensitive,
                "partner_role": "NOT_BOUND", "timing_authorized": False,
                "purpose": "ASTRONOMICAL_GEOMETRY_ONLY",
            },
            "diagnostic_roles": {},
        }
        try:
            views = chart_views(a)
            profiles = a["doctrine_comparison"]["profile_evidence_v31"]["systems"]
            for system in views:
                rulers = profiles[system]["candidate_house_rulers"]
                owner, target = manual["subject_house"], manual["matter_house"]
                result["diagnostic_roles"][system] = {
                    "subject_house": owner, "subject_planet": rulers[owner-1],
                    "matter_house": target, "matter_planet": rulers[target-1],
                    "authority": "OPERATOR_SELECTED_HOUSES_GEOMETRY_ONLY",
                }
            result["consultation_gate"] = safe_chart_gate(views["REGIOMONTANUS"])
        except Exception as exc:
            result["status"] = "DOCTRINE_UNRESOLVED"
            result["reason"] = "MANUAL_HOUSE_PROFILE_GEOMETRY_UNAVAILABLE"
            result["diagnostic_roles"] = {}
            result["consultation_gate"] = gate("UNKNOWN", "MODERN_CHART_UNAVAILABLE",
                                                error_type=type(exc).__name__)
        return result
    return _build_before_manual_profile_v1(a, request)

# MODERN_RESTRICTED_STATE_EVIDENCE_V2
_before_restricted_state_v2 = build_from_analysis

def build_from_analysis(a, request):
    result = _before_restricted_state_v2(a, request)
    if result.get("status") != "MODERN_MEDICAL_SYMBOLIC_GEOMETRY":
        return result
    context = result.get("diagnostic_role_context") or {}
    owner, target = context.get("subject_house"), context.get("matter_house")
    if type(owner) is not int or type(target) is not int or not (1 <= owner <= 12 and 1 <= target <= 12):
        return result
    # STATE is a native non-event route. Do not bind the named partner or
    # enable an occurrence judgment from manual house selection.
    views = chart_views(a)
    report = {"status":"EVALUATED_WITH_EXPLICIT_SCOPE",
              "owner":owner,"target":target,"binding":"HYPOTHESIS",
              "intent":"STATE","matter":None,"proposition":None,
              "systems":{name:{} for name in views}}
    native = build(a, report)
    systems = native.get("systems") or {}
    if set(systems) != set(views):
        raise ValueError("RESTRICTED_STATE_SYSTEM_COVERAGE")
    for branches in systems.values():
        branch = branches["PRIMARY"]
        if branch.get("judgment") is not None or branch.get("consultation_judgment") is not None or branch.get("intent") != "STATE":
            raise ValueError("RESTRICTED_STATE_EVENT_AUTHORITY")
        if len(branch.get("conditions") or {}) != 10:
            raise ValueError("RESTRICTED_STATE_PLANET_COVERAGE")
        branch["manual_role_context"] = {**context, "purpose":"SYMBOLIC_CONDITIONS_ONLY"}
    return {**result, "systems":systems,
            "diagnostic_role_context":{**context,"purpose":"SYMBOLIC_CONDITIONS_ONLY"},
            "judgment":None,"combined_judgment":None,"real_event_date":None,
            "terminal_authority":False,"event_prediction_certified":False}

# MODERN_MANUAL_EXPORT_V4
_before_manual_export_v4 = build_from_analysis

def _export_manual_v4(result, context):
    # Existing native accepted judgment is authoritative within its original scope.
    if result.get("judgment") is not None or not context:
        return result
    primary = (result.get("systems") or {}).get("REGIOMONTANUS", {}).get("PRIMARY") or {}
    if len(primary.get("conditions") or {}) != 10 or primary.get("intent") != "EVENT":
        return result
    from horary_engine.doctrine_profiles import MODERN_SYMBOLIC_STATUSES
    j = primary.get("judgment") or primary.get("consultation_judgment")
    if not isinstance(j, dict):
        return result
    if j.get("status") not in MODERN_SYMBOLIC_STATUSES or j.get("real_event_date") is not None:
        return result
    j = {**j, "manual_context": True, "semantic_intent_verified": False,
         "terminal_authority": False, "event_prediction_certified": False}
    primary["judgment"] = j
    return {**result, "status":"MODERN_SOURCE_BOUNDED_JUDGMENT",
            "judgment":j,"terminal_authority":False,"event_prediction_certified":False,
            "real_event_date":None}

def build_from_analysis(a, request):
    result = _before_manual_export_v4(a, request)
    if request.house_selection_source not in ("MANUAL","AI_RECOMMENDED_MODIFIED"):
        return result
    if _sensitive_manual_matter_v1(a, request):
        return result
    ctx = _manual_house_context(a, request)
    if ctx is None or result.get("status") == "CALCULATION_ERROR":
        return result
    if not result.get("systems"):
        views = chart_views(a)
        result = build(a, {"status":"EVALUATED_WITH_EXPLICIT_SCOPE",
            "owner":ctx["subject_house"],"target":ctx["matter_house"],
            "binding":"VERIFIED","intent":"EVENT","matter":None,
            "proposition":None,"systems":{name:{} for name in views}})
        result["manual_role_context"] = ctx
    # Only export branches actually computed for the verified manual pair.
    for branches in result["systems"].values():
        primary = branches.get("PRIMARY")
        if not primary:
            return result
        manual = primary.get("manual_role_context") or result.get("manual_role_context")
        if not manual or any(manual.get(k)!=ctx.get(k) for k in ("subject_house","matter_house")):
            return result
    return _export_manual_v4(result, ctx)

# HORAR_RUNTIME_EXPERT_SEMANTICS_V1
_sensitive_before_raw_manual_v1 = _sensitive_manual_matter_v1
_build_before_runtime_expert_v1 = build_from_analysis

def _sensitive_manual_matter_v1(a,request):
    from .manual_semantic_context_v1 import restricted_codes, valid_snapshot
    from horary_engine.contextual_judgment_v78 import SENSITIVE_MATTERS
    codes=set(_sensitive_before_raw_manual_v1(a,request))
    if request.house_selection_source in ("MANUAL","AI_RECOMMENDED_MODIFIED"):
        codes.update(restricted_codes(request.question))
        ctx=_manual_house_context(a,request)
        snapshot=valid_snapshot(request,ctx) if ctx else {}
        if snapshot:
            code=snapshot.get("matter_code")
            if isinstance(code,str) and code.upper() in SENSITIVE_MATTERS:
                codes.add(code.upper())
    return sorted(codes)

def build_from_analysis(a,request):
    from .manual_semantic_context_v1 import advisory
    result=_build_before_runtime_expert_v1(a,request)
    context=_manual_house_context(a,request)
    if context is None:return result
    codes=_sensitive_manual_matter_v1(a,request)
    result["manual_semantic_context"]=advisory(a,request,context,codes)
    if codes:
        # The existing restricted-state route is the only allowed manual
        # result for these questions. No generic event fallback may escape.
        if (result.get("status")!="MODERN_MEDICAL_SYMBOLIC_GEOMETRY"
            or result.get("judgment") is not None
            or any(b.get("intent")!="STATE" or b.get("judgment") is not None or b.get("consultation_judgment") is not None
                   for rows in (result.get("systems") or {}).values() for b in rows.values())):
            raise ValueError("RESTRICTED_MANUAL_SCOPE_NOT_DESCRIPTIVE")
    return result

# HORAR_NAMED_PARTNER_GEOMETRY_V1
_previous_named_partner_build=build_from_analysis
def build_from_analysis(a,request):
    m=_previous_named_partner_build(a,request)
    from . import named_partner_geometry_v1 as _partner
    if _partner.eligible(a,request,m) is not None:
        context=_partner.compute(a,request,m,chart_views(a))
        if context is not None:
            m["named_partner_context"]=context
            m["prediction_scope"]="MEDICAL_OUTCOME_NOT_EVALUATED"
    return m

# HORAR_MODERN_ADVISABILITY_V1
_advisability_previous_build_v1=build
def build(a,report):
    m=_advisability_previous_build_v1(a,report)
    from . import modern_advisability_bridge_v1 as advisory
    return advisory.attach(a,m)

# HORAR_UNIVERSAL_ROLE_GRAPH_V1
from . import modern_universal_role_graph_bridge_v1 as _universal_roles_v1
_universal_previous_build=build
# Existing event and complex-network scans use the same scoped cache.
doctrine_contact_inventory=_universal_roles_v1.inventory_for
def build(a,report):
    with _universal_roles_v1.calculation_scope():
        return _universal_roles_v1.attach(a,_universal_previous_build(a,report))

# HORAR_MANUAL_INTENT_ROLE_BINDING_V1
_manual_intent_previous_build_from_analysis=build_from_analysis
def build_from_analysis(a,request):
    from horary_engine import manual_intent_role_binding_v1 as manual
    from . import modern_universal_role_graph_bridge_v1 as graph
    from .manual_semantic_context_v1 import advisory as manual_advisory
    contract=manual.archived(a)
    if contract is None:return _manual_intent_previous_build_from_analysis(a,request)
    ctx=_manual_house_context(a,request)
    if ctx!=contract["manual_role_context"] or _sensitive_manual_matter_v1(a,request):
        raise ValueError("Manual intent/actual request mismatch")
    views=chart_views(a)
    systems={name:{} for name in views}
    if set(systems)!=({"REGIOMONTANUS","PLACIDUS","WHOLE_SIGN"} if request.include_house_system_comparison else {"REGIOMONTANUS"}):
        raise ValueError("Manual profile system mismatch")
    intent=contract["intent"]
    with graph.calculation_scope():
        # One shared native inventory for each calculation. Even descriptive
        # manual charts retain real cross-role contact context.
        graph.inventory_for("MODERN_10",views["REGIOMONTANUS"])
        report={"status":"EVALUATED_WITH_EXPLICIT_SCOPE","owner":ctx["subject_house"],
            "target":ctx["matter_house"],"binding":"VERIFIED" if intent=="EVENT" else "HYPOTHESIS",
            "intent":intent,"matter":contract["matter_code"],"proposition":None,"systems":systems}
        # Use the existing native build before graph attachment. For an
        # explicit manual EVENT retain the computed LOCAL contact assessment,
        # but never adopt it as an event judgment without verified semantics.
        result=_universal_previous_build(a,report)
        for rows in result["systems"].values():
            b=rows["PRIMARY"]
            if b["intent"]!=intent:raise ValueError("Manual intent changed in native build")
            if intent=="EVENT":
                local=b.get("consultation_judgment") or b.get("judgment")
                b["manual_pair_contact_assessment"]=local
                b["judgment"]=None;b["consultation_judgment"]=None
                b["strict_audit_judgment"]=None;b["bound"]=False
            b["manual_role_context"]=dict(ctx)
        if intent=="EVENT":
            result.update(status="MODERN_SOURCE_BOUNDED_EVIDENCE",judgment=None,combined_judgment=None)
        if result.get("judgment") is not None:raise ValueError("Manual hypothesis must not adopt event judgment")
        result["manual_role_context"]=dict(ctx)
        result["manual_semantic_context"]=manual_advisory(a,request,ctx,[])
        result["manual_semantic_context"].update(scope="MANUAL_INTENT_ROLE_GRAPH",
            requested_intent=contract["requested_intent"],calculation_intent=intent,
            intent_source=contract["intent_source"],event_judgment_authorized=False)
        result["manual_intent_role_binding_v1"]=contract
        result=graph.attach(a,result)
        if "universal_role_graph_v1" not in result:raise ValueError("Manual universal graph missing")
        return result

# HORAR_DECISION_COMPARISON_V80
_v80_previous_synthesize=synthesize
def synthesize(rows,plan,epoch):
    result=_v80_previous_synthesize(rows,plan,epoch)
    from .decision_comparison_v80 import KEY,scope_text
    d=plan.get(KEY)
    if d and d.get("status")!="SYMBOLIC_AXIS_READY":
        c=result.get("comparison")
        if isinstance(c,dict):
            c.update(axis=None,selected=None,status="DOCTRINE_UNRESOLVED",real_world_winner=None,
                     decision_scope=d,client_scope=scope_text(d))
    return result

# HORAR_VOC_INTERVAL_V1
_before_interval_ensure_voc_gate_v1=_ensure_voc_gate
def _ensure_voc_gate(a,result):
    from .modern_voc_gate import display_voc_interval_v1,with_voc_interval_v1
    out=_before_interval_ensure_voc_gate_v1(a,result)
    g=out.get("consultation_gate") or {}
    if g.get("blocked") is True:
        # The safe_chart_gate already attaches the numeric interval. This
        # branch is a compatibility guard for older result-building paths.
        if "interval_v1" not in (g.get("evidence") or {}):
            try:g=with_voc_interval_v1(chart_views(a)["REGIOMONTANUS"],g)
            except Exception:
                # Keep the original status on diagnostic failure.
                g={**g,"evidence":{**(g.get("evidence") or {}),"interval_v1":{"version":"HORAR_VOC_INTERVAL_V1","status":"UNAVAILABLE"}}}
        out={**out,"consultation_gate":display_voc_interval_v1(g,a)}
    return out
