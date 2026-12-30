"""Compare the browser's 30 offline outputs with the same token windows in FP32."""
import json
import os
from pathlib import Path

from backend.detection.neural.runtime import resident, tensor_lib
from backend.detection.neural.catalog import model_root, SNAPSHOTS
from eval.score import offline, checksum


def main():
    root = Path(__file__).resolve().parents[1]
    os.environ.update(SPYGLASS_DEVICE="cpu", SPYGLASS_THREADS="6")
    if checksum(model_root()/"desklib"/"model.safetensors") != SNAPSHOTS["desklib"].sha256:
        raise ValueError("Unexpected Desklib checkpoint")
    cases = json.loads((root/"data/sg22/fixtures.json").read_text(encoding="utf8"))
    directory = root/"eval/results"
    web = json.loads((directory/"neural-v2.3.json").read_text(encoding="utf8"))
    assert len(cases)==len(web)==30
    with resident("desklib") as (_, models):
        net, tok = models[0]
        out = {}
        for row in cases:
            ids = tok.encode(row["text"], add_special_tokens=False)
            count = (len(ids)+509)//510
            assert 1 <= count <= 8
            mass = total = 0
            for j in range(count):
                part = ids[j*len(ids)//count:(j+1)*len(ids)//count]
                tensor = tensor_lib().tensor([[1, *part, 2]])
                logits = net.classifier(net.model(input_ids=tensor,
                    attention_mask=tensor_lib().ones_like(tensor)).last_hidden_state.mean(1))
                total += len(part)*logits.sigmoid().item()
                mass += len(part)
            out[row["id"]] = dict(score=total/mass, tokens=mass)
    (directory/"desklib-fp32-v2.3.json").write_text(
        json.dumps(out,indent=2)+"\n",encoding="utf8",newline="\n")
    delta = [abs(out[r["id"]]["score"] - r["score"]) for r in web]
    print("Mean / max absolute difference in points",100*sum(delta)/len(delta),100*max(delta))
    print("0.5 boundary changes",sum((out[r["id"]]["score"]>.5)!=(r["score"]>.5) for r in web))


if __name__=="__main__":
    with offline():
        main()
