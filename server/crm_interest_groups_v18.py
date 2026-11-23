"""Read-only interest cohorts based on stored CRM facts; no AI and no outbound."""
from fastapi import Depends
import json
import re

def register(router, admin_auth, db_connect):
    @router.get('/interest-groups/v18', dependencies=[Depends(admin_auth)])
    def interest_groups_v18():
        db=db_connect()
        try:
            # Connection-local guard; no writes are permitted on this connection.
            db.execute('PRAGMA query_only=ON')
            contacts=db.execute('SELECT id,display_name,lifecycle FROM crm_contacts').fetchall()
            products=db.execute('SELECT id,name FROM crm_products').fetchall()
            facts=db.execute("SELECT contact_id,source,value,evidence_ref FROM crm_memory_facts WHERE kind='interest'").fetchall()
            confirmed=db.execute('SELECT contact_id,product_id,temperature,confidence,evidence_ref FROM crm_v2_product_interests').fetchall()
            history=db.execute("SELECT contact_id,result_json,created_at FROM crm_ai_analysis_history WHERE analysis_type='interests' ORDER BY created_at DESC").fetchall()
            def get(row,key,pos):
                try:return row[key]
                except (TypeError,IndexError,KeyError):return row[pos]
            catalog={str(get(p,'id',0)):str(get(p,'name',1)) for p in products}
            people={str(get(c,'id',0)):{'id':str(get(c,'id',0)),'name':str(get(c,'display_name',1) or get(c,'id',0)), 'lifecycle':str(get(c,'lifecycle',2) or 'unknown')} for c in contacts}
            groups={}
            def add(contact_id,category,key,label,source,evidence,confidence=None):
                person=people.get(str(contact_id))
                if not person:return
                group_key=(person['lifecycle'],category,key)
                g=groups.setdefault(group_key,{'lifecycle':person['lifecycle'],'category':category,'key':key,'label':label,'members':{}})
                m=g['members'].setdefault(person['id'],{'contact_id':person['id'],'display_name':person['name'],'evidence':[]})
                item={'source':source,'reference':str(evidence or '')}
                if confidence is not None:item['confidence']=confidence
                if item not in m['evidence']:m['evidence'].append(item)
            for r in confirmed:
                cid,pid=get(r,'contact_id',0),str(get(r,'product_id',1))
                add(cid,'confirmed_product',pid,catalog.get(pid,pid),'crm_v2_product_interests',get(r,'evidence_ref',4),get(r,'confidence',3))
            for r in facts:
                cid,src,val,ref=get(r,'contact_id',0),str(get(r,'source',1) or ''),str(get(r,'value',2) or '').strip(),get(r,'evidence_ref',3)
                if not val:continue
                if src=='telegram_group_membership':
                    add(cid,'membership','telegram_group_membership','Членство в Telegram-групі',src,ref)
                elif val.startswith('product:'):
                    product_key=val[len('product:'):].strip()
                    if product_key:
                        # CRM_PRODUCT_GROUP_NAMES_V2
                        labels = {
                            'regression': 'Регресія',
                            'divine_flow': 'Божественний потік',
                            'bv_session': 'Божественне вирівнювання — сеанс',
                            'bv_training': 'Божественне вирівнювання — навчання',
                            'karmic_analysis': 'Кармічний розбір',
                            'numerology': 'Нумерологія',
                            'horary': 'Хорарна астрологія',
                        }
                        canonical = product_key.strip().lower()
                        add(cid,'product_marker',canonical,
                            labels.get(canonical,catalog.get(canonical,canonical)),src,ref)
                else:
                    # Exact evidence only: no keyword-based product inference.
                    # CRM_GROUPS_V19_PROFILE_AUDIENCES
                    # Preserve raw interest facts in CRM; do not turn arbitrary text
                    # (e.g. shampoo, clothing, prices) into campaign audiences.
                    pass
            # CRM_NONPROFILE_V1: explicit semantic no-profile finding is distinct
            # from an unavailable conversation, model failure or missing evidence.
            # Evaluate ALL saved channels; do not let a later empty-channel attempt
            # hide a meaningful finding on the other channel.
            cold_with_product={cid for (life,cat,_),grp in groups.items()
                               if life=='cold' and cat in ('confirmed_product','product_marker')
                               for cid in grp['members']}
            explicit_no_profile=set()
            bulk_rows=db.execute("""SELECT contact_id,channel,status,result_json
                FROM crm_bulk_ai_history_v1 ORDER BY created_at DESC,rowid DESC""").fetchall()
            # One latest result per contact/channel; old attempts remain auditable.
            latest={}
            for r in bulk_rows:
                cid=str(get(r,'contact_id',0));ch=str(get(r,'channel',1))
                latest.setdefault((cid,ch),r)
            for (cid,ch),r in latest.items():
                if people.get(cid,{}).get('lifecycle')!='cold' or cid in cold_with_product:continue
                if str(get(r,'status',2)) not in ('NO_EVIDENCE','REVIEW','UNVERIFIED'):continue
                try:payload=json.loads(get(r,'result_json',3) or '{}')
                except (ValueError,TypeError):continue
                analysis=payload.get('analysis') if isinstance(payload,dict) else None
                if not isinstance(analysis,dict):continue
                summary=str(analysis.get('summary') or '')
                if not re.search(r'Профільного інтересу до послуг не виявлено',summary,re.I):continue
                if re.search(r'Профільний інтерес\s*:\s*(?!не|немає|відсутн)',summary,re.I):continue
                # The AI must have read real incoming text from THIS channel.
                platform="m.platform='instagram'" if ch=='instagram' else "LOWER(m.platform) LIKE 'telegram%'" if ch.startswith('telegram') else '0'
                evidence=db.execute(f"""SELECT 1 FROM crm_v2_messages m
                    WHERE m.contact_id=? AND {platform}
                      AND LOWER(m.direction) IN ('incoming','inbound')
                      AND LENGTH(TRIM(COALESCE(m.message_text,'')))>0 LIMIT 1""",(cid,)).fetchone()
                if evidence:explicit_no_profile.add(cid)
            for cid,person in people.items():
                if person['lifecycle']!='cold' or cid in cold_with_product:continue
                if cid in explicit_no_profile:
                    add(cid,'explicit_no_profile','explicit_no_profile',
                        'Непрофільний інтерес', 'crm_bulk_ai_history_v1',
                        'explicit_ai_no_profile_with_incoming_dialogue')
                else:
                    add(cid,'interest_unknown','interest_unknown',
                        'Немає підтвердженого висновку / недостатньо даних',
                        'crm_contacts','requires_review')
            # CRM_COLD_WORKGROUP_V2: one marketing work audience, with reasons preserved.
            # A missing product signal is NOT a proven nonprofile interest.
            cold_work={}
            for cid,person in people.items():
                if person['lifecycle']!='cold' or cid in cold_with_product:continue
                reason='explicit_no_profile' if cid in explicit_no_profile else 'interest_unknown'
                cold_work[cid]=reason
                add(cid,'cold_no_profile','cold_no_profile',
                    'Без підтвердженого профільного інтересу',
                    'crm_interest_classification',reason)
            # Do not count a person twice within the combined audience.
            # Other stored group memberships remain available for audit.
            proposals=[];seen=set()
            for r in history:
                cid=str(get(r,'contact_id',0))
                try:result=json.loads(get(r,'result_json',1))
                except (ValueError,TypeError):continue
                if not isinstance(result,dict):continue
                for item in result.get('product_interests',[]):
                    if not isinstance(item,dict):continue
                    pid=str(item.get('product_id') or '')
                    if not pid or (cid,pid) in seen:continue
                    seen.add((cid,pid))
                    proposals.append({'contact_id':cid,'display_name':people.get(cid,{}).get('name',cid),'product_id':pid,'product_name':catalog.get(pid,pid),'reason':str(item.get('reason') or '')[:600],'evidence_refs':item.get('evidence_refs',[]) if isinstance(item.get('evidence_refs'),list) else [],'status':'REQUIRES_OPERATOR_REVIEW'})
            out=[]
            for g in groups.values():
                g['members']=list(g['members'].values());g['count']=len(g['members']);out.append(g)
            for group in out:
                if group['category']=='cold_no_profile':
                    for member in group['members']:
                        member['reason']=cold_work.get(member['contact_id'],'interest_unknown')
            out.sort(key=lambda g:(-g['count'],g['lifecycle'],g['label']))
            return {'schema':'crm-interest-groups-v18','total_contacts':len(people),'products':[{'id':k,'name':v} for k,v in catalog.items()],'groups':out,'ai_proposals':proposals,'ai_requests':0,'outbound_messages':0,'read_only':True}
        finally:
            db.close()
