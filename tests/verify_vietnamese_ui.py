"""Render all three workspaces with offline fixtures and assert Vietnamese text."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
os.environ['PLAYWRIGHT_BROWSERS_PATH'] = str(ROOT / '.tools/browsers')
from playwright.sync_api import sync_playwright, expect

SHOTS = ROOT / 'artifacts/screenshots/vietnamese'


def check_page(page, phrases):
    for phrase in phrases:
        expect(page.get_by_text(phrase, exact=False).first).to_be_visible()
    text = page.locator('body').inner_text()
    for broken in ('Chưa kết ni', 'Tnh hung', 'cấu hnh', 'nhn vật', 'khng', 'Phng chat', '\ufffd', 'áº', 'á»', 'Æ°'):
        assert broken not in text, repr(broken)


def check_fixture(browser, fixture, audience=False):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    base = f'http://127.0.0.1:{port}'
    log_path = SHOTS / (Path(fixture).stem + '.log')
    with log_path.open('w', encoding='utf-8') as log:
        proc = subprocess.Popen([sys.executable, '-m', 'streamlit', 'run', fixture,
            '--server.address=127.0.0.1', f'--server.port={port}',
            '--server.headless=true', '--browser.gatherUsageStats=false',
            '--server.fileWatcherType=none'], cwd=ROOT, stdout=log, stderr=log,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        context = browser.new_context(viewport={'width': 1600, 'height': 1050})
        # Prevent external requests even if a fixture or asset accidentally tries one.
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
        try:
            for _ in range(100):
                try:
                    with urlopen(base + '/_stcore/health', timeout=1):
                        break
                except OSError:
                    time.sleep(.1)
            page = context.new_page()
            page.goto(base)
            check_page(page, ['Bắt đầu từ một câu hỏi.', 'Phân tích ý tưởng', 'Chưa kiểm tra trạng thái GPU.'])
            hero = page.frame_locator('iframe[title="Gemma Terminal Studio"]')
            expect(hero.locator('h1')).to_have_text('Ý tưởng của bạn.Không gian để xây.')
            expect(hero.get_by_role('button', name='Phân tích')).to_be_visible()
            expect(hero.locator('.spec').last).to_have_css('opacity', '1')
            if audience:
                page.get_by_text('🎭 Virtual Audience (3 AI)', exact=True).click()
                check_page(page, ['Tài khoản (3)', 'Nhân vật & Kênh', 'Nhịp & Chi phí',
                    'Chưa kết nối', 'Kết nối OAuth', 'Tình huống vừa xảy ra',
                    'Lưu cấu hình', 'Ba nhân vật · Một phòng chat · Worker độc lập.'])
                page.screenshot(path=str(SHOTS / 'audience-accounts.png'), full_page=True)
                page.get_by_role('tab', name='Nhân vật & Kênh').click()
                page.get_by_text('01 ·', exact=False).first.click()
                check_page(page, ['Cho nhân vật tham gia', 'Tên hiển thị', 'Tính cách', 'Màu nick', 'Trọng số nói'])
                page.screenshot(path=str(SHOTS / 'audience-personas.png'), full_page=True)
                page.get_by_role('tab', name='Nhịp & Chi phí').click()
                check_page(page, ['Tin nhắn mỗi đợt Burst', 'Khoảng cách giữa tin nhắn (giây)',
                    'Thời gian Rest (phút)', 'Tối đa tin / phiên'])
                page.screenshot(path=str(SHOTS / 'audience-cost.png'), full_page=True)
            else:
                page.screenshot(path=str(SHOTS / 'chatbot.png'), full_page=True)
                page.get_by_text('Twitch Bot', exact=True).click()
                check_page(page, ['Trợ lý trên kênh Twitch', 'Tài khoản', 'Chưa kết nối',
                    '1 / Kết nối tài khoản bot', '2 / Kênh, cá tính và giới hạn'])
                page.screenshot(path=str(SHOTS / 'twitch.png'), full_page=True)
            assert page.get_by_text('Mưa mã Matrix', exact=True).is_visible()
            assert page.locator('[data-testid="stException"]').count() == 0
            print(f'PASS: rendered UTF-8 text in {fixture}')
        finally:
            context.close()
            proc.terminate()
            proc.wait(timeout=15)


if __name__ == '__main__':
    SHOTS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            check_fixture(browser, 'tests/browser_app.py')
            check_fixture(browser, 'tests/audience_browser_app.py', audience=True)
        finally:
            browser.close()
