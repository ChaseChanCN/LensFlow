"""Unexecuted fixed Linux diagnostic; this is separate from consumed preflight A."""

PROGRAM = r'''
import datetime,hashlib,json,os,platform,pwd,re,shutil,signal,socket,stat,subprocess,time
from pathlib import Path
START=time.monotonic()
DOMAINS=['api.imaginedragons.net','danreynolds.cn','fanpages.cn']
ENV={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LANG':'C','LC_ALL':'C','HOME':'/nonexistent','MYSQL_TEST_LOGIN_FILE':'/dev/null'}
RESULT={'scope':'S1_DEPLOY_V3_SERVICE_DIAGNOSTIC','nonce':'__NONCE__','remoteStateWrites':0,'automaticRetry':False,'oldPreflightReused':False}
FINISHED=False
def finish(status):
 global FINISHED
 if not FINISHED:
  FINISHED=True;RESULT['status']=status;RESULT['elapsedSeconds']=round(time.monotonic()-START,3)
  print('LENSFLOW_V3_DIAGNOSTIC '+json.dumps(RESULT,allow_nan=False),flush=True)
def alarm(*args):
 finish('REMOTE_DIAGNOSTIC_TIME_BUDGET_STOP');raise SystemExit(2)
signal.signal(signal.SIGALRM,alarm);signal.alarm(90)
def read(path,limit=65536):
 with open(path,'rb') as f:data=f.read(limit+1)
 if len(data)>limit:raise ValueError('bounded read')
 return data.decode(errors='replace')
def command(argv,timeout=4,limit=131072,input_bytes=None):
 try:
  kw={'capture_output':True,'timeout':timeout,'env':ENV}
  if input_bytes is None:kw['stdin']=subprocess.DEVNULL
  else:kw['input']=input_bytes
  r=subprocess.run(argv,**kw)
  if len(r.stdout)>limit or len(r.stderr)>limit:return {'exit':None,'category':'OUTPUT_BUDGET','stdout':'','stderr':''}
  return {'exit':r.returncode,'stdout':r.stdout.decode(errors='replace'),'stderr':r.stderr.decode(errors='replace')}
 except subprocess.TimeoutExpired:return {'exit':None,'category':'TIMEOUT','stdout':'','stderr':''}
 except OSError:return {'exit':None,'category':'UNAVAILABLE','stdout':'','stderr':''}
def metadata(path):
 try:
  p=Path(path);s=p.lstat();return {'path':path,'exists':True,'symlink':p.is_symlink(),'uid':s.st_uid,'gid':s.st_gid,'mode':oct(stat.S_IMODE(s.st_mode)),'socket':stat.S_ISSOCK(s.st_mode),'device':s.st_dev,'inode':s.st_ino}
 except OSError:return {'path':path,'exists':False}
def executable(paths):
 for path in paths:
  try:
   p=Path(path);s=p.stat()
   if stat.S_ISREG(s.st_mode) and s.st_uid==0 and not s.st_mode&0o022 and os.access(path,os.X_OK):return path
  except OSError:pass
 return None
def tls_category(code,stderr,exit_code):
 labels={7:'CERTIFICATE_SIGNATURE_FAILURE',9:'CERTIFICATE_NOT_YET_VALID',10:'CERTIFICATE_EXPIRED',18:'SELF_SIGNED_LEAF',19:'SELF_SIGNED_CHAIN',20:'ISSUER_NOT_TRUSTED_OR_CHAIN_INCOMPLETE',21:'LEAF_SIGNATURE_NOT_VERIFIED',23:'CERTIFICATE_REVOKED',24:'INVALID_CA',62:'HOSTNAME_MISMATCH'}
 if code in labels:return labels[code]
 if code not in [None,0]:return 'CERTIFICATE_VERIFY_ERROR'
 lower=stderr.lower()
 if 'unknown option' in lower or 'unrecognized flag' in lower:return 'CLIENT_OPTION_UNSUPPORTED'
 if 'connection refused' in lower or 'connect:errno=' in lower:return 'TLS_CONNECTION_FAILED'
 return 'TLS_HANDSHAKE_FAILED' if exit_code else 'VERIFIED'
def cert_fields(text):
 out={'publicCertificateOnly':True}
 for key in ['notBefore','notAfter','issuer']:
  m=re.search(r'^'+key+r'=(.{1,512})$',text,re.M)
  if m:out[key]=m.group(1).strip()
 out['dnsSAN']=re.findall(r'DNS:([A-Za-z0-9*._-]{1,253})',text)[:64]
 out['ipSAN']=re.findall(r'IP Address:([A-Fa-f0-9:.]{1,64})',text)[:16]
 m=re.search(r'(?:sha256|SHA256) Fingerprint=([A-Fa-f0-9:]{64,100})',text)
 if m:out['sha256Fingerprint']=m.group(1)
 return out
def tls_diagnostics():
 cli=executable(['/usr/bin/openssl','/bin/openssl'])
 if not cli:return {'status':'NOT_VERIFIED_NO_OPENSSL','checks':[]}
 help_result=command([cli,'s_client','-help'],timeout=3)
 help_text=help_result.get('stdout','')+help_result.get('stderr','')
 required=['-verify_return_error','-verify_hostname','-showcerts']
 if not all(x in help_text for x in required):return {'status':'NOT_VERIFIED_REQUIRED_VERIFY_OPTIONS_UNAVAILABLE','checks':[]}
 out=[]
 for host in DOMAINS:
  r=command([cli,'s_client','-connect','127.0.0.1:443','-servername',host,'-verify_return_error','-verify_hostname',host,'-verify','6','-showcerts','-CApath','/etc/ssl/certs'],timeout=8)
  stdout,stderr=r.get('stdout',''),r.get('stderr','')
  codes=re.findall(r'verify error:num=(\d+)',stderr)
  if not codes:codes=re.findall(r'Verify return code:\s*(\d+)',stdout)
  code=int(codes[-1]) if codes else None
  leaf=re.search(r'-----BEGIN CERTIFICATE-----[A-Za-z0-9+/=\r\n]+-----END CERTIFICATE-----',stdout)
  row={'host':host,'connectAddress':'127.0.0.1:443','sni':host,'hostnameVerificationEnabled':True,'chainVerificationEnabled':True,'verificationBypass':False,'verifyErrorCode':code,'exitCode':r.get('exit'),'category':r.get('category') or tls_category(code,stderr,r.get('exit')),'publicLeafParsed':False,'certificatePEMPersisted':False}
  if leaf and len(leaf.group(0))<=16384:
   parsed=command([cli,'x509','-noout','-dates','-issuer','-ext','subjectAltName','-fingerprint','-sha256'],timeout=2,input_bytes=leaf.group(0).encode())
   if parsed.get('exit')==0:row['publicLeafParsed']=True;row['certificate']=cert_fields(parsed['stdout'])
  if row['category']=='VERIFIED' and (not leaf or code!=0):row['category']='NOT_VERIFIED_INCOMPLETE_TLS_RESULT'
  out.append(row)
 missing=[x['host'] for x in out if not x['publicLeafParsed']]
 configured=configured_public_certificates(cli,missing) if missing else {}
 for row in out:
  if row['host'] in configured:row['configuredPublicCertificates']=configured[row['host']];row['configuredFileIsNotVerifiedPeerEvidence']=True
 return {'status':'BOUNDED_STRICT_TLS_CHECKS','opensslBinary':cli,'checks':out,'rawHandshakePersisted':False,'privateKeysRead':False,'maximumHandshakes':3}
def server_blocks(text):
 # Only bounded existing config text; strip comments outside quotes, then balance server blocks.
 clean=[];quote=None;escaped=False;comment=False
 for c in text:
  if comment:
   if c=='\n':comment=False;clean.append(c)
   continue
  if escaped:clean.append(c);escaped=False;continue
  if c=='\\':clean.append(c);escaped=True;continue
  if quote:
   clean.append(c)
   if c==quote:quote=None
   continue
  if c in ['"',"'"]:quote=c;clean.append(c)
  elif c=='#':comment=True
  else:clean.append(c)
 clean=''.join(clean);blocks=[]
 for match in re.finditer(r'\bserver\s*\{',clean):
  depth=1;quote=None;escaped=False;end=match.end()
  while end<len(clean) and depth:
   c=clean[end];end+=1
   if escaped:escaped=False;continue
   if c=='\\':escaped=True;continue
   if quote:
    if c==quote:quote=None
   elif c in ['"',"'"]:quote=c
   elif c=='{':depth+=1
   elif c=='}':depth-=1
  if depth==0:blocks.append(clean[match.end():end-1])
 return blocks
def public_leaf(path):
 # Reject credential/key names before opening; read only the first explicitly labelled certificate.
 roots=['/etc/letsencrypt','/etc/ssl/certs','/www/server/panel/vhost/cert']
 if not isinstance(path,str) or not path.startswith('/') or '\x00' in path:raise ValueError('PUBLIC_PATH_REQUIRED')
 p=Path(path).resolve(strict=True)
 if not any(p.is_relative_to(Path(root)) for root in roots):raise ValueError('PUBLIC_CERT_ROOT_REQUIRED')
 name=p.name.lower()
 if p.suffix.lower() not in ['.pem','.crt','.cer'] or any(x in str(p).lower() for x in ['privkey','private','id_rsa','id_ed25519','.mylogin','.my.cnf']) or any(x.lower() in ['key','keys'] for x in p.parts) or name in ['key.pem','key.crt','key.cer']:raise ValueError('PRIVATE_FILE_REFUSED')
 s=p.stat()
 if not stat.S_ISREG(s.st_mode) or s.st_uid!=0 or s.st_mode&0o022 or s.st_size>262144:raise ValueError('PUBLIC_FILE_METADATA_REFUSED')
 data=bytearray()
 with open(p,'rb',buffering=0) as f:
  while len(data)<128:
   c=f.read(1)
   if not c:break
   data.extend(c)
   if c==b'\n' and data.strip():break
  if bytes(data).strip()!=b'-----BEGIN CERTIFICATE-----':raise ValueError('PUBLIC_CERT_HEADER_REQUIRED')
  while len(data)<32768 and not data.endswith(b'-----END CERTIFICATE-----'):
   c=f.read(1)
   if not c:break
   data.extend(c)
 if not data.endswith(b'-----END CERTIFICATE-----'):raise ValueError('PUBLIC_CERT_BOUNDARY_REQUIRED')
 return bytes(data)
def configured_public_certificates(cli,hosts):
 candidates={host:[] for host in hosts};seen=0;used=0;folders=0
 for root in ['/etc/nginx','/www/server/panel/vhost/nginx']:
  if seen>=80 or used>=4*1024*1024 or folders>=100:break
  if not Path(root).is_dir():continue
  for folder,dirs,files in os.walk(root,followlinks=False):
   folders+=1
   if seen>=80 or used>=4*1024*1024 or folders>100:dirs[:]=[];break
   dirs[:]=sorted(x for x in dirs if not Path(folder,x).is_symlink())[:20]
   for name in sorted(files):
    f=Path(folder,name)
    if f.is_symlink() or not (name.endswith('.conf') or root=='/etc/nginx' and any(x in f.parts for x in ['sites-enabled','sites-available'])):continue
    seen+=1
    if seen>80 or used>4*1024*1024:break
    try:text=read(f,131072);used+=len(text)
    except (OSError,ValueError):continue
    for block in server_blocks(text):
     names=[]
     for match in re.finditer(r'\bserver_name\s+([^;{}]+);',block):names.extend(x.strip('"\'') for x in match.group(1).split())
     for host in hosts:
      if host not in names:continue
      for match in re.finditer(r'(?<![A-Za-z0-9_])ssl_certificate\s+(?:"([^"$;]+)"|\'([^\'$;]+)\'|([^\s;$]+))\s*;',block):
       path=next(x for x in match.groups() if x)
       if len(candidates[host])<2 and path not in candidates[host]:candidates[host].append(path)
 result={}
 for host,paths in candidates.items():
  result[host]=[]
  for path in paths:
   row={'source':'EXISTING_NGINX_PUBLIC_CERT_FILE','verifiedPeerCertificate':False,'certificatePEMPersisted':False}
   try:
    leaf=public_leaf(path)
    r=command([cli,'x509','-noout','-dates','-issuer','-ext','subjectAltName','-fingerprint','-sha256'],timeout=2,input_bytes=leaf)
    if r.get('exit')==0:row['certificate']=cert_fields(r['stdout']);row['status']='PUBLIC_FIELDS_PARSED'
    else:row['status']='PUBLIC_CERT_PARSE_FAILED'
   except (OSError,ValueError):row['status']='PUBLIC_PATH_OR_CERT_REFUSED'
   result[host].append(row)
 return result
def client_identity(text):
 if 'mariadb' in text.lower():
  m=re.search(r'Distrib\s+(\d+\.\d+(?:\.\d+)?)',text,re.I) or re.search(r'Ver\s+(\d+\.\d+(?:\.\d+)?)',text,re.I)
  return {'vendor':'MariaDB','version':m.group(1) if m else None}
 if 'mysql' in text.lower():
  m=re.search(r'Distrib\s+(\d+\.\d+(?:\.\d+)?)',text,re.I) or re.search(r'Ver\s+(\d+\.\d+(?:\.\d+)?)',text,re.I)
  return {'vendor':'OracleMySQL','version':m.group(1) if m else None}
 return {'vendor':'UNRECOGNIZED','version':None}
def safe_mysql_options(identity,help_text):
 if '--no-defaults' not in help_text:return None
 if identity.get('vendor')=='MariaDB':return {'options':['--no-defaults'],'policy':'MARIADB_DOCUMENTED_NO_OPTION_FILES'}
 version=identity.get('version')
 if identity.get('vendor')!='OracleMySQL' or not version:return None
 number=tuple(int(x) for x in version.split('.')[:2])
 if number>=(8,2) and '--no-login-paths' in help_text:return {'options':['--no-defaults','--no-login-paths'],'policy':'ORACLE_MYSQL_NO_LOGIN_PATHS_SUPPORTED'}
 if number in [(5,7),(8,0)]:return {'options':['--no-defaults'],'policy':'ORACLE_MYSQL_DOCUMENTED_LOGIN_FILE_ENV_REDIRECT'}
 return None
def mysql_error(stderr):
 m=re.search(r'\bERROR\s+(\d+)(?:\s+\(([A-Z0-9]{5})\))?',stderr)
 code=int(m.group(1)) if m else None
 lower=stderr.lower()
 if 'unknown option' in lower or 'unknown variable' in lower:category='CLIENT_OPTION_UNSUPPORTED'
 elif code in [1045,1698]:category='AUTHENTICATION_DENIED'
 elif code in [2002,2003]:category='SOCKET_CONNECTION_FAILED'
 elif code==2026:category='CLIENT_TLS_ERROR'
 else:category='CLIENT_OR_QUERY_FAILED'
 return {'category':category,'errorNumber':code,'sqlState':m.group(2) if m else None}
def mysql_diagnostics():
 paths=['/run/mysqld/mysqld.sock','/var/run/mysqld/mysqld.sock','/tmp/mysql.sock','/www/server/mysql/mysql.sock','/www/server/data/mysql.sock']
 sockets=[metadata(p) for p in paths]
 row={'queryAttempts':0,'retry':False,'businessTablesRead':False,'credentialsRead':False,'rawClientOutputPersisted':False,'sockets':sockets,'minimalEnvironment':{'HOME':'/nonexistent','MYSQL_TEST_LOGIN_FILE':'/dev/null','inheritedVariables':False}}
 cli=executable(['/usr/bin/mysql','/usr/local/bin/mysql','/www/server/mysql/bin/mysql','/usr/bin/mariadb'])
 if not cli:row['status']='NOT_VERIFIED_NO_CLIENT';return row
 row['clientBinary']=cli;row['clientBinaryMetadata']=metadata(cli)
 version=command([cli,'--no-defaults','--version'],timeout=3,limit=8192)
 if version.get('exit')!=0:row.update(status='NOT_VERIFIED_CLIENT_VERSION_FAILED',clientExit=version.get('exit'),failure=mysql_error(version.get('stderr','')));return row
 identity=client_identity(version['stdout']);row['clientIdentity']=identity
 help_result=command([cli,'--no-defaults','--help'],timeout=3,limit=131072)
 if help_result.get('exit')!=0:row.update(status='NOT_VERIFIED_CLIENT_HELP_FAILED',clientExit=help_result.get('exit'),failure=mysql_error(help_result.get('stderr','')));return row
 help_text=help_result.get('stdout','')+help_result.get('stderr','');policy=safe_mysql_options(identity,help_text)
 row['safeOptionEvidence']={'noDefaultsAdvertised':'--no-defaults' in help_text,'noLoginPathsAdvertised':'--no-login-paths' in help_text,'policy':policy['policy'] if policy else 'UNRECOGNIZED_STOP'}
 if not policy:row['status']='NOT_VERIFIED_SAFE_OPTION_POLICY';return row
 listen=command(['ss','-H','-xlnp'],timeout=3,limit=65536)
 active=[]
 if listen.get('exit')==0:
  for s in sockets:
   if not s.get('socket'):continue
   for line in listen['stdout'].splitlines():
    if re.search(r'(?<!\S)'+re.escape(s['path'])+r'(?!\S)',line) and re.search(r'\("(?:mysqld|mariadbd)"',line):active.append(s);break
 row['activeMySQLSocketPaths']=[s['path'] for s in active]
 unique={(s['device'],s['inode']):s['path'] for s in active}
 if len(unique)!=1:row['status']='NOT_VERIFIED_NO_UNAMBIGUOUS_MYSQL_SOCKET';return row
 selected=next(iter(unique.values()));row['selectedSocket']=selected;row['queryAttempts']=1
 query=command([cli,*policy['options'],'--protocol=socket','--socket='+selected,'--user=root','--connect-timeout=3','--batch','--skip-column-names','--execute=SELECT 1, VERSION()'],timeout=4,limit=8192)
 parts=query.get('stdout','').strip().split();ok=query.get('exit')==0 and len(parts)==2 and parts[0]=='1' and re.fullmatch(r'[A-Za-z0-9.+_~\-]{1,100}',parts[1])
 row['status']='VERIFIED_READONLY_SELECT' if ok else 'NOT_VERIFIED_QUERY_FAILED';row['queryExit']=query.get('exit')
 if ok:row['serverVersion']=parts[1]
 else:row['failure']=dict(mysql_error(query.get('stderr','')),transportCategory=query.get('category'))
 return row
def disk_diagnostics():
 fs=os.statvfs('/');out={'root':{'totalBytes':fs.f_blocks*fs.f_frsize,'availableBytes':fs.f_bavail*fs.f_frsize,'totalInodes':fs.f_files,'availableInodes':fs.f_favail},'resizeCommandsExecuted':False,'tools':{}}
 block=command(['lsblk','--json','--bytes','--output','NAME,PATH,TYPE,SIZE,FSTYPE,MOUNTPOINTS,PKNAME'],timeout=3,limit=32768)
 if block.get('exit')==0:
  try:out['blockDevices']=json.loads(block['stdout'])
  except ValueError:out['blockDevices']={'status':'NOT_VERIFIED'}
 for label,args in [('dfBytes',['df','-P','-B1','/']),('dfInodes',['df','-Pi','/'])]:
  r=command(args,timeout=3,limit=4096)
  if r.get('exit')==0:out[label]=r['stdout'].splitlines()[:3]
 for name in ['growpart','resize2fs']:
  path=shutil.which(name,path=ENV['PATH']);out['tools'][name]={'exists':bool(path),'metadata':metadata(path) if path else None,'executed':False}
 return out
try:
 identity={'hostname':platform.node(),'uid':os.getuid(),'username':pwd.getpwuid(os.getuid()).pw_name,'architecture':platform.machine(),'observedAtUTC':datetime.datetime.now(datetime.timezone.utc).isoformat(),'bootId':read('/proc/sys/kernel/random/boot_id',64).strip()}
 RESULT['identity']=identity
 if identity['hostname'].lower()!='iz7xvc6kgcbss4vkj304raz' or identity['uid']!=0 or identity['username']!='root' or identity['architecture']!='x86_64':finish('EXPECTED_REMOTE_IDENTITY_MISMATCH')
 else:
  RESULT['tls']=tls_diagnostics();RESULT['mysql']=mysql_diagnostics();RESULT['disk']=disk_diagnostics();finish('VERIFIED_BOUNDED_DIAGNOSTIC_EXECUTION')
except Exception:
 RESULT['exceptionDetailRedacted']=True;finish('READONLY_DIAGNOSTIC_FAILED')
'''
