"""Sessions Playwright isolées, limitées aux serveurs locaux."""
from urllib.parse import urlsplit
from core.project import ProjectError
from core.security import redact
import base64
import threading
from concurrent.futures import ThreadPoolExecutor

class WebTests:
    def __init__(self):
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.browser = self.page = self.engine = None
        self.errors = []
        self.network = []

    def call(self, action, *args):
        return self.worker.submit(getattr(self, action), *args).result()

    @staticmethod
    def local(url):
        u = urlsplit(url)
        return u.scheme in ('http','https') and u.hostname in ('localhost','127.0.0.1','::1') and not u.username

    def open_page(self, url):
        if not self.local(url):
            raise ProjectError('Seules les pages locales sont autorisées.')
        if self.browser is None:
            try:
                from playwright.sync_api import sync_playwright
            except ImportError as exc:
                raise ProjectError('Installer playwright puis playwright install chromium.') from exc
            self.engine = sync_playwright().start()
            self.browser = self.engine.chromium.launch()
            context = self.browser.new_context(service_workers='block', accept_downloads=False)
            context.route('**/*', lambda route: route.continue_() if self.local(route.request.url) else route.abort())
            self.page = context.new_page()
            self.page.set_default_timeout(10000)
            self.page.on('pageerror', lambda e: self.errors.append(redact(str(e))))
            self.page.on('console', lambda m: self.errors.append(redact(m.text)) if m.type == 'error' else None)
            self.page.on('requestfailed', lambda r: self.network.append(redact(r.url + ' ' + str(r.failure))))
            self.page.on('response', lambda r: self.network.append(redact(f'{r.status} {r.url}')) if r.status >= 400 else None)
        self.errors.clear(); self.network.clear()
        response = self.page.goto(url, timeout=15000, wait_until='domcontentloaded')
        return {'url': self.page.url, 'status': response.status if response else None}

    def require(self):
        if self.page is None: raise ProjectError('Ouvrir une page avant le test.')
        return self.page

    def take_screenshot(self):
        return {'mime_type':'image/png','base64':base64.b64encode(self.require().screenshot(timeout=10000)).decode()}
    def click_element(self, selector):
        self.require().locator(selector).click(); return {'ok':True}
    def fill_input(self, selector, text):
        self.require().locator(selector).fill(text); return {'ok':True}
    def scroll_page(self, pixels):
        self.require().mouse.wheel(0, max(-10000,min(10000,pixels))); return {'ok':True}
    def get_dom(self): return {'html':redact(self.require().content())[:200000]}
    def get_browser_errors(self): return self.errors[-200:]
    def get_network_errors(self): return self.network[-200:]
    def test_responsive(self, width, height):
        if not (200 <= width <= 3840 and 200 <= height <= 2160): raise ProjectError('Dimensions invalides.')
        p=self.require(); p.set_viewport_size({'width':width,'height':height})
        return p.evaluate('() => ({width: innerWidth, height: innerHeight, overflow: document.documentElement.scrollWidth > innerWidth})')
    def get_performance(self): return self.require().evaluate("() => performance.getEntriesByType('navigation').map(x => x.toJSON())")
    def reload_page(self):
        self.require().reload(timeout=15000, wait_until='domcontentloaded'); return {'ok':True}
    def close(self):
        if self.browser: self.browser.close()
        if self.engine: self.engine.stop()
        self.browser=self.page=self.engine=None
