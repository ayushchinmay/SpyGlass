"""CPU-only SG3 export. Weight-only block INT8, FP32 activations and output heads."""
import math
import time

from sg3_model import (DATA, EXPORT, REFINED, REVISION, VERSION, Paired, nn, np, rows,
                       sha, torch, verify, write_json)
import onnx
import onnxruntime as ort
from safetensors import safe_open
from safetensors.torch import load_file
from tokenizers import Tokenizer
from transformers.models.deberta_v2.modeling_deberta_v2 import build_relative_position


def pack(weight, block):
    """Minimize rounding error on each block using an INT8 lattice and a scalar fit.

    The scaling search sees only fixed model parameters. No text, calibration examples,
    or benchmark results are used. Peak workspace is bounded by chunking the embedding.
    """
    codes, scales = [], []
    width = weight.size(1)
    for x in weight.detach().view(-1, block).split(65536):
        maximum = x.abs().amax(-1, keepdim=True).clamp_min(1e-12)
        best = torch.full_like(maximum, float("inf"))
        q, scale = torch.zeros_like(x), maximum
        for levels in range(127, 95, -1):
            candidate = (x * (levels / maximum)).round().clamp(-127, 127)
            factor = (candidate*x).sum(-1, keepdim=True) / candidate.square().sum(-1, keepdim=True).clamp_min(1)
            mse = (candidate*factor - x).square().sum(-1, keepdim=True)
            update = mse < best
            q, scale = torch.where(update, candidate, q), torch.where(update, factor, scale)
            best = torch.minimum(best, mse)
        codes.append(q.to(torch.int8))
        scales.append(scale)
    return torch.cat(codes).reshape(-1, width//block, block), torch.cat(scales).reshape(-1, width//block, 1)


class Embedding(nn.Module):
    def __init__(self, layer):
        super().__init__()
        q, scale = pack(layer.weight, 8)
        self.register_buffer("q", q)
        self.register_buffer("scale", scale)

    def forward(self, ids):
        # Gather the needed rows before expanding any weights, even in an unoptimized graph.
        return (self.q[ids].float() * self.scale[ids]).flatten(-2)


class Linear(nn.Module):
    def __init__(self, layer):
        super().__init__()
        q, scale = pack(layer.weight, 4)
        self.register_buffer("q", q)
        self.register_buffer("scale", scale)
        self.bias = layer.bias

    def forward(self, state):
        return nn.functional.linear(state, (self.q.float()*self.scale).flatten(1), self.bias)


def compress(module):
    for name, layer in module.named_children():
        if isinstance(layer, nn.Linear):
            setattr(module, name, Linear(layer))
        else:
            compress(layer)


class StaticAttention(nn.Module):
    """Fixed position indices avoid dynamic log buckets, Repeat and scripted graph ops."""
    def __init__(self, layer):
        super().__init__()
        self.query, self.key, self.value = layer.query_proj, layer.key_proj, layer.value_proj
        shape = torch.empty((1, 192, 1))
        relative = build_relative_position(shape, shape, bucket_size=256, max_position=512)
        self.register_buffer("c2p", (256+relative).unsqueeze(0))
        self.register_buffer("p2c", (256-relative).unsqueeze(0))

    def forward(self, hidden_states, attention_mask, output_attentions=False, query_states=None,
                relative_pos=None, rel_embeddings=None):
        def heads(x, length):
            return x.reshape(-1, length, 6, 64).transpose(1, 2)
        q = heads(self.query(hidden_states), 192)
        k = heads(self.key(hidden_states), 192)
        v = heads(self.value(hidden_states), 192)
        pos_q = heads(self.query(rel_embeddings), 512)
        pos_k = heads(self.key(rel_embeddings), 512)
        scale = math.sqrt(64 * 3)
        score = q @ (k.transpose(-1, -2) / scale)
        c2p = (q @ pos_k.transpose(-1, -2)).gather(-1, self.c2p.expand_as(score))
        p2c = (k @ pos_q.transpose(-1, -2)).gather(-1, self.p2c.expand_as(score))
        score = score + (c2p/scale + p2c.transpose(-1, -2)/scale)
        score = score.masked_fill(~attention_mask.bool(), torch.finfo(torch.float32).min)
        state = (score.softmax(-1) @ v).transpose(1, 2).reshape(-1, 192, 384)
        return state, None


def samples():
    tokenizer = Tokenizer.from_file(str(EXPORT / "tokenizer.json"))
    data = rows("fit")
    x = np.zeros((8, 192), dtype=np.int64)
    for i, row in enumerate(data[::max(1, len(data)//8)][:8]):
        ids = tokenizer.encode(row["text"], add_special_tokens=False).ids[:190]
        x[i, :len(ids)+2] = [1, *ids, 2]
    return torch.from_numpy(x), torch.from_numpy((x != 0).astype(np.int64))


def check_graph(path, inputs, quantized):
    graph = onnx.load(path)
    onnx.checker.check_model(graph)
    bad = {"DynamicQuantizeLinear", "QuantizeLinear", "QLinearMatMul", "MatMulInteger"}
    if any(node.op_type in bad for node in graph.graph.node):
        raise ValueError("Activation quantization is prohibited")
    int8 = sum(math.prod(item.dims) for item in graph.graph.initializer if item.data_type == onnx.TensorProto.INT8)
    if int8 < 70_000_000 or path.stat().st_size > 150_000_000:
        raise ValueError(f"Invalid graph {int8} INT8 values, {path.stat().st_size} bytes")
    print("INT8 values", int8, "graph size", path.stat().st_size, flush=True)
    del graph
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 4
    session = ort.InferenceSession(str(path), sess_options=opts, providers=["CPUExecutionProvider"])
    for n in (1, 8):
        args = {k:v[:n].numpy() for k,v in zip(("input_ids", "attention_mask"), inputs)}
        pred, = session.run(["logits"], args)
        np.testing.assert_allclose(pred, quantized[:n].numpy(), atol=.0003, rtol=.0003)
        print("ORT CPU batch", n, "max logit difference to quantized eager",
              np.abs(pred-quantized[:n].numpy()).max(), flush=True)


def finalize():
    filenames = ["model.onnx", "tokenizer.json", "tokenizer_config.json", "calibration.json"]
    files = {name:dict(size=(EXPORT / name).stat().st_size, sha256=sha(EXPORT / name)) for name in filenames}
    manifest = dict(version=VERSION, files=files, revision=REVISION,
                    license="CC BY-NC 4.0", distribution="Local research only")
    if REFINED:
        manifest["localization"] = "paragraph-v1"
    if DATA.name == "strict":
        manifest["preprocessing"] = "clean-v1"
    write_json(EXPORT / "manifest.json", manifest)


@torch.no_grad()
def run():
    start = time.perf_counter()
    manifest = verify()
    weights = DATA / "final.safetensors"
    with safe_open(weights, framework="pt") as f:
        if f.metadata()["manifest"] != manifest:
            raise ValueError("Checkpoint came from another split")
    model = Paired()
    model.load_state_dict(load_file(weights))
    model.eval()
    inputs = samples()
    reference = model(*inputs)
    for layer in model.encoder.encoder.layer:
        layer.attention.self = StaticAttention(layer.attention.self)
    lowered = model(*inputs)
    torch.testing.assert_close(reference, lowered, atol=.0002, rtol=.0002)
    print("FP32 static lowering max logit error", (lowered-reference).abs().max().item(), flush=True)
    model.encoder.embeddings.word_embeddings = Embedding(model.encoder.embeddings.word_embeddings)
    compress(model.encoder.encoder)
    quantized = model(*inputs)
    print("Development window mean abs logit error", (quantized-reference).abs().mean().item(),
          "elapsed", round(time.perf_counter()-start, 1), flush=True)
    tmp = DATA / "pending.onnx"
    torch.onnx.export(model, tuple(t[:1] for t in inputs), str(tmp),
                      input_names=["input_ids", "attention_mask"], output_names=["logits"],
                      dynamic_axes={k:{0:"batch"} for k in ("input_ids", "attention_mask", "logits")},
                      opset_version=17, dynamo=False, do_constant_folding=False)
    check_graph(tmp, inputs, quantized)
    tmp.replace(EXPORT / "model.onnx")
    if (EXPORT / "calibration.json").exists():
        finalize()
    print("Export complete", round(time.perf_counter()-start, 1), "s", flush=True)


if __name__ == "__main__":
    run()
