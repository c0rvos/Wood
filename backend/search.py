"""Read-only search for short public questions. No site visits or model calls."""
import asyncio
from html.parser import HTMLParser
import re
from urllib.parse import parse_qs, quote, urlsplit

import httpx

from backend.model_router import private_text
from backend.wood import safe, words


ENDPOINT = "https://html.duckduckgo.com/html/"
QUESTION = re.compile(
    r"^(?:who|what|when|where|why|which|how|whose|is|are|can|does|did|do|was|were|"
    r"explain|define|compare|tell me about|give me (?:the |a )?(?:history|definition) of|"
    r"latest|current|meaning of|capital of|population of|weather in|price of)\b", re.I)
PRIVATE = re.compile(
    r"[\x00-\x1f@`\\<>{}\[\]]|://|\bwww\.|(?:^|\s)[~/]\S+|\b(?:\d{1,3}\.){3}\d{1,3}\b|"
    r"\b[\w-]{28,}\b|\d{6,}|(?:\d[\s().+-]*){8,}|"
    r"\b(?:my|mine|our|ours|we|your|you|remember|personal|private|confidential|secret|"
    r"localhost|password|token|credential|passphrase|pin code|address|phone number|email|"
    r"attachment|uploaded|screenshot|clipboard|current file|user profile|previous message|"
    r"medical record|bank account|account number|ssn|offline|local only|do not search|"
    r"don['’]t search|without (?:the )?(?:internet|web|search))\b|"
    r"\b(?:let|help|for|about) us\b|\b(?:api|access|ssh)[ _-]?key\b", re.I)
ABSTENTION = re.compile(
    r"^(?:(?:sorry|i['’]m sorry)[,!. ]+)?(?:i (?:don['’]t|do not) (?:know|have (?:enough|access|information|"
    r"current|real.time|up.to.date|live|reliable))|i (?:can['’]t|cannot|couldn['’]t) "
    r"(?:verify|find|confirm|access|look up)|i(?:['’]m| am) (?:not sure|unsure)|"
    r"i (?:lack|have no) (?:access|information))\b", re.I)


def public_query(text):
    text = re.sub(r"^(?:please |(?:can|could|would) you (?:please )?)", "", text, flags=re.I)
    if len(text)>240 or not safe(text) or PRIVATE.search(text):
        return None
    # Allow impersonal how-to questions but never expand the query with chat context.
    text = re.sub(r"^how (?:do|can|should) i\b", "how to", text, flags=re.I)
    text = re.sub(r"^tell me about\b", "explain", text, flags=re.I)
    if re.search(r"\b(i|me|myself)\b", text, re.I):
        return None
    if not (QUESTION.match(text) or text.endswith(("?", "？", "؟"))):
        return None
    return text if words(text) else None


def source_url(href):
    try:
        url = urlsplit(href)
        if url.netloc == "duckduckgo.com" and url.path == "/l/":
            href = parse_qs(url.query, max_num_fields=12).get("uddg", [""])[0]
            url = urlsplit(href)
        if (url.scheme!="https" or len(href)>700 or private_text(href)
                or re.search(r"[\s\\<>\x00-\x1f]", href)
                or not re.fullmatch(r"(?:[a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}", url.netloc)
                or url.netloc.lower().endswith((".local",".internal",".localhost",".lan",".duckduckgo.com"))
                or url.netloc.lower()=="duckduckgo.com"):
            return None
        return quote(href, safe=":/?#&=%+.,;~-_")
    except ValueError:
        return None


class Results(HTMLParser):
    def __init__(self):
        super().__init__()
        self.link = self.title = self.kind = None
        self.items = []

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        attr = dict(attrs)
        classes = attr.get("class") or ""
        self.kind = None
        if "result__a" in classes.split():
            self.link = source_url(attr.get("href") or "")
            self.title = None
            self.kind = "title"
        elif "result__snippet" in classes.split() and self.link and self.title:
            self.kind = "snippet"
        self.text = []

    def handle_data(self, data):
        if self.kind:
            self.text.append(data)

    def handle_endtag(self, tag):
        if tag!="a" or not self.kind:
            return
        text = " ".join("".join(self.text).split())
        if self.kind=="title":
            self.title = text[:150]
        elif len(text)>=30 and not private_text(text+self.title):
            self.items.append((self.title, text[:480], self.link))
            self.link = None
        self.kind = None


def markdown(text):
    return re.sub(r"([\\`*_{}\[\]()<>#!|~])", r"\\\1", text)


def format_results(query, items):
    terms = set(words(query))
    seen, matches = set(), []
    for title, snippet, link in items:
        host = urlsplit(link).hostname.removeprefix("www.")
        if host in seen or not terms.intersection(words(title+" "+snippet)):
            continue
        seen.add(host)
        matches.append((title, snippet, link, host))
        if len(matches)==8:
            break
    if not matches:
        return None
    # Prefer a self-contained explanation to a teaser such as "Learn about …".
    def quality(item):
        snippet = item[1]
        score = len(terms.intersection(words(snippet))) / len(terms)
        if re.match(r"^(?:Learn|Discover|Find out|Explore|Read|Watch|Click|To understand)\b",snippet,re.I):
            score -= .6
        if query.lower().startswith("why") and re.search(r"\b(because|due to|caused by)\b",snippet,re.I):
            score += .7
        if "?" in snippet:
            score -= .25
        return score
    best = max(matches, key=quality)
    matches.remove(best)
    matches.insert(0,best)
    sources = "\n".join(f"- [{markdown(t)}]({url}) · {host}" for t,_,url,host in matches[:3])
    excerpts="\n\n".join(markdown(snippet) for _,snippet,_,_ in matches[:3])
    return f"{excerpts}\n\n**Web sources**\n\n{sources}"


async def lookup(query):
    try:
        async with asyncio.timeout(9), httpx.AsyncClient(
            trust_env=False, follow_redirects=False, timeout=6,
            headers={"User-Agent":"WOOD/1.0 (local desktop assistant; Python httpx)"}
        ) as client:
            async with client.stream("GET",ENDPOINT,params={"q":query}) as response:
                if response.status_code!=200:
                    return None
                page = bytearray()
                async for chunk in response.aiter_bytes():
                    page.extend(chunk)
                    if len(page)>512_000:
                        return None
        results = Results()
        results.feed(page.decode("utf-8",errors="replace"))
        results.close()
        return format_results(query, results.items)
    except (httpx.HTTPError, TimeoutError, ValueError, AssertionError):
        return None
