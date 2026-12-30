"""Fetch fixed MAABench research data (CC BY-NC 4.0). Do not redistribute samples."""

from fetch_eval import fetch, ROOT

REVISION = "1d92517f263cf56a75424fd4bcdae504dd9a7770"
FILES = {
    "id": "ee21fda964c4d76442516875d8b552fc4ac22960f5575bcbf6c63f9b88a60998",
    "domain": "2bbeef7ecfd30cc9428d51e2b06b49c1164d1de1dda38a6b869eb8cdfef2ec7f",
    "version": "1cab8bb8e1e141d4c2e675f1edefd6416012ec6865cfe001b937aacc0e80925c",
    "joint": "285a1576718ffcdbd3093d957670173bcfad27fe75db6e11d18297cecaa07f48",
}
if __name__ == "__main__":
    ROOT.mkdir(parents=True, exist_ok=True)
    for split, digest in FILES.items():
        name = "maabench_" + split + ".jsonl"
        fetch(
            name, f"https://huggingface.co/datasets/ming9999/maabench/resolve/{REVISION}/{name}", digest
        )
