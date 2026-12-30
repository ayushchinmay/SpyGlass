"""Generate local challenge prose from fictional, partition-specific writing briefs only."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import time
import httpx

OUT = Path(__file__).resolve().parents[1] / "data/sg30/strict"
MODEL = "qwen3.5:4b"
DIGEST = "d8b0f5e9760cd1682034f292d7ef72ec46f432149be0df7574bf2d6e92e38c04"
SCENES = {
    "train": (
        "a night bakery", "a school garden", "a bike co-op", "a pottery class", "a ski lift",
        "a diner", "a caravan park", "a school play", "a volunteer-run bookshop", "a garage sale",
        "a canoe rental", "a village post office", "a community choir", "a radio repair shop",
    ),
    "style": (
        "a ceramics market", "a railway museum", "a camping supply shop", "a lifeguard course",
        "a pet shelter", "a flooded footpath", "a small fishing pier", "a pop-up science fair",
        "a lunchtime running group", "a charity auction",
    ),
}
EVENTS = {
    "train": ("the rota was lost", "a recurring noise stopped", "a local rule was reconsidered",
              "someone forgot their lunch", "a younger visitor taught me something",
              "a storm arrived too early", "a cheap fix actually worked", "a light kept flickering"),
    "style": ("a spare key turned up", "my neighbour arrived unexpectedly", "the first attempt was too expensive",
              "the wrong box got delivered", "a small disagreement gave us a better idea", "we ran out of change",
              "a kid left a note", "a volunteer remembered how things used to work"),
}
BRIEFS = {
    "train": ("Use casual spoken English in a first-person account.", "Write a low-key note to a friend.",
              "Use relaxed British English and a little dry humour.", "Use informal North American English.",
              "Use a natural Australian turn of phrase and plain syntax.", "Write like a matter-of-fact community post.",
              "Give an unpolished first-person anecdote with a digression.", "Sound like an informal forum regular."),
    "style": ("Use a believable everyday human voice in a group chat update.", "Make the story breezy and conversational.",
              "Use a little ordinary Irish English without caricature.", "Use understated Canadian phrasing.",
              "Write like a New Zealander chatting to a neighbour.", "Use plain English as in an old local newsletter.",
              "Try a loose personal aside or parenthesis, like a quick email.", "Respond like a hobbyist on a message board."),
}
STYLES = ("casual", "informal", "regional", "regional", "regional", "plain", "casual", "informal")


def plans():
    for split in ("style", "train"):
        for i, scene in enumerate(SCENES[split]):
            for j, event in enumerate(EVENTS[split]):
                s = (i+j) % 8
                short = (i+3*j) % 5 == 0
                length = "68 to 75" if short else "115 to 145"
                voice = BRIEFS[split][s]
                if split == "train":
                    prompt = (f"Write a fictional account in {length} words. It takes place at {scene} and {event}. "
                              f"{voice} Avoid AI clichés, section headings, em dashes and a concluding moral. "
                              "Give just the passage. No introduction, links, emails, names or addresses.")
                else:
                    prompt = (f"Imagine an incident at {scene} when {event}. {voice} Aim for {length} words. "
                              "Skip predictable AI phrases, em dashes and polished transitions. "
                              "Only the fictional account, with no identifying details or preface.")
                key = hashlib.sha256(prompt.encode()).hexdigest()
                yield dict(part=split, prompt_text=prompt, key=key, style=STYLES[s], brief=s, short_target=short)


@contextmanager
def server():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        url = "127.0.0.1:" + str(sock.getsockname()[1])
    env = dict(os.environ, OLLAMA_HOST=url, OLLAMA_NO_CLOUD="1", OLLAMA_NOPRUNE="1", OLLAMA_NUM_PARALLEL="3",
               OLLAMA_MAX_LOADED_MODELS="1", OLLAMA_KEEP_ALIVE="5m")
    with (OUT / "local-generation.log").open("a") as log:
        proc = subprocess.Popen([shutil.which("ollama"), "serve"], stdout=log, stderr=subprocess.STDOUT,
                                env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            with httpx.Client(base_url="http://"+url, timeout=120, trust_env=False) as client:
                for _ in range(50):
                    if proc.poll() is not None:
                        raise RuntimeError("Local server exited")
                    try:
                        models = client.get("/api/tags").raise_for_status().json()["models"]
                        break
                    except httpx.HTTPError:
                        time.sleep(.25)
                else:
                    raise RuntimeError("Local server unavailable")
                if not any(m["name"] == MODEL and m["digest"] == DIGEST and not m.get("remote_host") for m in models):
                    raise RuntimeError("Approved Qwen3.5:4b digest not installed")
                try:
                    yield client
                finally:
                    client.post("/api/generate", json=dict(model=MODEL, keep_alive=0))
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=15)


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    cache = OUT / "generation"
    cache.mkdir(exist_ok=True)
    todo = [r for r in plans() if not (cache / (r["key"]+".json")).exists()]
    if not todo:
        return
    start = time.monotonic()
    with server() as client:
        def generate(r):
            if time.monotonic() - start > 900:
                raise TimeoutError("Local generation budget exhausted")
            seed = int(r["key"][:7], 16)
            payload = dict(model=MODEL, stream=False, think=False, messages=[dict(role="user", content=r["prompt_text"])],
                           options=dict(num_ctx=1024, num_predict=280, seed=seed, temperature=.92, top_p=.93))
            result = client.post("/api/chat", json=payload).raise_for_status().json()
            text = result["message"]["content"].strip()
            if not text:
                raise RuntimeError("Missing local completion")
            path = cache / (r["key"] + ".json")
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(dict(**r, text=text, seed=seed, model=MODEL, digest=DIGEST,
                                           tokens=result["eval_count"], stop=result["done_reason"])), encoding="utf8")
            tmp.replace(path)
            return result["eval_count"]
        pilot = generate(todo[0])
        active = client.get("/api/ps").raise_for_status().json()["models"]
        vram = sum(m["size_vram"] for m in active)
        print("Pilot", pilot, "tokens, GPU bytes", vram, "elapsed", round(time.monotonic()-start, 2), flush=True)
        if not 0 < vram < 10*2**30:
            raise RuntimeError("Unexpected device allocation")
        with ThreadPoolExecutor(3) as pool:
            for n, size in enumerate(pool.map(generate, todo[1:]), 2):
                pilot += size
                if n % 12 == 0 or n == len(todo):
                    print(n, "/", len(todo), "tokens", pilot, "seconds", round(time.monotonic()-start, 2), flush=True)


if __name__ == "__main__":
    run()
