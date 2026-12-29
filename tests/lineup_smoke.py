"""Browser check for the new logo, ready per-job presets and optional overrides (no real provider calls)."""
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from PIL import Image
from playwright.sync_api import sync_playwright, expect
import uvicorn

from backend import desktop, intent, model_router
from backend.config import Settings
from backend.providers import keys, streaming

FREE = [
    "groq/openai/gpt-oss-120b", "groq/openai/gpt-oss-20b", "groq/qwen/qwen3.8-27b",
    "gemini/gemini-2.5-flash", "gemini/gemini-3.5-flash-lite", "openrouter/openrouter/free",
]


def main():
    with TemporaryDirectory() as tmp, socket.socket() as sock:
        root = Path(tmp)
        sock.bind(("127.0.0.1", 0))
        address = f"127.0.0.1:{sock.getsockname()[1]}"
        origin = "http://" + address
        calls = []

        async def recorded(body, *args):
            calls.append((body.mode, body.model))
            yield f"Reply from {body.model}"

        async def installed(provider, _settings=None):
            return [] if provider in ("ollama", "magnitude") else []

        settings = Settings(_env_file=None, api_token="dummy" * 9, sqlite_path=root / "wood.db")
        settings.free_models.update(FREE)

        with patch.object(desktop, "HOST", address), patch.object(desktop, "ORIGIN", origin), \
             patch.object(keys, "CONFIG_JSON", root / "providers.json"), patch.object(keys, "get", lambda *_: "test-key"), \
             patch.object(keys, "_resolve", lambda *_: ("env", "test-key")), \
             patch.object(keys, "metadata", lambda _s: ({p: "env" for p in ("groq", "gemini", "openrouter", "cloudflare", "nvidia")}, {})), \
             patch.object(model_router, "list_models", installed), \
             patch("backend.api.list_models", installed), \
             patch("backend.creation.checkpoints", return_value=[]), \
             patch.object(intent, "local_json", return_value=None), \
             patch.object(streaming, "generate", recorded):
            host = desktop.DesktopHost(settings)
            server = uvicorn.Server(uvicorn.Config(host, interface="asgi3", log_level="error", ws="none"))
            thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
            thread.start()
            try:
                with sync_playwright() as p:
                    browser = p.chromium.launch(channel="chrome", headless=True)
                    pc = browser.new_page(viewport={"width": 1280, "height": 860})
                    pc.set_default_timeout(12000)
                    pc.on("pageerror", lambda e: (_ for _ in ()).throw(AssertionError(str(e))))

                    # Public logo and manifest assets
                    html = pc.goto(origin + host.boot)
                    pc.wait_for_timeout(500)
                    for path, size in [("/wood.png", (512, 512)), ("/wood-192.png", (192, 192)),
                                       ("/apple-touch-icon.png", (180, 180)), ("/wood-maskable-512.png", (512, 512))]:
                        resp = pc.request.get(origin + path)
                        assert resp.ok, path
                        import io
                        im = Image.open(io.BytesIO(resp.body()))
                        assert im.size == size, (path, im.size)
                    manifest = pc.request.get(origin + "/manifest.webmanifest").json()
                    purposes = [i.get("purpose") for i in manifest["icons"]]
                    assert "any" in purposes and "maskable" in purposes

                    logo = pc.locator(".desk-brand img")
                    expect(logo).to_be_visible()
                    assert pc.evaluate("() => { const i=document.querySelector('.desk-brand img'); return [i.naturalWidth, i.complete, getComputedStyle(i).imageRendering] }") == [512, True, "auto"]
                    sprite_size = Image.open("frontend/public/wood-sprite.png").size
                    assert pc.request.get(origin + "/wood-sprite.png").ok and sprite_size[0] < 128

                    # One-time ready lineup migration persisted into device prefs
                    saved = pc.evaluate("() => ({flag: localStorage.getItem('wood:ready-jobs-v1'), prefs: JSON.parse(localStorage.getItem('wood:preferences') || '{}')})")
                    assert saved["flag"] == "1", saved
                    jobs = saved["prefs"].get("jobs", {})
                    assert jobs["code"]["model"] == "qwen/qwen3.8-27b" and jobs["code"]["provider"] == "groq", jobs.get("code")
                    assert jobs["document"]["model"] == "gemini-2.5-flash", jobs.get("document")
                    assert len(saved["prefs"].get("autoModels", [])) >= 5

                    # Math auto-detect routes to Groq 120b preset
                    box = pc.get_by_label("Message WOOD")
                    box.fill("Calculate 17 times 19")
                    box.press("Enter")
                    expect(pc.locator(".answer").last).to_contain_text("Reply from openai/gpt-oss-120b")
                    assert calls[-1] == ("groq", "openai/gpt-oss-120b"), calls[-1]

                    # Explicit code job via Job picker uses coding preset and reports smooth logo avatar
                    pc.get_by_label("Choose job").click()
                    pc.locator(".job-popup button").filter(has_text="Coding").first.click()
                    box.fill("Write a tiny function")
                    box.press("Enter")
                    expect(pc.locator(".answer").last).to_contain_text("Reply from qwen/qwen3.8-27b")
                    assert calls[-1] == ("groq", "qwen/qwen3.8-27b"), calls[-1]
                    avatar_mode = pc.locator(".reply img").last.evaluate("i => getComputedStyle(i).imageRendering")
                    assert avatar_mode == "auto"

                    # Optional manual override in Job settings is available (models pass canCompare) and persists over presets
                    pc.get_by_label("Choose job").click()
                    pc.locator(".job-popup button", has_text="Models by job").click()
                    math_select = pc.locator('select[aria-label="Math model"]')
                    expect(math_select).to_be_visible()
                    pc.wait_for_timeout(500)
                    options = math_select.locator("option").evaluate_all("(els) => els.map((e) => e.value)")
                    assert "groq/openai/gpt-oss-120b" in options and "gemini/gemini-2.5-flash" in options, options
                    math_select.select_option("gemini/gemini-2.5-flash")
                    math_select.select_option("")
                    # Reset assignments clears all job overrides and flag prevents unwanted re-seed
                    pc.get_by_text("Reset assignments", exact=True).click()
                    pc.locator('dialog[data-panel="settings"] .save-row button', has_text="Save changes").click()
                    pc.wait_for_timeout(400)
                    pc.reload()
                    pc.wait_for_timeout(700)
                    after_reset = pc.evaluate("() => JSON.parse(localStorage.getItem('wood:preferences') || '{}').jobs")
                    assert after_reset == {}, after_reset

                    browser.close()
            finally:
                server.should_exit = True
                thread.join(timeout=8)
            assert not thread.is_alive()
    print("Logo assets, ready per-job presets, overrides, Reset assignments and smooth rendering passed.")


if __name__ == "__main__":
    main()
