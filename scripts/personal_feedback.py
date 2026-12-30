"""Local-only feedback. Strict numeric and categorical allowlist, with no text column."""
import json
import threading

_lock = threading.Lock()
fields = dict(engine={'quick','paired','local34','python'},
              mode={'balanced','strict','conservative'},
              register={'unknown','narrative_prose','professional_writing','prompt_response'},
              correction={'human','assisted','generated','review'})


def validate(row):
    if not isinstance(row,dict):
        raise ValueError('Expected scores')
    scores = {'signal','extent'}
    if row.get('engine')=='local34':
        scores.update(('generation','editing'))
    if set(row)!=set(fields)|scores:
        raise ValueError('Unexpected fields')
    for k,allowed in fields.items():
        if not isinstance(row[k],str) or row[k] not in allowed:
            raise ValueError('Invalid category')
    for k in scores:
        if type(row[k]) not in (int,float) or not 0 <= row[k] <= 1:
            raise ValueError('Invalid score')


def ledger(path,command):
    if not isinstance(command,dict):
        raise ValueError('Invalid request')
    action=command.get('action')
    if action not in ('read','clear','reset','rate'):
        raise ValueError('Unknown action')
    if action=='rate':
        validate(command.get('row'))
    with _lock:
        state={'rows':[],'start':0}
        if action!='clear' and path.exists():
            state=json.loads(path.read_text(encoding='utf8'))
            for row in state['rows']:
                validate(row)
        if action=='read':
            return state
        rows=state['rows']
        if action=='reset':
            state['start']=len(rows)
        if action=='rate':
            row=command['row']
            for i,old in enumerate(rows):
                if {**old,'correction':row['correction']}==row:
                    rows.pop(i)
                    if i<state['start']:
                        state['start']-=1
                    break
            rows.append(row)
        path.parent.mkdir(exist_ok=True,parents=True)
        tmp=path.with_suffix('.tmp')
        tmp.write_text(json.dumps(state,allow_nan=False),encoding='utf8')
        tmp.replace(path)
        return state
