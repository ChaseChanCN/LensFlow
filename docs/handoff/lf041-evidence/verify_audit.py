"""Validate new LF-041 artifacts and ensure frozen product sources did not drift."""
import ast
import collections
import hashlib
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[2]
CLIENT=ROOT.parent/'LensFlow-Wechat'

def sha(b):return hashlib.sha256(b).hexdigest()
def load(n):return json.loads((OUT/n).read_bytes())
def write(n,v):
    with (OUT/n).open('x',encoding='utf8') as f:json.dump(v,f,ensure_ascii=False,indent=2)

def main():
    drift=[];checked={}
    for key,root in [('canonical',ROOT),('candidate',CLIENT)]:
        rows=load(key+'-source-sha256.json')
        checked[key]=len(rows)
        for row in rows:
            p=root/row['path']
            if not p.exists():drift.append({'repository':key,'path':row['path'],'change':'MISSING'})
            elif sha(p.read_bytes())!=row['sha256']:drift.append({'repository':key,'path':row['path'],'change':'HASH_CHANGED'})
    matrix=load('api-compatibility-matrix.json')
    assert len(matrix['rows'])==127
    keys=[(r['method'],r['endpoint']) for r in matrix['rows']]
    assert len(keys)==len(set(keys))
    fields={'method','endpoint','canonical','candidate','request','response','authentication','authorization','oldClient','newClient','webClient','conflict','action','classification'}
    assert all(fields<=r.keys() for r in matrix['rows'])
    graph=load('migration-graph.json')
    assert all(not v['missingParents'] and not v['duplicateRevisions'] for v in graph.values())
    assert len(graph['canonical']['revisions'])==14 and len(graph['candidate']['revisions'])==8
    merges=load('merge-decision-matrix.json')['rows']
    assert len(merges)==153
    allowed={'KEEP_CANONICAL','PORT_ADDITIVE','MANUAL_MERGE','ADAPT_CONTRACT','REPLACE_WITH_REVIEW','DEFER','DO_NOT_MERGE'}
    assert all(r['decision'] in allowed for r in merges)
    risks=load('risk-register.json')
    for row in risks:
        for e in row['evidence']:
            root=ROOT if e['repository']=='canonical' else CLIENT
            p=root/e['path'];assert p.is_file()
            assert sha(p.read_bytes())==e['sha256']
            assert e['needle'] in p.read_text(encoding='utf8').splitlines()[e['line']-1]
    documents=['LF041_BACKEND_BASELINE_AUDIT.md','LF041_API_COMPATIBILITY_MATRIX.md','LF041_MIGRATION_REVIEW.md','LF041_TO_LF042_HANDOFF.md']
    broken=[]
    for name in documents:
        text=(ROOT/'docs/handoff'/name).read_text(encoding='utf8')
        assert text.count('```')%2==0,name
        import re
        for target in re.findall(r'\]\(([^)]+)\)',text):
            if not target.startswith(('http:','https:','/')) and not (ROOT/'docs/handoff'/target.split('#')[0]).exists():broken.append((name,target))
    assert not broken,broken
    config=[]
    for key,root in [('canonical',ROOT),('candidate',CLIENT)]:
        template=root/'backend/.env.example'
        config.append({'repository':key,'template':str(template),'templateSHA256':sha(template.read_bytes()) if template.exists() else None,
            'templateKeys':[{'line':i,'key':line.split('=',1)[0].strip()} for i,line in enumerate(template.read_text(encoding='utf8').splitlines(),1) if '=' in line and not line.strip().startswith('#')],
            'settingsSource':'backend/app/core/config.py','migrationURLSource':'backend/alembic/env.py uses settings.sync_database_url',
            'realEnvValuesRead':False,'databaseConnected':False})
    write('configuration-sources.json',config)
    original=Path('C:/Users/Chase/.codex/attachments/0cd1ff90-9107-4db3-b6d0-18f9e149e86c/已粘贴的文本.txt')
    write('scope-and-execution.json',{'task':'LF-041','formalInstructionPath':str(original),'formalInstructionSHA256':sha(original.read_bytes()),
        'mode':'Read-only Git/source/archive/log/AST audit; new reports/evidence only',
        'previousDevelopmentPreserved':True,'newApplicationTests':0,'newDatabaseConnections':0,'migrationsExecuted':0,'sshConnections':0,
        'providerCalls':0,'productionRequests':0,'dockerOperations':0,'businessSourceWritesAfterFormalInstruction':0,
        'excludedFromThisAudit':'Earlier broad development before the pasted scope; explicitly recorded in pre-audit-development-provenance.json',
        'warnings':['No current published WeChat package identity','No current online image/schema verification','No PG16.15 restored production copy','Source frozen after premature development, not pristine f3']})
    state={'checkedAt':datetime.now(timezone(timedelta(hours=8))).isoformat(),'frozenSourcesChecked':checked,'sourceDrift':drift,
        'apiRows':len(matrix['rows']),'fileDecisionRows':len(merges),'riskCounts':dict(collections.Counter(x['severity'] for x in risks)),
        'brokenReportLinks':broken,'status':'PASS' if not drift else 'SOURCE_DRIFT_DETECTED',
        'scope':'Only new LF-041 docs/evidence written after formal task; old product changes retained, not silently reverted'}
    write('audit-integrity.json',state)
    index=[]
    for p in sorted(OUT.iterdir()):
        if p.is_file() and p.name!='evidence-index.json':index.append({'path':p.name,'bytes':p.stat().st_size,'sha256':sha(p.read_bytes())})
    for name in documents:
        p=ROOT/'docs/handoff'/name
        index.append({'path':'../'+name,'bytes':p.stat().st_size,'sha256':sha(p.read_bytes())})
    write('evidence-index.json',{'artifacts':index,'scope':'Hashes bind audit content, not a deployment approval'})
    print(json.dumps(state,ensure_ascii=False))
    assert not drift,'Frozen source drift: preserve evidence and investigate'

if __name__=='__main__':main()
