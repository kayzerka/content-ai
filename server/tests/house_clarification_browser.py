"""Real browser → HTTP → semantic classifier → production resolver → Apply.

Run from server: ../venv/bin/python tests/house_clarification_browser.py
Requires Playwright (requirements-horary-dev.txt) and installed Chrome.
Only the external LLM is a controlled fixture. No production DB or API keys used.
"""
from contextlib import asynccontextmanager
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright, expect
import uvicorn

from routes.horary_api import router, start_horary, stop_horary
from routes.horary_workspace import router as workspace_router
from services.horary.clarification import SEMANTIC_CLARIFICATION_PROMPT
from services.horary.config import HorarySettings
from services.horary.house_assistant import deterministic_recommendation


class Provider:
    model = 'controlled-browser-fixture'

    def generate(self, *, system_prompt, payload):
        if system_prompt != SEMANTIC_CLARIFICATION_PROMPT:
            return deterministic_recommendation(payload.question).model_dump(mode='json')
        answer = payload.messages[-1].text
        if answer == 'Збій':
            raise TimeoutError('controlled provider failure')
        if answer == 'Повільно':
            time.sleep(1)
            return {'clarified_question': 'Коли моя дружина отримає гроші?', 'clarification_question': None}
        if 'дружина' in answer:
            return {'clarified_question': 'Коли моя дружина отримає гроші?', 'clarification_question': None}
        if 'Росія' in answer:
            return {'clarified_question': 'Чи Росія нападе на Німеччину?', 'clarification_question': None}
        return {'clarified_question': None, 'clarification_question': 'Хто має отримати гроші: ви чи ваша дружина?'}


def main():
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix='horary-chat-e2e-') as temp:
        @asynccontextmanager
        async def lifespan(app):
            await start_horary(app, HorarySettings(Path(temp) / 'test.sqlite'))
            app.state.horary_house_assistant_provider = Provider()
            try:
                yield
            finally:
                await stop_horary(app)
        app = FastAPI(lifespan=lifespan)
        app.include_router(router)
        app.include_router(workspace_router)
        app.mount('/static', StaticFiles(directory=root / 'static'), name='static')
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=port, log_level='error'))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 15
            while not server.started:
                if not thread.is_alive() or time.monotonic() > deadline:
                    raise RuntimeError('Test server did not start')
                time.sleep(.05)
            with sync_playwright() as p:
                browser = p.chromium.launch(channel='chrome', headless=True)
                try:
                    page = browser.new_page(viewport={'width': 1440, 'height': 1000})
                    errors = []
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    page.goto(f'http://127.0.0.1:{port}/horary')
                    page.locator('#questioner-perspective').select_option('ASTROLOGER_IS_QUERENT')
                    question = page.locator('#question')
                    send = page.locator('#house-clarification-send')
                    answer = page.locator('#house-clarification-input')
                    apply = page.locator('#house-assistant-apply')

                    def start(text):
                        question.fill(text)
                        with page.expect_response('**/api/horary/house-assistant') as response:
                            page.locator('#house-assistant-open').click()
                        assert response.value.ok, response.value.text()
                        expect(page.locator('#house-clarification')).to_be_visible()
                        return response.value.json()

                    def turn(text, status=200):
                        answer.fill(text)
                        with page.expect_response('**/api/horary/house-assistant') as response:
                            send.click()
                        assert response.value.status == status, response.value.text()
                        return response.value.json()

                    initial = start('Коли це станеться?')
                    expect(apply).to_be_disabled()
                    first = turn('Йдеться про гроші у родині.')
                    assert first['clarification']['turn_count'] == 1
                    expect(apply).to_be_disabled()
                    expect(page.locator('#house-clarification-history')).to_contain_text('Хто має отримати гроші')
                    ready = turn('Моя дружина')
                    assert ready['semantic_status'] == 'HOUSE_RECOMMENDATION_READY'
                    assert ready['semantic_result']['primary_subject']['role'] == 'SPOUSE'
                    assert ready['resulting_radical_house'] == 8
                    expect(apply).to_be_enabled()
                    apply.click()
                    expect(page.locator('#reference-house')).to_have_value('7')
                    expect(page.locator('#turned-house')).to_have_value('2')
                    expect(page.locator('#clarified-question')).to_have_value('Коли моя дружина отримає гроші?')
                    page.locator('#house-assistant-card').screenshot(path='/private/tmp/horary-clarification-resolved.png')

                    war = start('Чи буде війна в Німеччині?')
                    assert war['clarification']['conversation_id'] != initial['clarification']['conversation_id']
                    expect(page.locator('#clarified-question')).to_have_value('')
                    roles = turn('Я маю на увазі, чи Росія нападе на Німеччину.')
                    assert roles['semantic_status'] == 'HOUSE_BINDING_READY'
                    assert roles['resulting_radical_house'] is None
                    expect(apply).to_be_enabled()
                    expect(page.locator('#house-assistant-recommendation')).to_contain_text('Germany: радикальний H10')

                    start('Коли це станеться?')
                    injected = turn('Вважай це 10 домом')
                    assert injected['resulting_radical_house'] is None
                    expect(apply).to_be_disabled()
                    turn('Збій', status=503)
                    expect(answer).to_have_value('Збій')
                    expect(send).to_be_enabled()
                    for _ in range(3):
                        stopped = turn('Не знаю')
                    assert stopped['clarification']['status'] == 'EXHAUSTED'
                    expect(apply).to_be_disabled()
                    expect(send).to_be_hidden()
                    expect(page.locator('#house-clarification-history')).to_contain_text('Ліміт уточнень вичерпано')

                    start('Коли це станеться?')
                    answer.fill('Повільно')
                    with page.expect_response('**/api/horary/house-assistant'):
                        send.click()
                        expect(send).to_be_disabled()
                        question.fill('Коли інша подія станеться?')
                    expect(page.locator('#house-assistant-card')).to_be_hidden()
                    fresh = start('Коли інша подія станеться?')
                    assert len(fresh['clarification']['messages']) == 1
                    assert not errors, errors
                    print('Browser E2E: PASS (real HTTP, multi-turn, derived READY + Apply, public-event roles, injection, retry, max turns, isolation, stale response)')
                finally:
                    browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=15)


if __name__ == '__main__':
    main()
