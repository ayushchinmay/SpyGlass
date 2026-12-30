"""Context-conditioned span estimates. The calibrated task is a synthetic splice, not provenance."""
from functools import lru_cache
import json
import numpy as np
from scipy.special import expit, logit
from . import stats

@lru_cache(1)
def line_model():
    path=stats.ART/"lines.json"
    if not path.exists(): return None
    model=json.loads(path.read_text(encoding="utf8"))
    # SG-2.3 reuses the frozen SG-2.2 sentence estimator and cutoffs.
    expected=stats.config()["version"]
    return model if model["version"]==("SG-2.2" if expected=="SG-2.3" else expected) else None

def design(spans,context_scores):
    # Project word/character occurrences onto the *trained* document coefficient directions.
    # There is no sentence classifier here. Intercepts are excluded.
    features=[logit(np.clip(context_scores,1e-5,1-1e-5))]
    for vectorizer,parameters in stats.parameters()[1]:
        block=vectorizer.transform(spans)@parameters[:,1:].T
        features.extend([block[:,0],block[:,2]])
    return np.column_stack(features)

def predict(features,counts,model):
    n=np.asarray(counts)
    damping=n/(n+model["k"])
    parts=features*np.array(model["coef"])*damping[:,None]
    p=expit(parts.sum(1)+model["offset"]*damping)
    return p,parts
