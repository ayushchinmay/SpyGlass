"""Public demonstration uses the bundled editor example only. Never read the personal fixtures."""
import ast
from sg34_local import analyze,offline
from sg34_data import ROOT,write
source=(ROOT/'frontend/src/App.tsx').read_text(encoding='utf8')
example=source.split('const example: Doc = {',1)[1].split('\n}',1)[0]
text=''.join(ast.literal_eval(line.strip().removeprefix('text: ').removeprefix('+ ').removesuffix(','))
             for line in example.splitlines() if line.strip().startswith(('text: ','+ ')))
if not text.startswith('I counted six people') or not text.endswith('Two have come up.'):raise ValueError('Example changed')
with offline():result=next(analyze([text]))
write(ROOT/'frontend/src/park34.json',result)
print(result['verdict'],len(result['tokens']))
