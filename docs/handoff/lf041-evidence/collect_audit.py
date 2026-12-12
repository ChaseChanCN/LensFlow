"""LF-041 read-only source collector. Writes NEW audit evidence only.

No application imports, tests, providers, database connections, or network I/O.
"""
import ast
import collections
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
REPOS = {"canonical": ROOT, "candidate": ROOT.parent / "LensFlow-Wechat"}
STAMP = datetime.now(timezone(timedelta(hours=8))).isoformat()
SKIP = {".git", "node_modules", "venv", ".venv", "__pycache__", ".pytest_cache",
        ".ruff_cache", "storage_local", "dist", ".agentwork", "artifacts", ".demo"}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def write(name, data):
    target = OUT / name
    with target.open("x", encoding="utf8", newline="\n") as stream:
        stream.write(data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, indent=2)+"\n")

def git(root, *args, binary=False):
    result = subprocess.run(["git", "--no-optional-locks", "-C", str(root), *args],
                            capture_output=True, check=True)
    return result.stdout if binary else result.stdout.decode("utf8", errors="replace").strip()

def files(root, folder):
    for parent, dirs, names in os.walk(root / folder):
        dirs[:] = [d for d in dirs if d not in SKIP]
        for name in names:
            p = Path(parent) / name
            if p.suffix in {".py", ".ts", ".tsx", ".js", ".json", ".toml", ".ini", ".wxss", ".wxml", ".css"} or name == "Dockerfile":
                if not name.startswith(".env"):
                    yield p

def record(root, p):
    data = p.read_bytes()
    result = {"path": p.relative_to(root).as_posix(), "bytes": len(data), "sha256": sha(data)}
    if p.suffix == ".py":
        try:
            tree = ast.parse(data)
            result["astSHA256"] = sha(ast.dump(tree, include_attributes=False).encode())
        except SyntaxError as e:
            result["parseError"] = {"line":e.lineno, "type":"SyntaxError"}
    return result

def module_name(path):
    return path.relative_to(path.parents[2]).with_suffix("").as_posix().replace("/", ".")

def route_inventory(root):
    modules = {}
    for p in (root / "backend/app").rglob("*.py"):
        if "__pycache__" in p.parts:
            continue
        tree = ast.parse(p.read_bytes())
        name = "app." + p.relative_to(root / "backend/app").with_suffix("").as_posix().replace("/", ".")
        imports = {}
        prefixes = {"app":""}
        routes, includes = [], []
        for node in tree.body:
            if isinstance(node, ast.ImportFrom) and node.module:
                for a in node.names:
                    imports[a.asname or a.name] = node.module+"."+a.name
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) and ast.unparse(node.value.func).endswith("APIRouter"):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        prefixes[target.id] = next((ast.literal_eval(k.value) for k in node.value.keywords if k.arg=="prefix"), "")
            if isinstance(node, (ast.FunctionDef,ast.AsyncFunctionDef)):
                for dec in node.decorator_list:
                    if not isinstance(dec,ast.Call) or not isinstance(dec.func,ast.Attribute) or dec.func.attr not in {"get","post","patch","put","delete","head","options"} or not dec.args:
                        continue
                    try:
                        path=ast.literal_eval(dec.args[0])
                    except (ValueError,TypeError):
                        continue
                    routes.append({"method":dec.func.attr.upper(),"localPath":path,"router":ast.unparse(dec.func.value),
                        "file":p.relative_to(root).as_posix(),"line":node.lineno,"function":node.name,
                        "signature":ast.unparse(node.args),
                        "status":next((ast.unparse(k.value) for k in dec.keywords if k.arg=="status_code"),"200"),
                        "responseModel":next((ast.unparse(k.value) for k in dec.keywords if k.arg=="response_model"),"unannotated; inspect returns"),
                        "functionAST":sha(ast.dump(node,include_attributes=False).encode())})
            if isinstance(node,ast.Expr) and isinstance(node.value,ast.Call) and isinstance(node.value.func,ast.Attribute) and node.value.func.attr=="include_router":
                call=node.value
                if not call.args: continue
                expr=ast.unparse(call.args[0]); alias=expr.split(".")[0]
                imported=imports.get(alias)
                if imported:
                    mod=imported[:-7] if imported.endswith(".router") else imported
                    target="router" if imported.endswith(".router") else expr.split(".")[-1]
                    prefix=next((ast.literal_eval(k.value) for k in call.keywords if k.arg=="prefix"),"")
                    includes.append((ast.unparse(call.func.value),mod,target,prefix))
        modules[name]=(prefixes,routes,includes)
    output=[]
    def mount(module, router, prefix, stack=()):
        if (module,router) in stack or module not in modules: return
        prefixes, routes, includes=modules[module]
        here=prefix+prefixes.get(router,"")
        for row in routes:
            if row["router"]==router: output.append({**row,"endpoint":here+row["localPath"],"statusEvidence":"VERIFIED_SOURCE"})
        for owner,child,target,extra in includes:
            if owner==router: mount(child,target,here+extra,(*stack,(module,router)))
    mount("app.main","app","")
    return output

def migrations(root):
    rows=[]
    for p in sorted((root/"backend/alembic/versions").glob("*.py")):
        values={}
        for n in ast.parse(p.read_bytes()).body:
            if isinstance(n,(ast.Assign,ast.AnnAssign)):
                for target in (n.targets if isinstance(n,ast.Assign) else [n.target]):
                    if isinstance(target,ast.Name) and target.id in {"revision","down_revision","branch_labels","depends_on"}:
                        values[target.id]=ast.literal_eval(n.value)
        if "revision" in values: rows.append({**values,**record(root,p)})
    parents={p for r in rows for p in (r.get("down_revision") if isinstance(r.get("down_revision"),(tuple,list)) else [r.get("down_revision")]) if p}
    defined={r["revision"] for r in rows}
    return {"revisions":rows,"heads":sorted(defined-parents),"missingParents":sorted(parents-defined),
            "duplicateRevisions":[k for k,v in collections.Counter(r['revision'] for r in rows).items() if v>1]}

def main():
    all_records={}
    baselines={"capturedAt":STAMP,"scope":"Current post-interruption working trees; includes earlier premature development", "repositories":{}}
    for key,root in REPOS.items():
        if not root.is_dir():
            baselines["repositories"][key]={"missing":True};continue
        prefix=key+"-"
        status=git(root,"status","--porcelain=v1","-uall")
        tracked=git(root,"diff","--name-only").splitlines()
        nested=[]
        for parent,dirs,names in os.walk(root):
            if Path(parent)!=root and (".git" in dirs or ".git" in names): nested.append(str(Path(parent)/".git"))
            dirs[:]=[d for d in dirs if d not in SKIP and d not in {"docs","pitch-qa","submission-qa","reevaluated-qa"}]
        selected=list(files(root,"backend"))
        for folder in (["frontend/src"] if key=="canonical" else ["miniprogram","tests/unit"]):
            selected.extend(files(root,folder))
        selected.extend(p for p in [root/"frontend/package.json",root/"package.json",root/"project.config.json"] if p.is_file())
        rows=[record(root,p) for p in sorted(set(selected))]
        all_records[key]={r["path"]:r for r in rows}
        write(prefix+"source-sha256.json",rows)
        write(prefix+"git-status.txt",status+"\n")
        # Tracked diff omits environment values, binary media and generated artifacts.
        diff=git(root,"diff","--binary","--no-ext-diff","--",".",":(exclude)**/.env*",":(exclude)**/*.png",":(exclude)**/*.jpg",":(exclude)**/*.webp",":(exclude)**/*.pdf",binary=True)
        (OUT/(prefix+"tracked.diff")).write_bytes(diff)
        write(prefix+"staged.diff",git(root,"diff","--cached","--no-ext-diff"))
        recent=git(root,"log","-5","--format=%H%x09%aI%x09%s").splitlines()
        branches=git(root,"branch","--show-current")
        baselines["repositories"][key]={"path":str(root),"branch":branches,"head":git(root,"rev-parse","HEAD"),
            "gitTopLevel":git(root,"rev-parse","--show-toplevel"),"gitDirectory":git(root,"rev-parse","--absolute-git-dir"),
            "lastFiveCommits":recent,"dirty":bool(status),"statusEntries":len(status.splitlines()),
            "trackedChangedFiles":tracked,"untrackedSourceFiles":[r["path"] for r in rows if git_untracked(root,r["path"])],
            "nestedRepositories":nested,"sourceCount":len(rows),"sourceManifest":prefix+"source-sha256.json",
            "sourceManifestSHA256":sha((OUT/(prefix+"source-sha256.json")).read_bytes()),
            "diffExcluded":"environment values and binary media; values were not read",
            "keyDirectories":[str(p.relative_to(root)) for p in (root/"backend").iterdir() if p.is_dir()]}
        write(prefix+"route-inventory.json",route_inventory(root))
    write("repository-baselines.json",baselines)
    source=[]
    for name in sorted(set(all_records['canonical'])|set(all_records['candidate'])):
        if not name.startswith("backend/"):continue
        a=all_records['canonical'].get(name);b=all_records['candidate'].get(name)
        status="CANONICAL_ONLY" if not b else "CANDIDATE_ONLY" if not a else "IDENTICAL" if a['sha256']==b['sha256'] else "TEXT_ONLY" if a.get('astSHA256') and a.get('astSHA256')==b.get('astSHA256') else "DIFFERENT"
        source.append({"path":name,"comparison":status,"canonical":a,"candidate":b,
            "applicationScope":name.startswith(("backend/app/","backend/alembic/versions/")) or name in {"backend/pyproject.toml","backend/alembic.ini","backend/Dockerfile"}})
    write("source-diff-manifest.json",{"capturedAt":STAMP,"counts":dict(collections.Counter(r['comparison'] for r in source)),
        "applicationCounts":dict(collections.Counter(r['comparison'] for r in source if r['applicationScope'])),"files":source})
    write("migration-graph.json",{k:migrations(v) for k,v in REPOS.items()})
    calls=[]
    for key,root in REPOS.items():
        folder="frontend/src" if key=='canonical' else "miniprogram"
        for p in files(root,folder):
            if p.suffix not in {'.ts','.tsx'}:continue
            text=p.read_text(encoding='utf8')
            for match in re.finditer(r'\.(get|post|patch|put|delete)(?:<[^;\n]*?>)?\(\s*([\x27\x22`])([^\x27\x22`\n]+)\2',text):
                if not match[3].startswith('/'):continue
                calls.append({'repository':key,'method':match[1].upper(),'expression':match[3],
                    'file':p.relative_to(root).as_posix(),'line':text.count('\n',0,match.start())+1,
                    'evidence':'VERIFIED_SOURCE','limitation':'literal/template call-site extraction; dynamic wrappers require manual review'})
    write('client-call-sites.json',calls)
    historical={}
    history_paths={
        'canonical':['docs/handoff/LENSFLOW_CLOUD_RELEASE_WECHAT_AUTH.md','docs/handoff/AUTH_CONTINUOUS_RELEASE.md','docs/handoff/LENSFLOW_NEXT_SPRINT_HANDOFF.md','docs/handoff/cloud-release-evidence/auth-continuous-02/result.json','docs/handoff/cloud-release-evidence/auth-continuous-02/post-deployment-wechat.json'],
        'candidate':['docs/handoff/LENSFLOW_WECHAT_UNIFIED_ORDER.md','docs/handoff/LENSFLOW_WECHAT_UNIFIED_LOGIN.md','docs/handoff/LENSFLOW_WECHAT_LOGIN_FINAL_POLISH.md','docs/handoff/LENSFLOW_WECHAT_MEDIA_RELEASE_READINESS.md','docs/handoff/unified-login-evidence/release-candidate/receipt.json','docs/handoff/unified-order-evidence/release-candidate/receipt.json','docs/handoff/unified-login-evidence/jest-baseline-comparison.json']}
    for key,names in history_paths.items():
        historical[key]=[record(REPOS[key],REPOS[key]/n) if (REPOS[key]/n).is_file() else {'path':n,'missing':True} for n in names]
    write('historical-evidence-index.json',historical)
    prior={}
    prior_dir=ROOT/'.agentwork/live-data-20261119'
    for name in ['import.json','client-changes.json','client-tests.json','backend-regression.xml','wechat-http.xml']:
        p=prior_dir/name
        if not p.exists():continue
        item={'path':str(p),'sha256':sha(p.read_bytes()),'scope':'PRE_LF041 development artifacts, not tests executed during this audit'}
        if name.endswith('.xml'):
            tree=ET.parse(p);item['suites']=[x.attrib for x in tree.iter('testsuite')]
        elif name=='client-tests.json':
            data=json.loads(p.read_bytes());item['summary']={k:data.get(k) for k in ['numTotalTests','numPassedTests','numFailedTests','numTotalTestSuites','success','wasInterrupted']}
        else:item['contents']=json.loads(p.read_bytes())
        prior[name]=item
    write('pre-audit-development-provenance.json',prior)
    print(json.dumps({'capturedAt':STAMP,'repositories':{k:{'branch':v['branch'],'head':v['head'],'statusEntries':v['statusEntries'],'sourceCount':v['sourceCount']} for k,v in baselines['repositories'].items()},'backendCounts':dict(collections.Counter(r['comparison'] for r in source if r['applicationScope']))}))

_UNTRACKED={}
def git_untracked(root,name):
    key=str(root)
    if key not in _UNTRACKED: _UNTRACKED[key]=set(git(root,'ls-files','--others','--exclude-standard').splitlines())
    return name in _UNTRACKED[key]

if __name__=='__main__':main()
