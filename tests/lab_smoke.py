"""Talk attachments + Code Lab in Chrome with isolated storage and simulated inference."""
import os
from zipfile import ZipFile
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from PIL import Image
from playwright.sync_api import expect, sync_playwright
import uvicorn

from backend import attachments, desktop, intent, model_router, search
from backend.config import Settings
from backend.providers import keys, streaming


async def installed(*_):
    return ["forest:3b","pine:2b"]


async def fake_ocr(frame):
    return {"width":80,"height":40,"colors":["#1e5078"],"text":"Chart axis maple label","ocr":"ok"}


async def fake_search(*_):
    if _==("pine forest ecology?",):
        return "Pines grow in forests.\n\n**Web sources** · excerpt\n\n- [Forest](https://example.org/forest)"
    raise AssertionError("attachment or lab requests must not trigger web search")


async def scene(*_):
    return '{"background":"#123456","shapes":[["ellipse","#ffaa55",100,100,300,300]]}',"magnitude"


def creation_flow(pc,calls):
    pc.get_by_label("Choose job").click()
    pc.get_by_text("Models by job",exact=True).click()
    pc.get_by_label("Coding model",exact=True).select_option("ollama/pine:2b")
    pc.get_by_label("Create document model").select_option("ollama/forest:3b")
    pc.get_by_label("Web search model").select_option("ollama/pine:2b")
    pc.get_by_label("Image engine").select_option("drawing")
    pc.get_by_text("Custom job",exact=True).click()
    pc.get_by_label("Job name").fill("Newsletter")
    pc.get_by_label("Match these phrases",exact=False).fill("weekly update")
    pc.get_by_label("Instructions for this job").fill("Use three paragraphs")
    pc.get_by_text("Add job",exact=True).click()
    pc.get_by_label("Newsletter model").select_option("ollama/forest:3b")
    pc.get_by_text("Save changes",exact=True).click()
    expect(pc.locator(".preferences")).to_have_count(0)
    pc.reload()
    field=pc.get_by_label("Message WOOD")
    def send(question):
        field.fill(question)
        field.press("Enter")
    send("Write Python code for a greeting")
    expect(pc.locator(".code-block").last).to_contain_text("Hello")
    assert calls[-1].model=="pine:2b" and "fenced blocks" in calls[-1].instructions
    with pc.expect_download() as source:
        pc.get_by_text("Download .py",exact=True).last.click()
    assert source.value.path().read_text().strip()=="print('Hello')"
    pc.get_by_text("Open in Code Lab",exact=True).last.click()
    expect(pc.locator(".cm-content")).to_contain_text("print('Hello')")
    expect(pc.get_by_label("Language",exact=True)).to_have_value("py")
    pc.once("dialog",lambda d:d.accept())
    pc.locator(".lab-exit").click()
    send("Create a Word document about trees")
    expect(pc.locator(".answer").last).to_contain_text("Tree report")
    assert calls[-1].model=="forest:3b"
    files=pc.locator(".document-files").last
    with pc.expect_download() as doc:
        files.get_by_text("Word (.docx)",exact=True).click()
    assert doc.value.suggested_filename == "Tree report.docx"
    with ZipFile(doc.value.path()) as archive:
        assert b"Tree report" in archive.read("word/document.xml")
    with pc.expect_download() as pdf:
        files.get_by_text("PDF",exact=True).click()
    assert pdf.value.suggested_filename == "Tree report.pdf"
    assert pdf.value.path().read_bytes().startswith(b"%PDF-")
    send("Make it shorter")
    expect(pc.locator(".answer").last).to_contain_text("Shorter report")
    assert calls[-1].model=="forest:3b" and calls[-1].history[-1].answer.startswith("# Tree report")
    send("Search the web for pine forest ecology")
    expect(pc.locator(".answer").last).to_contain_text("Web sources")
    assert calls[-1].model=="pine:2b" and not calls[-1].history and "Pines grow" in calls[-1].message
    send("Generate an image of the sun")
    expect(pc.locator(".rendered-picture")).to_be_visible()
    with pc.expect_download() as image:
        pc.get_by_text("Download PNG").click()
    assert Image.open(image.value.path()).size==(768,768)
    send("Draft our weekly update")
    expect(pc.locator(".answer").last).to_contain_text("Newsletter ready")
    assert calls[-1].model=="forest:3b" and all("Generated image" not in t.answer for t in calls[-1].history)
    pc.get_by_role("button",name="Edit prompt").last.click()
    expect(field).to_have_value("Draft our weekly update")
    if os.getenv("WOOD_CHAT_SHOT"):
        pc.screenshot(path=os.environ["WOOD_CHAT_SHOT"])


def run_browser(origin, host, root, calls):
    notes = root / "maple-notes.txt"
    notes.write_text("Maple syrup output increased eighteen percent in spring.", encoding="utf-8")
    secret = root / "secret-notes.txt"
    secret.write_text("password=hunter999", encoding="utf-8")
    png = root / "chart.png"
    Image.new("RGB", (80, 40), (30, 80, 120)).save(png)

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        pc = browser.new_page(viewport={"width":1280, "height":860})
        pc.set_default_timeout(10000)
        pc.on("pageerror", lambda e: (_ for _ in ()).throw(AssertionError(str(e))))

        def send_button():
            return pc.get_by_role("button", name="Send message")

        def prefs(value):
            value = {"jobs":{}, "autoModels":[], **value}
            pc.wait_for_function("() => localStorage.getItem('wood:ready-jobs-v1')==='1'")
            pc.wait_for_timeout(150)
            pc.evaluate("(v)=>localStorage.setItem('wood:preferences',JSON.stringify(v))", value)
            pc.reload()

        pc.goto(origin + host.boot)
        prefs({"auto":True,"compare":False,"mode":"local","models":{"ollama":"forest:3b"},"localOnly":False})

        picker = pc.locator(".composer input[type=file]")
        picker.set_input_files([str(notes), str(png)])
        expect(pc.locator(".attached button")).to_have_count(2)
        pc.get_by_role("button", name="Remove maple-notes.txt").click()
        expect(pc.locator(".attached button")).to_have_count(1)
        picker.set_input_files([str(notes)])
        expect(pc.locator(".attached button")).to_have_count(2)
        send_button().click()
        expect(pc.locator(".answer").last).to_contain_text("Local vision answer about maple.")
        assert calls and calls[-1].messages()[-1].get("images"), "expected image payload for local vision"
        assert "Maple syrup output" in calls[-1].message
        assert "data:image/png;base64," not in pc.content(), "preview base64 must leave DOM after send"
        expect(pc.locator(".attached button")).to_have_count(0)
        # Analysis excerpts stay out of manual WOOD Local teaching and later model history.
        assert pc.get_by_role("button", name="Teach WOOD").count() == 0
        pc.get_by_label("Message WOOD").fill("Audit this code carefully")
        pc.get_by_label("Message WOOD").press("Enter")
        expect(pc.locator(".answer").last).to_contain_text("Joint analysis")
        assert all(not body.history and not body.memories for body in calls[-4:])

        prefs({"auto":False,"compare":False,"mode":"openrouter","models":{"openrouter":"vision:free"},"localOnly":False})
        picker = pc.locator(".composer input[type=file]")
        hosted_before = sum(1 for c in calls if c.mode == "openrouter")
        picker.set_input_files([str(png)])
        pc.once("dialog", lambda d: d.dismiss())
        send_button().click()
        expect(pc.locator(".answer").last).to_contain_text("Chart axis maple label")
        assert sum(1 for c in calls if c.mode == "openrouter") == hosted_before

        picker.set_input_files([str(png)])
        pc.once("dialog", lambda d: d.accept())
        send_button().click()
        expect(pc.locator(".answer").last).to_contain_text("Hosted vision reply.")
        assert sum(1 for c in calls if c.mode == "openrouter") == hosted_before + 1
        hosted = calls[-1]
        assert hosted.mode == "openrouter" and isinstance(hosted.messages()[-1]["content"], list)
        assert any(part.get("type") == "image_url" for part in hosted.messages()[-1]["content"])

        picker.set_input_files([str(secret)])
        pc.once("dialog", lambda d: d.accept())
        send_button().click()
        expect(pc.locator(".chat-error")).to_contain_text("credential")
        expect(pc.get_by_role("button", name="Remove secret-notes.txt")).to_be_visible()
        pc.get_by_role("button", name="Remove secret-notes.txt").click()

        # Code Lab: syntax check, local assistant, draft proposal + dirty protection.
        pc.locator(".work-modes").get_by_text("Code Lab").click()
        pc.locator(".lab-grid").wait_for()
        pc.locator('img[src="/doctor.png"]').first.wait_for()
        assert pc.evaluate("document.querySelector('img[src=\"/doctor.png\"]').naturalWidth") > 0
        pc.get_by_text("Load an example").click()
        pc.get_by_role("button", name="Check syntax").click()
        expect(pc.locator(".editor-foot")).to_contain_text("No syntax errors")
        pc.get_by_role("button", name="Find bugs").click()
        expect(pc.locator(".lab-result").last).to_contain_text("Found edge case: guard empty input.")
        pc.get_by_label("Ask Dr. WOOD").fill("Make the function return 42")
        pc.get_by_role("button", name="Generate draft").click()
        expect(pc.get_by_role("button", name="Use as draft")).to_be_visible()
        pc.get_by_role("button", name="Use as draft").click()
        expect(pc.locator(".cm-content")).to_contain_text("const answer = 42")
        assert "```" not in pc.locator(".cm-content").inner_text()
        pc.keyboard.press("Control+n")
        expect(pc.locator(".bench:visible > .lab-grid .cm-content")).to_have_text("")
        pc.keyboard.press("Control+p")
        pc.get_by_label("Search commands").fill("Find bugs")
        pc.get_by_label("Search commands").press("Enter")
        expect(pc.locator(".cm-content:visible")).to_contain_text("const answer = 42")
        pc.get_by_role("button",name="Toggle editor").click()
        expect(pc.locator(".cm-content:visible")).to_have_count(0)
        pc.get_by_role("button",name="Toggle editor").click()

        pc.once("dialog", lambda d: d.dismiss())
        pc.locator(".lab-exit").click()
        expect(pc.locator("dialog[data-panel=developer]")).to_be_visible()
        pc.once("dialog", lambda d: d.accept())
        pc.locator(".lab-exit").click()
        pc.locator("dialog[data-panel=developer]").wait_for(state="hidden")

        # Reopening remounts a clean editor and responsive layout stacks cleanly.
        pc.locator(".work-modes").get_by_text("Code Lab").click()
        pc.locator(".lab-grid").wait_for()
        expect(pc.locator(".cm-content")).to_have_text("")
        pc.locator(".bench-tabs").get_by_text("Projects").click()
        pc.get_by_role("button",name="Open folder").click()
        pc.locator(".dev-list").get_by_text("sum.js",exact=True).click()
        pc.get_by_role("button",name="Open in session").click()
        pc.get_by_role("button",name="Reference a file").click()
        pc.locator(".reference-picker").get_by_text("types.ts").click()
        pc.locator(".lab-grid:visible").get_by_label("Lab model").select_option("ollama:pine:2b")
        pc.get_by_role("button",name="Find bugs").click()
        expect(pc.locator(".lab-result:visible").last).to_contain_text("Found edge case")
        assert calls[-1].mode=="ollama" and calls[-1].model=="pine:2b" and "type Amount" in calls[-1].message
        editor=pc.locator(".cm-content:visible")
        expect(editor).to_contain_text("const total = 5")
        editor.click()
        pc.keyboard.press("Control+a")
        pc.keyboard.insert_text("const total = 8")
        pc.get_by_role("button",name="Review diff").click()
        expect(pc.locator(".lab-overlay")).to_contain_text("+const total = 8")
        assert (root/"project/sum.js").read_text()=="const total = 5"
        pc.get_by_role("button",name="Approve · Save file").click()
        expect(pc.locator(".lab-overlay")).to_have_count(0)
        assert (root/"project/sum.js").read_text()=="const total = 8"
        if os.getenv("WOOD_SHOT"):
            pc.screenshot(path=os.environ["WOOD_SHOT"])
        pc.set_viewport_size({"width":620, "height":800})
        expect(pc.locator(".lab-grid:visible")).to_be_visible()
        direction = pc.locator(".lab-grid:visible").evaluate("e=>getComputedStyle(e).flexDirection")
        assert direction == "column"
        overflow = pc.evaluate("document.querySelector('dialog[data-panel=developer]').scrollWidth > window.innerWidth")
        assert not overflow
        pc.once("dialog", lambda d: d.accept())
        pc.locator(".lab-exit").click()
        field=pc.get_by_label("Message WOOD")
        field.fill("I want an appoitement at 15/Mar/27 at 3 pm")
        field.press("Enter")
        expect(pc.locator(".run-panel")).to_contain_text("2027-03-15 15:00")
        pc.get_by_role("button",name="Approve step 1").click()
        expect(pc.locator(".run-panel")).to_contain_text("Scheduled in Calendar")
        expect(pc.locator(".work-modes").get_by_text("Talk")).to_have_attribute("aria-pressed","true")
        field.fill("Every weekday at 8 am, show my agenda and pick my top task")
        field.press("Enter")
        pc.get_by_role("button",name="Draft with AI").click()
        expect(pc.get_by_label("Step 2")).to_have_value("focus")
        expect(pc.get_by_label("Enable automatic check-ins")).not_to_be_checked()
        pc.get_by_role("button",name="Save workflow").click()
        expect(pc.get_by_text("Run now",exact=True)).to_be_visible()
        pc.keyboard.press("Escape")
        pc.set_viewport_size({"width":1280,"height":860})
        prefs({"auto":True,"compare":False,"mode":"local","localOnly":False})
        creation_flow(pc,calls)
        browser.close()


def main():
    with TemporaryDirectory() as tmp, socket.socket() as sock:
        root = Path(tmp)
        sock.bind(("127.0.0.1", 0))
        address = f"127.0.0.1:{sock.getsockname()[1]}"
        origin = "http://" + address
        calls = []

        async def recorded(body, *args):
            calls.append(body)
            if "Choose two" in body.instructions:
                yield '{"workers":[0,1]}'
            elif "Resolve conflicting" in body.instructions:
                yield "Joint analysis"
            elif "Use three paragraphs" in body.instructions:
                yield "Newsletter ready"
            elif "WOOD creates the Word and PDF files" in body.instructions:
                yield "# Shorter report" if body.message=="Make it shorter" else "# Tree report\n\nPines & oaks."
            elif "fenced blocks" in body.instructions:
                yield "```python\nprint('Hello')\n```"
            elif body.mode == "openrouter":
                yield "Hosted vision reply."
            elif body.message.startswith("Return only"):
                yield "```js\nconst answer = 42\n```"
            elif "Untrusted source follows:" in body.message:
                yield "Found edge case: guard empty input."
            else:
                yield "Local vision answer about maple."

        with patch.object(desktop, "HOST", address), patch.object(desktop, "ORIGIN", origin), \
             patch.object(keys, "CONFIG_JSON", root / "providers.json"), patch.object(keys, "get", lambda *_: "test-key"), \
             patch.object(model_router, "list_models", installed), \
             patch("backend.api.list_models",installed), \
             patch("backend.creation.checkpoints",return_value=[]),patch("backend.creation.models.local_task",scene), \
             patch.object(intent,"local_json",return_value=None), \
             patch.object(streaming, "generate", recorded), \
             patch.object(attachments, "analyze", fake_ocr), patch.object(search, "lookup", fake_search):
            project=root/"project"
            project.mkdir()
            (project/"sum.js").write_text("const total = 5")
            (project/"types.ts").write_text("type Amount = number")
            host = desktop.DesktopHost(Settings(_env_file=None, api_token="dummy"*9, sqlite_path=root / "wood.db"),picker=lambda:str(project))
            server = uvicorn.Server(uvicorn.Config(host, interface="asgi3", log_level="error", ws="none"))
            thread = Thread(target=server.run, kwargs={"sockets":[sock]}, daemon=True)
            thread.start()
            try:
                run_browser(origin, host, root, calls)
            finally:
                server.should_exit = True
                thread.join(timeout=8)
            assert not thread.is_alive()
    print("Talk, job assignments, PNG, DOCX, code export and handoff, search, privacy, workspace and automation passed.")


if __name__ == "__main__":
    main()
