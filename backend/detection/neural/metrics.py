"""Loss, curvature and token ranks at identical next-token positions."""
import math

from .runtime import resident, tensor_lib


def _one(text, models, device):
    torch = tensor_lib()
    observer, tokenizer = models[0]
    encoded = tokenizer(text, add_special_tokens=False, return_offsets_mapping=True,
                        return_token_type_ids=False, verbose=False)
    ids = encoded["input_ids"]
    if not ids:
        raise ValueError("No tokens in this passage.")
    offsets = encoded["offset_mapping"]
    # Carry context across internal chunks, scoring each target exactly once.
    prefix = [tokenizer.bos_token_id] + ids
    if prefix[0] is None:
        prefix[0] = observer.config.bos_token_id
    tokens = []
    deviation = variance = observed_loss = cross_loss = 0.0
    for start in range(0, len(ids), 448):
        stop = min(start + 448, len(ids))
        left = max(start - 64, 0)
        context = torch.tensor([prefix[left:stop]], device=device)
        labels = torch.tensor(ids[start:stop], device=device).unsqueeze(1)
        prediction = observer(context, use_cache=False).logits[0, start-left:].float()
        # P = conditional reference. Fast-DetectGPT uses the same small base LM
        # for reference and scoring, with exact first and second moments.
        log_p = prediction.log_softmax(-1)
        del prediction
        observed = log_p.gather(1, labels).squeeze(-1)
        p = log_p.exp()
        expected = (p * log_p).sum(-1)
        centered = log_p - expected[:, None]
        deviation += (observed - expected).sum().item()
        variance += (p * centered.square()).sum().item()
        del centered
        ranks = 1 + (log_p > observed[:, None]).sum(-1)
        del log_p
        for i, (surprise, rank) in enumerate(zip((-observed).tolist(), ranks.tolist()), start):
            a, b = offsets[i]
            tokens.append(dict(text=text[a:b], start=a, end=b, rank=rank, surprisal=surprise))
        if len(models) == 2:
            performer = models[1][0]
            log_q = performer(context, use_cache=False).logits[0, start-left:].float().log_softmax(-1)
            # Both terms are summed over the same number of targets. The factors
            # 1/N in the ratio of the two mean cross-entropies cancel.
            observed_loss -= log_q.gather(1, labels).sum().item()
            cross_loss -= (p * log_q).sum().item()
            del log_q
        del p
    if not math.isfinite(variance) or variance <= 1e-12 or not math.isfinite(deviation):
        raise ValueError("Degenerate conditional distribution.")
    if len(models) == 2 and (cross_loss <= 0 or not math.isfinite(cross_loss + observed_loss)):
        raise ValueError("Invalid cross entropy.")
    return deviation / math.sqrt(variance), observed_loss / cross_loss if cross_loss else None, tokens


def metrics(texts, pair=False, *, large=False):
    prefix = "smol-large-" if large else "smol-"
    keys = (prefix+"base", prefix+"instruct") if pair else (prefix+"base",)
    with resident(*keys) as (device, models):
        if pair and models[0][1].get_vocab() != models[1][1].get_vocab():
            raise ValueError("Binoculars requires identical token-to-ID mappings.")
        rows = [_one(text, models, device) for text in texts]
    return [r[0] for r in rows], [r[1] for r in rows], [r[2] for r in rows]
