"""Fixture setup only for the owned disposable FastAPI harness, never production."""
import json
import sqlite3
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT/'scripts/roadshow'))
from verify_browser import http
CONTROL = ROOT/'.agentwork/roadshow/pro-20261106/control.json'
state = json.loads(CONTROL.read_text())
assert state['ready'] and state['environment'] == 'ISOLATED_TEST_ONLY'
api = state['api'] + '/api/v1'
assert api.startswith('http://127.0.0.1:')
admin = http(api+'/auth/login','POST',{'email':state['adminEmail'],'password':state['adminPassword']})['access_token']
companies = http(api+'/platform/companies',token=admin)
company = next(c for c in companies if c['name']=='专业工作区隔离验收工作室')
http(api+f'/platform/companies/{company["id"]}/review','PATCH',{'expected_status':'pending','status':'approved'},admin)
booking = http(api+'/bookings','POST',{'company_id':company['id'],'photographer_id':None,'shoot_type':'专业工作区真实API验收','contact_info':'隔离测试客户','note':'仅临时数据库'},state['clientToken'])
people = {}
for suffix, name, role in [('2','隔离验收摄影师','photographer'),('3','隔离验收员工','staff')]:
    phone='+861380013900'+suffix
    challenge=http(api+'/auth/sms/codes','POST',{'phone':phone,'purpose':'register'})
    code=json.loads(CONTROL.read_text())['codes'][phone]['code']
    registered=http(api+'/business/register','POST',{'phone':phone,'challenge_id':challenge['challenge_id'],'code':code,'name':name,'mode':'join','company_id':company['id']})
    people[role]={'phone':phone,'id':registered['user']['id']}
    dbpath=Path(state['database']); assert dbpath.parent.name.startswith('lensflow-roadshow-http-')
    with sqlite3.connect(dbpath) as db:
        db.execute('UPDATE company_memberships SET status=?,role=?,is_bookable=? WHERE user_id=? AND company_id=?',('active',role,role=='photographer',registered['user']['id'],company['id']))
    if role=='photographer':
        other=http(api+'/bookings','POST',{'company_id':company['id'],'photographer_id':registered['user']['id'],'shoot_type':'本人拍摄任务','contact_info':'隔离测试'},state['clientToken'])
        # The member accepts its own bookable booking using the actual contract.
        http(api+f'/bookings/{other["id"]}/confirm','PATCH',{'photographer_id':registered['user']['id']},registered['access_token'])
http(api+'/auth/logout','POST',{},admin)
(CONTROL.parent/'people.json').write_text(json.dumps({'company':company['id'],'booking':booking['id'],'people':people}),encoding='utf-8')
print(json.dumps({'status':'ISOLATED_REAL_API_FIXTURES_READY','company':company['id'],'pendingBooking':booking['id'],'roles':list(people)}))
