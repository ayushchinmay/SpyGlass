"""In-memory plain text extraction. Never render, execute or resolve document links."""
from io import BytesIO
from pathlib import Path
import zipfile
from defusedxml import ElementTree
from pypdf import PdfReader

MAX_FILE = 8*1024*1024
MAX_TEXT = 60_000

def parse(name,data):
    kind=Path(name).suffix.lower()
    if len(data)>MAX_FILE: raise ValueError("Choose a file up to 8 MiB.")
    if kind not in (".txt",".md",".docx",".pdf"): raise ValueError("Use TXT, MD, DOCX or PDF.")
    try:
        if kind in (".txt",".md"):
            text=data.decode("utf-16" if data.startswith((b"\xff\xfe",b"\xfe\xff")) else "utf-8-sig")
        elif kind==".docx":
            with zipfile.ZipFile(BytesIO(data)) as book:
                member=book.getinfo("word/document.xml")
                if member.file_size>12*1024*1024: raise ValueError()
                root=ElementTree.fromstring(book.read(member))
                ns="{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
                def paragraph(p):
                    return "".join((n.text or "") if n.tag==ns+"t" else "\t" if n.tag==ns+"tab" else "\n" if n.tag==ns+"br" else "" for n in p.iter())
                text="\n".join(paragraph(p) for p in root.iter(ns+"p"))
        else:
            doc=PdfReader(BytesIO(data),strict=False)
            if doc.is_encrypted or len(doc.pages)>150: raise ValueError()
            chunks=[]
            for page in doc.pages:
                chunks.append(page.extract_text() or "")
                if sum(map(len,chunks))>MAX_TEXT: break
            text="\n\n".join(chunks)
    except Exception as e:
        raise ValueError("Could not read that file. Use UTF-8 text, DOCX or an unlocked PDF up to 150 pages.") from e
    text=text.replace("\r\n","\n").replace("\r","\n")
    if "\x00" in text or not text.strip(): raise ValueError("No readable text. Scanned PDFs need OCR first.")
    if len(text)>MAX_TEXT: raise ValueError("Use an excerpt of at most 60,000 characters.")
    return dict(title=Path(name).stem[:160],text=text)
