"""Independent acquisition of unmodified public controls during development only."""
from pathlib import Path
import json
from urllib.request import urlopen
from fetch_eval import fetch,ROOT

SOURCES={
    "polsci/ghostbuster-essay-cleaned": ("953b44b7b1d8278a5c955ba0649846900cab4285","essay"),
    "SpeedAI-Lab/SciDet-Bench": ("5f0b7d0b1d38952e49c08f0d8fdbfd4575c04187","academic"),
    "OpenAssistant/oasst1": ("fdf72ae0827c1cda404aff25b6603abec9e3399b","assistant"),
}
BOOKS=[98,174,244,120,768,1260,345,76,1400,5200,16328,1998,2600,3207,1200,35,158,2500,4300,2707,64317,1399,23,215,45,730,4217,1934,36,320]
if __name__=="__main__":
    ROOT.mkdir(exist_ok=True,parents=True)
    for repo,(revision,prefix) in SOURCES.items():
        meta=json.load(urlopen(f"https://huggingface.co/api/datasets/{repo}/revision/{revision}?blobs=true",timeout=20))
        for item in meta["siblings"]:
            name=item["rfilename"]
            if not name.endswith(".parquet") or "attack" in name: continue
            short=Path(name).stem.split("-")[0]
            fetch(f"{prefix}-{short}.parquet",f"https://huggingface.co/datasets/{repo}/resolve/{revision}/{name}",item["lfs"]["sha256"])
    for book in BOOKS:
        fetch(f"book-{book}.txt",f"https://www.gutenberg.org/cache/epub/{book}/pg{book}.txt",None)
    for name,sha in [("en_hard","a47e4e2fe26f24002ae0b8b8ca15f00968cfe5af4abd8528b53f56dc208b4b9d"),("en_paired","1688f922c42c2ed12f432b701295884f1073a5e62ae85d17ae157690f44b9a6e")]:
        fetch(name+".jsonl","https://huggingface.co/datasets/sloptotal/slopbench/resolve/93c11d6a37be37a3ea2bf02f4feadebdea7e31a7/data/"+name+".jsonl",sha)
