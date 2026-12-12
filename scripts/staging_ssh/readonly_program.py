"""One fixed in-memory remote program, no upload or deployment."""

PROGRAM = r"""
import json,os,platform,pwd,time,subprocess
from pathlib import Path
start=time.monotonic()
result={'scope':'S1_SSH_READONLY','nonce':'__NONCE__','status':'NOT_VERIFIED','remoteWrites':0,'externalHTTPRequests':0,'databaseQueries':0,'mailContentsRead':False,'residue':{'status':'NOT_EXECUTED_EXISTING_SERVICE_FUNCTIONAL_HEALTH_NOT_VERIFIED'}}
def finish(status):
 result['status']=status;result['elapsedSeconds']=round(time.monotonic()-start,3)
 print('LENSFLOW_SSH_RESULT '+json.dumps(result,allow_nan=False),flush=True)
def counters(path):
 out={}
 for line in Path(path).read_text().splitlines():
  p=line.split()
  if len(p)>1 and p[1].isdigit():out[p[0].rstrip(':')]=int(p[1])
 return out
def sample():
 m=counters('/proc/meminfo');v=counters('/proc/vmstat');pressure={}
 for kind in ['cpu','memory','io']:
  path=Path('/proc/pressure')/kind;rows={}
  if path.exists():
   for line in path.read_text().splitlines():
    p=line.split();rows[p[0]]={k:float(value) for k,value in (s.split('=') for s in p[1:])}
  pressure[kind]=rows or None
 ticks=[int(n) for n in Path('/proc/stat').read_text().splitlines()[0].split()[1:]]
 return {'elapsedSeconds':round(time.monotonic()-start,3),'totalMiB':m.get('MemTotal',0)/1024,'availableMiB':m.get('MemAvailable',0)/1024,'swapTotalMiB':m.get('SwapTotal',0)/1024,'swapUsedMiB':(m.get('SwapTotal',0)-m.get('SwapFree',0))/1024,'swapIn':v.get('pswpin'),'swapOut':v.get('pswpout'),'oomKillSinceBoot':v.get('oom_kill'),'loadAverage':[float(n) for n in Path('/proc/loadavg').read_text().split()[:3]],'pressure':pressure,'cpuTicks':ticks}
try:
 identity={'hostname':platform.node(),'uname':list(platform.uname()),'uid':os.getuid(),'gid':os.getgid(),'username':pwd.getpwuid(os.getuid()).pw_name,'uptimeSeconds':float(Path('/proc/uptime').read_text().split()[0]),'bootId':Path('/proc/sys/kernel/random/boot_id').read_text().strip(),'cpuCount':os.cpu_count(),'osVersion':platform.freedesktop_os_release().get('PRETTY_NAME')}
 result['identity']=identity
 if identity['uid']!=0 or identity['username']!='root' or identity['hostname'].lower()!='iz7xvc6kgcbss4vkj304raz':
  finish('EXPECTED_REMOTE_IDENTITY_MISMATCH')
 else:
  a=sample();time.sleep(2);b=sample();fs=os.statvfs('/')
  total=sum(b['cpuTicks'][:8])-sum(a['cpuTicks'][:8]);idle=(b['cpuTicks'][3]+b['cpuTicks'][4])-(a['cpuTicks'][3]+a['cpuTicks'][4])
  busy=100*(total-idle)/total if total>0 else None
  swap_in=b['swapIn']-a['swapIn'] if None not in [a['swapIn'],b['swapIn']] else None
  swap_out=b['swapOut']-a['swapOut'] if None not in [a['swapOut'],b['swapOut']] else None
  oom=b['oomKillSinceBoot']-a['oomKillSinceBoot'] if None not in [a['oomKillSinceBoot'],b['oomKillSinceBoot']] else None
  result['resources']={'samples':[a,b],'sampleWindowSeconds':round(b['elapsedSeconds']-a['elapsedSeconds'],3),'cpuBusyPercent':busy,'swapInDelta':swap_in,'swapOutDelta':swap_out,'oomKillDelta':oom,'rootDisk':{'freeBytes':fs.f_bavail*fs.f_frsize,'totalBytes':fs.f_blocks*fs.f_frsize,'freeInodes':fs.f_favail,'totalInodes':fs.f_files},'peakBaseline':'NOT_VERIFIED','minimumDeploymentAvailableMiB':832,'deploymentAdmissionPassed':False}
  pressure=b['pressure'];memory_full=((pressure.get('memory') or {}).get('full') or {}).get('avg10',0);io_full=((pressure.get('io') or {}).get('full') or {}).get('avg10',0)
  severe=min(a['availableMiB'],b['availableMiB'])<128 or (swap_in or 0)>0 or (swap_out or 0)>0 or (oom or 0)>0 or memory_full>=1 or io_full>=10 or (busy is not None and busy>=95)
  if severe:
   finish('RESOURCE_PRESSURE_STOPPED_NO_FURTHER_QUERIES')
  else:
   allowed={'nginx','mysqld','mariadbd','dovecot','master','sshd','exim4','exim'};processes={}
   for p in Path('/proc').iterdir():
    if not p.name.isdigit():continue
    try:
     name=(p/'comm').read_text().strip()
     if name in allowed:
      x=processes.setdefault(name,{'count':0,'rssKiB':0});x['count']+=1;x['rssKiB']+=counters(p/'status').get('VmRSS',0)
    except (OSError,ValueError):pass
   states={};names={'nginx.service','mysqld.service','mysql.service','mariadb.service','postfix.service','dovecot.service','sshd.service','ssh.service','exim.service','exim4.service'}
   try:
    p=subprocess.run(['systemctl','list-units','--all','--type=service','--no-legend','--no-pager','--plain'],capture_output=True,timeout=3)
    if p.returncode==0 and len(p.stdout)<=131072:
     for line in p.stdout.decode(errors='replace').splitlines():
      parts=line.split()
      if len(parts)>=4 and parts[0] in names:states[parts[0]]={'load':parts[1],'active':parts[2],'sub':parts[3]}
    service_exit=p.returncode
   except (OSError,subprocess.TimeoutExpired):service_exit=None
   result['services']={'processSummary':processes,'discoveredUnits':states,'systemctlExitCode':service_exit,'functionalHealth':'NOT_VERIFIED','websitesQueried':0,'mysqlQueried':False,'mailQueueRead':False,'configsRead':False}
   finish('SERVICE_STATE_BLOCKER_STOPPED' if any(x['active']=='failed' for x in states.values()) else 'VERIFIED_BOUNDED_REMOTE_BASELINE')
except Exception:
 result['unexpectedExceptionRedacted']=True;finish('REMOTE_READONLY_PROGRAM_FAILED')
"""
