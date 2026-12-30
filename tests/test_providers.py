"""Mock both model server wire formats, never connect to a running model during unit tests."""
import json
import httpx
import pytest


def simulate(monkeypatch, handler):
    original=httpx.AsyncClient
    def local_client(**kwargs):
        assert kwargs["base_url"].startswith("http://127.0.0.1:")
        assert not kwargs["trust_env"] and not kwargs["follow_redirects"]
        return original(transport=httpx.MockTransport(handler),**kwargs)
    monkeypatch.setattr(httpx,"AsyncClient",local_client)


def request(client,provider="ollama",**kwargs):
    body=dict(text="Never transmit these notes outside this device.",style="academic",provider=provider,**kwargs)
    response=client.post("/api/paraphrase/stream",json=body)
    assert response.status_code==200
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


@pytest.mark.parametrize("provider",["ollama","llamacpp"])
def test_local_stream_and_profile_prompt(client,provider,monkeypatch,sample):
    pid=client.post("/api/profiles",json=dict(name="A",notes="Methods",whitelist=["notes"])).json()["id"]
    client.post("/api/profiles/"+pid+"/samples",json=dict(text=sample,label="human"))
    paths=[]
    def handler(req):
        paths.append(req.url.path)
        assert req.url.host=="127.0.0.1"
        if req.url.path=="/api/show":
            return httpx.Response(200,json=dict(model_info={"architecture":"qwen"},details={"format":"gguf"}))
        if req.url.path=="/props":
            return httpx.Response(200,json=dict(model_path="local-model.gguf"))
        body=json.loads(req.content)
        assert body["stream"]
        assert body["messages"][0]["role"]=="system"
        assert "Sentence length variance" in body["messages"][0]["content"]
        assert "contractions per 100 words" in body["messages"][0]["content"]
        assert sample[:90] not in body["messages"][0]["content"]
        user=json.loads(body["messages"][1]["content"])
        assert user["profile"]["domain"]=="Methods"
        assert user["profile"]["examples"][0]==sample[:180]
        assert user["profile"]["protected_terms"]==["notes"]
        if req.url.path=="/api/chat":
            assert not body["think"]
            return httpx.Response(200,text='{"message":{"content":"Keep "}}\n{"message":{"content":"this."},"done":true}\n')
        assert req.url.path=="/v1/chat/completions"
        return httpx.Response(200,text='data: {"choices":[{"delta":{"content":"Keep "}}]}\n\ndata: {"choices":[{"delta":{"content":"this."}}]}\n\ndata: [DONE]\n\n')
    simulate(monkeypatch,handler)
    msgs=request(client,provider,profile_id=pid)
    assert len(paths)==2
    assert msgs==[{"type":"token","text":"Keep "},{"type":"token","text":"this."},{"type":"done","provider":provider}]


@pytest.mark.parametrize("provider,port", [("ollama",11434),("llamacpp",8080)])
def test_connection_only_sends_metadata(client, monkeypatch, provider, port):
    paths=[]
    def handler(req):
        assert req.url.host=="127.0.0.1" and req.url.port==port
        paths.append(req.url.path)
        if provider=="ollama":
            assert json.loads(req.content)=={"model":"local"}
            return httpx.Response(200,json=dict(model_info={"architecture":"fixture"},details={"format":"gguf"}))
        assert not req.content
        return httpx.Response(200,json=dict(model_path="fixture.gguf"))
    simulate(monkeypatch, handler)
    data=dict(provider=provider,model="local",port=port)
    assert client.post("/api/models/test",json={**data,"text":"private"}).status_code==422
    assert client.post("/api/models/test",json={**data,"model":"test:cloud"}).status_code==400
    assert client.post("/api/models/test",json=data).json()=={"context":4096}
    assert paths==["/api/show" if provider=="ollama" else "/props"]


@pytest.mark.parametrize("provider,response",[
    ("ollama",httpx.Response(200,json={"remote_host":"https://example.invalid","model_info":{"a":"b"},"details":{"format":"gguf"}})),
    ("ollama",httpx.Response(302,headers={"location":"https://example.invalid"})),
    ("llamacpp",httpx.Response(200,json={"model_path":"https://example.invalid/model"})),
    ("llamacpp",httpx.Response(200,json={"model_path":"//remote/share/model.gguf"})),
    ("ollama",httpx.Response(404)),
])
def test_no_prose_before_local_verification(client,provider,response,monkeypatch):
    calls=[]
    def handler(req):
        calls.append(req)
        assert b"Never transmit" not in req.content
        return response
    simulate(monkeypatch,handler)
    messages=request(client,provider)
    assert len(calls)==1 and len(messages)==1
    assert messages[0]["type"]=="error"


def test_partial_stream_does_not_complete(client,monkeypatch):
    def handler(req):
        if req.url.path=="/props":
            return httpx.Response(200,json={"model_path":"weights.gguf"})
        return httpx.Response(200,text='data: {"choices":[{"delta":{"content":"Partial"}}]}\n\n')
    simulate(monkeypatch,handler)
    messages=request(client,"llamacpp")
    assert [m["type"] for m in messages]==["token","error"]
