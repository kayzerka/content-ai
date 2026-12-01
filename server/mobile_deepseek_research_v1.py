"""Explicit public-reference research only. No private editor media or Render jobs.
Budget uses conservative configurable pricing assumptions, not a provider billing guarantee.
"""
import base64
import hashlib
import json
import math
import os
from pathlib import Path
from mobile_earshot_v1 import write_json

class ResearchBudgetError(RuntimeError):pass

class DeepSeekResearch:
    model="deepseek-flash"
    def __init__(self,root,ledger_path,budget=1.0,*,post=None):
        import requests
        if not math.isfinite(budget) or not 0<budget<=100:raise ValueError("Invalid research budget")
        self.key=os.getenv("DEEPSEEK_API_KEY","").strip()
        if not self.key:raise ValueError("DEEPSEEK_API_KEY not configured")
        self.cache=Path(root)/"research"/"deepseek-cache"
        self.cache.mkdir(parents=True,exist_ok=True)
        self.ledger=Path(ledger_path);self.ledger.parent.mkdir(parents=True,exist_ok=True)
        self.post=post or requests.post
        self.budget=budget
        self.input_rate=float(os.getenv("MOBILE_RESEARCH_INPUT_USD_PER_MILLION","0.30"))
        self.output_rate=float(os.getenv("MOBILE_RESEARCH_OUTPUT_USD_PER_MILLION","1.20"))
        if not all(math.isfinite(x) and x>0 for x in (self.input_rate,self.output_rate)):raise ValueError("Invalid research pricing")
        self.input=0;self.output=0;self.requests=0;self.hits=0;self.uncertain=0.0
        self.blocked=False
        self.save()
    def cost(self,inp,out):
        return (inp*self.input_rate+out*self.output_rate)/1_000_000
    def stats(self):
        return {"model":self.model,"prompt_tokens":self.input,"completion_tokens":self.output,
                "total_tokens":self.input+self.output,"requests":self.requests,"cache_hits":self.hits,
                "estimated_cost_usd":round(self.cost(self.input,self.output),9),
                "unconfirmed_request_reserve_usd":round(self.uncertain,9),
                "budget_usd":self.budget,"input_usd_per_million":self.input_rate,
                "output_usd_per_million":self.output_rate,"blocked":self.blocked}
    def save(self):write_json(self.ledger,self.stats())
    def ask(self,messages,*,tokens,validator,image=None):
        # Cache by exact prompt + image bytes + model + contract. Only validated results are cached.
        payload={"model":self.model,"thinking":{"type":"disabled"},"max_tokens":tokens,
                 "response_format":{"type":"json_object"},"messages":messages}
        if image is not None:
            payload["messages"]=[{"role":"user","content":[{"type":"text","text":messages[0]["content"]},
                {"type":"image_url","image_url":{"url":"data:image/jpeg;base64,"+base64.b64encode(image).decode(),"detail":"high"}}]}]
        signature=json.dumps(payload,ensure_ascii=False,sort_keys=True)
        path=self.cache/(hashlib.sha256(("v1:"+signature).encode()).hexdigest()+".json")
        if path.is_file():
            try:result=validator(json.loads(path.read_text(encoding="utf-8")))
            except (ValueError,TypeError,KeyError):pass
            else:
                self.hits+=1;self.save();return result
        # Reserve a deliberately conservative text-byte bound plus image allowance.
        # The provider's actual reported usage is authoritative for the local estimate.
        reserve=self.cost(len(json.dumps(messages,ensure_ascii=False).encode())+512+(4096 if image is not None else 0),tokens)
        if self.blocked or self.cost(self.input,self.output)+self.uncertain+reserve>self.budget:
            self.blocked=True;self.save();raise ResearchBudgetError("Research estimated budget limit reached")
        self.requests+=1;self.uncertain+=reserve;self.save()
        try:
            response=self.post("https://api.deepseek.com/chat/completions",
                headers={"Authorization":"Bearer "+self.key},json=payload,timeout=(10,120),allow_redirects=False)
            if not response.ok:raise RuntimeError("DeepSeek HTTP "+str(response.status_code))
            data=response.json()
            usage=data.get("usage") or {}
            i,o=usage.get("prompt_tokens"),usage.get("completion_tokens")
            if type(i) is not int or type(o) is not int or min(i,o)<0:raise ValueError("Missing usage")
        except Exception as exc:
            # Unknown billing: keep reserved estimate and stop, rather than retry blindly.
            self.blocked=True;self.save()
            raise ResearchBudgetError("DeepSeek request failed; budget accounting stopped: "+type(exc).__name__) from None
        self.uncertain=max(0,self.uncertain-reserve)
        self.input+=i;self.output+=o
        if self.cost(self.input,self.output)>self.budget:self.blocked=True
        self.save()
        raw=json.loads(data["choices"][0]["message"]["content"])
        result=validator(raw)
        write_json(path,raw)
        return result

    def vision(self,jpeg,times,prompt,validator):
        return self.ask([{"role":"user","content":prompt}],tokens=800,image=jpeg,validator=lambda value:validator(value,times))
    def content(self,system,payload,validator):
        return self.ask([{"role":"system","content":system},{"role":"user","content":json.dumps(payload,ensure_ascii=False)}],
                        tokens=1800,validator=validator)
