"""Offline round-trips through the same ASGI handlers used in the browser."""
from io import BytesIO
import json
import os
from zipfile import ZipFile

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject, DictionaryObject


def stream(client,path,body):
    response=client.post("/api/"+path+"/stream",json=body)
    assert response.status_code==200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.text.endswith("\n\n")
    return [json.loads(line.removeprefix("data: ")) for line in response.text.split("\n\n") if line]


def extract(text,row):
    return text.encode("utf-16le")[2*row["start"]:2*row["end"]].decode("utf-16le")


def test_loopback_and_offline_status(client):
    status=client.get("/api/models/status")
    assert status.status_code==200 and status.json()["offline"]
    assert os.environ["HF_HUB_OFFLINE"]=="1"
    assert status.headers["cache-control"]=="no-store"
    assert "connect-src 'self'" in status.headers["content-security-policy"]
    assert client.get("/api/history",headers={"Host":"example.invalid"}).status_code==400
    assert client.get("/api/history",headers={"Origin":"https://example.invalid"}).status_code==403
    assert client.post("/api/history",headers={"sec-fetch-site":"cross-site"},json={"text":"x"}).status_code==403
    gated=client.post("/api/models/download",json={"id":"editlens"}).json()
    assert "scripts/models.py editlens" in gated["command"]
    assert "noncommercial" in gated["message"].lower()
    assert client.post("/api/models/download",json={"id":"not-a-detector"}).status_code==404


def test_scan_sse_and_history_roundtrip(client,sample):
    text="📚 Māori 🧭. \n "+sample+" ¿Qué?"
    original=client.post("/api/analyze",json=dict(text=text)).json()
    assert not client.get("/api/history").json()["items"]
    msgs=stream(client,"analyze",dict(text=text,save=True,title="Local draft"))
    assert msgs[0]["type"]=="progress"
    assert msgs[-1]["type"]=="result"
    result=msgs[-1]["result"]
    assert result["score"]==original["score"]
    assert result["engines"]==[ev["engine"] for ev in msgs if ev["type"]=="engine"]
    assert all(extract(text,line)==line["text"] for line in result["lines"])
    stored=client.get("/api/history").json()["items"]
    assert len(stored)==1 and stored[0]["id"]==result["id"]
    url="/api/history/"+result["id"]
    reopened=client.get(url).json()
    assert reopened["text"]==text and reopened["result"]==result
    assert client.delete(url).json()["ok"] and client.get(url).status_code==404
    draft=client.post("/api/history",json=dict(text=sample)).json()["id"]
    assert client.get("/api/history/"+draft).json()["result"] is None


def test_context_and_feedback(client,sample):
    assert client.post("/api/profiles",json={"name":" "}).status_code==422
    pid=client.post("/api/profiles",json=dict(name="A",esl=True)).json()["id"]
    url="/api/profiles/"+pid
    changed=client.patch(url,json=dict(whitelist=["pivotal"])).json()
    assert changed["name"]=="A" and changed["esl"]
    assert client.post(url+"/adapter").status_code==409
    p=client.post(url+"/samples",json=dict(text=sample,label="human")).json()
    assert p["count"]==p["human"]==1
    own=client.post("/api/analyze",json=dict(text=sample,profile_id=pid)).json()
    assert own["voice_match"] is None
    other=client.post("/api/analyze",json=dict(text="We planned a trip. "+sample,profile_id=pid)).json()
    assert 0<=other["voice_match"]<=1
    resp=client.post("/api/feedback",json=dict(text=sample,profile_id=pid,label="assisted")).json()
    assert resp["assisted"]==1 and resp["human"]==0
    vote=client.post("/api/feedback",json=dict(text="A sentence.",profile_id=pid,label="ai",scope="line")).json()
    assert vote["count"]==1 and vote["ai"]==0
    skipped=client.post("/api/feedback",json=dict(text="No update.",profile_id=pid,label="skip")).json()
    assert skipped["version"]==vote["version"]
    client.post(url+"/rollback")
    assert client.post(url+"/rollback").json()["human"]==1
    assert client.post(url+"/reset").json()["count"]==0
    assert client.delete(url).json()["ok"]
    assert client.get(url).status_code==404
    assert stream(client,"analyze",dict(text=sample,profile_id=pid))[-1]["type"]=="error"


def test_utf16_editorial_advice_and_thesaurus(client):
    text="🤖 We delve into a pivotal question. We do not use color."
    options=dict(contractions=True,region="UK")
    pid=client.post("/api/profiles",json={"name":"Editorial","whitelist":["pivotal"]}).json()["id"]
    suggestions=client.post("/api/humanize/suggest",json=dict(text=text,profile_id=pid,options=options)).json()["suggestions"]
    assert all(extract(text,s)==s["original"] for s in suggestions)
    mapping={s["original"]:s["replacement"] for s in suggestions}
    assert mapping["color"]=="colour" and mapping["do not"]=="don't"
    assert mapping["delve into"]=="examine" and "pivotal" not in mapping
    for term in ["important","delve into"]:
        groups=client.get("/api/thesaurus",params={"q":term}).json()["groups"]
        assert groups and all(g["pos"] and g["tone"] for g in groups)
        words={w["word"]:w["overused"] for g in groups for w in g["words"]}
        if term=="important": assert words["pivotal"]
        else: assert "examine" in words


def test_all_styles_apply_only_explicit_provider(client):
    text="We do not explore a very important change in order to show 27 cases."
    outputs=[]
    for style in ("academic","technical","creative","concise","conversational"):
        msgs=stream(client,"paraphrase",dict(text=text,style=style,provider="rules"))
        assert msgs[-1]=={"type":"done","provider":"rules"}
        output="".join(m["text"] for m in msgs[:-1])
        assert "27" in output
        outputs.append(output)
    assert len(set(outputs))==5
    assert stream(client,"paraphrase",dict(text=text,style="creative",model="model:cloud"))[-1]["type"]=="error"


@pytest.mark.parametrize("body",[{"text":"  "},{"text":"x"*60001},{"text":"x","engines":["remote"]},
                                  {"text":"hi","unexpected":True}])
def test_bad_scans(client,body):
    assert client.post("/api/analyze",json=body).status_code==422


def docx():
    buf=BytesIO()
    with ZipFile(buf,"w") as archive:
        archive.writestr("word/document.xml",(
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:body><w:p><w:r><w:t>Great </w:t><w:t>news</w:t></w:r></w:p>'
            '<w:p><w:r><w:t>for all.</w:t></w:r></w:p></w:body></w:document>'))
    return buf.getvalue()


def pdf(blank=False):
    writer=PdfWriter()
    page=writer.add_blank_page(width=420,height=600)
    if not blank:
        font=DictionaryObject({NameObject("/Type"):NameObject("/Font"),
                               NameObject("/Subtype"):NameObject("/Type1"),
                               NameObject("/BaseFont"):NameObject("/Helvetica")})
        page[NameObject("/Resources")]=DictionaryObject({
            NameObject("/Font"):DictionaryObject({NameObject("/F1"):font})})
        content=DecodedStreamObject()
        content.set_data(b"BT /F1 12 Tf 10 560 Td (Example document.) Tj ET")
        page[NameObject("/Contents")]=writer._add_object(content)
    buf=BytesIO()
    writer.write(buf)
    return buf.getvalue()


def test_local_file_import(client):
    for name,raw,expected in [
        ("a.txt","Fête\r\nline".encode("utf-16"),"Fête\nline"), ("b.md",b"# title","# title"),
        ("d.docx",docx(),"Great news\nfor all."),("c.pdf",pdf(),"Example document.")]:
        resp=client.post("/api/import",files={"file":(name,raw)})
        assert resp.status_code==200 and resp.json()["text"].strip()==expected
    for name,raw in [("x.jpeg",b"a"),("empty.pdf",pdf(True)),("bad.docx",b"bad"),("too-long.md",b"a"*60001)]:
        assert client.post("/api/import",files={"file":(name,raw)}).status_code==422
