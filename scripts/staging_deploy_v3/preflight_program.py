"""Fixed, bounded Linux read-only program; importing this module never connects."""

PROGRAM = r'''
import json,os,platform,pwd,re,signal,socket,stat,subprocess,time,http.client
from pathlib import Path
START=time.monotonic()
RESULT={'scope':'S1_DEPLOY_V3_READONLY','nonce':'__NONCE__','remoteStateWrites':0,'automaticRetry':False,'resourcePeakVerified':False}
ENV={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LANG':'C','LC_ALL':'C','HOME':'/nonexistent','MYSQL_TEST_LOGIN_FILE':'/dev/null','DOCKER_CONFIG':'/dev/null'}
UNITS=['nginx.service','mysqld.service','mysql.service','mariadb.service','postfix.service','dovecot.service','ssh.service','sshd.service','docker.service','containerd.service']
FINISHED=False
def finish(status):
 global FINISHED
 if not FINISHED:
  FINISHED=True;RESULT['status']=status;RESULT['elapsedSeconds']=round(time.monotonic()-START,3)
  print('LENSFLOW_V3_PREFLIGHT '+json.dumps(RESULT,allow_nan=False),flush=True)
def alarm(*args):
 finish('REMOTE_READONLY_TIME_BUDGET_STOP');raise SystemExit(2)
signal.signal(signal.SIGALRM,alarm);signal.alarm(120)
def read(path,limit=65536):
 with open(path,'rb') as f:data=f.read(limit+1)
 if len(data)>limit:raise ValueError('bounded read')
 return data.decode(errors='replace')
def counts(path):
 out={}
 for line in read(path).splitlines():
  p=line.split()
  if len(p)>1 and p[1].isdigit():out[p[0].rstrip(':')]=int(p[1])
 return out
def command(argv,timeout=4,limit=65536):
 try:
  r=subprocess.run(argv,capture_output=True,timeout=timeout,env=ENV,stdin=subprocess.DEVNULL)
  return {'exit':r.returncode,'stdout':r.stdout.decode(errors='replace')[:limit]} if len(r.stdout)<=limit else {'exit':None,'error':'OUTPUT_BUDGET'}
 except (OSError,subprocess.TimeoutExpired):return {'exit':None,'error':'UNAVAILABLE_OR_TIMEOUT'}
def sample():
 m=counts('/proc/meminfo');v=counts('/proc/vmstat');pressure={}
 for kind in ['cpu','memory','io']:
  try:pressure[kind]={p[0]:{k:float(n) for k,n in (x.split('=') for x in p[1:])} for p in (s.split() for s in read('/proc/pressure/'+kind).splitlines())}
  except OSError:pressure[kind]=None
 return {'seconds':round(time.monotonic()-START,3),'totalMiB':m.get('MemTotal',0)/1024,'availableMiB':m.get('MemAvailable',0)/1024,'swapTotalMiB':m.get('SwapTotal',0)/1024,'swapUsedMiB':(m.get('SwapTotal',0)-m.get('SwapFree',0))/1024,'swapIn':v.get('pswpin',0),'swapOut':v.get('pswpout',0),'oomKills':v.get('oom_kill',0),'cpuTicks':[int(n) for n in read('/proc/stat').splitlines()[0].split()[1:]],'loadAverage':[float(n) for n in read('/proc/loadavg').split()[:3]],'pressure':pressure}
def severe(samples):
 if samples[-1]['oomKills']>samples[0]['oomKills']:return True
 if len(samples)<2:return False
 def pressured(s):
  memory=((s['pressure'].get('memory') or {}).get('full') or {}).get('avg10',0)
  io=((s['pressure'].get('io') or {}).get('full') or {}).get('avg10',0)
  return s['availableMiB']<256 or memory>=1 or io>=10
 return all(pressured(s) for s in samples[-2:])
def metadata(path):
 p=Path(path)
 try:
  s=p.lstat();return {'path':path,'exists':True,'symlink':stat.S_ISLNK(s.st_mode),'uid':s.st_uid,'gid':s.st_gid,'mode':oct(stat.S_IMODE(s.st_mode)),'size':s.st_size,'socket':stat.S_ISSOCK(s.st_mode)}
 except OSError:return {'path':path,'exists':False}
def service_states():
 r=command(['systemctl','show',*UNITS,'--no-pager','--property=Id,LoadState,ActiveState,SubState,MainPID,NRestarts,ExecMainStatus'],limit=32768)
 values={};current={}
 for line in r.get('stdout','').splitlines()+['']:
  if not line:
   if current.get('Id') in UNITS:values[current['Id']]=current
   current={}
  elif '=' in line:
   k,v=line.split('=',1)
   if k in {'Id','LoadState','ActiveState','SubState','MainPID','NRestarts','ExecMainStatus'}:current[k]=v
 state='PARSED_ALLOWED_UNIT_STATES' if values else 'NOT_VERIFIED'
 values['_commandExitCode']=r.get('exit');values['_status']=state
 return values
def process_summary():
 allowed={'nginx','mysqld','mariadbd','dovecot','master','sshd','dockerd','containerd','docker-proxy'};out={}
 for p in list(Path('/proc').iterdir())[:4096]:
  if not p.name.isdigit():continue
  try:
   name=read(p/'comm',256).strip()
   if name in allowed:
    x=out.setdefault(name,{'count':0,'rssKiB':0});x['count']+=1;x['rssKiB']+=counts(p/'status').get('VmRSS',0)
  except (OSError,ValueError):pass
 return out
def listeners():
 r=command(['ss','-H','-lntp'],limit=65536);out=[]
 if r.get('exit')!=0:return {'status':'NOT_VERIFIED'}
 for line in r['stdout'].splitlines()[:200]:
  p=line.split()
  if len(p)>=5:out.append({'local':p[3],'processNames':sorted(set(re.findall(r'\("([^"\\]+)",pid=',line)))})
 return out
class UnixHTTP(http.client.HTTPConnection):
 def __init__(self,path):super().__init__('localhost',timeout=2);self.path=path
 def connect(self):self.sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);self.sock.settimeout(2);self.sock.connect(self.path)
def docker_get(path,endpoint):
 c=UnixHTTP(path)
 try:
  c.request('GET',endpoint);r=c.getresponse();data=r.read(262145)
  if r.status!=200 or len(data)>262144:return None
  return json.loads(data)
 except (OSError,ValueError,http.client.HTTPException):return None
 finally:c.close()
def docker_summary():
 paths=['/var/run/docker.sock','/opt/lensflow-staging-s1-20261024/docker.sock'];out=[]
 for path in paths:
  row={'socketMetadata':metadata(path)}
  if row['socketMetadata'].get('socket') and not row['socketMetadata'].get('symlink'):
   info=docker_get(path,'/info');version=docker_get(path,'/version')
   if info is not None:row['info']={k:info.get(k) for k in ['ID','ServerVersion','Driver','DockerRootDir','Containers','ContainersRunning','ContainersStopped','Images','NCPU','MemTotal']}
   if version is not None:row['version']={k:version.get(k) for k in ['Version','ApiVersion','Os','Arch']}
   containers=docker_get(path,'/containers/json?all=1')
   if isinstance(containers,list):row['containers']=[{'id':x.get('Id'),'names':x.get('Names'),'imageID':x.get('ImageID'),'state':x.get('State'),'status':x.get('Status'),'owner':(x.get('Labels') or {}).get('lensflow.s1.owner'),'project':(x.get('Labels') or {}).get('com.docker.compose.project')} for x in containers[:64]]
   volumes=docker_get(path,'/volumes')
   if isinstance(volumes,dict):row['volumes']=[{'name':x.get('Name'),'driver':x.get('Driver'),'owner':(x.get('Labels') or {}).get('lensflow.s1.owner'),'project':(x.get('Labels') or {}).get('com.docker.compose.project')} for x in (volumes.get('Volumes') or [])[:64]]
   networks=docker_get(path,'/networks')
   if isinstance(networks,list):row['networks']=[{'id':x.get('Id'),'name':x.get('Name'),'driver':x.get('Driver'),'owner':(x.get('Labels') or {}).get('lensflow.s1.owner')} for x in networks[:64]]
  out.append(row)
 cli=None
 for path in ['/usr/bin/docker','/usr/local/bin/docker','/opt/lensflow-staging-s1-20261024/docker/docker']:
  if os.path.isfile(path) and os.access(path,os.X_OK):cli=path;break
 if cli:
  for name,args in [('cliVersion',['--version']),('composeVersion',['compose','version','--short'])]:
   r=command([cli,*args],timeout=3,limit=512);out.append({name:re.sub(r'[^A-Za-z0-9 .,/_+()\-]','',r.get('stdout','')).strip() if r.get('exit')==0 else 'NOT_VERIFIED'})
 return out
def residues():
 out=[]
 for path in ['/opt/lensflow-staging-s1-20261024','/opt/lensflow-staging-v3']:
  row=metadata(path);p=Path(path)
  if row.get('exists') and not row.get('symlink') and p.is_dir():
   row['topLevelNames']=[x.name for x in sorted(p.iterdir(),key=lambda p:p.name)[:64]]
   r=command(['du','-sx','--block-size=1',path],timeout=3,limit=1024)
   if r.get('exit')==0 and r['stdout'].split() and r['stdout'].split()[0].isdigit():row['boundedDuBytes']=int(r['stdout'].split()[0])
  out.append(row)
 return out
def website_names():
 names=set();seen=0;used=0
 for root in ['/etc/nginx','/www/server/panel/vhost/nginx']:
  p=Path(root)
  if not p.is_dir():continue
  for folder,dirs,files in os.walk(p,followlinks=False):
   dirs[:]=sorted(x for x in dirs if not Path(folder,x).is_symlink())[:20]
   for name in sorted(files):
    f=Path(folder,name)
    if f.is_symlink() or not (name.endswith('.conf') or root=='/etc/nginx' and any(x in f.parts for x in ['sites-enabled','sites-available'])):continue
    seen+=1
    if seen>80 or used>4*1024*1024:return sorted(names)[:3]
    try:text=read(f,131072);used+=len(text)
    except (OSError,ValueError):continue
    text=re.sub(r'#[^\n]*','',text)
    for match in re.finditer(r'\bserver_name\s+([^;{}]+);',text):
     for host in match.group(1).split():
      host=host.strip('"\'').lower()
      if len(host)<=253 and re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+',host) and not re.fullmatch(r'[0-9.]+',host):names.add(host)
 return sorted(names)[:3]
def websites():
 names=website_names();out=[]
 for host in names:
  for scheme,port in [('http',80),('https',443)]:
   r=command(['curl','--disable','--noproxy','*','--proxy','','--head','--silent','--connect-timeout','3','--max-time','5','--max-redirs','0','--resolve',host+':'+str(port)+':127.0.0.1','--output','/dev/null','--write-out','%{http_code}',scheme+'://'+host+'/'],timeout=6,limit=64)
   code=r.get('stdout','').strip();out.append({'host':host,'scheme':scheme,'status':int(code) if re.fullmatch(r'\d{3}',code) else None,'transportVerified':r.get('exit')==0,'exit':r.get('exit'),'tlsVerificationDisabled':False})
 return {'configuredNames':names,'checks':out,'status':'CHECKED_BOUNDED_HEAD_ONLY' if names else 'NOT_VERIFIED_NO_CONFIGURED_NAMES'}
def mysql_health():
 # Exactly one safe attempt; no inherited MYSQL_PWD, option/login files or fallback.
 r=command(['mysql','--no-defaults','--no-login-paths','--protocol=socket','--connect-timeout=3','--batch','--skip-column-names','--execute=SELECT 1, VERSION()'],timeout=4,limit=512)
 p=r.get('stdout','').strip().split()
 return {'status':'VERIFIED_READONLY_SELECT' if r.get('exit')==0 and len(p)==2 and p[0]=='1' and re.fullmatch(r'[A-Za-z0-9.+_~\-]+',p[1]) else 'NOT_VERIFIED','exit':r.get('exit'),'version':p[1] if r.get('exit')==0 and len(p)==2 and re.fullmatch(r'[A-Za-z0-9.+_~\-]+',p[1]) else None,'queryAttempts':1,'credentialFilesRead':False,'businessTablesRead':False,'retry':False}
def mail_health():
 out=[]
 for port in [25,143]:
  try:
   with socket.create_connection(('127.0.0.1',port),timeout=2) as s:
    s.settimeout(2);data=s.recv(256)
   out.append({'port':port,'connected':True,'expectedGreeting':data.startswith(b'220') if port==25 else data.upper().startswith(b'* OK'),'bannerPersisted':False,'authenticated':False})
  except OSError:out.append({'port':port,'connected':False,'bannerPersisted':False,'authenticated':False})
 return out
def log_counts():
 r=command(['journalctl','--no-pager','--since=-30min','--priority=0..4','--output=json','--output-fields=PRIORITY','--lines=1000',*sum((['--unit='+x] for x in UNITS),[])],timeout=4,limit=131072)
 if r.get('exit')!=0:return {'status':'NOT_VERIFIED'}
 counts={};n=0
 for line in r['stdout'].splitlines():
  try:p=json.loads(line).get('PRIORITY');p=str(p);n+=1;counts[p]=counts.get(p,0)+1
  except ValueError:pass
 return {'status':'BOUNDED_PRIORITY_COUNTS_ONLY','priorityCounts':counts,'count':n,'maximum':1000,'possiblyTruncated':n==1000,'logTextPersisted':False}
try:
 identity={'hostname':platform.node(),'uid':os.getuid(),'username':pwd.getpwuid(os.getuid()).pw_name,'architecture':platform.machine(),'cpuCount':os.cpu_count(),'os':platform.freedesktop_os_release().get('PRETTY_NAME'),'bootId':read('/proc/sys/kernel/random/boot_id',64).strip(),'uptimeSeconds':float(read('/proc/uptime',256).split()[0])}
 RESULT['identity']=identity
 if identity['uid']!=0 or identity['username']!='root' or identity['hostname'].lower()!='iz7xvc6kgcbss4vkj304raz' or identity['architecture']!='x86_64':
  finish('EXPECTED_REMOTE_IDENTITY_MISMATCH')
 else:
  samples=[]
  for n in range(7):
   if n:time.sleep(5)
   samples.append(sample())
   if severe(samples):break
  fs=os.statvfs('/');a,b=samples[0],samples[-1];total=sum(b['cpuTicks'][:8])-sum(a['cpuTicks'][:8]);idle=sum(b['cpuTicks'][3:5])-sum(a['cpuTicks'][3:5])
  RESULT['resources']={'samples':samples,'sampleWindowSeconds':round(b['seconds']-a['seconds'],3),'cpuBusyPercent':100*(total-idle)/total if total>0 else None,'swapInDelta':b['swapIn']-a['swapIn'],'swapOutDelta':b['swapOut']-a['swapOut'],'oomKillDelta':b['oomKills']-a['oomKills'],'rootDisk':{'totalBytes':fs.f_blocks*fs.f_frsize,'freeBytes':fs.f_bavail*fs.f_frsize,'totalInodes':fs.f_files,'freeInodes':fs.f_favail},'deploymentAdmission':'NOT_EVALUATED_BY_READONLY_PROBE'}
  if severe(samples):finish('RESOURCE_PRESSURE_STOPPED')
  else:
   RESULT['services']=service_states();RESULT['processes']=process_summary();RESULT['listeners']=listeners()
   if any(isinstance(v,dict) and v.get('ActiveState')=='failed' for v in RESULT['services'].values()):finish('EXISTING_SERVICE_FAILED_STOPPED')
   else:
    block=command(['lsblk','--json','--bytes','--output','NAME,SIZE,TYPE,FSTYPE,MOUNTPOINTS'],timeout=3,limit=32768)
    if block.get('exit')==0:
     try:RESULT['blockDevices']=json.loads(block['stdout'])
     except ValueError:RESULT['blockDevices']={'status':'NOT_VERIFIED'}
    RESULT['docker']=docker_summary();RESULT['residue']=residues();RESULT['websites']=websites();RESULT['mysql']=mysql_health();RESULT['mail']=mail_health();RESULT['logs']=log_counts()
    finish('VERIFIED_BOUNDED_READONLY_PREFLIGHT')
except Exception:
 RESULT['exceptionDetailRedacted']=True;finish('READONLY_PREFLIGHT_FAILED')
'''
