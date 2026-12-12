"""Standalone, bounded metadata inventory; importing this module performs no inventory."""

FRAME = "LENSFLOW_V3_DOCKER_INVENTORY "
SCOPE = "S1_DEPLOY_V3_DOCKER_INVENTORY"
FALSE_CONTROLS = {
    "automaticRetry",
    "oldPreflightReused",
    "rawCommandOutputPersisted",
    "argvRead",
    "environmentRead",
    "socketConnectionsAttempted",
}
TRUE_CONTROLS = {"exceptionDetailRedacted"}
PUBLIC_KEYS = {
    "scope",
    "nonce",
    "remoteStateWrites",
    "automaticRetry",
    "oldPreflightReused",
    "status",
    "elapsedSeconds",
    "identity",
    "units",
    "processes",
    "sockets",
    "exceptionDetailRedacted",
    "hostname",
    "uid",
    "gid",
    "architecture",
    "observedAtUTC",
    "bootId",
    "records",
    "rawCommandOutputPersisted",
    "unit",
    "exitCode",
    "properties",
    "missingProperties",
    "restartCounterPresent",
    "errorCode",
    "Id",
    "LoadState",
    "ActiveState",
    "SubState",
    "NRestarts",
    "MainPID",
    "FragmentPath",
    "UnitFileState",
    "Names",
    "ControlGroup",
    "complete",
    "argvRead",
    "environmentRead",
    "pid",
    "comm",
    "exe",
    "cgroupUnits",
    "cgroupSlices",
    "cgroupV2",
    "socketConnectionsAttempted",
    "path",
    "exists",
    "symlink",
    "socket",
    "mode",
    "device",
    "inode",
}

PROGRAM = r"""
import datetime,json,os,platform,re,selectors,signal,stat,subprocess,sys,time

FRAME='LENSFLOW_V3_DOCKER_INVENTORY '
SCOPE='S1_DEPLOY_V3_DOCKER_INVENTORY'
HOST='iZ7xvc6kgcbss4vkj304raZ'
UNIT_IDS=('docker.service','docker.socket','containerd.service')
PROPERTIES=('Id','LoadState','ActiveState','SubState','NRestarts','MainPID','FragmentPath','UnitFileState','Names','ControlGroup')
SOCKET_PATHS=('/run/docker.sock','/var/run/docker.sock','/run/containerd/containerd.sock','/var/run/containerd/containerd.sock','/opt/lensflow-staging-v3/engine/docker.sock','/opt/lensflow-staging-s1-20261024/docker.sock')
ENV={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LANG':'C','LC_ALL':'C','HOME':'/nonexistent','SYSTEMD_COLORS':'0','SYSTEMD_PAGER':'cat'}
MAX_OUTPUT_BYTES=65536
MAX_COMMAND_BYTES=32768
MAX_PROCESSES=16
ERROR_CODES=frozenset(('READ_PATH_REFUSED','READ_OUTPUT_BUDGET','PROPERTY_FORMAT_REFUSED','UNIT_QUERY_REFUSED','UNIT_OUTPUT_EMPTY','UNIT_PROPERTY_FORMAT_REFUSED','UNIT_QUERY_TIMEOUT','UNIT_QUERY_OUTPUT_BUDGET','UNIT_QUERY_UNAVAILABLE','SYSTEMCTL_UNAVAILABLE','PROCESS_CGROUP_FORMAT_REFUSED','PROCESS_CGROUP_OUTPUT_BUDGET','PROCESS_SCAN_TIME_BUDGET','PROCESS_COUNT_BUDGET','PROCESS_EXECUTABLE_UNAVAILABLE','IDENTITY_METADATA_UNAVAILABLE','SOCKET_PATH_REFUSED'))

class InventoryTimeout(BaseException):
 pass

class FixedFailure(Exception):
 def __init__(self,code):
  super().__init__(code if code in ERROR_CODES else 'INVENTORY_COMPONENT_FAILED')

def timeout_handler(*unused):
 raise InventoryTimeout()

def bounded_read(path,limit):
 if not (path=='/proc/sys/kernel/random/boot_id' or re.fullmatch(r'/proc/[1-9][0-9]{0,9}/(?:comm|cgroup)',path)):
  raise FixedFailure('READ_PATH_REFUSED')
 with open(path,'rb') as stream:
  data=stream.read(limit+1)
 if len(data)>limit:
  raise FixedFailure('READ_OUTPUT_BUDGET')
 return data.decode('utf-8',errors='strict')

def public_path(value):
 if value and (not value.startswith('/') or len(value)>1024 or any(ord(c)<32 or ord(c)==127 for c in value)):
  raise FixedFailure('PROPERTY_FORMAT_REFUSED')
 return value

def unit_name(value):
 if not re.fullmatch(r'[A-Za-z0-9_.@:\\-]{1,128}',value) or not value.endswith(('.service','.socket','.target','.slice','.scope','.mount','.automount','.path','.timer','.swap','.device')):
  raise FixedFailure('PROPERTY_FORMAT_REFUSED')
 return value

def parse_properties(text,unit):
 if unit not in UNIT_IDS:
  raise FixedFailure('UNIT_QUERY_REFUSED')
 if not text.strip():
  raise FixedFailure('UNIT_OUTPUT_EMPTY')
 values={}
 for line in text.splitlines():
  if not line:
   continue
  key,separator,value=line.partition('=')
  if not separator or key not in PROPERTIES or key in values:
   raise FixedFailure('UNIT_PROPERTY_FORMAT_REFUSED')
  if key in ('NRestarts','MainPID'):
   if not re.fullmatch(r'[0-9]{1,19}',value) or int(value)>2**63-1:
    raise FixedFailure('UNIT_PROPERTY_FORMAT_REFUSED')
   value=int(value)
  elif key=='Id':
   value=unit_name(value)
  elif key in ('LoadState','ActiveState','SubState'):
   if not re.fullmatch(r'[a-z][a-z0-9-]{0,63}',value):
    raise FixedFailure('UNIT_PROPERTY_FORMAT_REFUSED')
  elif key=='UnitFileState':
   if value and not re.fullmatch(r'[a-z][a-z0-9-]{0,63}',value):
    raise FixedFailure('UNIT_PROPERTY_FORMAT_REFUSED')
  elif key=='Names':
   value=value.split()
   if len(value)>16 or len(value)!=len(set(value)):
    raise FixedFailure('UNIT_PROPERTY_FORMAT_REFUSED')
   value=[unit_name(item) for item in value]
  else:
   value=public_path(value)
  values[key]=value
 missing=[key for key in PROPERTIES if key not in values]
 complete=all(key in values for key in ('Id','LoadState','ActiveState','SubState'))
 return {'unit':unit,'status':'UNIT_PROPERTIES_RECORDED' if complete else 'UNIT_PROPERTIES_INCOMPLETE','properties':values,'missingProperties':missing,'restartCounterPresent':'NRestarts' in values}

def systemctl_binary():
 for path in ('/usr/bin/systemctl','/bin/systemctl'):
  try:
   info=os.stat(path)
   if stat.S_ISREG(info.st_mode) and info.st_uid==0 and not info.st_mode&0o022 and os.access(path,os.X_OK):
    return path
  except OSError:
   pass
 return None

def unit_command(binary,unit):
 if binary not in ('/usr/bin/systemctl','/bin/systemctl') or unit not in UNIT_IDS:
  raise FixedFailure('UNIT_QUERY_REFUSED')
 argv=[binary,'show','--no-pager','--property='+','.join(PROPERTIES),unit]
 process=None
 selector=selectors.DefaultSelector()
 data=bytearray()
 used=0
 deadline=time.monotonic()+3.0
 try:
  process=subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=ENV,cwd='/',shell=False,start_new_session=True)
  for stream,label in ((process.stdout,'stdout'),(process.stderr,'stderr')):
   selector.register(stream,selectors.EVENT_READ,label)
  while selector.get_map():
   remaining=deadline-time.monotonic()
   if remaining<=0:
    raise FixedFailure('UNIT_QUERY_TIMEOUT')
   for selected,unused in selector.select(min(remaining,0.1)):
    part=os.read(selected.fileobj.fileno(),4096)
    if not part:
     selector.unregister(selected.fileobj)
     continue
    used+=len(part)
    if used>MAX_COMMAND_BYTES:
     raise FixedFailure('UNIT_QUERY_OUTPUT_BUDGET')
    if selected.data=='stdout':
     data.extend(part)
  code=process.wait(timeout=max(0.001,deadline-time.monotonic()))
  return code,data.decode('utf-8',errors='strict')
 except subprocess.TimeoutExpired:
  raise FixedFailure('UNIT_QUERY_TIMEOUT') from None
 except (OSError,UnicodeError):
  raise FixedFailure('UNIT_QUERY_UNAVAILABLE') from None
 finally:
  selector.close()
  if process is not None:
   try:
    if process.poll() is None:
     # Only this Popen-created systemctl child group; never a discovered daemon.
     os.killpg(process.pid,signal.SIGKILL)
    process.wait(timeout=1)
   except (OSError,subprocess.SubprocessError):
    pass
   for stream in (process.stdout,process.stderr):
    if stream is not None:
     stream.close()

def collect_units(component):
 binary=systemctl_binary()
 component['status']='UNIT_METADATA_COLLECTING'
 complete=True
 for unit in UNIT_IDS:
  row={'unit':unit,'status':'UNIT_QUERY_PENDING','exitCode':None,'properties':{},'missingProperties':[],'restartCounterPresent':None}
  component['records'].append(row)
  try:
   if binary is None:
    raise FixedFailure('SYSTEMCTL_UNAVAILABLE')
   code,text=unit_command(binary,unit)
   row['exitCode']=code
   row.update(parse_properties(text,unit))
   if row['status']!='UNIT_PROPERTIES_RECORDED':
    complete=False
  except Exception as error:
   row['status']='UNIT_QUERY_FAILED'
   row['errorCode']=str(error) if isinstance(error,FixedFailure) else 'UNIT_QUERY_FAILED'
   complete=False
 component['status']='UNIT_METADATA_COLLECTED' if complete else 'UNIT_METADATA_PARTIAL'

def cgroup_metadata(text):
 units=set()
 slices=set()
 unified=False
 lines=text.splitlines()
 if not lines or len(lines)>64:
  raise FixedFailure('PROCESS_CGROUP_FORMAT_REFUSED')
 for line in lines:
  parts=line.split(':',2)
  if len(parts)!=3 or not parts[0].isdigit() or not parts[2].startswith('/'):
   raise FixedFailure('PROCESS_CGROUP_FORMAT_REFUSED')
  unified=unified or parts[:2]==['0','']
  for part in parts[2].split('/'):
   if part.endswith(('.service','.scope','.slice')):
    unit_name(part)
    (slices if part.endswith('.slice') else units).add(part)
 if len(units)>4 or len(slices)>4:
  raise FixedFailure('PROCESS_CGROUP_OUTPUT_BUDGET')
 return {'cgroupUnits':sorted(units),'cgroupSlices':sorted(slices),'cgroupV2':unified}

def collect_processes(component):
 component['status']='PROCESS_SCAN_COLLECTING'
 component['complete']=False
 deadline=time.monotonic()+4.0
 count=0
 try:
  with os.scandir('/proc') as entries:
   for entry in entries:
    count+=1
    if count>65536 or time.monotonic()>deadline:
     raise FixedFailure('PROCESS_SCAN_TIME_BUDGET')
    if not re.fullmatch(r'[1-9][0-9]{0,9}',entry.name):
     continue
    base='/proc/'+entry.name
    try:
     comm=bounded_read(base+'/comm',64).strip()
    except FileNotFoundError:
     continue
    except Exception:
     component.update(status='PROCESS_SCAN_PARTIAL',complete=False,errorCode='PROCESS_SCAN_READ_FAILED')
     continue
    if comm not in ('dockerd','containerd'):
     continue
    if len(component['records'])>=MAX_PROCESSES:
     raise FixedFailure('PROCESS_COUNT_BUDGET')
    row={'pid':int(entry.name),'comm':comm,'status':'PROCESS_METADATA_UNAVAILABLE'}
    component['records'].append(row)
    try:
     info=os.stat(base,follow_symlinks=False)
     executable=public_path(os.readlink(base+'/exe'))
     if not executable:
      raise FixedFailure('PROCESS_EXECUTABLE_UNAVAILABLE')
     group=cgroup_metadata(bounded_read(base+'/cgroup',8192))
     row.update(status='PROCESS_METADATA_RECORDED',exe=executable,uid=info.st_uid,gid=info.st_gid,**group)
    except Exception:
     row['errorCode']='PROCESS_METADATA_UNAVAILABLE'
     component.update(status='PROCESS_SCAN_PARTIAL',complete=False)
 except Exception as error:
  component.update(status='PROCESS_SCAN_PARTIAL',complete=False,errorCode=str(error) if isinstance(error,FixedFailure) else 'PROCESS_SCAN_UNAVAILABLE')
 component['records'].sort(key=lambda row:row['pid'])
 if component['status']=='PROCESS_SCAN_COLLECTING':
  component.update(status='PROCESS_SCAN_COMPLETE',complete=True)

def socket_metadata(path):
 if path not in SOCKET_PATHS:
  raise FixedFailure('SOCKET_PATH_REFUSED')
 try:
  info=os.lstat(path)
  return {'path':path,'status':'SOCKET_METADATA_RECORDED','exists':True,'symlink':stat.S_ISLNK(info.st_mode),'socket':stat.S_ISSOCK(info.st_mode),'uid':info.st_uid,'gid':info.st_gid,'mode':oct(stat.S_IMODE(info.st_mode)),'device':info.st_dev,'inode':info.st_ino}
 except FileNotFoundError:
  return {'path':path,'status':'SOCKET_PATH_ABSENT','exists':False}
 except Exception:
  return {'path':path,'status':'SOCKET_METADATA_UNAVAILABLE','exists':None,'errorCode':'SOCKET_METADATA_UNAVAILABLE'}

def collect_sockets(component):
 component['status']='SOCKET_METADATA_COLLECTING'
 complete=True
 for path in SOCKET_PATHS:
  row=socket_metadata(path)
  component['records'].append(row)
  if row['status']=='SOCKET_METADATA_UNAVAILABLE':
   complete=False
 component['status']='SOCKET_METADATA_COLLECTED' if complete else 'SOCKET_METADATA_PARTIAL'

def collect_identity(result):
 identity={'hostname':platform.node(),'uid':os.geteuid(),'gid':os.getegid(),'architecture':platform.machine(),'observedAtUTC':datetime.datetime.now(datetime.timezone.utc).isoformat()}
 result['identity']=identity
 if platform.system()!='Linux' or identity['hostname']!=HOST or identity['uid']!=0 or identity['architecture']!='x86_64':
  return False
 boot=bounded_read('/proc/sys/kernel/random/boot_id',128).strip()
 if not re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}',boot):
  raise FixedFailure('IDENTITY_METADATA_UNAVAILABLE')
 identity['bootId']=boot
 return True

def initial_result():
 return {'scope':SCOPE,'nonce':'__NONCE__','remoteStateWrites':0,'automaticRetry':False,'oldPreflightReused':False,'status':'READONLY_DOCKER_INVENTORY_FAILED','elapsedSeconds':0.0,'identity':{},'units':{'status':'NOT_COLLECTED','records':[],'rawCommandOutputPersisted':False},'processes':{'status':'NOT_COLLECTED','complete':False,'records':[],'argvRead':False,'environmentRead':False},'sockets':{'status':'NOT_COLLECTED','records':[],'socketConnectionsAttempted':False}}

def emit_result(result,start):
 result['elapsedSeconds']=round(max(0,time.monotonic()-start),3)
 def encode():
  return FRAME+json.dumps(result,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n'
 text=encode()
 if len(text.encode('utf-8'))>MAX_OUTPUT_BYTES:
  result.update(status='REMOTE_DOCKER_INVENTORY_OUTPUT_BUDGET_STOP',exceptionDetailRedacted=True)
  for name in ('processes','sockets','units'):
   result[name]['records']=[]
   result[name]['status']='OUTPUT_BUDGET_REDACTED'
   if name=='processes':
    result[name]['complete']=False
   text=encode()
   if len(text.encode('utf-8'))<=MAX_OUTPUT_BYTES:
    break
 if len(text.encode('utf-8'))>MAX_OUTPUT_BYTES:
  result=initial_result()
  result.update(status='REMOTE_DOCKER_INVENTORY_OUTPUT_BUDGET_STOP',exceptionDetailRedacted=True,elapsedSeconds=round(max(0,time.monotonic()-start),3))
  text=FRAME+json.dumps(result,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n'
 print(text,end='',flush=True)

def main():
 start=time.monotonic()
 result=initial_result()
 try:
  signal.signal(signal.SIGALRM,timeout_handler)
  signal.alarm(60)
  if sys.version_info<(3,11):
   result['status']='PYTHON_3_11_REQUIRED'
  elif not collect_identity(result):
   result['status']='EXPECTED_REMOTE_IDENTITY_MISMATCH'
  else:
   collect_units(result['units'])
   collect_processes(result['processes'])
   collect_sockets(result['sockets'])
   complete=(result['units']['status']=='UNIT_METADATA_COLLECTED' and result['processes']['status']=='PROCESS_SCAN_COMPLETE' and result['sockets']['status']=='SOCKET_METADATA_COLLECTED')
   result['status']='VERIFIED_BOUNDED_DOCKER_INVENTORY' if complete else 'PARTIAL_BOUNDED_DOCKER_INVENTORY'
 except InventoryTimeout:
  result.update(status='REMOTE_DOCKER_INVENTORY_TIME_BUDGET_STOP',exceptionDetailRedacted=True)
 except Exception:
  result.update(status='READONLY_DOCKER_INVENTORY_FAILED',exceptionDetailRedacted=True)
 finally:
  signal.alarm(0)
 emit_result(result,start)
 return 0 if result['status']=='VERIFIED_BOUNDED_DOCKER_INVENTORY' else 2

if __name__=='__main__':
 raise SystemExit(main())
"""
