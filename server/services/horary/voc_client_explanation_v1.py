"""Separate, bounded descriptive VOC explanation; never an event judgment."""
import json,hashlib
from datetime import datetime,timezone
from uuid import uuid4
from .modern_voc_gate import completed_gate

SCHEMA="""
CREATE TABLE IF NOT EXISTS horary_voc_explanations_v1 (
 sequence INTEGER PRIMARY KEY AUTOINCREMENT,
 generation_id TEXT UNIQUE NOT NULL,
 analysis_sha256 TEXT NOT NULL REFERENCES horary_analyses(analysis_sha256),
 generated_at TEXT NOT NULL,
 content_json TEXT NOT NULL,
 content_sha256 TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS horary_voc_explanations_v1_latest
 ON horary_voc_explanations_v1(analysis_sha256,sequence DESC);
"""
# HORAR_VOC_WARNING_V1_R2
LABEL="Місяць без курсу — STOP"
OPTIONS={
 "observation":{
 "A":"На момент постановки питання Місяць перебуває без курсу: до виходу з поточного знака він не утворить жодного нового точного основного аспекту з іншими планетами.",
 "B":"У цій хорарній карті Місяць завершив попередні основні аспекти, а до переходу в наступний знак нових точних основних аспектів з іншими планетами не буде."},
 "meaning":{
 "A":"За обраним методом хорарної астрології це є підставою не робити однозначного прогнозу щодо вашого питання.",
 "B":"У межах цієї хорарної консультації така конфігурація означає, що визначена відповідь на питання зараз не формується."},
 "limit":{
 "A":"Це не відповідь «ні» і не означає, що бажаний результат неможливий.",
 "B":"Відсутність однозначного астрологічного судження не підтверджує і не заперечує можливості реалізації вашої мети."}
}
PROMPT="""Return exactly one JSON object with keys observation, meaning, limit.
Choose A or B independently for each key from the supplied approved Ukrainian sentences.
Choose the clearest coherent explanation for a client. Do not write new text, add keys, predict an event, give timing or make metaphysical claims. The server will compose the selected sentences. This is a descriptive VOC explanation, not a horoscope judgment."""
class Payload:
    def model_dump(self,mode="json"):
        return {"task":"explain confirmed planetary void of course","options":OPTIONS}
def require_voc(completed):
    g=completed_gate(completed)
    if g.get("status")!="VOC" or g.get("blocked") is not True:raise ValueError("Confirmed VOC required")
    return g
def compose(choice):
    if not isinstance(choice,dict) or set(choice)!=set(OPTIONS) or any(type(choice[k]) is not str or choice[k] not in OPTIONS[k] for k in OPTIONS):
        raise ValueError("Invalid VOC provider selection")
    return " ".join(OPTIONS[k][choice[k]] for k in OPTIONS)
def fallback():
    return compose({k:"A" for k in OPTIONS})
def envelope(h,row):
    raw=row["content_json"]
    if hashlib.sha256(raw.encode()).hexdigest()!=row["content_sha256"]:raise ValueError("VOC archive integrity")
    content=json.loads(raw)
    if set(content)!={"choice","text","version"} or content["version"]!="VOC_DESCRIPTIVE_V1" or content["text"]!=compose(content["choice"]):raise ValueError("VOC archive content")
    return {"analysis_sha256":h,"mode":"AI_VOC_VALIDATED_SELECTION","label":LABEL,"explanation":content["text"],
            "generation_id":row["generation_id"],"generated_at":row["generated_at"]}
def latest(repository,completed):
    require_voc(completed);h=completed.analysis_sha256
    con=repository._connect()
    try:
        row=con.execute("SELECT * FROM horary_voc_explanations_v1 WHERE analysis_sha256=? ORDER BY sequence DESC LIMIT 1",(h,)).fetchone()
        return envelope(h,row) if row is not None else None
    finally:con.close()
def generate(repository,completed,provider):
    require_voc(completed);h=completed.analysis_sha256
    if provider is None:raise RuntimeError("AI provider unavailable")
    choice=provider.generate(system_prompt=PROMPT,payload=Payload())
    text=compose(choice)
    raw=json.dumps({"choice":choice,"text":text,"version":"VOC_DESCRIPTIVE_V1"},ensure_ascii=False,sort_keys=True,separators=(",",":"))
    digest=hashlib.sha256(raw.encode()).hexdigest()
    gid=str(uuid4());stamp=datetime.now(timezone.utc).isoformat()
    con=repository._connect()
    try:
        with con:
            con.execute("BEGIN IMMEDIATE")
            if con.execute("SELECT 1 FROM horary_analyses WHERE analysis_sha256=?",(h,)).fetchone() is None:raise ValueError("VOC parent missing")
            con.execute("INSERT INTO horary_voc_explanations_v1(generation_id,analysis_sha256,generated_at,content_json,content_sha256) VALUES(?,?,?,?,?)",(gid,h,stamp,raw,digest))
            row=con.execute("SELECT * FROM horary_voc_explanations_v1 WHERE generation_id=?",(gid,)).fetchone()
        return envelope(h,row)
    finally:con.close()
