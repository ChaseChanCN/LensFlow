"""Derive LF-041 matrices and source-bound findings; audit artifacts only."""
import ast
import collections
import hashlib
import json
import re
import tarfile
from pathlib import Path

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[2]
CLIENT=ROOT.parent/'LensFlow-Wechat'

def load(n):return json.loads((OUT/n).read_bytes())
def save(n,v):
    with (OUT/n).open('x',encoding='utf8') as f:json.dump(v,f,ensure_ascii=False,indent=2)
def sha(b):return hashlib.sha256(b).hexdigest()
def ref(repo,name,needle):
    root=ROOT if repo=='canonical' else CLIENT
    p=root/name;data=p.read_bytes();lines=data.decode('utf8').splitlines()
    matches=[i+1 for i,l in enumerate(lines) if needle in l]
    assert matches,(repo,name,needle)
    return {'repository':repo,'path':name,'line':matches[0],'needle':needle,'sha256':sha(data)}

def risk(id,sev,module,trigger,impact,evidence,tests,fix,task,block=True,status='VERIFIED_SOURCE'):
    return dict(id=id,severity=sev,module=module,trigger=trigger,impact=impact,evidence=evidence,
                existingTestEvidence=tests,recommendation=fix,task=task,releaseBlocker=block,status=status)

def main():
    routes={k:load(k+'-route-inventory.json') for k in ['canonical','candidate']}
    lookup={k:{(r['method'],r['endpoint']):r for r in v} for k,v in routes.items()}
    calls=load('client-call-sites.json')
    matrix=[]
    for method,ep in sorted(set(lookup['canonical'])|set(lookup['candidate'])):
        a=lookup['canonical'].get((method,ep));b=lookup['candidate'].get((method,ep))
        active=a or b
        tags=[];note='Both local implementations need their transitive auth/tenant services; identical handler bodies do not establish equal authorization.'
        if not b:tags=['NEW_ENDPOINT'];note='Present in canonical only relative to old WeChat backend; do not backport the older auth/config stack.'
        elif not a:tags=['NEW_ENDPOINT'];note='Candidate-only route: port only after canonical dependency review.'
        elif a['functionAST']==b['functionAST']:tags=['UNCHANGED']
        else:tags=['BEHAVIOR_CHANGE']
        if '/auth/' in ep and b and not ep.startswith('/api/v1/auth/customer/sms'):
            tags=['SECURITY_CONFLICT'];note='Keep canonical identity trust, revocation, customer scope, continuous policy and admin isolation. Older candidate handler/dependencies are not an interchangeable implementation.'
        if '/service-orders' in ep or '/studio-' in ep or ep.endswith('/public-logo'):
            tags=['ADDITIVE_CHANGE'];note='Already present in current canonical due to pre-audit import; new against historical f3 deployment. Requires g1 schema and tenant modules missing from raw candidate.'
        if '/auth/customer/sms/' in ep:
            tags=['NEW_ENDPOINT','NEEDS_VERIFICATION'];note='File exists in both trees; raw candidate main does not register this router. Current canonical registration was added before LF-041. Historic production GET returned 404; no current online probe.'
        if ep.endswith('/retouch-review'):
            tags=['ADDITIVE_CHANGE'];note='Complete expected version set CAS exists locally. Not evidence of online publication; raw candidate also lacks canonical customer principal dependencies.'
        if ep.endswith('/confirm-retouch'):
            tags=['BREAKING_CHANGE','SECURITY_CONFLICT'];note='Current canonical requires expected_versions and rejects empty body with 409; raw candidate accepts no body, changes RETOUCHING itself, then confirms all tasks. Old compiled callers need identification and upgrade handling.'
        if ep=='/api/v1/orders/{order_id}/status':
            tags=['SECURITY_CONFLICT'];note='Canonical client guard blocks selection shortcut only. Ordinary client JWT can still request WAITING_CLIENT_CONFIRM -> WAITING_DELIVERY without versions; scoped customer JWT is separately denied by route whitelist.'
        if ep in ['/api/v1/retouch-tasks/{task_id}/feedback','/api/v1/retouch-tasks/{task_id}/status'] and method in ['POST','PATCH']:
            tags=['SECURITY_CONFLICT'];note='Legacy writes are unversioned. Feedback binds server latest; per-task status can confirm/reject without an expected version or order-stage gate. Review all consent mutation entrances in LF-042.'
        matching=[]
        shape=re.sub(r'\{[^}]+\}','[^/?]+',ep)
        for c in calls:
            expr=c['expression'];path=expr if expr.startswith('/api/v1') else '/api/v1'+expr
            path=re.sub(r'\$\{[^}]+\}','ID',path).split('?')[0]
            if c['method']==method and re.fullmatch(shape,path):matching.append(c)
        auth='Bearer + canonical get_current_user; exact role/resource guards in handler and dependencies'
        if '/auth/' in ep and not ep.endswith(('/me','/logout')):auth='Endpoint-specific OTP, password or WeChat proof; no client provider secrets'
        if '/companies' in ep and method=='GET' and '/platform/' not in ep and '/company/' not in ep or '/studio-' in ep and method=='GET':auth='Public approved-directory/explicit public logo only'
        if ep=='/api/v1/customer/media':auth='Authorization: MediaGrant only; not Bearer and not query-token'
        response={'canonical':({'status':a['status'],'model':a['responseModel'],'source':{'file':a['file'],'line':a['line']}} if a else None),
                  'candidate':({'status':b['status'],'model':b['responseModel'],'source':{'file':b['file'],'line':b['line']}} if b else None),
                  'limitation':'Declared success contract from AST; exception codes and unannotated return fields require semantic notes. No HTTP execution in LF-041.'}
        request={'canonical':a['signature'] if a else None,'candidate':b['signature'] if b else None}
        old='NOT_VERIFIED: no currently published WeChat release artifact/version bound to this audit; historical preview compatibility only.'
        if ep.endswith('/confirm-retouch'):old='BREAKING for any no-body caller; reject safely and require refresh/update; do not silently attach latest versions.'
        matrix.append({'method':method,'endpoint':ep,'canonical':a,'candidate':b,'request':request,'response':response,
                       'authentication':auth,'authorization':'Authoritative owner/tenant/company membership; candidate deps lack canonical guarantees. See module audit.',
                       'oldClient':old,'newClient':('Current call sites captured' if any(c['repository']=='candidate' for c in matching) else 'No literal current mini-program call located; wrappers/dynamic calls require review'),
                       'webClient':('Current call sites captured' if any(c['repository']=='canonical' for c in matching) else 'No literal current Web call located; not proof of unused external API'),
                       'callSites':matching,'classification':tags,'conflict':note,'action':'KEEP_CANONICAL' if 'SECURITY_CONFLICT' in tags and not ep.endswith(('/confirm-retouch','/status','/feedback')) else 'ADAPT_CONTRACT' if 'SECURITY_CONFLICT' in tags else 'MANUAL_MERGE' if any(x in ep for x in ['service-orders','/auth/customer/sms','retouch-review']) else 'KEEP_CANONICAL',
                       'evidence':'VERIFIED_SOURCE','runtimeCompatibility':'NOT_VERIFIED'})
    save('api-compatibility-matrix.json',{'source':'AST-mounted current routers + current TypeScript call sites; not historical OpenAPI','routeCounts':{k:len(v) for k,v in routes.items()},'unionCount':len(matrix),'rows':matrix})
    diffs=load('source-diff-manifest.json')['files']
    decisions=[]
    features={
        'backend/app/api/v1/customer_retouch.py':('ADAPT_CONTRACT','LF-042','Reuse complete-version-set CAS; close generic status and legacy mutation bypasses.'),
        'backend/app/api/v1/retouch.py':('MANUAL_MERGE','LF-042','Preserve canonical tenant/capability check; re-review pre-audit CAS patch, response compatibility and publication serialization.'),
        'backend/app/schemas/retouch.py':('ADAPT_CONTRACT','LF-042','Canonical contains premature expected_versions schema. Unify exact version-ref contract; no nullable consent.'),
        'backend/app/api/v1/orders.py':('ADAPT_CONTRACT','LF-042','Reject generic customer retouch status transitions without version-bound decision.'),
        'backend/app/services/order_state.py':('KEEP_CANONICAL','LF-042','Keep state machine; route-specific consent checks must not rely on a status enum alone.'),
        'backend/app/api/v1/customer_services.py':('PORT_ADDITIVE','LF-043','Already imported locally before audit; do not duplicate. Depend on current tenancy and exact stable service ID.'),
        'backend/app/models/customer_service.py':('PORT_ADDITIVE','LF-043','Accompanying registry only; no second production Order; explicit public-logo storage.'),
        'backend/app/services/customer_service_orders.py':('PORT_ADDITIVE','LF-043','SQL keyset, user-bound cursor, ambiguous history; preserve canonical actor and company checks.'),
        'backend/app/services/customer_workflow.py':('MANUAL_MERGE','LF-043','Merge service registry hook into existing idempotency transaction; preserve canonical company validation.'),
        'backend/app/api/v1/customer_sms_auth.py':('PORT_ADDITIVE','LF-044','Raw candidate main omits registration and dependencies; canonical module exists from pre-audit import.'),
        'backend/app/services/customer_principal.py':('MANUAL_MERGE','LF-044','Trusted client projection plus exact whitelist, preserving explicit admin opt-in/source/phone/WeChat binding.'),
        'backend/app/main.py':('MANUAL_MERGE','LF-043/LF-044','No wholesale replacement. Preserve auth, f3 identity, companies, renditions, middleware; register additions exactly once.'),
        'backend/app/models/__init__.py':('MANUAL_MERGE','LF-043','Register new model while retaining all f3 identity and rendition models.'),
        'backend/app/api/v1/customer.py':('MANUAL_MERGE','LF-042','Include nested review route once; preserve existing customer adapters and grant redemption.'),
        'backend/app/schemas/customer.py':('ADAPT_CONTRACT','LF-042','Add retouch grant kind, preview only. Do not permit retouch original download.'),
        'backend/app/services/customer_media.py':('MANUAL_MERGE','LF-042','Add current published retouch lookup without removing scoped principal/token rechecks or private/no-store.'),
        'backend/app/services/schema_readiness.py':('ADAPT_CONTRACT','LF-045','Readiness must distinguish forward g1 and reviewed compatibility rollback; exact f3 alone fails after migration.'),
        'backend/alembic/versions/g1d5e8b2c901_customer_service_orders.py':('ADAPT_CONTRACT','LF-045','Same revision, different parent across raw repositories. Main f3 parent is canonical; freeze bytes and rehearse PG16.15.'),
    }
    for r in diffs:
        if not r['applicationScope']:continue
        name=r['path'];cmp=r['comparison']
        decision,task,reason=features.get(name,('KEEP_CANONICAL','LF-041','Identical/format-only modules need no transplant; preserve canonical security and dependencies.' if cmp in ('IDENTICAL','TEXT_ONLY') else 'Raw candidate predates f3 authentication/tenancy/renditions. Keep canonical; no wholesale downgrade.'))
        decisions.append({'file':name,'canonical':r['canonical'],'candidate':r['candidate'],'comparison':cmp,'decision':decision,
                          'task':task,'reason':reason,'risk':'See risk register and LF-045 dependency gates' if name in features else 'Replacing with older raw candidate can regress canonical authority',
                          'alreadyPortedBeforeLF041':name in {x['path'] for x in load('pre-audit-development-provenance.json')['import.json']['contents']['files']}})
    save('merge-decision-matrix.json',{'rows':decisions,'decisionCounts':dict(collections.Counter(x['decision'] for x in decisions)),'note':'Decisions are for later review; PORT_ADDITIVE does not authorize or imply repeating an already-present import.'})
    risks=[
      risk('LF041-R01','P0 BLOCKER','修图确认','普通未限scope的client JWT调用PATCH /orders/{id}/status，WAITING_CLIENT_CONFIRM→WAITING_DELIVERY','绕过expected_versions；提前交付；此前旧确认入口修补未覆盖此路径',
        [ref('canonical','backend/app/api/v1/orders.py','if current_user.role == "client" and req.target_status'),ref('canonical','backend/app/services/order_state.py','OrderStatus.WAITING_DELIVERY: frozenset({"client"})')],
        '前置183项SQLite回归通过不覆盖该负向断言；LF-041未运行复现。新customer-scope令牌另有白名单拒绝，不可泛化为全部令牌受保护。',
        'LF-042将所有客户修图决定收口同一版本集合事务；通用状态入口拒绝相关绕行；补普通JWT与customer-scope两组负向回归。','LF-042'),
      risk('LF041-R02','P0 BLOCKER','候选认证/权限','整树发布微信backend或采用其deps/security/config替代canonical','丢失JWT撤销、租户、可信手机号、持续认证及显式管理员客户投影；候选还有未满足的内部依赖',
        [ref('candidate','backend/app/deps.py','def get_current_user('),ref('canonical','backend/app/deps.py','not_revoked_predicate(token)'),ref('candidate','backend/app/api/v1/customer_sms_auth.py','from app.api.private_auth')],
        'missing-internal-imports.json记录candidate 11个导入位置；不是运行时导入测试。',
        '保留canonical；只按冻结文件移植增量，逐项核对新路由/身份依赖及反滥用策略。','LF-043/LF-044'),
      risk('LF041-R03','P0 BLOCKER','迁移/回退','迁移至g1后直接回滚历史f3镜像或直接使用微信g1迁移','同名revision不同parent；历史readiness只接受f3；有服务标识时downgrade拒绝，不能无损删表恢复',
        [ref('canonical','backend/alembic/versions/g1d5e8b2c901_customer_service_orders.py','down_revision ='),ref('candidate','backend/alembic/versions/g1d5e8b2c901_customer_service_orders.py','down_revision ='),ref('canonical','backend/app/services/schema_readiness.py','return revisions == [REQUIRED_REVISION]')],
        '历史PG14.24通过不是PG16.15生产备份预演；LF-041无迁移执行。',
        'LF-045使用canonical完整图与PG16.15恢复副本；预构兼容g1的回退镜像，保留UUID/新表/原卷。','LF-045'),
      risk('LF041-R04','P0 BLOCKER','客户端媒体','新小程序进入选片/修图预览/下载并尝试批准平台','approvedProfiles为空，微信私有传输失败关闭；没有真机媒体验收就无法形成发布业务闭环',
        [ref('candidate','miniprogram/services/private-media-acceptance.ts','approvedProfiles:'),ref('candidate','miniprogram/services/retouch-runtime.ts','verifiedPrivateTransport()?')],
        '历史iPhone公开目录PASS不覆盖有效授权、重定向、相册；Node回环HTTP同样不是wx设备证据。',
        '后续专门验收确切设备/SDK、重定向/授权头/大小/MIME/临时文件/相册，证据绑定后才审查profile。','后续真机/预发布'),
      risk('LF041-R05','P1 HIGH','旧确认契约','旧客户端或外部集成对confirm-retouch发送空body','当前canonical返回409，raw candidate仍会自动发布并确认；严格XFAIL仍在微信候选，无法直接沿用其预期',
        [ref('canonical','backend/app/api/v1/retouch.py','if req is None:'),ref('candidate','backend/app/api/v1/retouch.py','if order.status == OrderStatus.RETOUCHING.value:'),ref('candidate','backend/tests/postgres/test_retouch_cloud_scope.py','@pytest.mark.xfail(')],
        '现存XFAIL strict=True，test_retouch_cloud_scope_legacy_unversioned_confirmation_is_denied断言409。当前canonical已不同；未重跑该PG测试，不能宣称XFAIL已转绿。',
        '确认已发布旧包版本与调用位置；安全拒绝并引导升级，不能由服务端替旧请求补最新版本；明确是否移除strict XFAIL及加红绿测试。','LF-042'),
      risk('LF041-R06','P1 HIGH','旧反馈/任务状态','普通客户经feedback或PATCH task/status直接写入，不提交version_id集合','反馈绑定的是服务器最新版本；已交付阶段仍可改task状态；存在与新版本审阅语义不一致的侧入口',
        [ref('canonical','backend/app/api/v1/retouch.py','def create_feedback('),ref('canonical','backend/app/api/v1/retouch.py','def update_task_status(')],
        '已有测试覆盖归属和旧任务确认兼容；未证明这些路径具有版本CAS；本轮只读。',
        'LF-042做mutation入口清单；旧反馈/确认须版本化或安全拒绝；限制终态写入并覆盖并发、重复、反馈与确认竞争。','LF-042'),
      risk('LF041-R07','P1 HIGH','订单回填/切换','旧API在迁移backfill完成后仍创建预约，或一预约关联多个生产订单','新登记可能缺失；多关联仅返回LINK_REVIEW_REQUIRED，不能猜测生产ID；上线前必须对账',
        [ref('canonical','backend/alembic/versions/g1d5e8b2c901_customer_service_orders.py','def backfill('),ref('canonical','backend/app/services/customer_service_orders.py','conflict = bool(')],
        '历史PG有并发创建/补录及歧义用例；无生产备份/当前数据证据。',
        '限定停写/切换窗口；新API前后insert-missing对账，验证Booking/可信Order/孤立Order映射、UUID不变、异常归属不泄露。','LF-043/LF-045'),
      risk('LF041-R08','P1 HIGH','认证source绑定','新代码SHA变化但复用旧持续认证/管理员客户投影配置','旧source绑定会拒绝运行或认证；不可关校验、换Pepper或回退旧试点解决',
        [ref('canonical','backend/app/core/auth_continuous.py','env.get("LENSFLOW_SOURCE_SHA256") != source'),ref('canonical','backend/app/services/customer_principal.py','os.environ.get("LENSFLOW_SOURCE_SHA256") != source')],
        '11/13回执证明旧source配置；当前新source部署NOT_VERIFIED。',
        '后续发布独立计划中绑定新source，保留public-cn/unlimited与反滥用；不静默改变身份、密钥、会话规则。','LF-044/后续发布'),
      risk('LF041-R09','P1 HIGH','基线/范围','将LF-041前已提前合流的工作树误称未修改f3，或自动重复移植','审计来源混淆，重复注册或覆盖现有成果；当前代码不是已批准发布候选',
        [ref('canonical','scripts/integrate_wechat_live_candidate.py','def main():'),ref('canonical','scripts/update_wechat_live_sources.py','def main():')],
        'pre-audit-development-provenance.json记录15文件import及7个客户端TS改动；此前183/67/1项测试是前置记录，非LF-041执行。',
        '当前工作树作为真实基线；保留before证据，不回退、不重跑整合脚本；LF-042先评审已有patch，后续逐任务边界处理。','LF-041/LF-042'),
      risk('LF041-R10','P1 HIGH','发布可验证性','把预览/历史记录当作已发布旧包或当前在线状态','无法给旧小程序兼容作确定结论，无法认定当前服务器schema/image',[],
        '旧M2-R2报告明确开发预览不是正式审核发布；LF-041未访问平台后台或线上。',
        '后续提供实际已发布版本/包摘要与调用清单；上线前新授权核实云端基线，不消耗历史SSH额度。','后续发布'),
      risk('LF041-R11','P2 MEDIUM','测试/维护','将定向通过或旧Mock假设失败忽略成全量全绿','历史27项Jest失败仍待分组处理；类型/编译与真机不等价',
        [ref('candidate','tests/unit/auth-adapter.test.ts','describe(')],
        '11/15 unified-login基线比较933 passed/27 failed/960，同名旧失败；LF-041未改测试。前置11/19定向67通过不取代全量。',
        '后续单独修正明确测试配置和Live夹具，不降低生产安全默认；保留失败名对照。','后续测试治理',False),
      risk('LF041-R12','P2 MEDIUM','数据库约束','数据库层绕过API写入retouch或service owner快照','RetouchTask/Version多为整数引用，无ORM外键/版本序号唯一约束；service client/company快照无FK，应用校验是主要边界',
        [ref('canonical','backend/app/models/retouch.py','class RetouchVersion'),ref('canonical','backend/app/models/customer_service.py','client_id: Mapped[int]')],
        '仅静态模型与迁移审计；未读取数据库实际约束。',
        'LF-045清点实际约束及孤儿，版本上传保持订单锁；任何约束强化另定迁移，不在LF-042顺手改schema。','LF-045',False),
    ]
    save('risk-register.json',risks)
    excerpts=[]
    for r in risks:
        for e in r['evidence']:
            root=ROOT if e['repository']=='canonical' else CLIENT
            lines=(root/e['path']).read_text(encoding='utf8').splitlines();lo=max(1,e['line']-3);hi=min(len(lines),e['line']+12)
            excerpts.append({**e,'start':lo,'end':hi,'lines':[f'{i}: {lines[i-1]}' for i in range(lo,hi+1)]})
    save('source-excerpts.json',excerpts)
    # Bind historical image source to current files without importing application.
    base=ROOT/'artifacts/auth-continuous/api/20261113T081123815790Z-ab26c3ffa8f1'
    manifest=json.loads((base/'source-manifest.json').read_bytes())
    archive=base/'context.tar'
    comparisons=[]
    with tarfile.open(archive) as tar:
        for row in manifest['files']:
            body=tar.extractfile(row['path']).read();assert sha(body)==row['sha256']
            p=ROOT/row['path'];now=sha(p.read_bytes()) if p.is_file() else None
            comparisons.append({'path':row['path'],'deployedManifestSHA256':row['sha256'],'currentSHA256':now,'equal':now==row['sha256']})
    save('historical-deployment-comparison.json',{'status':'VERIFIED_HISTORY','currentOnlineState':'NOT_VERIFIED',
        'source':manifest['sourceSHA256'],'archiveSHA256':sha(archive.read_bytes()),'fileHashesVerified':True,
        'rows':comparisons,'note':'Historical archive verified locally; this does not verify current server or all added local files.'})
    # Extract declared Pydantic models, not evaluated Settings or environment values.
    schemas={}
    for key,root in [('canonical',ROOT),('candidate',CLIENT)]:
        rows=[]
        for p in list((root/'backend/app/schemas').glob('*.py'))+[root/'backend/app/api/v1/customer_retouch.py',root/'backend/app/api/v1/customer_services.py',root/'backend/app/api/v1/customer_sms_auth.py']:
            if not p.exists():continue
            for n in ast.parse(p.read_bytes()).body:
                if isinstance(n,ast.ClassDef):
                    fields=[{'field':ast.unparse(x.target),'type':ast.unparse(x.annotation),'default':ast.unparse(x.value) if x.value else 'REQUIRED'} for x in n.body if isinstance(x,ast.AnnAssign)]
                    rows.append({'file':p.relative_to(root).as_posix(),'line':n.lineno,'class':n.name,'bases':[ast.unparse(x) for x in n.bases],'fields':fields})
        schemas[key]=rows
    save('request-response-schema-inventory.json',schemas)
    print(json.dumps({'apiRows':len(matrix),'classifications':dict(collections.Counter(t for r in matrix for t in r['classification'])),'mergeDecisions':len(decisions),'risks':dict(collections.Counter(r['severity'] for r in risks))}))

if __name__=='__main__':main()
