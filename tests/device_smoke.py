"""Opt-in PWA smoke test: two independent Chromium profiles, isolated HTTPS, mock Supabase."""
from datetime import datetime,timezone,timedelta
import ipaddress
import base64
import hashlib
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from playwright.sync_api import sync_playwright
import uvicorn

from backend.auth.sessions import Session, Sessions
from backend.cloud import Cloud
from backend.config import Settings
from backend.database.sqlite import SQLite
from backend.providers import keys


def certificate(root):
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    issuer=x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME,"localhost")])
    now=datetime.now(timezone.utc)
    cert=(x509.CertificateBuilder().subject_name(issuer).issuer_name(issuer).public_key(key.public_key())
          .serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=1))
          .not_valid_after(now+timedelta(hours=1)).add_extension(
              x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]),False)
          .sign(key,hashes.SHA256()))
    (root/"test.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (root/"test.key").write_bytes(key.private_bytes(serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    public=key.public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
    return base64.b64encode(hashlib.sha256(public).digest()).decode()


def exercise(origin, test_certificate):
    with sync_playwright() as runtime:
        browser=runtime.chromium.launch(channel="chrome",headless=True,
            args=["--ignore-certificate-errors-spki-list="+test_certificate])
        pages=[]
        errors=[]
        for width,height in [(1366,800),(390,844)]:
            context=browser.new_context(viewport={"width":width,"height":height},
                                        is_mobile=width<500,has_touch=width<500)
            page=context.new_page()
            page.set_default_timeout(10000)
            page.on("pageerror",lambda exc:errors.append(str(exc)))
            page.on("response",lambda r: print("HTTP",r.status,r.url,flush=True) if r.status>=400 else None)
            page.on("console",lambda msg:print(msg.text[:220],flush=True) if msg.type=="error" else None)
            page.goto(origin,wait_until="networkidle")
            page.locator('input[type=email]').fill("owner@example.invalid")
            page.locator('input[type=password]').fill("test-only")
            page.get_by_role("button",name="Sign in").click()
            page.get_by_label("Assistant tools").click()
            page.get_by_role("button",name="Workflows",exact=False).click()
            page.get_by_text("New workflow",exact=True).wait_for()
            assert not page.locator("[aria-label='Developer workspace']").count()
            assert page.locator("dialog").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
            pages.append(page)
        pc,phone=pages
        pc.get_by_text("New workflow",exact=True).click()
        pc.get_by_label("Workflow name").fill("Check my morning")
        pc.get_by_text("Add step",exact=True).click()
        pc.get_by_placeholder("Task due today").fill("Water the plants")
        pc.get_by_role("button",name="Save workflow").click()
        pc.get_by_role("button",name="Run now").click()
        pc.get_by_text("Open Build",exact=True).wait_for()
        phone.get_by_text("Inbox",exact=True).click()
        phone.get_by_text("Open Build",exact=True).click()
        phone.get_by_text("Water the plants",exact=False).first.wait_for()
        assert phone.evaluate("async()=> (await (await fetch('/api/v1/tasks',{headers:{'X-Wood-Client':'local'}})).json()).length") == 0
        phone.get_by_role("button",name="Approve step 1",exact=True).click()
        phone.locator(".run-title").get_by_text("Completed",exact=True).wait_for()
        assert pc.evaluate("async()=> (await (await fetch('/api/v1/tasks',{headers:{'X-Wood-Client':'local'}})).json())[0].text") == "Water the plants"
        phone.wait_for_function("navigator.serviceWorker.controller !== null")
        assert phone.evaluate("async()=> (await caches.keys()).includes('wood-public-v2')")
        phone.context.set_offline(True)
        phone.reload(wait_until="domcontentloaded")
        phone.get_by_text("WOOD is offline").wait_for()
        assert not errors,errors
        print("Desktop and mobile profiles: session, workflow, approval boundary and PWA offline fallback passed")
        browser.close()


def main():
    with TemporaryDirectory() as tmp,socket.socket() as sock:
        root=Path(tmp)
        sock.bind(("127.0.0.1",0))
        origin=f"https://127.0.0.1:{sock.getsockname()[1]}"
        cert=certificate(root)
        cfg=Settings(_env_file=None,api_token="dummy"*8,public_origin=origin,sqlite_path=root/"wood.sqlite3",
            supabase_url="https://demo.supabase.co",supabase_publishable_key="sb_publishable_test",
            supabase_owner_id="cafecafe-1111-1111-1111-111111111111")
        async def login(*args,**kwargs):
            return Session(str(cfg.supabase_owner_id),expires=monotonic()+300)
        with patch.object(Sessions,"exchange",login),patch.object(keys,"CONFIG_JSON",root/"missing.json"),\
                patch("backend.api.foundation.Supabase",lambda *_:SQLite(cfg.sqlite_path)):
            server=uvicorn.Server(uvicorn.Config(Cloud(cfg),interface="asgi3",log_level="warning",access_log=False,
                ssl_certfile=str(root/"test.pem"),ssl_keyfile=str(root/"test.key")))
            thread=Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
            thread.start()
            try:
                exercise(origin,cert)
            finally:
                server.should_exit=True
                thread.join(8)


if __name__=="__main__":
    main()
