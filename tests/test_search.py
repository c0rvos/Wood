import asyncio
import json
import httpx
import pytest

from backend import search, model_router
from backend.providers import streaming
from tests.test_wood import ask, client, settings, save_exchange


PAGE = """
<a class="result__a" href="https://example.org/info">Discover the sky</a>
<a class="result__snippet">Learn all about why the sky is blue on this page.</a>
<a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fscience.example%2Fsky">Light &amp; air</a>
<a class="result__snippet">The sky is <b>blue</b> because air scatters shorter wavelengths of sunlight.</a>
<a class="result__a" href="http://localhost:9999">Untrusted</a>
<a class="result__snippet">This result should not appear when searching for the sky.</a>
"""
Q = "Why is the sky blue?"


def test_search_transport(monkeypatch):
    def respond(request):
        assert request.url.host=="html.duckduckgo.com"
        assert dict(request.url.params)=={"q":Q}
        assert "authorization" not in request.headers and "cookie" not in request.headers
        return httpx.Response(200,text=PAGE)
    original=httpx.AsyncClient
    monkeypatch.setattr(httpx,"AsyncClient",lambda **kw:original(transport=httpx.MockTransport(respond),**kw))
    answer=asyncio.run(search.lookup(Q))
    assert answer.startswith("The sky is blue because")
    assert "[Light & air](https://science.example/sky)" in answer and "localhost" not in answer


@pytest.mark.parametrize("query",[
    "How can I recover my password?", "Where does jane@example.org work?",
    "What is in C:\\Users\\notes?", "How do I open http://127.0.0.1?",
    "What is my dog's name?", "Remember this code: 121415", "What is this?\nfile content",
    "Can you explain this confidential document?", "What is a secret API key?",
    "How is your day?", "What is this 555-234-9876?", "I feel lonely", "How do I reset my account?",
])
def test_private_or_personal(query):
    assert search.public_query(query) is None


def test_fallback_only_on_public_miss(client,monkeypatch):
    calls=[]
    async def lookup(query):
        calls.append(query)
        return "Scattering of light."
    monkeypatch.setattr(search,"lookup",lookup)
    on={"web_search":True}
    assert "haven’t learned" in ask(client,Q)["reply"]
    assert "haven’t learned" in ask(client,Q,extra={**on,"local_only":True})["reply"]
    for query in ["Who are you?", "What is my favorite food?", "How old is my cat?", "Hello"]:
        assert ask(client,query,extra=on)["selection"]["provider"]=="local"
    assert not calls
    got=ask(client,Q,extra={**on,"history":[{"provider":"local","question":"private","answer":"notes"}],
                             "memories":["saved fact"],"instructions":"private rules"})
    assert got["selection"]["provider"]=="web" and calls==[Q]
    assert save_exchange(client,Q,got["reply"],provider="web")[1].is_success
    assert "haven’t learned" in ask(client,Q)["reply"]


def test_stream_replaces_uncertain_model_reply(client,monkeypatch):
    async def generate(*_):
        yield "I don’t "
        yield "know."
    async def lookup(query):
        assert query==Q
        return "An excerpt"
    monkeypatch.setattr(streaming,"generate",generate)
    monkeypatch.setattr(search,"lookup",lookup)
    body={"message":Q,"web_search":True,"mode":"ollama","model":"local-test"}
    data=client.post("/api/v1/chat/stream",json=body)
    events=[json.loads(s[6:]) for s in data.text.splitlines() if s.startswith("data: ")]
    assert events[-4]["type"]=="search" and events[-3]["provider"]=="web"
    assert events[-2]["text"]=="An excerpt"
    assert client.post("/api/v1/chat",json=body).json()["reply"]=="An excerpt"


def test_auto_no_model_and_no_results(client,monkeypatch):
    async def installed(*_):
        return []
    async def lookup(query):
        return None
    monkeypatch.setattr(model_router,"list_models",installed)
    monkeypatch.setattr(search,"lookup",lookup)
    result=ask(client,Q,extra={"strategy":"auto","web_search":True})
    assert "couldn’t get a useful web result" in result["reply"]
