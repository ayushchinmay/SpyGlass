"""Bounded, offline SG-3.0 paired training. Pass --resume explicitly after interruption."""
import argparse
from collections import Counter, defaultdict
import math
import time

from sg3_model import (DATA, REFINED, REGISTERS, Paired, encode, init_gpu, monitor, np, rows,
                       tokenizer, torch, verify, window, write_json)
import torch.nn.functional as F
from safetensors.torch import save_file

SEED = 63109
BATCH = 32
EPOCHS = 2
PILOT = 100
RECOVERY = DATA / "resume.pt"


def paired_order(data, rng):
    """Pair each positive to a same-group human when possible, preserving every row."""
    groups = defaultdict(list)
    for i, row in enumerate(data):
        groups[row["group"]].append(i)
    units, singles = [], []
    for ids in groups.values():
        human = [i for i in ids if data[i]["level"] == 0]
        edits = [i for i in ids if data[i]["level"] > 0]
        rng.shuffle(human)
        rng.shuffle(edits)
        while human and edits:
            units.append((human.pop(), edits.pop(), 1))
        singles.extend(human + edits)
    rng.shuffle(singles)
    if len(singles) % 2:
        raise ValueError("Expected even training partition")
    units.extend((a, b, 0) for a, b in zip(singles[::2], singles[1::2]))
    rng.shuffle(units)
    return np.asarray(units)


def build_epoch(data, token_ids, epoch, transform=None, device="cuda"):
    rng = np.random.default_rng(SEED + epoch)
    units = paired_order(data, rng)
    order = units[:, :2].reshape(-1)
    tokens = np.empty((len(order), 192), dtype=np.int32)
    # Align the relative crop locations of paired drafts. Draw another crop next epoch.
    offsets = np.repeat(rng.uniform(size=len(units)), 2)
    for i, row in enumerate(order):
        ids = token_ids[row]
        start = int(offsets[i] * max(0, len(ids)-189))
        tokens[i] = window(ids[start:start+190])
    classes = Counter(r["level"] for r in data)
    registers = Counter(r["register"] for r in data)
    generators = Counter((r["level"], r["generator"]) for r in data)
    # Tempered inverse prevalence avoids explosive weights for small generator slices.
    weights = np.array([(classes[r["level"]] * registers[r["register"]])**-.5 *
                        (classes[r["level"]]/generators[r["level"], r["generator"]])**.25
                        for r in data])
    for level in classes:
        mask = np.asarray([r["level"] == level for r in data])
        weights[mask] *= classes[level]**.35 / weights[mask].sum()
    weights /= weights.mean()
    if transform is not None:
        transform(data, token_ids, units, tokens, weights, rng)
    cols = ([r["level"] for r in data], [REGISTERS.index(r["register"]) for r in data],
            [r["intensity"] for r in data], weights.astype(np.float32))
    return (torch.as_tensor(tokens, device=device, dtype=torch.long),
            *(torch.as_tensor(np.asarray(col)[order], device=device) for col in cols),
            torch.as_tensor(units[:, 2], device=device, dtype=torch.float32))


def objective(logits, labels, registers, extent, weights, pairs):
    intensity = logits[:, 0]
    loss = F.cross_entropy(logits[:, 1:5], labels, reduction="none")
    loss += .65 * F.binary_cross_entropy_with_logits(intensity, extent.float(), reduction="none")
    loss += .22 * F.cross_entropy(logits[:, 5:8], registers, reduction="none")
    gap = intensity[1::2] - intensity[::2]
    rank = (F.softplus(.3 - gap) * pairs).sum() / pairs.sum().clamp_min(1)
    return (weights * loss).mean() + .25 * rank


def run(resume, recipe=None):
    if REFINED != (recipe is not None):
        raise RuntimeError("Use sg3_refine.py for isolated refinement")
    epochs, seed = (EPOCHS, SEED) if recipe is None else (1, SEED+2)
    manifest = verify()
    init_gpu()
    if RECOVERY.exists() != resume:
        raise RuntimeError("An existing recovery file requires --resume")
    torch.manual_seed(seed)
    model = Paired().cuda().train()
    if recipe is not None:
        recipe.initialize(model, manifest)
    tok = tokenizer()
    data = rows("train")
    token_ids = list(encode(tok, data))
    batches = math.ceil(len(data)/BATCH)
    steps = epochs * batches
    params = [p for p in model.parameters() if p.requires_grad]
    backbone_lr, head_lr = (2e-5, 2e-4) if recipe is None else (7e-6, 4e-5)
    optim = torch.optim.AdamW([{"params": [p for p in model.encoder.parameters() if p.requires_grad], "lr": backbone_lr},
                               {"params": [p for name, p in model.named_parameters()
                                           if not name.startswith("encoder.")], "lr": head_lr}],
                              weight_decay=.01, fused=True)
    def decay(i):
        pct = i / steps
        return pct/.08 if pct < .08 else (.5 + .5 * math.cos(math.pi*(pct-.08)/.92))
    schedule = torch.optim.lr_scheduler.LambdaLR(optim, decay)
    start = 0
    log = []
    if resume:
        state = torch.load(RECOVERY, map_location="cpu", weights_only=True)
        if state["manifest"] != manifest:
            raise RuntimeError("Recovery data mismatch")
        model.load_state_dict(state["model"])
        optim.load_state_dict(state["optim"])
        schedule.load_state_dict(state["schedule"])
        torch.cuda.set_rng_state(state["cuda_rng"])
        torch.set_rng_state(state["rng"])
        start, log = state["step"], state["log"]
        del state
    print("Training", len(data), "rows", steps, "batches, trainable",
          sum(p.numel() for p in params), "of", sum(p.numel() for p in model.parameters()), flush=True)
    for epoch in range(start // batches, epochs):
        build, loss_fn = (build_epoch, objective) if recipe is None else (recipe.build, recipe.loss)
        x, y, r, extent, weights, pairs = build(data, token_ids, epoch)
        print("Epoch", epoch+1, "pairs", int(pairs.sum()), flush=True)
        torch.cuda.synchronize()
        t0, losses, count = time.perf_counter(), torch.zeros((), device="cuda"), 0
        for batch in range(max(0, start-epoch*batches), batches):
            step = epoch*batches + batch + 1
            a, b = batch*BATCH, (batch+1)*BATCH
            optim.zero_grad(set_to_none=True)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                logits = model(x[a:b], (x[a:b] != 0).long())
                loss = loss_fn(logits, y[a:b], r[a:b], extent[a:b], weights[a:b], pairs[a//2:b//2])
            loss.backward()
            grad = torch.nn.utils.clip_grad_norm_(params, 1., error_if_nonfinite=True)
            optim.step()
            schedule.step()
            losses += loss.detach()
            count += 1
            checkpoint = step == PILOT or step % 400 == 0 or batch == batches-1
            if step in (1, 10) or step % 50 == 0 or checkpoint:
                mean = losses.item() / count
                dt = time.perf_counter() - t0
                stats = dict(step=step, loss=round(mean, 5), grad=round(grad.item(), 3),
                             elapsed=round(dt, 2), batches=count,
                             remaining_s=round((steps-step)*dt/count), **monitor(disk=checkpoint))
                print(stats, flush=True)
                log.append(stats)
                write_json(DATA / "training.json", dict(steps=steps, manifest=manifest, stats=log))
                if checkpoint:
                    tmp = RECOVERY.with_suffix(".tmp")
                    torch.save(dict(step=step, manifest=manifest, model=model.state_dict(), optim=optim.state_dict(),
                                    rng=torch.get_rng_state(), cuda_rng=torch.cuda.get_rng_state(),
                                    schedule=schedule.state_dict(), log=log), tmp)
                    tmp.replace(RECOVERY)
                losses.zero_()
                t0, count = time.perf_counter(), 0
    temp = DATA / "final.tmp"
    save_file(model.state_dict(), temp, metadata={"manifest":manifest})
    temp.replace(DATA / "final.safetensors")
    print("Saved FP32 model", monitor(disk=True), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resume", action="store_true")
    run(parser.parse_args().resume)
