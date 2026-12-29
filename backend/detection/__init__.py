"""Public interface. Keep third-party engines out of the core import path."""
def analyze(text,context="",profile=None,engines=None):
    from .scan import events
    for item in events(text,context,profile,engines):
        if item["type"]=="result": return item["result"]
    raise RuntimeError("Scan did not finish.")
