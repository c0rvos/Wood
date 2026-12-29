"""Small deterministic skills available without a model or network."""
from collections import Counter
from datetime import date
from decimal import Decimal, InvalidOperation
import re

from backend.agent.tools import EXPRESSION, OPS

NUMBER=r"(-?\d{1,15}(?:\.\d{1,10})?)"
UNITS={"km":("length","1000"),"m":("length","1"),"cm":("length",".01"),
       "mi":("length","1609.344"),"ft":("length",".3048"),"in":("length",".0254"),
       "kg":("mass","1"),"g":("mass",".001"),"lb":("mass",".45359237"),
       "hours":("time","3600"),"minutes":("time","60"),"seconds":("time","1")}


def number(value):
    text=format(value,"f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def offline(message):
    text=message.lower().strip().rstrip("?.!")
    expr=re.sub(r"^(?:calculate|compute|what is|what's|how much is|convert)[: ]+","",text)
    if m:=EXPRESSION.fullmatch(expr):
        a,op,b=m.groups()
        if op=="/" and not Decimal(b):
            return "Cannot divide by zero."
        return number(OPS[op](Decimal(a),Decimal(b)))
    if m:=re.fullmatch(NUMBER+r"\s*(?:%|percent) of "+NUMBER,expr):
        return number(Decimal(m[1])*Decimal(m[2])/100)
    if m:=re.fullmatch(NUMBER+r"\s*([a-z]+) (?:in|to) ([a-z]+)",expr):
        src,dest=UNITS.get(m[2]),UNITS.get(m[3])
        if src and dest and src[0]==dest[0]:
            value=Decimal(m[1])*Decimal(src[1])/Decimal(dest[1])
            return f"{number(round(value,8))} {m[3]}"
    if m:=re.fullmatch(r"(?:how many )?days (?:until|between) (\d{4}-\d\d-\d\d)(?: and (\d{4}-\d\d-\d\d))?",text):
        try:
            start,end=(date.fromisoformat(m[1]),date.fromisoformat(m[2])) if m[2] else (date.today(),date.fromisoformat(m[1]))
            return f"{(end-start).days} days"
        except ValueError:
            return "Check the dates and use YYYY-MM-DD."
    if m:=re.fullmatch(r"(?:statistics|stats|average|mean|median|total)(?: of)?[: ]+([0-9, .\-]+)",text):
        try:
            parts=re.split(r"[, ]+",m[1].strip())
            if not all(re.fullmatch(NUMBER,x) for x in parts):
                return
            values=sorted(map(Decimal,parts))
            n=len(values)
            median=(values[(n-1)//2]+values[n//2])/2
            return f"Count: {n} · Total: {number(sum(values))} · Mean: {number(sum(values)/n)} · Median: {number(median)}"
        except InvalidOperation:
            return
    if m:=re.fullmatch(r"(?:word count|count words|reading time)[:\s]+(.+)",message,re.I|re.S):
        words=len(m[1].split())
        return f"{words} words · {len(m[1])} characters · about {max(1,round(words/220))} min to read"
    if m:=re.fullmatch(r"(?:summari[sz]e(?: this)?|summary|tl;dr|summarize this text, highlight the key decisions and list any open questions)[:\n]\s*(.{80,})",message,re.I|re.S):
        sentences=re.split(r"(?<=[.!?])\s+|\n+",m[1])
        words=[set(re.findall(r"\b\w{5,}\b",s.casefold())) for s in sentences]
        freq=Counter(word for row in words for word in row)
        def score(i):
            return sum(freq[w] for w in words[i])/max(1,len(words[i]))**.5
        keep=sorted(range(len(words)),key=score,reverse=True)[:3]
        return "Key excerpts:\n"+"\n".join("• "+sentences[i][:420] for i in sorted(keep))
