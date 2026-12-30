from __future__ import annotations
from bisect import bisect_left
from time import perf_counter
from uuid import uuid4
import numpy as np
from scipy.special import expit
from .features import spans,WORD,histogram
from .stats import batch_predict,config,parameters,band,tier,english_supported,BANDS,ENGINE_NAMES
from .. import learning
from . import neural
from .localize import line_model, design, predict

def passages(text,context):
    """Map original sentence spans onto an evidence-only copy with source sentences masked."""
    low=" ".join(context.casefold().split())
    sentences=[]
    pieces=[]
    offset=0
    for a,b in spans(text):
        part=text[a:b]
        words=len(WORD.findall(part))
        exclude=bool(low and words>=4 and " ".join(part.casefold().split()) in low)
        sentences.append((a,b,words,exclude))
        if exclude:
            pieces.extend([text[offset:a]," "*(b-a)])
            offset=b
    pieces.append(text[offset:])
    return sentences,"".join(pieces)

def windows(text):
    """Half-overlapping 120-word passages, padded to a full window at the trailing edge."""
    words=list(WORD.finditer(text))
    if len(words)<=120: return [(0,len(text))]
    offsets=list(range(0,len(words)-119,55))
    if offsets[-1]!=len(words)-120: offsets.append(len(words)-120)
    return [(0 if i==0 else words[i].start(),len(text) if i+120==len(words) else words[i+119].end()) for i in offsets]

def weights(a,b,win):
    overlap=np.asarray([max(0,min(b,j)-max(a,i)) for i,j in win],dtype=float)
    if not overlap.any():
        overlap[np.argmin([abs(i+j-a-b) for i,j in win])]=1.
    return overlap/overlap.sum()

def engine_rows(raw,pieces):
    out=[]
    details=["Word and phrase evidence across edit levels, including half of any corroborating edit signal.",
             "Four-character evidence across edit levels, including half of any corroborating edit signal.",
             "Rhythm and function words. Paragraph spacing is ignored and this contribution is capped at ±0.60.",
             "Variance across the three model outputs. Its fitted effect is shown in log odds."]
    for j,(identity,name) in enumerate(ENGINE_NAMES):
        value=float(raw[j])
        out.append(dict(id=identity,name=name,score=float(expit(value)) if j<3 else value,
                   weight=config()["weights"][0][j+1],raw=value,contribution=float(pieces[j]),detail=details[j]))
    return out

def cosine(values):
    return values/np.maximum(np.linalg.norm(values,axis=-1,keepdims=True),1.e-9)

def events(text,context="",profile=None,engines=None):
    start_time=perf_counter()
    engines=list(dict.fromkeys(engines or []))
    cfg=config()
    yield {"type":"progress","message":"Reading sentence patterns"}
    sentences,masked=passages(text,context)
    if len(sentences)>3000: raise ValueError("Use up to 3,000 sentences per scan.")
    n=len(WORD.findall(masked))
    warnings=[]
    if any(s[3] for s in sentences):
        warnings.append("Sentences matching the supplied context were excluded from scoring.")
    if n<80: warnings.append("Low confidence. Fewer than 80 original words are available.")
    unsupported=not english_supported(masked)
    if unsupported and n: warnings.append("The reference model is for English prose. Treat this result as inconclusive.")
    if not n: warnings.append("No original words to analyze.")
    win=windows(masked)
    strings=[masked[a:b] for a,b in win]
    documents=[masked,*strings] if len(win)>1 else [masked]
    ps,features,raw,pieces,intercepts=batch_predict(documents)
    aswindows=slice(1,None) if len(win)>1 else slice(None)
    raw_engines=engine_rows(raw[0,0],pieces[0,0])
    if not n or unsupported:
        ps[:]=.5
        intercepts[:]=0
        for e in raw_engines: e.update(weight=0.,contribution=0.,score=None,raw=None,detail="Insufficient supported text.")
    for item in raw_engines:
        yield {"type":"engine","engine":item}
    voice=[]
    style_delta=[]
    conformal=None
    if profile and n and not unsupported:
        matches,change=learning.adjustment(profile,raw,features)
        if matches is not None: voice.append(matches)
        if np.any(change):
            ps=np.minimum(ps,expit(learning.log_odds(ps)+change[:,None]))
            row=dict(id="profile",name="Profile adjustment",score=float(matches[0]) if matches is not None else None,
                     weight=1.,contribution=float(change[0]),detail="Bounded local adjustment. A mismatch cannot raise the global score.")
            raw_engines.append(row)
            yield {"type":"engine","engine":row}
        if profile.get("adapter"):
            from ..adapter import apply, factor_changes
            ps=apply(ps,raw,profile["adapter"])
            row=dict(id="adapter",name="Profile adapter",score=float(ps[0,0]),weight=1.,
                contribution=float(factor_changes(raw,profile["adapter"])[0,0]),
                detail="Rank-one adjustment to the three frozen statistical heads.")
            raw_engines.append(row)
            yield {"type":"engine","engine":row}
            warnings.append("Profile adapter active. Conformal sets require fresh independent calibration.")
        conformal=learning.sets(profile.get("calibration"),float(ps[0,0]))
        if conformal and conformal["n"]<19:
            warnings.append("Too few held-out examples for a narrow profile prediction set.")
    doc_score=float(ps[0,0])
    intensity=float(ps[0].mean())
    disagreement=np.sqrt(raw[:,0,3])
    decision=band(doc_score,intensity,n,unsupported=unsupported)
    if decision==BANDS[4] and n>=80 and not unsupported:
        warnings.append("The binary signal falls between the human range and the alert threshold. No verdict was assigned.")
    ranks=None
    token_map={}
    curvature=None
    diagnostics={}
    # Optional models see overlapping passages. Each displayed token uses a single occurrence.
    requested=[k for k in engines if k not in ("style","luar")]
    if n:
        for key in ("style","luar"):
            if key not in engines: continue
            if not profile or not profile["samples"]:
                warnings.append("Voice comparison needs a separate known-human reference.")
                continue
            label="StyleDistance" if key=="style" else "LUAR-CRUD"
            yield {"type":"progress","message":"Comparing author style with "+label}
            try:
                # Bound neural work on long portfolios. All references feed the global fingerprint.
                refs=profile["samples"][:12]
                vectors=np.asarray(neural.embed([*documents,*refs],key))
                centroid=cosine(vectors[len(documents):].mean(0))
                values=np.clip(vectors[:len(documents)]@centroid,0,1)
                voice.append(values)
                v=vectors[:len(documents)][aswindows]
                style_delta.append(np.r_[0.,1-(v[:-1]*v[1:]).sum(1)].clip(0,1))
                row=dict(id=key,name=label,score=float(values[0]),weight=0.,contribution=0.,
                         detail=f"Style cosine similarity against {len(refs)} verified references.")
                raw_engines.append(row)
                yield {"type":"engine","engine":row}
            except Exception as exc:
                warnings.append(f"{label} unavailable ({type(exc).__name__}).")
        if requested: yield {"type":"progress","message":"Running local neural diagnostics"}
        for item in neural.evaluate(strings,requested):
            if item.get("error"):
                warnings.append(item["name"]+" · "+item["error"])
                continue
            vals=np.asarray(item["values"])
            row=dict(id=item["id"],name=item["name"],score=float(vals.mean()),
                     raw=float(np.mean(item["raw"])),weight=0.,contribution=0.,detail=item["detail"])
            if item["id"] in ("editlens","desklib","modernbert"): diagnostics[item["name"]]=vals
            if item.get("tokens") and ranks is None:
                curvature=np.asarray(item["curvatures"])
                for (a,b),sequence in zip(win,item["tokens"]):
                    for tok in sequence:
                        # Favor the earliest overlapping window (most left context).
                        begin,end=a+tok["start"],a+tok["end"]
                        if masked[begin:end].strip():
                            token_map.setdefault((begin,end),{k:tok[k] for k in ("text","rank","surprisal")})
                rr=[v["rank"] for v in token_map.values()]
                ranks=(np.histogram(rr,bins=[1,11,101,1001,np.inf])[0]/max(1,len(rr))).tolist()
            raw_engines.append(row)
            yield {"type":"engine","engine":row}
    token_list=sorted((a,b,v) for (a,b),v in token_map.items())
    starts=[a for a,b,v in token_list]
    matches=np.mean(voice,axis=0) if voice else None
    window_x=learning.standardize(features[aswindows])
    drift=1-np.exp(-.6*learning.differences(window_x[1:],window_x[:-1]))
    style_delta.append(np.r_[0.,drift])
    shifts=np.mean(style_delta,axis=0)
    lines=[]
    context_weights=np.array([weights(a,b,win) for a,b,_,_ in sentences])
    contextual=context_weights@ps[aswindows] if sentences else []
    local=line_model()
    if local and sentences and not unsupported:
        spans_x=design([masked[a:b] for a,b,_,_ in sentences],contextual[:,0])
        estimates,local_parts=predict(spans_x,[s[2] for s in sentences],local)
    for idx,(a,b,count,excluded) in enumerate(sentences):
        overlap=context_weights[idx]
        p=contextual[idx]
        short=count<80
        # Local certainty is deliberately damped separately from the document posterior.
        reliability=count/(count+cfg["k"])
        score=.5+float(p[0]-.5)*reliability
        invalid=excluded or unsupported or count==0
        if invalid: score=.5
        size=max(count,120) if len(win)>1 else n
        if local and not invalid:
            score=float(estimates[idx])
            if n<80: score=.5+(score-.5)*(n/(n+cfg["k"]))
            line_band=band(score,float(p.mean()),size,thresholds=local["thresholds"])
        else:
            line_band=band(float(p[0]),float(p.mean()),size,unsupported=invalid)
        div=float(overlap@disagreement[aswindows])
        match=float(overlap@matches[aswindows]) if matches is not None and not invalid else None
        d=float(overlap@shifts)
        if excluded: reasons=["Matched supplied context. This sentence does not count toward the document score."]
        elif invalid: reasons=["Insufficient supported text for a local estimate."]
        else:
            reasons=[f"{count} words in {int(np.count_nonzero(overlap))} overlapping window(s). Short spans shrink toward 50%.",
                     f"Surrounding passage estimate {p[0]:.0%}."]
            if local:
                contributions=local_parts[idx]
                reasons.append(f"Context {contributions[0]:+.2f}, local word patterns {sum(contributions[1:3]):+.2f}, character patterns {sum(contributions[3:]):+.2f} log odds. The local model was fitted on joined human and generated paragraphs.")
            reasons.append(f"{text[a:b].count(',')} commas, {text[a:b].count(';')} semicolons and {text[a:b].count('—')} long dashes. Punctuation alone cannot identify an author.")
            piece=overlap@pieces[aswindows,0]
            main=int(np.argmax(np.abs(piece[:3])))
            reasons.append(f"{ENGINE_NAMES[main][1]} contributed {piece[main]:+.2f} log odds in this context.")
            if short: reasons.append("Low confidence (short span).")
            if d>.35: reasons.append("The surrounding writing style changes here. A topic change can have the same effect.")
            for name,vals in diagnostics.items(): reasons.append(f"{name} contextual diagnostic {overlap@vals:.1%}.")
        tokens=[t for _,_,t in token_list[bisect_left(starts,max(0,a-1)):bisect_left(starts,b)]]
        lines.append(dict(index=idx,start=a,end=b,text=text[a:b],words=count,score=score,confidence=tier(count,div,line_band),
            band=line_band,short=short,excluded=excluded,voice_match=match,drift=d if not invalid else 0.,
            reasons=reasons,curvature=float(overlap@curvature) if curvature is not None and not invalid else None,
            disagreement=div,tokens=[] if invalid else tokens))
    from . import stats
    from .wave2 import involvement
    extent,support=involvement(stats.ART/"extent.json",lines,doc_score,intensity,
                               n>=80 and not unsupported and cfg["version"]=="SG-2.2")
    result=dict(id=uuid4().hex,score=doc_score,intensity=intensity,band=decision,
        involvement=extent,span_fraction=support,
        confidence=tier(n,disagreement[0],decision),calibrated=bool(n>=80 and not unsupported and not profile),
        words=len(WORD.findall(text)),lines=lines,engines=raw_engines,warnings=warnings,
        voice_match=float(matches[0]) if matches is not None else None,disagreement=float(disagreement[0]),
        intercept=float(intercepts[0,0]),thresholds=cfg["thresholds"],conformal=conformal,
        histogram=histogram(masked),baseline=parameters()[0]["baseline"].tolist(),ranks=ranks,
        version=cfg["version"],elapsed_ms=round((perf_counter()-start_time)*1000,1))
    yield {"type":"result","result":result}
