"""Identity, RBAC and project membership administration."""
from __future__ import annotations
from typing import Any
from fastapi import Depends, Request
from .common import bad, nonempty, page, logged_in, obj_or_404
from .security import hash_password, ROLE_PERMISSIONS, require_permission
from .storage import Store, ident, now


def register(api,store:Store,runtime):
    def admin(request:Request): return require_permission(request,'admin.users')

    @api.get('/api/v1/auth/permissions')
    def permission_catalog(_:Any=Depends(logged_in)):
        return {'roles':{k:sorted(v) for k,v in ROLE_PERMISSIONS.items()}}

    @api.get('/api/v1/auth/users')
    def users(request:Request):
        admin(request)
        return page([{k:v for k,v in u.items() if k!='passwordHash'} for u in store.all('user')])

    @api.post('/api/v1/auth/users',status_code=201)
    def create_user(request:Request,body:dict):
        actor=admin(request)
        username=nonempty(body.get('username'),'username',64)
        if any(u.get('username')==username for u in store.all('user')):bad('Username already exists',409)
        role=body.get('role','viewer')
        if role not in ROLE_PERMISSIONS:bad('Unknown system role')
        password=nonempty(body.get('password'),'password',256)
        if len(password)<12:bad('Password must contain at least 12 characters')
        with store.tx():
            u={'id':ident('user'),'username':username,'displayName':str(body.get('displayName') or username)[:120],
               'role':role,'passwordHash':hash_password(password),'disabled':False,'allProjects':bool(body.get('allProjects',False)),
               'extraPermissions':[],'deniedPermissions':[],'createdAt':now()}
            store.put('user',u)
            store.audit('auth',f'User {username} created by {actor.username}')
            return {k:v for k,v in u.items() if k!='passwordHash'}

    @api.patch('/api/v1/auth/users/{user_id}')
    def update_user(user_id:str,request:Request,body:dict):
        actor=admin(request)
        with store.tx():
            u=obj_or_404(store,'user',user_id)
            if 'role' in body:
                if body['role'] not in ROLE_PERMISSIONS:bad('Unknown system role')
                u['role']=body['role']
            if 'displayName' in body:u['displayName']=str(body['displayName'])[:120]
            if 'disabled' in body:
                if user_id==actor.id and bool(body['disabled']):bad('Cannot disable current administrator',409)
                u['disabled']=bool(body['disabled'])
            if 'allProjects' in body:u['allProjects']=bool(body['allProjects'])
            for field in ('extraPermissions','deniedPermissions'):
                if field in body:
                    if not isinstance(body[field],list) or any(not isinstance(x,str) for x in body[field]):bad('Invalid '+field)
                    u[field]=list(dict.fromkeys(body[field]))[:128]
            if 'password' in body:
                password=nonempty(body['password'],'password',256)
                if len(password)<12:bad('Password must contain at least 12 characters')
                u['passwordHash']=hash_password(password)
            store.put('user',u);store.audit('auth',f'User {u["username"]} updated by {actor.username}')
            return {k:v for k,v in u.items() if k!='passwordHash'}

    @api.get('/api/v1/auth/users/{user_id}/projects')
    def memberships(user_id:str,request:Request):
        admin(request);obj_or_404(store,'user',user_id)
        return page([m for m in store.all('membership') if m.get('userId')==user_id])

    @api.put('/api/v1/auth/users/{user_id}/projects/{project_id}')
    def grant_project(user_id:str,project_id:str,request:Request):
        actor=admin(request);obj_or_404(store,'user',user_id);obj_or_404(store,'project',project_id)
        with store.tx():
            mid=f'{user_id}:{project_id}'
            m={'id':mid,'userId':user_id,'projectId':project_id,'createdAt':now()}
            store.put('membership',m,project_id);store.audit('auth',f'Project access granted by {actor.username}',project_id)
            return m

    @api.delete('/api/v1/auth/users/{user_id}/projects/{project_id}',status_code=204)
    def revoke_project(user_id:str,project_id:str,request:Request):
        actor=admin(request)
        with store.tx():
            store.delete('membership',f'{user_id}:{project_id}');store.audit('auth',f'Project access revoked by {actor.username}',project_id)
        return None
