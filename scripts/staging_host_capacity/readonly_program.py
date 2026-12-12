"""Fixed resource-only plan, awaiting fresh human authorization; never auto-runs."""

PROGRAM = r"""
import json,os,platform,pwd,subprocess,time
from pathlib import Path
begin=time.monotonic()
result={'scope':'S1_SSH_READONLY','phase':'S1_HOST_CAPACITY','nonce':'__NONCE__',
 'remoteWrites':0,'dockerOperations':0,'databaseQueries':0,'websiteRequests':0,
 'mailContentsRead':False,'sampleCountMaximum':13,'resourcePeakVerified':False}

def finish(status):
 result['status']=status;result['elapsedSeconds']=round(time.monotonic()-begin,3)
 print('LENSFLOW_SSH_RESULT '+json.dumps(result,allow_nan=False),flush=True)

def read(path,limit=65536):
 with open(path,'rb') as f:
  data=f.read(limit+1)
 if len(data)>limit:raise ValueError('bounded read exceeded')
 return data.decode(errors='replace')

def counts(path):
 out={}
 for line in read(path).splitlines():
  p=line.split()
  if len(p)>1 and p[1].isdigit():out[p[0].rstrip(':')]=int(p[1])
 return out

def log_sizes():
 out={}
 for label,path in [('system_log','/var/log/syslog'),('journal_directory_metadata_only','/var/log/journal')]:
  try:
   s=os.stat(path,follow_symlinks=False)
   out[label]={'statBytes':s.st_size,'isRegular':__import__('stat').S_ISREG(s.st_mode)}
  except OSError:out[label]=None
 return out

def processes():
 allowed={'nginx','mysqld','mariadbd','dovecot','master','sshd','dockerd','containerd','docker-proxy'}
 out={};seen=matched=0
 for p in Path('/proc').iterdir():
  if not p.name.isdigit():continue
  seen+=1
  if seen>2048:break
  try:
   name=read(p/'comm',256).strip()
   if name not in allowed:continue
   matched+=1
   if matched>32:break
   x=out.setdefault(name,{'count':0,'rssKiB':0,'pssKiB':0,'pssReadableCount':0})
   x['count']+=1;x['rssKiB']+=counts(p/'status').get('VmRSS',0)
   try:
    v=counts(p/'smaps_rollup')
    if 'Pss' in v:x['pssKiB']+=v['Pss'];x['pssReadableCount']+=1
   except OSError:pass
  except OSError:pass
 return {'aggregates':out,'processesVisited':seen,'matchingReadLimit':32,
         'complete':seen<=2048 and matched<=32,'rssMustNotBeAddedToHostPressureFootprint':True}

def sample():
 m=counts('/proc/meminfo');v=counts('/proc/vmstat');psi={}
 for kind in ['cpu','memory','io']:
  rows={}
  try:
   for line in read('/proc/pressure/'+kind,2048).splitlines():
    p=line.split();rows[p[0]]={k:float(x) for k,x in (s.split('=') for s in p[1:])}
  except OSError:pass
  psi[kind]=rows or None
 ticks=[int(n) for n in read('/proc/stat').splitlines()[0].split()[1:9]]
 fs=os.statvfs('/')
 return {'elapsedSeconds':round(time.monotonic()-begin,3),'memoryKiB':{k:m.get(k) for k in
  ['MemTotal','MemAvailable','Buffers','Cached','SReclaimable','Shmem','SwapTotal','SwapFree']},
  'swapIn':v.get('pswpin'),'swapOut':v.get('pswpout'),'oomKill':v.get('oom_kill'),
  'load':[float(n) for n in read('/proc/loadavg',1024).split()[:3]],'psi':psi,'ticks':ticks,
  'root':{'totalBytes':fs.f_blocks*fs.f_frsize,'freeBytes':fs.f_bavail*fs.f_frsize,
          'totalInodes':fs.f_files,'freeInodes':fs.f_favail}}

def danger(a,b):
 reasons=[]
 if (b['memoryKiB'].get('MemAvailable') or 0)<128*1024:reasons.append('AVAILABLE_BELOW_READONLY_EMERGENCY_128MIB')
 for key in ['swapIn','swapOut','oomKill']:
  if a.get(key) is not None and b.get(key) is not None and b[key]>a[key]:reasons.append(key.upper()+'_ACTIVITY')
 total=sum(b['ticks'])-sum(a['ticks']);idle=sum(b['ticks'][3:5])-sum(a['ticks'][3:5])
 busy=100*(total-idle)/total if total>0 else None
 b['cpuBusyIntervalPercent']=busy
 if busy is not None and busy>=95:reasons.append('CPU_BUSY_AT_LEAST_95_PERCENT')
 for kind,limit in [('memory',1),('io',10)]:
  if ((b['psi'].get(kind) or {}).get('full') or {}).get('avg10',0)>=limit:reasons.append(kind.upper()+'_PRESSURE')
 return reasons

try:
 identity={'hostname':platform.node(),'uid':os.getuid(),'username':pwd.getpwuid(os.getuid()).pw_name,
  'cpuCount':os.cpu_count(),'machine':platform.machine(),'os':platform.freedesktop_os_release().get('PRETTY_NAME'),
  'bootId':read('/proc/sys/kernel/random/boot_id',256).strip(),
  'uptimeSeconds':float(read('/proc/uptime',256).split()[0])}
 result['identity']=identity
 if identity['hostname'].lower()!='iz7xvc6kgcbss4vkj304raz' or identity['uid']!=0 or identity['username']!='root':
  finish('IDENTITY_MISMATCH_STOP')
 else:
  a=sample();result['samples']=[a]
  reasons=danger(a,a)
  if reasons:result['stopReasons']=reasons;finish('PRESSURE_STOP')
  else:
   names={'nginx.service','mysql.service','mysqld.service','mariadb.service','postfix.service',
          'dovecot.service','ssh.service','sshd.service','docker.service','containerd.service'}
   p=subprocess.run(['/usr/bin/systemctl','list-units','--all','--type=service','--no-legend','--no-pager','--plain'],
      stdin=subprocess.DEVNULL,capture_output=True,timeout=3,env={'PATH':'/usr/bin:/bin','LC_ALL':'C','HOME':'/nonexistent'})
   result['serviceQueryExit']=p.returncode;states={}
   if len(p.stdout)>131072:raise ValueError('service output budget')
   for line in p.stdout.decode(errors='replace').splitlines():
    x=line.split()
    if len(x)>=4 and x[0] in names:states[x[0]]={'load':x[1],'active':x[2],'sub':x[3]}
   result['serviceStates']=states
   if any(v['active']=='failed' for v in states.values()):finish('EXISTING_SERVICE_RECOVERY_PRIORITY')
   else:
    result['processBefore']=processes();result['logsBefore']=log_sizes()
    for index in range(1,13):
     wait=begin+index*5-time.monotonic()
     if wait>0:time.sleep(wait)
     b=sample();result['samples'].append(b);reasons=danger(a,b);a=b
     if reasons:break
    if reasons:result['stopReasons']=reasons;finish('PRESSURE_STOP')
    else:
     result['processAfter']=processes();result['logsAfter']=log_sizes()
     result['functionalServices']='NOT_VERIFIED_NO_PROTOCOL_OR_BUSINESS_PROBES'
     result['productionDiskBreakdown']='UNKNOWN_NO_RECURSIVE_SCAN'
     result['deploymentAdmitted']=False
     finish('VERIFIED_BOUNDED_RESOURCE_WINDOW_ONLY')
except Exception:
 result['exceptionRedacted']=True;finish('READONLY_PROGRAM_FAILED')
"""
