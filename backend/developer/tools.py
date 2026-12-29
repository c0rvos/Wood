"""Short-lived MCP stdio clients. Only the PC owner's registry can add commands."""
import asyncio
import json
import os
from pathlib import Path
import re
import sys

from backend.model_router import private_text
from backend.providers.models import ModelError


def servers(directory):
    python = Path(sys.executable)
    if python.name.lower()=="pythonw.exe":
        python = python.with_name("python.exe")
    result = {"Project inspector":{"command":str(python),
              "args":["-I",str(Path(__file__).with_name("inspector.py").resolve())]}}
    file = directory/"mcp.json"
    if not file.exists():
        return result
    try:
        if file.stat().st_size > 65536:
            raise ValueError
        rows = json.loads(file.read_text("utf-8-sig"))["mcpServers"]
        for name, entry in rows.items():
            exe = Path(entry["command"])
            args = entry.get("args",[])
            if (not re.fullmatch(r"[\w .-]{1,64}", name) or name in result or
                    set(entry)-{"command","args"} or not exe.is_absolute() or
                    str(exe).startswith(("\\\\","//")) or exe.suffix.lower()!=".exe" or
                    not exe.is_file() or not isinstance(args,list) or len(args)>40 or
                    any(not isinstance(s,str) or len(s)>1024 or private_text(s) for s in args)):
                raise ValueError
            result[name] = {"command":str(exe),"args":args}
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        raise ModelError("mcp_config") from None
    return result


async def exchange(root, server, tool="", arguments=None, schema=None):
    from jsonschema import validate
    from referencing import Registry
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    params = StdioServerParameters(**server, cwd=str(root))
    try:
        async with asyncio.timeout(25):
            with open(os.devnull, "w") as errlog:
                async with stdio_client(params, errlog=errlog) as pipes:
                    async with ClientSession(*pipes) as session:
                        await session.initialize()
                        listing = await session.list_tools()
                        items = [{"name":t.name,"description":(t.description or "")[:1000],
                                  "schema":t.inputSchema} for t in listing.tools[:100]]
                        if len(json.dumps(items))>512000:
                            raise ValueError
                        if not tool:
                            return {"tools":items, "more":bool(listing.nextCursor) or len(listing.tools)>100}
                        item = next(t for t in items if t["name"]==tool)
                        if schema != item["schema"]:
                            raise ValueError
                        validate(arguments, schema, registry=Registry())
                        reply = await session.call_tool(tool, arguments)
                        text = "\n".join(c.text for c in reply.content if c.type=="text")
                        if not text and reply.structuredContent is not None:
                            text = json.dumps(reply.structuredContent, indent=2, ensure_ascii=False)
                        return {"error":reply.isError, "output":text[:65536] or "No text returned."}
    except Exception:
        raise ModelError("mcp_failed") from None
