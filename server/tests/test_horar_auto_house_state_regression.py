"""Run the actual UI readiness/invalidation functions in Node without provider calls."""
from pathlib import Path
import shutil
import subprocess

import pytest

JS = Path(__file__).parents[1] / "static/js/horary.js"


def test_auto_house_state_regression():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required for JavaScript regression tests")
    source = JS.read_text(encoding="utf-8")
    def extract(name, next_name):
        return source[source.index("function " + name + "("):source.index("function " + next_name + "(")]
    funcs = extract("houseRecommendationReady", "renderHouseClarification") + extract("clearAcceptedHouseSelection", "activeSubjectEntityHint")
    harness = r"""
const assert = require('node:assert/strict');
let houseSelectionSource='AI_RECOMMENDED_ACCEPTED', acceptedMultiRoleHouseBinding={bindings:[1,7]};
let openHouseOperatorConfirmed=true, houseAssistantRequestSequence=0, houseAssistantRequestContext={};
let houseClarificationBusy=false, appliedClarifiedQuestion=null, houseAssistantStale=false, houseAssistantRecommendation={};
const fields = Object.fromEntries(['radical-house','reference-house','turned-house','house-resolution-summary','house-assistant-apply','house-assistant-card'].map(id=>[id,{value:'7'}]));
const byId=id=>fields[id];
const certifiedMultiRoleHouseBinding=()=>null, armedContactHouseBinding=()=>null;
""" + funcs + r"""
const rec={primary_doctrine:'MODERN_10',modern_house_recommendation:{apply_allowed:true},semantic_status:'HOUSE_BINDING_READY',house_source:'DERIVED',base_house:7,turned_house:6,resulting_radical_house:12};
assert.equal(houseRecommendationReady(rec),true);
assert.equal(houseRecommendationReady({...rec,resulting_radical_house:11}),false);
assert.equal(houseRecommendationReady({...rec,modern_house_recommendation:{apply_allowed:false}}),false);
assert.equal(houseRecommendationReady({...rec,clarification:{status:'REQUIRED'}}),false);
invalidateSubjectRecommendation();
assert.equal(houseSelectionSource,'MANUAL');
assert.equal(acceptedMultiRoleHouseBinding,null);
assert.equal(houseAssistantRecommendation,null);
assert.equal(houseAssistantStale,true);
for(const id of ['radical-house','reference-house','turned-house'])assert.equal(fields[id].value,'');
fields['radical-house'].value='5';
invalidateSubjectRecommendation();
assert.equal(fields['radical-house'].value,'5');
"""
    subprocess.run([node, "-e", harness], check=True)
    subprocess.run([node, "--input-type=module", "--check"], input=source, text=True, check=True)
