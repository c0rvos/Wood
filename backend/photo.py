"""Optional local Windows photo engine. Run `python -m backend.photo` to install."""
import asyncio
import hashlib
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import httpx

from backend.providers.models import ModelError


ENGINE = ("https://github.com/leejet/stable-diffusion.cpp/releases/download/"
          "master-1352-400a530/sd-master-400a530-bin-win-cpu-x64.zip")
MODEL = ("https://huggingface.co/Lykon/dreamshaper-8-lcm/resolve/"
         "4645d8bc6a8e6b106d21606d63e8460cdad4f1a6/DreamShaper8_LCM.safetensors")
ENGINE_HASH = "3e33a8c40f7527dcf2a9e0942f44df200529badc1ba7e747c3bc023dcd7e4be0"
MODEL_HASH = "a4f3e1526c5dc4fcbe342f5c410d83ae202c7a415fcefcbb92e0f93fcd0a87c3"
SIZES = {"square": (512, 512), "landscape": (704, 448), "portrait": (448, 704)}


def folder(settings):
    return settings.sqlite_path.resolve().parent / "photo"


def installed(settings):
    root = folder(settings)
    return (os.name == "nt" and not settings.public_origin and
            (root / "bin/sd-cli.exe").is_file() and (root / "DreamShaper8_LCM.safetensors").is_file())


def download(url, target, checksum, size):
    if target.is_file() and target.stat().st_size == size:
        with target.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() == checksum:
                return
    with TemporaryDirectory(dir=target.parent) as temp:
        part = Path(temp) / "download"
        digest = hashlib.sha256()
        with httpx.stream("GET", url, follow_redirects=True, timeout=90) as response, part.open("wb") as out:
            response.raise_for_status()
            for chunk in response.iter_bytes(1024 * 1024):
                if out.tell() + len(chunk) > size:
                    raise ValueError("Unexpected download size")
                out.write(chunk)
                digest.update(chunk)
                print(f"\r{target.name}: {out.tell() * 100 // size}%", end="", flush=True)
        if digest.hexdigest() != checksum:
            raise ValueError("Photo download failed verification")
        part.replace(target)
        print()


def install(settings):
    if os.name != "nt" or settings.public_origin:
        raise SystemExit("Photo setup requires local WOOD on Windows x64.")
    root = folder(settings)
    root.mkdir(parents=True, exist_ok=True)
    download(ENGINE, root / "engine.zip", ENGINE_HASH, 21088491)
    with ZipFile(root / "engine.zip") as archive:
        for name in archive.namelist():
            if name == "sd-cli.exe" or name.endswith((".dll", ".txt")):
                archive.extract(name, root / "bin")
    download(MODEL, root / "DreamShaper8_LCM.safetensors", MODEL_HASH, 2133804992)
    print("Local photo generation is ready.")


async def generate(settings, prompt, shape, request=None):
    if not installed(settings):
        raise ModelError("photo_missing")
    root = folder(settings)
    width, height = SIZES[shape]
    # Keep prompts off the command line and avoid interpreting model/LoRA tags.
    subject = re.sub(r"[<>\x00]", " ", prompt)
    subject = re.sub(r"^(?:please )?(?:generate|create|make|render|show|give)(?: me)? "
                     r"(?:(?:a|an) )?(?:realistic )?(?:photo(?:graph)?|picture|image) of ",
                     "", subject.strip(), flags=re.I)
    if not re.search(r"\b(draw|painting|illustration|logo|poster|cartoon|sketch|anime)\b", subject, re.I):
        subject = "professional photograph, natural light, realistic detail, " + subject
    with TemporaryDirectory(dir=root) as work:
        path = Path(work)
        (path / "prompt.txt").write_text(subject, encoding="utf-8")
        cmd = [
            str(root / "bin/sd-cli.exe"), "-m", str(root / "DreamShaper8_LCM.safetensors"),
            "--prompt-file", "prompt.txt", "-o", "picture.png", "-W", str(width), "-H", str(height),
            "--sampling-method", "lcm", "--scheduler", "lcm", "--steps", "6", "--cfg-scale", "1.5",
            "-n", "nudity, explicit content, blurry, watermark, text, signature, distortion",
            "-t", str(max(1, min(6, (os.cpu_count() or 2) // 2))), "-s", "-1",
        ]
        proc = subprocess.Popen(cmd, cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            while proc.poll() is None:
                if request and await request.is_disconnected():
                    raise ModelError("image_failed")
                await asyncio.sleep(.4)
            output = path / "picture.png"
            if proc.returncode or not output.is_file() or output.stat().st_size > 16_000_000:
                raise ModelError("image_failed")
            return output.read_bytes()
        finally:
            if proc.poll() is None:
                proc.kill()
                await asyncio.to_thread(proc.wait)


if __name__ == "__main__":
    from backend.config import Settings
    install(Settings())
