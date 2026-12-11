"""Browser regression for the collapsed diagnostic layout, no live provider calls."""
from pathlib import Path
import pytest
import re
SERVER=Path(__file__).parents[1]
SOURCE=SERVER/"static/js/horary-render.js"
def test_layout_wiring():
    s=SOURCE.read_text()
    assert "target.append(readiness72);" in s
    assert "explanation.prepend(readiness72)" not in s
    assert "organizeResultDetailsV1(target);" in s
    assert "appendReadinessSectionsV1(results73,result?.sections||[])" in s
    assert "lazyDetailsV1(raw,()=>[node('pre', JSON.stringify(a, null, 2))]);" in s

def test_browser_collapsed_groups_and_lazy_evidence():
    pw=pytest.importorskip("playwright.sync_api")
    with pw.sync_playwright() as p:
        try: browser=p.chromium.launch(headless=True)
        except pw.Error as e:pytest.skip("Chromium unavailable: "+str(e))
        page=browser.new_page()
        page.route("**/*",lambda route:route.fulfill(content_type="text/html",body="<main id='result'></main>"))
        page.goto("http://horar.test/")
        s=SOURCE.read_text()
        # Run the actual layout helpers in Chromium without loading external chart assets.
        node_source=s[s.index("export function node("):s.index("const ukLabels")]
        lazy=s[s.index("function lazyDetailsV1("):s.index("function tree(")]
        layout=s[s.index("function closedGroupV1("):].replace("export function ","function ")
        page.evaluate("()=>{"+node_source.replace("export function ","function ")+lazy+layout+"""
          const root=document.querySelector('#result');
          const main=node('section');main.id='horary-answer-main-v1';
          const answer=node('p','Основний висновок');main.append(answer);
          const readiness=node('section');readiness.id='horary-judgment-readiness-v72';
          const compare=node('section');compare.id='horary-house-comparison-v70';
          const archive=node('details');archive.className='horar-result-evidence-v18';
          archive.append(node('summary','Детальні дані'),readiness);
          main.append(compare);root.append(main,archive);
          organizeResultDetailsV1(root);
          appendReadinessSectionsV1(readiness,[
            {title:'MODERN_10 — загальна оцінка',paragraphs:['Один']},
            {title:'Альтернативна оцінка · PLACIDUS · ENGINE',paragraphs:['Два']},
            {title:'Альтернативна оцінка · PLACIDUS · LILLY',paragraphs:['Три']}]);
          window.originalAnswer=answer;
          window.originalCompare=compare;
        }""")
        assert page.evaluate("""() => {
          const root=document.querySelector('#result'),a=root.lastElementChild;
          return a.classList.contains('horar-result-evidence-v18')&&!a.open&&
            a.contains(window.originalCompare)&&
            root.firstElementChild.contains(window.originalAnswer)&&
            a.querySelectorAll('[data-horar-result-group="PLACIDUS"] > details').length===2&&
            !a.textContent.includes('Два');
        }""")
        page.evaluate("""()=>{const a=document.querySelector('.horar-result-evidence-v18');
          a.open=true;a.querySelector('[data-horar-result-group="audit"]').open=true;
          const g=a.querySelector('[data-horar-result-group="PLACIDUS"]');
          g.open=true;g.querySelector('details').open=true;}""")
        page.wait_for_function("document.querySelector('[data-horar-result-group=PLACIDUS]').textContent.includes('Два')")
        browser.close()
