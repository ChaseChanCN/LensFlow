"""Render the full LF-041 compatibility/file matrices from static evidence."""
import ast
import hashlib
import importlib.metadata
import json
import subprocess
import sys
import tomllib
from pathlib import Path

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[2]
CLIENT=ROOT.parent/'LensFlow-Wechat'

def load(n):return json.loads((OUT/n).read_bytes())
def cell(v):return str(v).replace('|','&#124;').replace('\n',' ')

def main():
    payload=load('api-compatibility-matrix.json')
    for row in payload['rows']:
        a=row['canonical'];b=row['candidate'];active=a or b
        sig=active['signature']
        if 'Depends(customer)' in sig or 'require_role(' in sig:
            row['authentication']='Bearer JWT; '+('client-only customer dependency' if 'Depends(customer)' in sig else 'require_role as declared in signature')
        elif 'Depends(get_current_user)' in sig:
            row['authentication']='Bearer JWT; canonical revocation/trust/scope rechecks; raw candidate deps are weaker'
        elif '/auth/' not in row['endpoint']:
            row['authentication']='No user auth dependency in handler; inspect nested router and exact resource policy'
        if row['endpoint']=='/api/v1/customer/media':row['authentication']='MediaGrant header only; Bearer/query-token rejected'
        if row['endpoint'].endswith('/studio-profiles') or '/studio-logos/' in row['endpoint'] or row['endpoint'] in ['/api/v1/companies','/api/v1/companies/{company_id}','/api/v1/companies/{company_id}/photographers']:
            row['authorization']='Public approved company / active bookable members / exact explicit public-logo digest; no private customer media'
        elif '/service-orders' in row['endpoint']:
            row['authorization']='client_id-filtered registry plus Booking/Order client/company recheck; company rejection requires same company_admin'
        elif row['endpoint'].startswith('/api/v1/customer/'):
            row['authorization']='Canonical client owner via order_access/selection or MediaGrant current-resource checks; customer scope exact route whitelist'
        elif any(s in row['endpoint'] for s in ['/orders','/retouch-tasks','/photos','/selection-sets','/deliver']):
            row['authorization']='Canonical object/tenant business_scope/order_access and role/capability where declared; legacy numeric access remains owner-bound'
        else:
            row['authorization']='Handler-specific role/ownership dependencies: see exact signature/source; runtime behavior not executed'
    # This matrix is a new artifact of this audit and may be refined in-place.
    (OUT/'api-compatibility-matrix.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    lines=['# LF-041 API契约兼容矩阵','',
        '依据当前实际FastAPI挂载路由及Web/小程序TypeScript调用，未运行应用、未读取历史OpenAPI来代替当前源码。主项目127条、微信原始backend88条，联合127条，无重复方法/路径。证据等级均为VERIFIED_SOURCE；网络行为及三端发布兼容另为NOT_VERIFIED。','',
        '## 1. 读表规则','',
        '- C=当前主项目；W=微信原始backend；不是“历史已部署”与“未来新功能”的简单二分。','- NEW_ENDPOINT是相对另一棵当前源码缺少；ADDITIVE_CHANGE是已在两边出现但相对历史cloud新增；重复注册为0。','- 同一函数体相同不证明认证相同，微信deps与canonical不同。','- Request列保留函数签名（含Schema、Query、Header、Path、Depends），完整Pydantic字段在[请求/响应Schema](lf041-evidence/request-response-schema-inventory.json)。','- Response列为源码声明成功码和response_model；未声明模型的动态字典参见下节语义契约和对应函数。并非实际HTTP响应。','- 旧微信列的未验证不是默认兼容：尚无当前正式已发布包/版本摘要。Web与新微信列含当前literal调用定位；未找到不等于不存在动态/外部调用。','',
        '## 2. 关键请求、响应与冲突语义','',
        '| 入口 | 请求及必需字段 | 源码响应 | 兼容/合流重点 |','|---|---|---|---|',
        '| POST /auth/customer/sms/codes | phone（canonical +86验证器），可选X-Device-ID；不含验证码 | 202，challenge_id/expires_in/resend_after/delivery_status | 复用login OTP与provider/限流；202不代表真实送达。raw微信未挂载。 |',
        '| POST /auth/customer/sms/session | phone/challenge_id/code/accept_terms=true/consent_version=client-account-v1 | token_response(access_token/token_type/user)，200；过期410、冲突409、权限403等依实际异常 | 只创建client或可信既有客户投影，User ID不换；不修改原/auth/login。 |',
        '| GET/POST /customer/service-orders | GET limit<=50/cursor；POST company_id/shoot_type/contact_info、Idempotency-Key，photographer_id/date/time等可选 | GET items/next_cursor；POST 201 booking/service_order | 事务原子登记；从预约开始稳定UUID；不能提前创建生产Order。 |',
        '| GET service-orders/{service_id} /by-booking/{booking_id} | 32hex服务ID或数字Booking ID，JWT | 详情含client/company/booking/production_order/status/actions/时间和必要预约信息，get_service补photographer_name | 唯一索引查找，禁止客户端分页扫描猜Order；跨用户404。 |',
        '| POST cancel / PATCH schedule / POST company reject | 本人serviceId；schedule显式preferred_date/preferred_time；reject非空reason | 当前Service或拒绝id/status | pending且无生产Order；公司拒绝必须同公司管理员；确认后冲突409。 |',
        '| GET studio-profiles / POST company/public-logo / GET studio-logos | profiles最多20个ids；显式Logo上传；公司ID＋64hex摘要 | items资料；Logo PNG/JPEG bytes；禁止私图路径 | 缺可选branding时仅使用真实公司首字，无假评分/标签。 |',
        '| GET customer/orders/{order_id}/selection | 本人Order数字ID | SelectionState及revision | 仅真实发布集；不以Mock或缺接口等价空结果。 |',
        '| PUT selection / POST selection/submit | expected_revision；PUT selected_photo_ids | 新revision/提交状态；冲突409 | 与原SelectionSubmission/RetouchTask同域，保留配额与对象集合校验。 |',
        '| GET/POST customer/orders/{order_id}/retouch-review | POST完整expected_versions，action=confirm或feedback；反馈另含task_id/content | order_id/status/editable/versions；冲突409/非法422 | 仅WAITING_CLIENT_CONFIRM、当前完整版本集合。不要绕过客户真实审阅。 |',
        '| POST orders/{order_id}/confirm-retouch | C: expected_versions必需（兼容入口缺body409）；W:无body | C/W均声明RetouchTaskResponse，成功200 | 当前确定性BREAKING_CHANGE；W还会代摄影师发布。不可自动补最新版本“兼容”。 |',
        '| PATCH orders/{order_id}/status | target_status/action，无版本集合 | OrderResponse | P0：普通client可绕过修图CAS；scope客户另有白名单限制。LF-042收口。 |',
        '| POST task/feedback / PATCH task/status | content或status，无expected版本 | Feedback/Task | 服务端最新版本不能代表客户所见；终态及旁路审查。 |',
        '| POST customer/media-grants / GET customer/media | kind/media_id/variant/size；兑换仅Authorization: MediaGrant | token/expires_at；有限二进制流 | retouch仅preview，当前版本/阶段重查；120秒TTL，private/no-store；不能把设备gate改为默认放行。 |','',
        '## 3. 全量127条逐接口矩阵','',
        '| Method | Endpoint | Canonical / Candidate源码 | Request | Response | Authentication | Authorization | Old Client | New Client | Web Client | Conflict / 分类 | Action |',
        '|---|---|---|---|---|---|---|---|---|---|---|---|']
    for row in payload['rows']:
        def location(r,repo):return (repo+': '+r['file']+':'+str(r['line'])) if r else repo+': MISSING'
        rsp=[]
        for k in ['canonical','candidate']:
            r=row['response'][k]
            if r:rsp.append(k+': '+r['status']+' '+r['model'])
        request='C '+(row['request']['canonical'] or 'MISSING')+'; W '+(row['request']['candidate'] or 'MISSING')
        values=[row['method'],row['endpoint'],location(row['canonical'],'C')+'; '+location(row['candidate'],'W'),request,'; '.join(rsp),
            row['authentication'],row['authorization'],row['oldClient'],row['newClient'],row['webClient'],','.join(row['classification'])+': '+row['conflict'],row['action']]
        lines.append('| '+' | '.join(cell(v) for v in values)+' |')
    lines+=['','## 4. 全量153行逐文件合流决策','',
        '完整双侧SHA256在JSON；相同/文本等价项也列出，防止误合并45个canonical独有模块。PORT_ADDITIVE是来源策略，alreadyPortedBeforeLF041=true时先评审现有代码，禁止重复移植。','',
        '| 文件 | 主项目状态 | 微信候选状态 | 处理决策 | 原因 | 风险 | 后续任务 |','|---|---|---|---|---|---|---|']
    for row in load('merge-decision-matrix.json')['rows']:
        vals=[row['file'],('EXISTS '+row['comparison'] if row['canonical'] else 'MISSING'),('EXISTS' if row['candidate'] else 'MISSING'),row['decision'],row['reason'],row['risk'],row['task']]
        lines.append('| '+' | '.join(cell(v) for v in vals)+' |')
    lines+=['','## 5. 后续合流依赖清单','',
        '| 增量 | 必要文件与修改 | 依赖/现有API/数据库影响 | 所需验证 |','|---|---|---|---|',
        '| LF-042 CAS | review路由/共享决定、retouch Schema/旧入口、orders status、customer嵌套路由；preview需要customer_media/customer Schema/principal白名单 | 保留canonical auth/tenancy；关闭同域旁路；旧成功响应兼容；不需要Service/Logo新表 | 全入口负向、普通JWT/scope、PG并发、旧版本/重放/回滚、客户端升级提示 |',
        '| LF-043统一订单 | customer_service模型、customer_service_orders服务、customer_services路由；main/models注册、workflow幂等事务hook；g1由LF-045预演 | 原Booking/Order/Selection状态机不改；新UUID及keyset；保持数字旧路由 | 并发幂等、同UUID全链、跨租户、历史多关联、24条分页、取消/改期/拒绝 |',
        '| LF-044客户短信 | customer_sms_auth、principal；main精确挂载 | 原SMS验证器/桶/provider/可信来源；新client scope，不新增业务角色；source绑定变化；无额外表 | 新/旧用户、并发同号、OTP消费/过期、冲突、admin客户投影、scope拒绝、限流不退款 |',
        '| LF-045 schema/回退 | canonical g1 parent、readiness兼容策略、完整迁移图/封存来源 | 新伴随表与回填；不改旧身份；旧镜像精确f3 readiness不兼容g1 | PG16.15生产备份副本、锁/对账、约束/行数/UUID、兼容镜像、失败分支 |','',
        '矩阵中未证实的当前线上行为、动态调用和正式旧包身份，保留NOT_VERIFIED；不以静态声明代替运行验收。']
    target=ROOT/'docs/handoff/LF041_API_COMPATIBILITY_MATRIX.md'
    with target.open('x',encoding='utf8') as f:f.write('\n'.join(lines)+'\n')
    metadata={'pythonCollectorRuntime':sys.version,'declaredBackendDependencies':{},'installedCollectorEnvironmentMetadata':{},'limitation':'Installed metadata belongs to this local collector Python, not the deployed image; no application imports or provider calls.'}
    for key,root in [('canonical',ROOT),('candidate',CLIENT)]:
        metadata['declaredBackendDependencies'][key]=tomllib.loads((root/'backend/pyproject.toml').read_text())['project']
    for name in ['fastapi','sqlalchemy','alembic','pydantic','psycopg2-binary','uvicorn']:
        try:metadata['installedCollectorEnvironmentMetadata'][name]=importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:metadata['installedCollectorEnvironmentMetadata'][name]='NOT_INSTALLED'
    metadata['nodeDeclarations']={key:json.loads((root/name).read_bytes()) for key,root,name in [('web',ROOT,'frontend/package.json'),('wechat',CLIENT,'package.json')]}
    (OUT/'dependency-inventory.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding='utf8')
    headrows={}
    for key,root in [('canonical',ROOT),('candidate',CLIENT)]:
        raw=subprocess.run(['git','--no-optional-locks','-C',str(root),'ls-tree','-r','HEAD'],check=True,capture_output=True).stdout.decode('utf8')
        with (OUT/(key+'-head-tree.txt')).open('x',encoding='utf8') as f:f.write(raw)
        headrows[key]={'pathCount':len(raw.splitlines()),'file':key+'-head-tree.txt','gitObjectHashes':'Git tree blob IDs, separate from current source SHA256'}
    (OUT/'head-tree-inventory.json').write_text(json.dumps(headrows,indent=2),encoding='utf8')
    print(json.dumps({'apiRows':len(payload['rows']),'matrixBytes':target.stat().st_size,'fileRows':153}))

if __name__=='__main__':main()
