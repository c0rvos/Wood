"""Visible, temporary research browser. Only public documentation and reference pages."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from threading import Timer
from typing import Literal
from urllib.parse import quote_plus, urljoin, urlsplit
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from backend.model_router import private_text
from backend.providers.models import ModelError

SITES = {
    "python": "https://docs.python.org/3/search.html?q=",
    "mdn": "https://developer.mozilla.org/en-US/search?q=",
}
HOSTS = {urlsplit(site).hostname for site in SITES.values()}


def permitted(url):
    try:
        parts = urlsplit(url)
        return parts.scheme=="https" and parts.netloc in HOSTS and "\\" not in url
    except ValueError:
        return False


def guard(route):
    """Validate every redirect; Playwright's continue_ would only intercept the first hop."""
    from playwright.sync_api import Error
    request = route.request
    url = request.url
    try:
        if request.method == "GET" and request.resource_type not in ("media", "websocket"):
            for _ in range(5):
                if not permitted(url) or urlsplit(url).hostname != urlsplit(request.url).hostname:
                    break
                response = route.fetch(url=url, max_redirects=0, timeout=8000)
                try:
                    if not 300 <= response.status < 400:
                        route.fulfill(response=response)
                        return
                    url = urljoin(url, response.headers["location"])
                finally:
                    response.dispose()
    except (Error, KeyError, ValueError):
        pass
    with suppress(Error):
        route.abort()


class BrowserAction(BaseModel):
    model_config = ConfigDict(extra="forbid",str_strip_whitespace=True)
    session: UUID
    action: Literal["search","follow","read","down","up","back","close"]
    site: Literal["python","mdn"] = "python"
    query: str = Field(default="", max_length=200)
    link: str = Field(default="",max_length=2048)


class Browser:
    def __init__(self):
        self.pool = ThreadPoolExecutor(max_workers=1,thread_name_prefix="wood-browser")
        self.session = self.driver = self.browser = self.page = self.timer = None
        self.links = {}

    def close(self):
        if self.timer:
            self.timer.cancel()
        for item,method in ((self.browser,"close"),(self.driver,"stop")):
            if item:
                try:
                    getattr(item,method)()
                except Exception:
                    pass
        self.session = self.driver = self.browser = self.page = self.timer = None
        self.links = {}

    def shutdown(self):
        self.pool.submit(self.close).result()
        self.pool.shutdown(wait=True, cancel_futures=True)

    def _start(self, session):
        from playwright.sync_api import sync_playwright, Error
        self.driver = sync_playwright().start()
        for channel in ("msedge","chrome"):
            try:
                self.browser = self.driver.chromium.launch(channel=channel,headless=False,
                                                          chromium_sandbox=True,timeout=6000)
                break
            except Error:
                continue
        if not self.browser:
            self.close()
            raise ModelError("browser_missing",503)
        context = self.browser.new_context(accept_downloads=False,service_workers="block")
        context.route("**/*",guard)
        context.route_web_socket("**/*",lambda socket:socket.close())
        self.page = context.new_page()
        self.page.on("popup",lambda popup:popup.close())
        self.page.set_default_timeout(10000)
        self.session = session

    def _apply(self, body):
        if self.page and self.page.is_closed():
            self.close()
        if self.session and self.session!=body.session:
            raise ModelError("browser_busy",409)
        if body.action=="close":
            self.close()
            return {"closed":True}
        if body.action=="search":
            if not body.query or private_text(body.query):
                raise ModelError("invalid_search")
            if not self.page:
                self._start(body.session)
        if not self.page:
            raise ModelError("browser_expired",409)
        if self.timer:
            self.timer.cancel()
        self.timer = Timer(300,lambda:self.pool.submit(self.close))
        self.timer.daemon = True
        self.timer.start()
        page = self.page
        if body.action=="search":
            page.goto(SITES[body.site]+quote_plus(body.query),wait_until="domcontentloaded")
        elif body.action=="follow":
            if body.link not in self.links or not permitted(body.link):
                raise ModelError("link_unavailable")
            page.goto(body.link,wait_until="domcontentloaded")
        elif body.action=="back":
            page.go_back(wait_until="domcontentloaded")
        elif body.action in ("down","up"):
            page.mouse.wheel(0,600 if body.action=="down" else -600)
        if not permitted(page.url):
            self.close()
            raise ModelError("link_unavailable")
        area = page.locator('main, [role="main"], #content, .document').first
        for site, selector in (("python","#search-results"), ("mdn",".site-search__results")):
            if page.url.startswith(SITES[site]):
                from playwright.sync_api import TimeoutError
                results = page.locator(selector).first
                with suppress(TimeoutError):
                    results.locator("a[href]").first.wait_for(timeout=3000)
                if results.count():
                    area = results
                break
        if not area.count():
            area = page.locator("body")
        pairs = area.locator("a[href]").evaluate_all(
            "els => els.slice(0,150).map(a=>[a.href,a.innerText.trim().slice(0,120)])")
        self.links = {}
        for href,label in pairs:
            if label and permitted(href) and len(href)<=2048 and href.split("#")[0]!=page.url.split("#")[0]:
                self.links[href]=label
                if len(self.links)>=25:
                    break
        return {"title":page.title()[:200],"text":area.inner_text()[:6000],"url":page.url,
                "links":[{"url":href,"label":label} for href,label in self.links.items()]}

    def perform(self, body: BrowserAction):
        try:
            return self.pool.submit(self._apply,body).result(timeout=28)
        except ModelError:
            raise
        except Exception:
            self.pool.submit(self.close)
            raise ModelError("browser_failed",503) from None
