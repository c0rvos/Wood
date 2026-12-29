"""One-shot attachment inspection. Raw uploads never enter history, tools or search."""
import asyncio
import base64
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import sys

from pydantic import Field, StrictBool, model_validator

from backend.control.desktop import Frame, analyze
from backend.database.contracts import Contract
from backend.model_router import Generation, private_text
from backend.providers.models import ChatInput, ModelError


class Upload(Contract):
    name: str = Field(min_length=1,max_length=180,pattern=r"^[^/\\\x00-\x1f]+$")
    data: str = Field(min_length=1,max_length=10_666_668)


class Analysis(Contract):
    files: list[Upload] = Field(min_length=1,max_length=3)
    request: Generation
    share: StrictBool = False

    @model_validator(mode="after")
    def bounded(self):
        if sum(len(f.data) for f in self.files)>10_666_676:
            raise ValueError("Attachments exceed 8 MB")
        return self


def read_file(upload):
    ext = upload.name.rsplit(".",1)[-1].lower()
    if ext not in "txt md csv tsv json log xml html css js mjs jsx ts tsx py java cpp c cs h rs go sql yaml yml toml rb php sh kt swift pdf docx pptx xlsx png jpg jpeg webp".split():
        raise ModelError("unsupported_file")
    try:
        raw=base64.b64decode(upload.data,validate=True)
        if len(raw)>8_000_000:
            raise ValueError()
        result=subprocess.run([sys.executable,"-I","-B",str(Path(__file__).with_name("file_reader.py")),ext],
            input=raw,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,check=True,timeout=10,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        return json.loads(result.stdout)
    except (ValueError,OSError,subprocess.SubprocessError):
        raise ModelError("unreadable_file") from None


def excerpt(text,question,limit):
    if len(text)<=limit:
        return text
    terms=set(re.findall(r"\w{4,}",question.casefold()))-{"what","this","file","that","from","please","analyze","summarize"}
    chunks=[text[i:i+520] for i in range(0,len(text),520)]
    def rank(i):
        return len(terms.intersection(re.findall(r"\w+",chunks[i].casefold())))
    selected=sorted(range(len(chunks)),key=rank,reverse=True)[:max(1,limit//524)]
    return "\n…\n".join(chunks[i] for i in sorted(selected))[:limit]


async def inspect_files(files,question):
    reports,sections,images=[],[],[]
    for upload in files:
        item=await asyncio.to_thread(read_file,upload)
        text=item["text"]
        if item.get("image"):
            image=item["image"]
            info=await analyze(Frame(image=image))
            if info["ocr"]=="private":
                raise ModelError("secret_detected")
            text=info["text"]
            images.append(image)
            meta=f"Preview: {info['width']} × {info['height']} · Palette: {', '.join(info['colors'])}"
            meta+="\nDetected text:" if text else "\nNo text detected. Use a vision model for a visual description."
        else:
            words=re.findall(r"\b\w+\b",text.casefold())
            top=Counter(w for w in words if len(w)>3 and w not in {"that","this","with","from","have","your","will"}).most_common(6)
            meta=f"{len(words):,} words · {len(text.splitlines()):,} lines"
            if item["partial"]:
                meta+=" · partial extraction"
            if top:
                meta+="\nFrequent terms: "+", ".join(f"{word[:50]} ({count})" for word,count in top)
            if upload.name.lower().endswith(".json"):
                try:
                    structure=json.loads(text)
                    if isinstance(structure,dict):
                        meta+="\nKeys: "+", ".join(list(structure)[:15])[:300]
                    elif isinstance(structure,list):
                        meta+=f"\nArray: {len(structure)} items"
                except (ValueError,RecursionError):
                    meta+="\nCould not parse as complete JSON."
        if private_text(upload.name) or private_text(text):
            raise ModelError("secret_detected")
        reports.append(f"{upload.name}\n{meta}\n{excerpt(text,question,1250).strip()}")
        sections.append(f"{upload.name}\n{excerpt(text,question,5100//len(files))}")
    return "\n\n".join(reports),"\n\n".join(sections),images


class VisionInput(ChatInput):
    images: list[str]

    def messages(self):
        messages=super().messages()
        if self.mode=="ollama":
            messages[-1]["images"]=self.images
        else:
            messages[-1]["content"]=[{"type":"text","text":self.message}]+[
                {"type":"image_url","image_url":{"url":"data:image/jpeg;base64,"+image}} for image in self.images]
        return messages
