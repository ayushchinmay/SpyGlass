"""Optional metadata refresh for the complete Re3-Sci source, independent of splits.

Run python -m eval.v31_re3_dates with internet access. No credentials are used.
The benchmark itself stays offline and verifies the resulting public DOI index.
"""
from collections import Counter
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT/'data/sg30/re3.zip'
OUT = ROOT/'eval/results/v31-re3-dates.json'
DOI = re.compile(r'10\.12688/f1000research\.(?:[0-9]+\.2|[0-9]+-[0-9]+\.v2)')
ARTICLE = re.compile(r'[0-9]+-[0-9]+')
CROSSREF = 'https://api.crossref.org/works/'
PUBLISHER = 'https://f1000research.com/articles/'
# Crossref currently returns version one for these two version-two requests.
# Dates transcribed from the publisher's version history next to each v2 DOI.
PUBLISHER_DATES = {
    '10.12688/f1000research.3605.2': ('3-67','2014-06-23'),
    '10.12688/f1000research.4260.2': ('3-126','2014-08-27'),
}


def inventory():
    """Extract only publicly assigned version-2 DOIs across the whole source."""
    with ARCHIVE.open('rb') as f:
        archive_hash = hashlib.file_digest(f,'sha256').hexdigest()
    hashes=json.loads((OUT.parent/'v3-splits.json').read_text(encoding='utf8'))['inputs']
    if archive_hash!=hashes['data/sg30/re3.zip']:
        raise ValueError('Source archive changed')
    articles={}
    n=0
    with zipfile.ZipFile(ARCHIVE) as z:
        for path in z.namelist():
            match=re.fullmatch(r'Re3-Sci_v1/docs/([^/]+)/v2\.json',path)
            if not match:
                continue
            n+=1
            doi=json.loads(z.read(path))['meta'].get('doi','').strip().lower()
            if not doi:
                continue
            if not DOI.fullmatch(doi) or not ARTICLE.fullmatch(match[1]) or doi in articles:
                raise ValueError('Unexpected or duplicate public identifier')
            articles[doi]=match[1]
    return archive_hash,n,articles


def publication(record,doi,article):
    """Require an exact DOI and an independent match to the publisher version URL."""
    if not DOI.fullmatch(doi) or not ARTICLE.fullmatch(article):
        raise ValueError('Invalid F1000 v2 identifier')
    if record['DOI'].lower()!=doi:
        raise ValueError('Crossref DOI mismatch')
    url=record['resource']['primary']['URL']
    if url.rstrip('/')!=PUBLISHER+article+'/v2':
        raise ValueError('Publisher URL does not identify the same article and version')
    parts=record['published-online']['date-parts']
    if len(parts)!=1 or len(parts[0])!=3 or not all(type(n) is int for n in parts[0]):
        raise ValueError('Exact online publication date unavailable')
    if 'published' in record and record['published']['date-parts']!=parts:
        raise ValueError('Conflicting published dates')
    return dict(article=article,published_online=date(*parts[0]).isoformat())


def refresh():
    archive,n,articles=inventory()
    output=dict(archive_sha256=archive,method='Crossref published-online and publisher URL unless explicit publisher version history',
                source_versions=n,missing_doi=n-len(articles),public_dois=len(articles),records={})
    found=output['records']
    if OUT.is_file():
        cached=json.loads(OUT.read_text(encoding='utf8'))
        if cached['archive_sha256']==archive:
            for doi,record in cached['records'].items():
                if articles[doi]!=record['article']:
                    raise ValueError('Cached identifier mismatch')
                date.fromisoformat(record['published_online'])
                found[doi]=record
    for doi,(article,stamp) in PUBLISHER_DATES.items():
        if articles.get(doi)!=article:
            raise ValueError('Unexpected source for direct publication date')
        found[doi]=dict(article=article,published_online=stamp,publisher_history=PUBLISHER+article)
    def save():
        tmp=OUT.with_suffix('.tmp')
        tmp.write_text(json.dumps(output,indent=2,sort_keys=True)+'\n',encoding='utf8',newline='\n')
        tmp.replace(OUT)
    for attempt in range(2):
        for doi in sorted(set(articles)-set(found)):
            query=Request(CROSSREF+doi,headers={'User-Agent':'SpyGlass/3.1 (public DOI date verification)'})
            try:
                with urlopen(query,timeout=12) as response:
                    record=json.load(response)['message']
                found[doi]=publication(record,doi,articles[doi])
            except HTTPError as error:
                if error.code in (403,429):
                    save()
                    raise
                print('Crossref response',error.code,doi,flush=True)
            except (URLError,TimeoutError,KeyError,ValueError) as error:
                print('Unverified',doi,type(error).__name__,flush=True)
            if len(found)%20==0:
                save()
                print(len(found),'of',len(articles),'verified',flush=True)
            time.sleep(.25)
        if len(found)==len(articles):
            break
    save()
    print('Version 2 publication years',sorted(Counter(v['published_online'][:4] for v in found.values()).items()))
    if len(found)!=len(articles):
        raise SystemExit('Unverified items retained as undated')


if __name__=='__main__':
    refresh()
