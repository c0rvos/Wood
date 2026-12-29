"""Desktop Talk in Chrome with isolated storage and simulated inference."""
import asyncio
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright
import uvicorn

from backend import desktop, model_router
from backend.config import Settings
from backend.providers import keys, streaming
from backend.providers.models import ModelError


async def installed(*_):
    return ["forest:3b"]


async def generate(body,*_):
    yield f"Reply from {body.model}. "
    if body.message=="Cancel this":
        await asyncio.Event().wait()
    if body.message=="Try again" and body.model=="second:free":
        raise ModelError("rate_limit")
    await asyncio.sleep(.25)
    yield "Complete."


def exercise(host,origin):
    with sync_playwright() as p:
        browser=p.chromium.launch(channel="chrome",headless=True)
        pc=browser.new_page(viewport={"width":1200,"height":820})
        pc.set_default_timeout(8000)
        pc.goto(origin+host.boot)

        def button(label):
            return pc.get_by_role("button",name=label,exact=True)

        def send(text):
            field=pc.get_by_label("Message WOOD")
            field.fill(text)
            field.press("Enter")

        send("/models")
        button("Compare").click()
        button("API provider").click()
        pc.get_by_label("API provider").select_option("openrouter")
        pc.get_by_label("API key").fill("fake-smoke-key")
        button("Save key").click()
        button("Remove saved key").wait_for()
        for model in ("first:free","second:free"):
            pc.get_by_label("Model ID").fill(model)
            button("Add to comparison").click()
        button("Ollama").click()
        pc.get_by_label("Model ID").fill("forest:3b")
        button("Add to comparison").click()
        button("Save changes").click()
        pc.locator("dialog").wait_for(state="hidden")
        expect(button("Compare · 3")).to_be_visible()
        # Lose the first save and retry the entire batch with the same revision.
        pc.route("**/messages",lambda route:route.abort(),times=1)
        send("Three perspectives")
        expect(pc.locator(".comparison-cards .answer")).to_have_count(3)
        button("Retry save").click()
        expect(button("Retry save")).to_have_count(0)
        pc.locator(".comparison-heading").first.click()
        expect(pc.locator(".comparison-heading")).to_have_count(1)
        pc.locator(".comparison-heading").first.click()
        pc.reload()
        button("Three perspectives").click()
        expect(pc.locator(".turn")).to_have_count(1)
        expect(pc.locator(".comparison-cards .answer")).to_have_count(3)
        send("Try again")
        expect(pc.locator(".turn").last.locator(".answer")).to_have_count(2)
        expect(pc.locator(".chat-error")).to_contain_text("second:free")
        send("Cancel this")
        expect(pc.locator(".comparison-cards .live-text")).to_have_count(3)
        button("Stop response").click()
        expect(pc.get_by_label("Message WOOD")).to_have_value("Cancel this")
        expect(pc.locator(".turn")).to_have_count(2)
        browser.close()


def main():
    with TemporaryDirectory() as tmp, socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        address=f"127.0.0.1:{sock.getsockname()[1]}"
        origin="http://"+address
        with patch.object(desktop,"HOST",address),patch.object(desktop,"ORIGIN",origin), \
             patch.object(keys,"CONFIG_JSON",Path(tmp)/"providers.json"),patch.object(keys,"saved",lambda *_:None), \
             patch.object(model_router,"list_models",installed),patch.object(streaming,"generate",generate):
            host=desktop.DesktopHost(Settings(_env_file=None,api_token="dummy"*9,sqlite_path=Path(tmp)/"wood.db"))
            server=uvicorn.Server(uvicorn.Config(host,interface="asgi3",log_level="error",ws="none"))
            thread=Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
            thread.start()
            try:
                exercise(host,origin)
            finally:
                server.should_exit=True
                thread.join(timeout=8)
            assert not thread.is_alive()
    print("Parallel model selection, batch retry, history, partial success and stop passed.")


if __name__=="__main__":
    main()
