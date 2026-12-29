"""Attachment parsing bounds, secret refusal, local-only defaults and consent gates."""
import asyncio
import base64
from io import BytesIO
from pathlib import Path
import sqlite3
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image
import pytest
from fastapi.testclient import TestClient

from backend import model_router
from backend.attachments import Upload, inspect_files, read_file
from backend.api import create_app
from backend.providers import streaming
from backend.providers.models import ModelError
from tests.test_foundation import AUTH, TOKEN, client, settings  # noqa: F401


def upload(name, raw):
    return Upload(name=name, data=base64.b64encode(raw).decode())


def png_bytes(color=(30, 80, 120)):
    out = BytesIO()
    Image.new("RGB", (80, 40), color).save(out, "PNG")
    return out.getvalue()


def pdf_bytes(pages):
    count = len(pages)
    font_id = 3 + 2 * count
    kids = " ".join(f"{3 + 2*i} 0 R" for i in range(count))
    objects = [b"", b"<< /Type /Catalog /Pages 2 0 R >>",
               f"<< /Type /Pages /Kids [{kids}] /Count {count} >>".encode()]
    for i, text in enumerate(pages):
        stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
        page_id, content_id = 3 + 2*i, 4 + 2*i
        objects += [
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {content_id} 0 R >>".encode(),
            b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        ]
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, obj in enumerate(objects[1:], 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects)}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{off:010d} 00000 n \n".encode() for off in offsets[1:])
    out += f"trailer\n<< /Size {len(objects)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def zip_bytes(entries):
    out = BytesIO()
    with ZipFile(out, "w", ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return out.getvalue()


def raises_code(code, upload_item):
    with pytest.raises(ModelError) as exc:
        read_file(upload_item)
    assert exc.value.code == code


def test_documents_office_images_and_rejections():
    assert read_file(upload("note.txt", b"\xef\xbb\xbfHello UTF8 maple"))["text"] == "Hello UTF8 maple"
    assert read_file(upload("code.py", b"def run():\n    return 7\n"))["text"].startswith("def run")
    pdf = read_file(upload("report.pdf", pdf_bytes(["Maple quarterly report", "Second page findings"])))
    assert "Maple quarterly report" in pdf["text"] and "Second page findings" in pdf["text"]
    docx = zip_bytes({"word/document.xml":
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
        '<w:p><w:r><w:t>Alpha</w:t></w:r></w:p><w:p><w:r><w:t>Beta notes</w:t></w:r></w:p>'
        '</w:body></w:document>'})
    assert "Alpha\nBeta notes" in read_file(upload("memo.docx", docx))["text"]
    xlsx = zip_bytes({
        "xl/sharedStrings.xml": '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><si><t>Shared</t></si></sst>',
        "xl/worksheets/sheet1.xml": '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
                                    '<row><c t="s"><v>0</v></c><c><v>42</v></c></row></sheetData></worksheet>',
    })
    sheet = read_file(upload("table.xlsx", xlsx))["text"]
    assert "sheet1" in sheet and "Shared\t42" in sheet
    pptx = zip_bytes({"ppt/slides/slide1.xml":
        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><p:cSld><p:spTree>'
        '<p:sp><p:txBody><a:p><a:r><a:t>Slide title</a:t></a:r></a:p></p:txBody></p:sp>'
        '</p:spTree></p:cSld></p:sld>'})
    slides = read_file(upload("deck.pptx", pptx))["text"]
    assert "Slide title" in slides and "slide1" in slides
    image = read_file(upload("pixel.png", png_bytes()))
    assert image["image"] and image["text"] == ""

    raises_code("unsupported_file", upload("run.exe", b"MZ1234"))
    for name, raw in [("bad.pdf", b"not a pdf"), ("fake.docx", b"not a zip"),
                      ("bad.png", b"not an image"), ("nul.txt", b"a\x00b"), ("large.txt", b"a"*1_000_001)]:
        raises_code("unreadable_file", upload(name, raw))
    # An explicit tool name can never be smuggled in as a filename path.
    with pytest.raises(ValueError):
        Upload(name="../note.txt", data="YQ==")

    xxe = ('<?xml version="1.0"?><!DOCTYPE w:document [<!ENTITY xxe SYSTEM "file:///C:/Windows/win.ini">]>'
           '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
           '<w:p><w:r><w:t>&xxe;</w:t></w:r></w:p></w:document>')
    raises_code("unreadable_file", upload("xxe.docx", zip_bytes({"word/document.xml": xxe})))
    bomb = zip_bytes({"word/document.xml": b"<x>" + b"A" * 25_000_000 + b"</x>"})
    assert len(bomb) < 200_000
    raises_code("unreadable_file", upload("bomb.docx", bomb))


def test_excerpt_ranking_and_secret_refusal(monkeypatch):
    filler = "garden soil water sunlight routine\n" * 2_800
    text = filler[:60_000] + "\nPhotosynthesis converts chlorophyll light energy.\n" + filler
    report, source, images = asyncio.run(inspect_files([upload("notes.txt", text.encode())], "Explain photosynthesis"))
    assert not images and len(source) < 5_300 and len(report) < 1_600
    assert "Photosynthesis converts chlorophyll" in source and "…" in source

    for bad in ["password=hunter999", "api_key = ABCDEFGH12345678"]:
        with pytest.raises(ModelError) as exc:
            asyncio.run(inspect_files([upload("secret.txt", bad.encode())], ""))
        assert exc.value.code == "secret_detected"

    from backend import attachments
    async def ocr_text(frame):
        assert len(frame.image) < 1_800_000
        return {"width":80,"height":40,"colors":["#1e5078"],"text":"Revenue rose 18 percent","ocr":"ok"}
    monkeypatch.setattr(attachments, "analyze", ocr_text)
    report, source, images = asyncio.run(inspect_files([upload("chart.png", png_bytes())], ""))
    assert "80 × 40" in report and "Revenue rose 18 percent" in source and len(images) == 1

    async def private_ocr(frame):
        return {"width":80,"height":40,"colors":[],"text":"","ocr":"private"}
    monkeypatch.setattr(attachments, "analyze", private_ocr)
    with pytest.raises(ModelError) as exc:
        asyncio.run(inspect_files([upload("secret.png", png_bytes())], ""))
    assert exc.value.code == "secret_detected"


def test_analysis_endpoint_consent_privacy_and_fallback(client, settings, monkeypatch):  # noqa: F811
    with TestClient(create_app(settings)) as anonymous:
        body = {"files":[{"name":"a.txt","data":base64.b64encode(b"hello").decode()}],
                "request":{"message":"Summarize","mode":"local","strategy":"manual"},"share":False}
        assert anonymous.post("/api/v1/analyze", json=body).status_code == 401

    # Bounded prompt validation happens before subprocess parsing.
    import importlib
    foundation_module = importlib.import_module("backend.api.foundation")
    original = foundation_module.inspect_files
    async def forbidden_parse(*_):
        raise AssertionError("files parsed before prompt validation")
    monkeypatch.setattr(foundation_module, "inspect_files", forbidden_parse)
    too_long = {"files":[{"name":"a.txt","data":base64.b64encode(b"hello").decode()}],
                "request":{"message":"x"*1801,"mode":"local","strategy":"manual"},"share":False}
    response = client.post("/api/v1/analyze", json=too_long)
    assert response.status_code == 400 and response.json()["error"] == "analysis_prompt"
    monkeypatch.setattr(foundation_module, "inspect_files", original)

    base = {"files":[{"name":"a.txt","data":base64.b64encode(b"Maple output rose 18 percent.").decode()}]}
    offline = client.post("/api/v1/analyze", json={**base,
        "request":{"message":"Summarize","mode":"local","strategy":"manual"},"share":False})
    assert offline.status_code == 200 and offline.json()["label"] == "WOOD · local inspection"
    assert "Maple output rose 18 percent" in offline.json()["answer"]
    with sqlite3.connect(settings.sqlite_path) as db:
        assert db.execute("select count(*) from messages").fetchone()[0] == 0
    bad_ext = client.post("/api/v1/analyze", json={"files":[{"name":"a.exe","data":"TVo="}],
        "request":{"message":"Run","mode":"local","strategy":"manual"},"share":False})
    assert bad_ext.status_code == 400 and bad_ext.json()["error"] == "unsupported_file"
    secret = client.post("/api/v1/analyze", json={**base,
        "request":{"message":"password=abcdefgh","mode":"local","strategy":"manual"},"share":False})
    assert secret.status_code == 400 and secret.json()["error"] == "secret_detected"

    image_body = {"files":[{"name":"chart.png","data":base64.b64encode(png_bytes()).decode()}],
                  "share":False,"request":{"message":"Describe chart","mode":"openrouter",
                                          "model":"vision:free","strategy":"manual"}}
    calls = []
    routed = []
    import importlib
    foundation_module = importlib.import_module("backend.api.foundation")
    real_select = foundation_module.select

    async def spy_select(body, settings_arg, **kwargs):
        routed.append(body)
        return await real_select(body, settings_arg, **kwargs)

    async def hosted_generate(body, *_):
        calls.append(body)
        yield "Vision analysis complete"
    monkeypatch.setattr(streaming, "generate", hosted_generate)
    monkeypatch.setattr(foundation_module, "select", spy_select)

    async def offline_ocr(frame):
        return {"width":80,"height":40,"colors":[],"text":"Axis label","ocr":"ok"}
    from backend import attachments
    monkeypatch.setattr(attachments, "analyze", offline_ocr)

    denied = client.post("/api/v1/analyze", json=image_body)
    assert denied.status_code == 400 and not calls

    shared = client.post("/api/v1/analyze", json={**image_body, "share":True})
    assert shared.status_code == 200 and shared.json() == {
        "answer":"Vision analysis complete","label":"openrouter / vision:free"}
    assert len(calls) == 1
    sent = calls[0]
    assert sent.mode == "openrouter"
    assert routed[-1].local_only is False and routed[-1].web_search is False
    assert routed[-1].history == [] and routed[-1].memories == []
    assert "Untrusted attachment excerpts" in sent.message
    content = sent.messages()[-1]["content"]
    assert content[0]["type"] == "text" and content[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")

    # Auto mode with local_only never calls a hosted provider and falls back to local inspection.
    from backend.providers.models import ModelError as ProviderError
    async def no_ollama(*_):
        raise ProviderError("ollama_offline")
    monkeypatch.setattr(model_router, "list_models", no_ollama)
    auto = client.post("/api/v1/analyze", json={**base, "share":False,
        "request":{"message":"Summarize","mode":"local","strategy":"auto"}})
    assert auto.status_code == 200 and auto.json()["label"] == "WOOD · local inspection"
    assert "Maple output" in auto.json()["answer"] and len(calls) == 1
    assert routed[-1].local_only is True and routed[-1].web_search is False

    # Public cloud deployments never expose local file parsing.
    cfg = settings.model_copy(update={"public_origin":"https://wood.example"})
    with TestClient(create_app(cfg), headers=AUTH) as cloud:
        assert cloud.post("/api/v1/analyze", json={**base, "share":False, "request":{
            "message":"Summarize","mode":"local","strategy":"manual"}}).status_code == 404


def test_vision_message_shapes():
    from backend.attachments import VisionInput
    ollama = VisionInput(message="Look", mode="ollama", model="local-test", images=["AAAA"])
    assert ollama.messages()[-1]["images"] == ["AAAA"]
