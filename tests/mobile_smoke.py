"""Windows + disposable, empty Android emulator only. Test the installed APK over emulator loopback."""
import base64
import os
from pathlib import Path
import re
import socket
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic
from unittest.mock import patch
from xml.etree import ElementTree

from playwright.sync_api import sync_playwright
import uvicorn

from backend import desktop, mobile
from backend.config import Settings
from backend.providers import keys


def adb(*args):
    binary=Path(os.environ["LOCALAPPDATA"])/"Android/Sdk/platform-tools/adb.exe"
    return subprocess.check_output([binary,"-s","emulator-5586",*args],timeout=25).decode("utf8")


def ui(text,click=False):
    deadline=monotonic()+36
    labels=[]
    while monotonic()<deadline:
        dump=adb("exec-out","uiautomator","dump","/dev/tty")
        if "</hierarchy>" not in dump:
            continue
        labels=[]
        nodes=ElementTree.fromstring(dump.split("</hierarchy>")[0]+"</hierarchy>")
        for node in nodes.iter("node"):
            name=node.get("text") or node.get("content-desc") or node.get("hint") or ""
            if name:
                labels.append(name[:65])
            if name=="Wait" and any("isn't responding" in label for label in labels):
                a,b,c,d=map(int,re.findall(r"\d+",node.get("bounds")))
                adb("shell","input","tap",str((a+c)//2),str((b+d)//2))
                break
            if re.fullmatch(text,name,re.I):
                if click:
                    a,b,c,d=map(int,re.findall(r"\d+",node.get("bounds")))
                    if a==c or b==d:
                        # WebView exposes off-screen controls with zero bounds.
                        _,_,width,height=map(int,re.findall(r"\d+",nodes.find("node").get("bounds")))
                        x=str(width//2)
                        start,end=(3*height//4,height//3)
                        if "Back to WOOD" in text or text=="Close":
                            start,end=end,start
                        adb("shell","input","swipe",x,str(start),x,str(end),"300")
                        break
                    if node.get("enabled")!="true":
                        break
                    adb("shell","input","tap",str((a+c)//2),str((b+d)//2))
                return name
    raise AssertionError((text,labels))


def exercise(host,origin,root):
    image="/sdcard/Download/WOOD-test.png"
    with sync_playwright() as p:
        browser=p.chromium.launch(channel="chrome",headless=True)
        pc=browser.new_page(viewport={"width":1140,"height":820})
        pc.set_default_timeout(30000)
        pc.goto(origin+host.boot)
        pc.get_by_role("button",name="Pair phone").click()
        pc.get_by_role("button",name="Create pairing QR").click()
        data=pc.get_by_alt_text("Android pairing QR").get_attribute("src")
        (root/"qr.png").write_bytes(base64.b64decode(data.split(",")[1]))
        adb("push",str(root/"qr.png"),image)
        adb("shell","am","broadcast","-a","android.intent.action.MEDIA_SCANNER_SCAN_FILE","-d","file:///storage/emulated/0/Download/WOOD-test.png")
        adb("shell","pm","clear","app.wood.companion")
        adb("shell","pm","grant","app.wood.companion","android.permission.POST_NOTIFICATIONS")
        adb("shell","am","start","-W","-n","app.wood.companion/.Main")
        ui("Open a QR image",True)
        ui("Show roots",True)
        ui("Downloads",True)
        ui(r"WOOD-test(?:\.png)?.*",True)
        code=ui(r"\d{6}")
        pc.get_by_label("Phone code").fill(code)
        pc.get_by_role("button",name="Approve phone").click()
        pc.locator(".sync-pill",has_text="Synced").wait_for()
        ui("Message WOOD|Ask WOOD anything…|Create document")
        pc.get_by_role("button",name="Close",exact=True).click()
        box=pc.get_by_label("Message WOOD")
        for message,receipt in [("Make a task to pack tea tomorrow at 2 pm","Added to Tasks"),
                                ("Schedule breakfast tomorrow at 8 am","Scheduled in Calendar")]:
            box.fill(message)
            pc.get_by_role("button",name="Send message",exact=True).click()
            pc.locator(".reply").filter(has_text=receipt).wait_for()
        pc.get_by_role("button",name="Tasks",exact=True).click()
        ui("Tasks",True)
        ui("pack tea.*")
        ui("Complete task",True)
        ui("Reopen task")
        pc.locator(".row").filter(has_text="pack tea").locator(".done").first.wait_for(timeout=10000)
        ui("Close",True)
        pc.get_by_role("button",name="Close",exact=True).click()
        box.fill("Remind me to check reminders today at 00:00")
        pc.get_by_role("button",name="Send message",exact=True).click()
        pc.get_by_label("Notifications (1)").wait_for()
        ui(r"Notifications \(1\)")
        assert "app.wood.companion" in adb("shell","cmd","notification","list")
        assert "app.wood.companion/.Reminders" in adb("shell","dumpsys","alarm")
        ui(r"Notifications \(1\)",True)
        ui("check reminders.*")
        ui("Dismiss",True)
        pc.get_by_label("Notifications (0)").wait_for()
        ui("Close",True)
        box.fill("Remember: My name is Ada")
        box.press("Enter")
        ui("Memory",True)
        ui("My name is Ada.*")
        ui("Close",True)

        # Code Lab: Lezer syntax check on the phone and mocked local Ollama review on the PC.
        ui("Assistant tools",True)
        ui("Code Lab.*",True)
        ui("Example",True)
        ui("Check syntax",True)
        ui("No syntax errors found.*")
        ui("Ask Dr. WOOD for a review",True)
        ui(r"(?s).*coder:test.*Guard the empty array.*")
        ui(".*Back to WOOD",True)
        ui("Close",True)

        # Talk attachment via native Android file picker -> local PC inspection -> synced reply.
        note=root/"WOOD-note.txt"
        note.write_text("Maple harvest rose 18 percent in March.",encoding="utf-8")
        adb("push",str(note),"/sdcard/Download/WOOD-note.txt")
        adb("shell","am","broadcast","-a","android.intent.action.MEDIA_SCANNER_SCAN_FILE",
            "-d","file:///storage/emulated/0/Download/WOOD-note.txt")
        ui("Attach files",True)
        ui("Show roots",True)
        ui("Downloads",True)
        ui(r"WOOD-note(?:\.txt)?.*",True)
        ui(r"(?:Remove )?WOOD-note\.txt.*")
        ui("Send message",True)
        ui(r"(?s).*Maple harvest rose 18 percent.*")
        ui("WOOD · local inspection")
        pc.get_by_label("Chat history").click()
        pc.locator("dialog[data-panel=history] button",has_text="WOOD-note.txt").first.click()
        turn=pc.locator(".turn",has_text="WOOD-note.txt").last
        turn.wait_for()
        assert "WOOD · local inspection" in turn.inner_text() and "Maple harvest rose 18 percent" in turn.inner_text()
        close=pc.get_by_role("button",name="Close",exact=True)
        if close.count():
            close.click()

        pc.locator(".sync-pill",has_text="Synced").click()
        pc.get_by_label("Android action").select_option("camera")
        pc.get_by_text("Request on phone",exact=True).click()
        ui("Open camera\\?")
        ui("Decline",True)
        pc.get_by_text("Declined on Android",exact=True).wait_for()
        pc.get_by_label("Android action").select_option("wifi")
        pc.get_by_text("Request on phone",exact=True).click()
        ui("Open Wi-Fi settings\\?")
        ui("Allow once",True)
        pc.get_by_text("Opened on Android",exact=True).wait_for()
        adb("shell","am","force-stop","com.android.settings")
        adb("shell","am","start","-W","-n","app.wood.companion/.Main")
        ui("Create document")
        pc.get_by_text("Disconnect",exact=True).click()
        pc.get_by_text("Create pairing QR").wait_for()
        ui(r"Offline.*|Pair phone|Settings")
        print("Android APK + PC: QR, Talk, Code Lab check/review, SAF attachment, task, memory, tools and disconnect passed.")
        browser.close()


def main():
    assert adb("emu","avd","name").splitlines()[0]=="WoodTest","Use a dedicated WoodTest emulator."
    with TemporaryDirectory() as tmp,socket.socket() as sock:
        root=Path(tmp)
        sock.bind(("127.0.0.1",0))
        address=f"127.0.0.1:{sock.getsockname()[1]}"
        origin="http://"+address
        async def ollama_models(provider,settings):
            assert provider=="ollama"
            return ["embed-model","coder:test"]

        async def ollama_complete(body,settings):
            assert body.mode=="ollama" and body.model=="coder:test" and "average" in body.message
            return "Guard the empty array before indexing."

        old_cert,init=mobile.certificate,mobile.Link.__init__
        # Emulator 10.0.2.2 resolves to host loopback. Never expose the test server to the LAN.
        with patch.object(desktop,"HOST",address),patch.object(desktop,"ORIGIN",origin), \
             patch.object(mobile.models,"list_models",ollama_models), \
             patch.object(mobile.models,"complete",ollama_complete), \
             patch.object(keys,"CONFIG_JSON",root/"providers.json"),patch.object(keys,"get",lambda *_:None), \
             patch.object(mobile,"addresses",lambda:["127.0.0.1"]), \
             patch.object(mobile,"private_ip",lambda ip:ip=="127.0.0.1"), \
             patch.object(mobile,"certificate",lambda _,r:old_cert("10.0.2.2",r)), \
             patch.object(mobile.Link,"__init__",lambda s,w,h,p,f:init(s,w,"10.0.2.2",p,f)):
            host=desktop.DesktopHost(Settings(_env_file=None,api_token="dummy"*9,sqlite_path=root/"wood.db"))
            server=uvicorn.Server(uvicorn.Config(host,interface="asgi3",log_level="error",ws="none"))
            thread=Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
            thread.start()
            try:
                exercise(host,origin,root)
            finally:
                server.should_exit=True
                thread.join(timeout=8)
                adb("shell","rm","-f","/sdcard/Download/WOOD-test.png","/sdcard/Download/WOOD-note.txt")


if __name__=="__main__":
    main()
