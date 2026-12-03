"""Strict, private state diagnostics. No field is dropped or treated as equivalent."""
import hashlib,json,os,stat,sqlite3,time
from pathlib import Path

ABSENT={"diagnostic_absent":True}

def context_ids(database,contexts):
    projects={};sessions={}
    with sqlite3.connect(Path(database).as_uri()+"?mode=ro",uri=True) as db:
        for context in contexts:
            rows=db.execute('select id,project_id from session where directory=? and workspace_id IS ?',context).fetchall()
            key=json.dumps(context);projects[key]=sorted(set(row[1] for row in rows));sessions[key]=sorted(row[0] for row in rows)
    return projects,sessions

def launch_state(server):
    root=Path('/proc')/str(server.pid)
    return {'pid':server.pid,'start_time':server.start_time,'executable':str(server.executable),
            'cwd':str(server.cwd),'argv':server.argv,'env':server.env,
            'limits':(root/'limits').read_text(),'status':(root/'status').read_text(),
            'timestamp_ns':time.time_ns()}

def capture(module,server,contexts,path):
    """Retain full raw API responses, including a partial capture on GET failure."""
    responses=[];get=server.get;launch=launch_state(server)
    def traced(endpoint,query=None,*args,**kwargs):
        started=time.monotonic()
        try:
            status,value=get(endpoint,query,*args,**kwargs)
            responses.append({'endpoint':endpoint,'query':query,'status':status,'value':value,'seconds':time.monotonic()-started})
            return status,value
        except Exception as error:
            responses.append({'endpoint':endpoint,'query':query,'error_class':type(error).__name__,'error':str(error),'seconds':time.monotonic()-started})
            raise
    server.get=traced
    try:return module.project_state(server,contexts)
    finally:
        server.get=get
        private_save(path,{'responses':responses,'launch':launch})

def database_rows(expected_file,actual_file,table_keys):
    """Field diagnostics from two online backup images; no SQL writes."""
    out=[]
    with sqlite3.connect(Path(expected_file).as_uri()+'?mode=ro',uri=True) as before,sqlite3.connect(Path(actual_file).as_uri()+'?mode=ro',uri=True) as after:
        before.row_factory=after.row_factory=sqlite3.Row
        for table,order in table_keys.items():
            keys=[x.strip() for x in order.split(',')]
            def rows(db):return {json.dumps([row[k] for k in keys]):dict(row) for row in db.execute('SELECT * FROM "'+table+'"')}
            a,b=rows(before),rows(after)
            for key in sorted(a.keys()|b.keys()):
                for field,want,got,kind in differences(a.get(key,ABSENT),b.get(key,ABSENT)):
                    row=b.get(key,a.get(key,{}));data=json.loads(row.get('data','{}')) if isinstance(row.get('data'),str) else {}
                    out.append({'endpoint':'sqlite-readonly:'+table,'project_id':row.get('project_id'),'session_id':row.get('session_id',row.get('id') if table=='session' else None),
                                'tool_call_id':data.get('callID'),'row_key':key,'field':field,'expected':want,'actual':got,'classification':'durable-'+kind})
    return out

def differences(expected,actual,path=""):
    if type(expected) is not type(actual):
        yield path,expected,actual,"type-change";return
    if isinstance(expected,dict):
        for key in sorted(expected.keys()|actual.keys()):
            field=path+"/"+str(key).replace("~","~0").replace("/","~1")
            if key not in expected:yield field,ABSENT,actual[key],"unexpected-field"
            elif key not in actual:yield field,expected[key],ABSENT,"missing-field"
            else:yield from differences(expected[key],actual[key],field)
    elif isinstance(expected,list):
        for index in range(max(len(expected),len(actual))):
            field=path+"/"+str(index)
            if index>=len(expected):yield field,ABSENT,actual[index],"unexpected-item"
            elif index>=len(actual):yield field,expected[index],ABSENT,"missing-item"
            else:yield from differences(expected[index],actual[index],field)
    elif expected!=actual:yield path,expected,actual,"value-change"

def project_diff(expected,actual,project_ids=None,session_ids=None):
    out=[];project_ids=project_ids or {};session_ids=session_ids or {}
    for context in sorted(expected.keys()|actual.keys()):
        before=expected.get(context,{});after=actual.get(context,{})
        for endpoint in sorted(before.keys()|after.keys()):
            for field,want,got,kind in differences(before.get(endpoint,ABSENT),after.get(endpoint,ABSENT)):
                out.append({"context":json.loads(context),"endpoint":endpoint,
                            "project_id":project_ids.get(context,[]),"session_id":session_ids.get(context,[]),
                            "field":field,"expected":want,"actual":got,"classification":kind})
    return out

def private_save(path,value):
    path=Path(path);root=path.parent;info=root.lstat()
    if root.is_symlink() or not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077:
        raise ValueError("Diagnostic directory is not owner-private")
    if path.is_symlink():raise ValueError("Diagnostic target is a symlink")
    tmp=path.with_name("."+path.name+".tmp")
    fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    try:
        with os.fdopen(fd,"w") as f:
            os.fchmod(f.fileno(),0o600);json.dump(value,f,ensure_ascii=True,sort_keys=True)
            f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
        fd=os.open(root,os.O_DIRECTORY|os.O_RDONLY)
        try:os.fsync(fd)
        finally:os.close(fd)
    finally:tmp.unlink(missing_ok=True)

def record(folder,expected,actual,database_expected,database_actual,files_expected,files_actual,**extra):
    """Must complete before raising a preservation gate or beginning recovery."""
    report={"schema":1,"expected_projects":expected,"actual_projects":actual,
            "project_differences":project_diff(expected,actual,extra.pop("project_ids",None),extra.pop("session_ids",None)),
            "database_differences":list(differences(database_expected,database_actual)),
            "file_differences":list(differences(files_expected,files_actual)),**extra}
    private_save(Path(folder)/"state-diff.json",report)
    return report
