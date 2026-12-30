"""Assemble local SG-3 research splits and verify supplied identity keys."""
from collections import Counter, defaultdict
import csv
import hashlib
import io
from itertools import combinations
import json
import re
import zipfile

import pyarrow.parquet as pq
from v3_clusters import clusters
from guard_splits import hashes, terms
from prepare_rows import canonical, digest, ROOT, SRC

OUT = ROOT/'data/sg30'
ROWS = ROOT/'eval/rows'
N, P, R = 'narrative_prose', 'professional_writing', 'prompt_response'
ALLOWED = {'HuggingFaceH4/zephyr-7b-beta', 'mistralai/Mistral-7B-Instruct-v0.1',
           'mistralai/Mixtral-8x7B-Instruct-v0.1'}


def sha(f):
    with f.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def lines(path):
    with path.open(encoding='utf8') as f:
        yield from map(json.loads, f)


def row(text, group, source, reg, level, scenario, generator=None, authors=(), prompt='', **extra):
    return dict(text=text, group=group, source=source, register=reg, level=level,
                intensity=(0., .20, .62, 1.)[level], scenario=scenario, generator=generator,
                authors=sorted(set(digest(canonical(a)) for a in authors)),
                prompt=digest(canonical(prompt)) if prompt else None, **extra)


def revisions():
    with zipfile.ZipFile(OUT/'re3.zip') as z:
        folder = 'Re3-Sci_v1/'
        changed = defaultdict(set)
        fi = io.StringIO(z.read(folder+'data_human/revision/edits_p.csv').decode('utf8'))
        for r in csv.DictReader(fi):
            if 'Modify,' in r['gold'] and r['node_type_src'] == r['node_type_tgt'] == 'p':
                changed[r['doc_name']].add((r['node_ix_src'], r['node_ix_tgt']))
        for name, pairs in sorted(changed.items()):
            docs = [json.loads(z.read(f'{folder}docs/{name}/v{v}.json')) for v in (1,2)]
            meta = [x['meta'] for x in docs]
            if not all(re.fullmatch(r'https?://creativecommons.org/licenses/by/[34]\.0/',
                                    m.get('license') or '') and m.get('contributors') for m in meta):
                continue
            people = [p for m in meta for p in m['contributors']]
            if any(not (p.get('surname') and p.get('given-names')) for p in people):
                continue
            by = [f"person/{p['surname']} {p['given-names']}" for p in people]
            g = digest('re3-'+name)
            phase = ('train','train','train','cal','test')[int(g[:8],16) % 5]
            old, new = ({n['ix']: n['content'] for n in d['nodes']} for d in docs)
            seen = set()
            for i, j in sorted(pairs):
                if i in seen or i not in new or j not in old:
                    continue
                if canonical(new[i]) == canonical(old[j]) or len(new[i].split()) < 60:
                    continue
                seen.add(i)
                yield phase, row(new[i], g, 'Re3', P, 0, 'human_revision', authors=by,
                                 original=digest(canonical(old[j])), doi=meta[1]['doi'],
                                 license=meta[1]['license'], paragraph=i, domain='scientific revision')


def supplement():
    # Pinned 64 MiB prefix of UltraFeedback's synthetic UltraChat shard.
    # Stop at the last complete line. Store hashed prompt IDs, never instructions.
    picks = Counter()
    with (OUT/'ultrachat.slice').open('rb') as f:
        for line in f:
            if not line.endswith(b'\n'):
                break
            r = json.loads(line)
            g = digest(canonical(r['instruction']))
            for item in r['completions']:
                model, text = item['model'], item['response']
                if model not in ('gpt-3.5-turbo','gpt-4') or picks[model] >= 420:
                    continue
                if not (80 <= len(text.split()) <= 700 and re.search(r'\b(the|and|that|is)\b', text)
                        and not re.search(r'https?://|@|[0-9]{7,}|\x60{3}', text)):
                    continue
                picks[model] += 1
                yield 'train', row(text,g,'UltraFeedback',R,3,'ultrachat',model,prompt=r['instruction'])
    used, seeds = Counter(), set()
    for r in lines(SRC/'maabench_id.jsonl'):
        if r['split'] != 'train' or r['role'] != 'train':
            continue
        domain, seed = r['domain'], r['seed_id']
        if seed not in seeds:
            if used[domain] >= 60:
                continue
            used[domain] += 1
            seeds.add(seed)
        if len(r['text'].split()) >= 55:
            yield 'train', row(r['text'], digest('maa-'+seed), 'MAABench',
                               N if domain == 'comment' else P, 3, domain, r['model'], prompt='maa/'+seed)
    papers = {r['id']:digest('paper-'+r['paper_id'])
              for r in pq.read_table(SRC/'academic-human.parquet').to_pylist()}
    for r in pq.read_table(SRC/'academic-ai.parquet').to_pylist():
        g = papers[r['human_id']]
        if r['generator'] == 'qwen' and r['task'] == 'topic' and int(g[:8],16)%100 < 55:
            yield 'train', row(r['text'], g, 'SciDet', P, 3, 'topic', 'qwen', prompt=g)


def base():
    prompts = {digest(r['prompt_id']):r['prompt'] for r in pq.read_table(SRC/'beemo.parquet').to_pylist()}
    for file in ('essay-train','essay-test'):
        for r in pq.read_table(SRC/(file+'.parquet')).to_pylist():
            prompts[digest('essay-'+r['filename'])] = r['prompt']
    oasst = {}
    for file in ('assistant-train','assistant-validation'):
        cols = ['message_id','message_tree_id','parent_id','text','role','lang']
        data = pq.read_table(SRC/(file+'.parquet'),columns=cols).to_pylist()
        texts = {r['message_id']:r['text'] for r in data}
        for r in data:
            if r['role']=='assistant' and r['lang']=='en':
                oasst[digest(canonical(r['text']))] = (digest(r['message_tree_id']),texts.get(r['parent_id']))
    grad, originals = {}, {}
    for name in ('train','validation','test'):
        cols = ['human_source_text','text','sub_source']
        for b in pq.ParquetFile(SRC/(name+'.parquet')).iter_batches(1024,columns=cols):
            for r in b.to_pylist():
                g = digest(canonical(r['human_source_text'] or r['text']))
                grad[g] = r['sub_source']
                if name == 'train' and r['human_source_text'] != r['text']:
                    originals[g] = r['human_source_text']
    prose = {'Yelp','ROCStories','Writing_Prompts_Reddit','Change_My_View','tldr'}
    selected = {r['group'] for r in lines(ROWS/'train.jsonl') if r['source']=='GRADTEX'
                and r['level'] and int(r['group'][:8],16)%100 < (0,75,13,40)[r['level']]}
    books = {}
    for f in sorted(SRC.glob('*.txt')):
        if f.name.startswith(('classic-','book-')):
            header = f.read_text(encoding='utf-8-sig')[:4000]
            if match := re.search(r'(?im)^Author: (.+)$',header):
                books[f.stem] = match[1].strip()
    for split in ('test','audit','cal','fit','train'):
        for index, r in enumerate(lines(ROWS/(split+'.jsonl'))):
            src, level, g = r['source'], r['level'], r['group']
            phase = 'test' if split=='audit' else split
            reg, by, prompt = P, [], prompts.get(g)
            if src == 'BEEMO':
                phase = ('train','train','train','cal','test')[int(g[:8],16)%5]
                if phase != 'test' and level and r['generator'] not in ALLOWED:
                    continue
                reg = R
            elif src == 'GRADTEX':
                sub = grad[g]
                reg = N if sub in prose else R if sub == 'ELI5' else P
                prompt = g  # MAGE source proxy, original instructions unavailable
                r['sub_source'] = sub
                if phase == 'train' and (g not in selected or not level):
                    continue
                if phase == 'train':
                    # The ordinary HWT rows are unrelated controls. Pair the actual
                    # original from the matching MIX/MGT record instead.
                    yield phase, row(originals[g],g,src,reg,0,'paired_original',prompt=g,
                                     sub_source=sub,domain=r['domain'])
            elif src == 'OASST':
                reg, by = R, ['oasst/'+g]
                tree, prompt = oasst[digest(canonical(r['text']))]
                r['tree'] = tree
            elif src in ('SciDet','Ghostbuster'):
                prompt = prompt or g
                if src == 'Ghostbuster':
                    reg = R
            elif phase != 'test':
                continue
            elif src in ('Gutenberg','Books-2'):
                reg = N
                book = r['domain'] if src == 'Gutenberg' else 'book-'+r['domain']
                if book in books:
                    by = ['book/'+books[book]]
                if src == 'Gutenberg':
                    if not by:
                        raise ValueError('Missing author')
                    r.update(author_name=books[book], genre='classic literature')
            r.update(row(r['text'],g,src,reg,level,r['scenario'],r['generator'],by,prompt),
                     origin=split,index=index)
            yield phase, r


def keys(r):
    yield 'identity', digest(canonical(r['text']))
    for field in ('group','original','tree'):
        if r.get(field):
            yield 'identity', r[field]
    for a in r['authors']:
        yield 'author', a
    if r['prompt']:
        yield 'prompt', r['prompt']
        yield 'identity', r['prompt']


def assemble():
    pools = defaultdict(lambda:defaultdict(list))
    for stream in (base, revisions, supplement):
        for phase,r in stream():
            pools[phase][r['group']].append(r)
        print(stream.__name__, {s:len(v) for s,v in pools.items()}, flush=True)
    fixtures = json.loads((ROOT/'data/sg22/fixtures.json').read_text(encoding='utf8'))
    components, audit = clusters(pools, fixtures, OUT)
    seen, blocks, reserved = set(), set(), {('cluster',components['fixture'])}
    for x in fixtures:
        reserved.add(('identity',digest(canonical(x['text']))))
        blocks.update(hashes(terms(x['text']),20))
    # Fixtures may be drawn from the external benchmark. Never remove test rows for this.
    parts, report = {}, {}
    for phase in ('test','cal','fit','train'):
        drop, counts, classes, reg, gen, unknown = (Counter() for _ in range(6))
        pairs = 0
        if phase != 'test':
            seen.update(reserved)
        stored, exact, newblocks = set(), set(), set()
        path = OUT/(phase+'.jsonl')
        with path.with_suffix('.part').open('w',encoding='utf8',newline='\n') as f:
            for group, items in pools[phase].items():
                ids = set(k for r in items for k in keys(r))
                if group in components:
                    ids.add(('cluster',components[group]))
                    for r in items:
                        r['cluster'] = components[group]
                if seen & ids or (phase != 'test' and any(h in blocks for r in items
                                                        for h in hashes(terms(r['text']),1))):
                    drop[items[0]['source']] += len(items)
                    continue
                if any(digest(canonical(r['text'])) in exact for r in items):
                    drop['repeated_document'] += len(items)
                    continue
                stored.update(ids)
                pairs += int(len(set(r['level'] for r in items)) > 1 and any(r['level']==0 for r in items))
                for r in items:
                    k = digest(canonical(r['text']))
                    if k in exact:
                        drop['repeated_document'] += 1
                        continue
                    exact.add(k)
                    newblocks.update(hashes(terms(r['text']),20))
                    f.write(json.dumps(r,ensure_ascii=False)+'\n')
                    counts[r['source']] += 1
                    if not r['authors'] and r['level'] != 3:
                        unknown[r['source']] += 1
                    classes[r['level']] += 1
                    reg[r['register']] += 1
                    if r['level']==3:
                        gen[str(r['generator'])] += 1
        path.with_suffix('.part').replace(path)
        seen.update(stored)
        blocks.update(newblocks)
        parts[phase] = stored
        report[phase] = dict(rows=len(exact), sha256=sha(path), source=counts, classes=classes,
                             register=reg, generated=gen, missing_writer_key=unknown, dropped=drop,
                             paired_groups=pairs, keys=Counter(k for k,_ in stored))
        print(phase,len(exact),counts,drop,flush=True)
    overlap = {a+'-'+b:{k:sum(t==k for t,_ in parts[a]&parts[b]) for k in ('identity','author','prompt','cluster')}
               for a,b in combinations(parts,2)}
    if any(sum(r.values()) for r in overlap.values()):
        raise ValueError('Split collision')
    if report['test']['source']['GRADTEX'] != 27604 or report['test']['dropped'].get('BEEMO'):
        raise ValueError('Frozen cohorts changed')
    if report['train']['paired_groups'] < 8000:
        raise ValueError('Matched drafts missing')
    if not all(report['train']['generated'].get(m) for m in ('gpt-3.5-turbo','gpt-4','qwen')):
        raise ValueError('Missing required generator')
    sources = [OUT/'re3.zip',OUT/'ultrachat.slice',SRC/'maabench_id.jsonl',
               *sorted(SRC.glob('*.txt')), *sorted(ROWS.glob('*.jsonl')), *sorted(SRC.glob('*.parquet'))]
    result = dict(parts=report, clustering=audit, observed_key_intersections=overlap,
                  full_writer_and_prompt_identity_verified=False,
                  inputs={str(f.relative_to(ROOT).as_posix()):sha(f) for f in sources})
    (ROOT/'eval/results/v3-splits.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n',encoding='utf8')


if __name__ == '__main__':
    assemble()
