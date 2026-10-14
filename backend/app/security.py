"""Server-side authentication and RBAC.

The browser never decides whether an action is authorized. Sessions carry only a signed
subject id; roles, permissions and project memberships are reloaded from SQLite on every
request so revocation takes effect immediately.
"""
from __future__ import annotations
import base64, hashlib, hmac, json, os, secrets, time
from dataclasses import dataclass
from fastapi import HTTPException, Request, Response

COOKIE='mrlc_session'
TTL=12*3600
PBKDF2_ROUNDS=310_000

ROLE_PERMISSIONS={
    'administrator': {'*','admin.users'},
    'operator': {
        'projects.read','projects.write','tasks.read','tasks.write','tasks.execute',
        'workspace.read','workspace.write','artifacts.read','artifacts.write',
        'approvals.read','approvals.decide','runtime.read','runtime.control',
        'roles.read','agents.read','agents.control','system.read','logs.read','settings.write'
    },
    'reviewer': {'projects.read','tasks.read','workspace.read','artifacts.read','approvals.read','approvals.decide','logs.read'},
    'viewer': {'projects.read','tasks.read','workspace.read','artifacts.read','approvals.read','runtime.read','roles.read','agents.read','system.read','logs.read'},
}

@dataclass(frozen=True)
class Principal:
    id:str
    username:str
    role:str
    permissions:frozenset[str]
    project_ids:frozenset[str]|None
    auth_type:str='session'

    def allows(self, permission:str, project_id:str|None=None) -> bool:
        if '*' not in self.permissions and permission not in self.permissions:
            return False
        return self.project_ids is None or project_id is None or project_id in self.project_ids


def _secret(request:Request): return request.app.state.secret.encode()

def _signed(request:Request,payload:dict):
    encoded=base64.urlsafe_b64encode(json.dumps(payload,separators=(',',':')).encode()).decode().rstrip('=')
    mac=hmac.new(_secret(request),encoded.encode(),hashlib.sha256).hexdigest()
    return encoded+'.'+mac

def sign(request:Request,sub:str):
    return _signed(request,{'sub':sub,'exp':int(time.time())+TTL,'nonce':secrets.token_hex(8)})

def verify_token(request:Request,token:str):
    try:
        payload,mac=token.rsplit('.',1)
        good=hmac.new(_secret(request),payload.encode(),hashlib.sha256).hexdigest()
        if not hmac.compare_digest(mac,good): return None
        parsed=json.loads(base64.urlsafe_b64decode(payload+'='*(-len(payload)%4)))
        return parsed if parsed.get('exp',0)>time.time() else None
    except (ValueError,TypeError,KeyError,json.JSONDecodeError): return None

def hash_password(password:str,salt:str|None=None):
    salt=salt or secrets.token_hex(16)
    digest=hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),PBKDF2_ROUNDS).hex()
    return f'pbkdf2_sha256${PBKDF2_ROUNDS}${salt}${digest}'

def verify_password(password:str,encoded:str):
    try:
        algo,rounds,salt,digest=encoded.split('$',3)
        if algo!='pbkdf2_sha256': return False
        candidate=hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),int(rounds)).hex()
        return hmac.compare_digest(candidate,digest)
    except Exception:return False

def _principal_from_user(request:Request,user:dict,auth_type='session'):
    if user.get('disabled'): raise HTTPException(403,'Account disabled')
    role=user.get('role','viewer')
    perms=set(ROLE_PERMISSIONS.get(role,set()))|set(user.get('extraPermissions',[]))
    denied=set(user.get('deniedPermissions',[])); perms-=denied
    memberships=request.app.state.store.all('membership')
    scoped={m['projectId'] for m in memberships if m.get('userId')==user['id']}
    project_ids=None if role=='administrator' or user.get('allProjects') else frozenset(scoped)
    return Principal(user['id'],user['username'],role,frozenset(perms),project_ids,auth_type)

def current_principal(request:Request):
    authorization=request.headers.get('authorization','')
    service_token=request.app.state.service_token
    if service_token and authorization.startswith('Bearer ') and hmac.compare_digest(authorization[7:],service_token):
        return Principal('service','service','administrator',frozenset({'*'}),None,'service')
    token=request.cookies.get(COOKIE,'')
    parsed=verify_token(request,token) if token else None
    if not parsed: raise HTTPException(401,'Authentication required')
    user=request.app.state.store.obj('user',parsed.get('sub',''))
    if not user: raise HTTPException(401,'Session subject no longer exists')
    return _principal_from_user(request,user)

def require_owner(request:Request):
    return current_principal(request)

def require_permission(request:Request,permission:str,project_id:str|None=None):
    principal=current_principal(request)
    if not principal.allows(permission,project_id): raise HTTPException(403,f'Missing permission: {permission}')
    return principal

def login(request:Request,response:Response,password:str,username:str='owner'):
    users=[u for u in request.app.state.store.all('user') if u.get('username')==username]
    if not users or not verify_password(password,users[0].get('passwordHash','')):
        raise HTTPException(401,'Invalid credentials')
    user=users[0]
    if user.get('disabled'): raise HTTPException(403,'Account disabled')
    secure=request.url.scheme=='https' or os.getenv('MRLC_SECURE_COOKIE','0')=='1'
    response.set_cookie(COOKIE,sign(request,user['id']),httponly=True,secure=secure,samesite='strict',max_age=TTL,path='/')
    return _principal_from_user(request,user)

READ_PERMISSIONS={
    'projects':'projects.read','tasks':'tasks.read','channels':'workspace.read','artifacts':'artifacts.read',
    'approvals':'approvals.read','runtime':'runtime.read','roles':'roles.read','agents':'agents.read','system':'system.read','logs':'logs.read','settings':'system.read'
}
WRITE_PERMISSIONS={
    'projects':'projects.write','tasks':'tasks.write','channels':'workspace.write','artifacts':'artifacts.write',
    'approvals':'approvals.decide','runtime':'runtime.control','roles':'projects.write','agents':'agents.control','system':'settings.write','logs':'settings.write','settings':'settings.write'
}

def permission_for_request(method:str,path:str):
    if path.startswith('/api/v1/auth/users'): return 'admin.users'
    if path.startswith('/api/v1/auth/') or path=='/api/v1/capabilities': return None
    parts=[p for p in path.removeprefix('/api/v1/').split('/') if p]
    root=parts[0] if parts else ''
    if root=='projects' and len(parts)>=3 and parts[2] in ('agents','tasks','channels','artifacts'):
        root=parts[2]
    if root=='tasks' and parts[-1:] == ['dispatch']: return 'tasks.execute'
    if root=='channels' and parts[-1:] == ['respond']: return 'tasks.execute'
    table=READ_PERMISSIONS if method in ('GET','HEAD','OPTIONS') else WRITE_PERMISSIONS
    return table.get(root)

def resolve_project_scope(store,path:str):
    parts=[p for p in path.removeprefix('/api/v1/').split('/') if p]
    if not parts:return None
    root=parts[0]; oid=parts[1] if len(parts)>1 else None
    if root=='projects' and oid and not oid in ('schedule',): return oid
    kind_map={'tasks':'task','channels':'channel','artifacts':'artifact','approvals':'approval','agents':'agent'}
    if root in kind_map and oid:
        obj=store.obj(kind_map[root],oid)
        if obj:return obj.get('projectId') or obj.get('project_id') or obj.get('project')
    if root=='runtime' and len(parts)>=3 and parts[1]=='slots':
        row=store.execute("SELECT project_id FROM objects WHERE kind='slot' AND id=?",(parts[2],)).fetchone()
        return row['project_id'] if row else None
    return None
