"""Controlled, read-only test-container runner against the dedicated S1 instance."""
import json
import os
import secrets
import subprocess
import sys

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

url = URL.create('postgresql+psycopg2', username=os.environ['S1_ADMIN_USER'],
    password=os.environ['S1_ADMIN_PASSWORD'], host='127.0.0.1',port=5432,database='postgres')
engine=create_engine(url,hide_parameters=True)
query=text("SELECT datname,oid,pg_get_userbyid(datdba),shobj_description(oid,'pg_database') FROM pg_database ORDER BY datname")
with engine.connect() as db:
    before=db.execute(query).all()
    version=db.scalar(text('SELECT version()'))
env={**os.environ,'APP_ENV':'development','APP_DEBUG':'false','DB_TYPE':'postgresql',
    'DB_PG_HOST':'127.0.0.1','DB_PG_PORT':'5432','DB_PG_USER':os.environ['S1_ADMIN_USER'],
    'DB_PG_PASSWORD':os.environ['S1_ADMIN_PASSWORD'],'DB_PG_NAME':'postgres',
    'LENSFLOW_PG_TEST_ADMIN_DSN':url.render_as_string(hide_password=False),
    'LENSFLOW_PG_TEST_ALLOW_CREATE':'CREATE_NEW_DISPOSABLE_DATABASES_ONLY',
    'JWT_SECRET_KEY':secrets.token_hex(48),'SMS_ENABLED':'false','WECHAT_AUTH_ENABLED':'false',
    'NOTIFICATIONS_ENABLED':'false','PYTHONPATH':'/opt/backend-tests:/app:/opt/s1-tools'}
command=[sys.executable,'-m','pytest','/opt/s1-tools/tests','--confcutdir=/opt/s1-tools/tests',
    '--basetemp=/tmp/s1-pytest','-p','no:cacheprovider','-q','--tb=short']
result=subprocess.run(command,env=env,cwd='/app',check=False)
with engine.connect() as db:
    after=db.execute(query).all()
assert after==before,'Test database cleanup did not restore exact initial catalog'
print('S1_PG16_RESULT='+json.dumps({'exit':result.returncode,'postgres':version,
    'catalogUnchanged':True,'databasesBefore':len(before),'databasesAfter':len(after),
    'platformProvider':'controlled HTTP substitute only','persistentAppDatabaseUntouched':True}))
engine.dispose()
raise SystemExit(result.returncode)
