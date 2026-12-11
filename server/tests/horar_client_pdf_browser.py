"""Local browser regression: edited preview and saved PDF share exact bytes.
Run with venv/bin/python server/tests/horar_client_pdf_browser.py.
All HTTP requests are intercepted; no production archive is written.
"""
import base64, json
from urllib.parse import urlparse
from pathlib import Path
from playwright.sync_api import sync_playwright

SOURCE = Path(__file__).parents[1] / 'static/js/horary-techreport-v1.js'
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page()
    saved = []
    def route(req):
        url = req.request.url
        if url.endswith('/report.js'):
            req.fulfill(content_type='application/javascript', body=SOURCE.read_text()+'\nexport {openClientEditor};')
        elif urlparse(url).path.startswith('/static/'):
            asset=SOURCE.parents[1]/urlparse(url).path.removeprefix('/static/')
            assert asset.resolve().is_relative_to(SOURCE.parents[1].resolve())
            req.fulfill(content_type='application/javascript',body=asset.read_text())
        elif '/client-report' in url:
            saved.append(req.request.post_data_json)
            req.fulfill(json={'status':'SAVED', 'path':'test-only.pdf'})
        elif '/api/' in url:
            req.fulfill(status=404,json={'status':'NOT_FOUND'})
        else:
            req.fulfill(content_type='text/html', body='<div id="result"></div>')
    page.route('**/*', route)
    page.on('dialog', lambda d: d.accept())
    page.goto('http://horar.test/?analysis='+'a'*64)
    page.evaluate('''async () => {
      window.report = await import('/report.js');
      const owner=report.startTechnicalReport(document.querySelector('#result'), {analysis_sha256:'a'.repeat(64),analysis:{question:'Чи відбудеться зустріч?'}});
      await Promise.resolve();
      window.editor=report.openClientEditor(owner,{identity:{name:'Тест',city:'Київ'},question:'Чи відбудеться зустріч?',moment:'2026-12-11',summary:{label:'Початковий текст',explanation:'Свідчення потребують обережного трактування.'}}, {raw:'<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100"><circle cx="50" cy="50" r="40"/></svg>'},false);
    }''')
    save=page.get_by_role('button',name='Зберегти PDF',exact=True)
    page.wait_for_function("!document.querySelector('.hce-actions button:last-child').disabled")
    answer=page.get_by_label('Коротка відповідь',exact=True)
    answer.fill('Проміжний текст')
    answer.fill('Оновлений висновок')
    page.get_by_label('Пояснення',exact=True).fill('Нові свідчення залишають результат невизначеним.')
    assert page.evaluate("document.querySelector('.hce-page').shadowRoot.textContent.includes('Оновлений висновок')")
    assert save.is_disabled()
    page.wait_for_function("!document.querySelector('.hce-actions button:last-child').disabled")
    expected=page.evaluate('''async()=>{
      const canvas=document.querySelector('.hce-sheets canvas');
      const blob=await new Promise(r=>canvas.toBlob(r,'image/jpeg',.96));
      const bytes=report.pdfFromJpegs([{width:canvas.width,height:canvas.height,bytes:new Uint8Array(await blob.arrayBuffer())}]);
      return Array.from(bytes);
    }''')
    save.click()
    try:
        page.wait_for_function("!document.querySelector('#horar-client-editor-v9')", timeout=10000)
    except Exception:
        print('Save diagnostic:',page.locator('.hce-message').inner_text(), 'requests:',len(saved))
        raise
    assert len(saved)==1
    pdf=base64.b64decode(saved[0]['pdf_base64'])
    assert pdf==bytes(expected) and pdf.startswith(b'%PDF-1.4') and pdf.endswith(b'%%EOF\n')
    archive=Path('/tmp/horar-current-recalculated.json')
    if archive.is_file():
        envelope=json.loads(archive.read_text())
        page.goto('http://horar.test/?analysis='+envelope['analysis_sha256'])
        page.evaluate('''async envelope=>{
          const renderer=await import('/static/js/horary-render.js');
          renderer.renderAnalysis(document.querySelector('#result'),envelope);
        }''',envelope)
        content=page.locator('#result').text_content()
        for label in ('MODERN_10','Ліллі','Фроулі','Placidus','Whole Sign'):
            assert label in content,label
        print('PASS: archive UI renders primary, house systems and separate historical doctrines')
    browser.close()
    print('PASS: edited preview, stale-save gate, exact displayed PDF bytes; no archive writes')
