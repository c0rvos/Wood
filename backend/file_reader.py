"""Short-lived, bounded document reader. Input arrives on stdin, never as a path."""
import base64
from io import BytesIO
import json
import re
import sys
from zipfile import ZipFile

LIMIT = 100_000


def office(raw, ext):
    from defusedxml.ElementTree import fromstring
    patterns = {"docx": r"word/document.xml", "pptx": r"ppt/slides/slide\d+.xml",
                "xlsx": r"xl/worksheets/sheet\d+.xml"}
    with ZipFile(BytesIO(raw)) as archive:
        if len(archive.filelist)>2000 or sum(x.file_size for x in archive.filelist)>24_000_000:
            raise ValueError()
        files = [n for n in archive.namelist() if re.fullmatch(patterns[ext],n)]
        files.sort(key=lambda n: int((re.findall(r"\d+",n) or ["0"])[-1]))
        shared = []
        if ext=="xlsx" and "xl/sharedStrings.xml" in archive.namelist():
            shared = ["".join(el.itertext()) for el in fromstring(archive.read("xl/sharedStrings.xml"))]
        lines, size = [], 0
        for name in files[:100]:
            if ext!="docx":
                lines.append(name.rsplit("/",1)[1][:-4])
            tree = fromstring(archive.read(name))
            for item in tree.iter():
                if ext=="xlsx" and item.tag.endswith("}row"):
                    cells=[]
                    for cell in item:
                        value=cell.findtext("{*}v") or "".join(el.text or "" for el in cell.findall(".//{*}t"))
                        if cell.get("t")=="s" and value:
                            value=shared[int(value)]
                        cells.append(value[:4096])
                        if len(cells)>=256:
                            break
                    line="\t".join(cells)
                elif item.tag.endswith("}p"):
                    line="".join(t.text or "" for t in item.findall(".//{*}t"))
                else:
                    continue
                lines.append(line)
                size+=len(line)+1
                if size>=LIMIT:
                    return "\n".join(lines)
        return "\n".join(lines)


def extract(raw,ext):
    if ext in {"png","jpg","jpeg","webp"}:
        from PIL import Image, ImageOps
        with Image.open(BytesIO(raw),formats=["PNG","JPEG","WEBP"]) as src:
            if src.width*src.height>24_000_000 or max(src.size)>12000:
                raise ValueError()
            src.thumbnail((1200,1200))
            image=ImageOps.exif_transpose(src).convert("RGBA")
            flat=Image.new("RGB",image.size,"white")
            flat.paste(image,mask=image.getchannel("A"))
            out=BytesIO()
            flat.save(out,"JPEG",quality=80)
            return {"text":"","image":base64.b64encode(out.getvalue()).decode()}
    if ext=="pdf":
        import pypdfium2 as pdf
        parts=[]
        with pdf.PdfDocument(raw) as doc:
            for i in range(min(len(doc),80)):
                page=doc[i]
                text=page.get_textpage()
                content=text.get_text_bounded().strip()
                if content:
                    parts.append(f"Page {i+1}: {content}")
                text.close()
                page.close()
                if sum(map(len,parts))>=LIMIT:
                    break
            truncated=i+1<len(doc)
        value="\n".join(parts)
    elif ext in {"docx","xlsx","pptx"}:
        value=office(raw,ext)
        truncated=len(value)>=LIMIT
    else:
        if b"\x00" in raw or len(raw)>1_000_000:
            raise ValueError()
        value=raw.decode("utf-8-sig")
        truncated=False
    if not value.strip():
        raise ValueError()
    return {"text":value[:LIMIT],"partial":truncated or len(value)>LIMIT}


if __name__=="__main__":
    try:
        print(json.dumps(extract(sys.stdin.buffer.read(8_000_001),sys.argv[1])))
    except Exception:
        sys.exit(1)
