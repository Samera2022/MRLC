# Phase 8 API additions

## Identity/RBAC
- `GET /api/v1/auth/permissions`
- `GET/POST /api/v1/auth/users`
- `PATCH /api/v1/auth/users/{userId}`
- `GET /api/v1/auth/users/{userId}/projects`
- `PUT/DELETE /api/v1/auth/users/{userId}/projects/{projectId}`

Login accepts `{ "username": "owner", "password": "..." }`; username remains optional for backward compatibility.

## Runtime recovery
- `POST /api/v1/runtime/jobs/{jobId}/cancel`
- `POST /api/v1/runtime/jobs/{jobId}/retry`
- `GET /api/v1/runtime/jobs/{jobId}/context`

Retry reuses the persisted logical ContextSnapshot. It does not claim to restore a provider KV checkpoint.

## Audit / telemetry
- `GET /api/v1/system/audit/verify`
- `GET /api/v1/system/host-metrics`
- `POST /api/v1/system/logs/export` accepts `format=audit_bundle`.

## Coordination/reporting
- `GET /api/v1/projects/{projectId}/coordination`
- `POST /api/v1/projects/{projectId}/reports`

## Typed approval effect
`POST /api/v1/approvals` may include:

```json
{
  "effect": {
    "kind": "grant_role_permission | archive_role | set_project_budget | update_project_setting",
    "payload": {}
  }
}
```

The effect runs in the same SQLite transaction as an approve/reduce-scope decision.
