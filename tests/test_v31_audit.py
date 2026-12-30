"""Synthetic SG-3.1 regression checks. No benchmark passages, artifacts or scores."""
from datetime import date
from hashlib import sha256
import json
import zipfile

import pytest

from eval import v31_audit as audit
from eval.v31_re3_dates import publication


def prediction(band,p=.5,eligible=True):
    return audit.Prediction(p,p,eligible,(band,band,band))


def test_metrics_review_abstention_and_inclusive_half():
    rows=[dict(level=y,local=prediction(b,p,ok)) for y,b,p,ok in [
        (0,5,.50,True),(0,0,.1,True),(0,1,.8,False),(3,3,.9,True),
        (1,4,.4,False),(2,5,.49,True),(1,2,.8,True)]]
    m=audit.summary(rows,'local','strict')
    e,a=m['eligible'],m['all']
    assert e['n']==5 and a['n']==7
    assert e['fpr']['rate']==0 and a['fpr']['rate']==pytest.approx(1/3)
    assert e['raw_fpr_05']['rate']==.50
    assert e['any_ai']['rate']==pytest.approx(2/3) and a['any_ai']['rate']==.5
    assert e['review']['k']==2 and e['abstention']['k']==0
    assert a['review']['k']==2 and a['abstention']['k']==1
    assert a['exact']['k']==2
    assert sum(map(sum,a['confusion']))==7 and a['confusion'][2][audit.REVIEW]==1


def test_missing_group_stays_missing():
    m=audit.summary([],'browser','strict')
    for values in m.values():
        assert values['n']==0 and values['raw_auc'] is None
        assert values['fpr']['rate'] is None and values['any_ai']['rate'] is None


@pytest.mark.parametrize('value,expected',[
    (.29999,0),(.30,5),(.54999,5),(.55,1),(.65,2),(.99,3)])
def test_strict_exact_boundaries(value,expected):
    assert not audit.strict_violation(prediction(expected,value),False)
    assert audit.strict_violation(prediction(4,value),False)
    if value>=.30:
        assert audit.strict_violation(prediction(0,value),False)


def test_provisional_is_never_human():
    assert audit.strict_violation(prediction(0,.01,False),True)
    assert not audit.strict_violation(prediction(5,.01,False),True)
    assert not audit.strict_violation(prediction(1,.55,False),True)
    assert not audit.strict_violation(prediction(4,.93,False),False)
    assert audit.strict_violation(prediction(1,.93,False),False)


def test_gate_logic_retains_all_conditions():
    full=dict(eligible=dict(raw_auc=.925,fpr={'rate':.005},raw_fpr_05={'rate':.15},any_ai={'rate':.95}))
    strict={k:full for k in ['GRADTEX','All human','Generated','Older GPT','specified_prompt',
                             'topical_prompt','Assisted','Light','Style','GRADTEX human',
                             'BEEMO human','Prompt responses']}
    matrix={'strict':strict,'conservative':strict}
    candidate=audit.gates(matrix,'browser',[5,2,3,2],0)
    assert all(v['status']=='pass' for v in candidate.values())
    local=audit.gates(matrix,'local',[4,1,0,2],1)
    assert local['Strict GRADTEX raw_auc']['status']=='fail'
    assert local['Casual example at least Review']['status']=='fail'
    assert local['Moderate or generated on four AI examples']['status']=='fail'
    assert local['Human verdicts on four AI examples']['status']=='fail'
    assert local['Strict decision rule violations']['status']=='fail'


def test_integrity_and_record_alignment():
    row={'text':'Hello\r\nworld','eligible':True}
    p=dict(text_sha256=audit.digest(row['text']),raw=.56,score=.52,eligible=True,
           bands=dict(strict='Possible AI / Review',balanced=5,conservative='Human Written'))
    assert audit.predicted(p,row).bands==(5,5,0)
    for edit in ({'text_sha256':audit.digest('Hello\nworld')},{'eligible':False},
                 {'score':float('nan')},{'raw':1.1},{'bands':{'strict':5}}):
        with pytest.raises(ValueError):
            audit.predicted({**p,**edit},row)
    for invalid in [True,7,0.1,'Uncertain']:
        with pytest.raises(ValueError):
            audit.label(invalid)


def test_manifest_rejects_fake_browser_and_corruption(tmp_path):
    source=tmp_path/'source.jsonl'
    source.write_text('{}\n')
    output=tmp_path/'test.predictions.jsonl'
    output.write_text('[]\n')
    manifest=tmp_path/'manifest.json'
    m={'version':'SG-3.1','backend':'browser','model_sha256':audit.digest('model'),
       'calibration_sha256':audit.digest('calibration'),'runtime':'python','provider':'wasm',
       'splits':{'test':dict(rows=1,source_sha256=audit.checksum(source),
                              predictions_sha256=audit.checksum(output))}}
    manifest.write_text(json.dumps(m))
    with pytest.raises(ValueError,match='browser evidence'):
        audit.load_manifest(tmp_path,'browser',{'test':source})
    m.update(runtime='onnxruntime-web',extra='private')
    manifest.write_text(json.dumps(m))
    assert 'extra' not in audit.load_manifest(tmp_path,'browser',{'test':source})
    output.write_text('altered')
    with pytest.raises(ValueError,match='prediction hash'):
        audit.load_manifest(tmp_path,'browser',{'test':source})


def test_dates_are_version_specific_and_missing_dates_explicit():
    assert audit.period(date(2019,12,31))=='Before 2020'
    assert audit.period(date(2020,1,1))==audit.period(date(2022,12,31))=='2020–2022'
    assert audit.period(date(2023,1,1))=='After 2022'
    assert audit.period(audit.piece_date({'doi':'example/2021.01.01','year':2021}))=='Unknown'
    assert audit.piece_date({'published':'2021-02-29'}) is None
    assert audit.piece_date({'pub-date':{'year':2020,'month':2,'day':29}})==date(2020,2,29)
    assert audit.piece_date({'pub-date':'2020-02-02','published':'2021-03-03'}) is None


def test_revision_date_requires_exact_version_and_paragraph(tmp_path,monkeypatch):
    monkeypatch.setattr(audit,'ROOT',tmp_path)
    monkeypatch.setattr(audit,'DATA',tmp_path)
    archive=tmp_path/'re3.zip'
    with zipfile.ZipFile(archive,'w') as z:
        for number,stamp in ((1,'2019-10-01'),(2,'2022-05-03')):
            z.writestr(f'Re3-Sci_v1/docs/example/v{number}.json',json.dumps(
                dict(meta={'publication_date':stamp,'doi':f'doi-v{number}'},
                     nodes=[dict(ix='target',content='verified')])) )
    r=dict(source='Re3',level=0,group=audit.digest('re3-example'),doi='doi-v2',
           paragraph='target',text='verified')
    hashes={'re3.zip':sha256(archive.read_bytes()).hexdigest()}
    audit.date_revisions([r],hashes)
    assert r['era']=='2020–2022'
    with pytest.raises(ValueError):
        audit.date_revisions([{**r,'text':'other'}],hashes)


def test_missing_verification_cannot_pass():
    assert all(v['status']=='missing' for v in audit.verification({}).values())
    complete={'python':{'total':41,'passed':41},'playwright':{'total':28,'passed':28},
              'parity':{'n':500,'mean_pp':.5,'max_pp':2.5},
              'licenses':{'checked':1,'undeclared':0}}
    assert all(v['status']=='pass' for v in audit.verification(complete).values())
    complete['parity']['n']=499
    assert audit.verification(complete)['Stratified parity documents']['status']=='fail'


def test_local_only_matrix_omits_browser_measurements():
    cohort=[dict(level=3,local=prediction(5,.4))]
    matrix={mode:{'Generated':audit.summary(cohort,'local',mode)} for mode in audit.MODES}
    model=dict(matrix=matrix,screens=[],checks={})
    report=dict(passed=False,provenance={'date_coverage':dict(rows=0,dates={},books=[],by_source={})},
                models={'3C':model,'local':model},verification=audit.verification({}))
    article=audit.markdown(report)
    assert 'Unverified. No measurements' in article
    assert '| Generated | 3.1 Browser |' not in article
    assert '100.00% (1/1)' in article
    assert all(line.count('|')==11 for line in article.splitlines() if line.startswith('|'))


@pytest.mark.parametrize('doi',['10.12688/f1000research.12345.2','10.12688/f1000research.1-2.v2'])
def test_versioned_doi_requires_matching_publisher_path_and_exact_date(doi):
    src={'DOI':doi,'resource':{'primary':{'URL':'https://f1000research.com/articles/1-2/v2'}},
         'published-online':{'date-parts':[[2021,3,25]]},
         'created':{'date-parts':[[2019,3,25]]}}
    match=publication(src,doi,'1-2')
    assert match==dict(article='1-2',published_online='2021-03-25')
    assert audit.version_date(doi,'1-2',{doi:match})==date(2021,3,25)
    assert audit.version_date('','1-2',{doi:match}) is None
    with pytest.raises(ValueError):
        audit.version_date(doi,'2-4',{doi:match})
    for update in [{'DOI':doi[:-1]+'1'},{'published-online':{'date-parts':[[2021]]}},
                   {'resource':{'primary':{'URL':'https://f1000research.com/articles/1-2/v1'}}},
                   {'published':{'date-parts':[[2021,3,26]]}}]:
        with pytest.raises(ValueError):
            publication({**src,**update},doi,'1-2')
