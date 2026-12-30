"""The opt-in discovery route must not follow redirects or send prose."""
import httpx


def test_discovery(client, monkeypatch):
    original = httpx.AsyncClient
    paths = set()

    def answer(req):
        assert req.method == 'GET' and not req.content
        paths.add(str(req.url))
        if req.url.port == 11434:
            return httpx.Response(200, json={'models': [
                {'model': 'demo:1b'}, {'name': 'demo:1b'}, {'name': 'demo:cloud'},
                {'name': 'remote', 'remote_host': 'https://example.invalid'},
                {'name': 'http://example.invalid'}, {'name': '../file'},
            ]})
        return httpx.Response(200, json={'data': [{'id': 'tiny.gguf'}, {'id': 'test-cloud'}]})

    def mock(**options):
        assert not options['trust_env'] and not options['follow_redirects']
        return original(transport=httpx.MockTransport(answer), **options)

    monkeypatch.setattr(httpx, 'AsyncClient', mock)
    client.get('/api/models/status')
    assert not paths
    result = client.get('/api/models/installed')
    assert result.json() == {'ollama': ['demo:1b'], 'llamacpp': ['tiny.gguf']}
    assert paths == {'http://127.0.0.1:11434/api/tags', 'http://127.0.0.1:8080/v1/models'}


def test_failed_discovery(client, monkeypatch):
    original = httpx.AsyncClient

    def answer(req):
        assert req.url.host == '127.0.0.1'
        if req.url.port == 11434:
            return httpx.Response(302, headers={'Location': 'https://example.invalid'})
        return httpx.Response(200, text='unexpected response')

    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kw: original(transport=httpx.MockTransport(answer), **kw))
    assert client.get('/api/models/installed').json() == {'ollama': [], 'llamacpp': []}
