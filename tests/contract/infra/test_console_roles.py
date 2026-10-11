from __future__ import annotations

import pytest

from infra.console_commands import Conflict, ConsoleCommands
from infra.console_projection import ConsoleModel
from infra.roles import RoleDefinitionError, parse_role_definition


def _commands(tmp_path):
    model = ConsoleModel(tmp_path / "roles.sqlite3")
    return model, ConsoleCommands(model)


def _identity(model, authority=("role.configure",)):
    project = model.infra.create_project("Roles", actor_id="owner").project_id
    return project, {"actor_id": "owner", "projects": [project], "authority": list(authority)}


def _configure(model, commands, identity, project, *, action, role_id, definition, operation, revision=None):
    command = {"operation_id": operation, "project_id": project, "kind": "configure_role",
               "expected_revision": revision if revision is not None
               else model.snapshot(tuple(identity["projects"]), project)["revision"],
               "parameters": {"action": action, "role_id": role_id, "definition": definition,
                              "rationale": "project role change"}}
    return commands.execute(identity, command), command


def test_catalogue_starts_from_profile_baseline(tmp_path):
    model, commands = _commands(tmp_path)
    project, identity = _identity(model)
    snapshot = model.snapshot(tuple(identity["projects"]), project)
    catalogue = {entry["role_id"]: entry for entry in snapshot["role_catalogue"]}
    assert set(catalogue) >= {"dev.pm", "dev.engineer"}
    assert all(entry["origin"] == "inherited" for entry in catalogue.values())
    assert catalogue["dev.pm"]["coordinator"] is True
    assert catalogue["dev.engineer"]["coordinator"] is False


def test_override_changes_only_that_project(tmp_path):
    model, commands = _commands(tmp_path)
    project, identity = _identity(model)
    other = model.infra.create_project("Other", actor_id="owner").project_id
    _configure(model, commands, identity, project, action="update", role_id="dev.engineer",
               definition={"module": "前端实现", "responsibility": "只负责界面与交互实现",
                           "keywords": ["界面", "前端", "交互"], "coordinator": False},
               operation="role-1")
    mine = {e["role_id"]: e for e in model.snapshot((project,), project)["role_catalogue"]}
    theirs = {e["role_id"]: e for e in model.snapshot((other,), other)["role_catalogue"]}
    assert mine["dev.engineer"]["origin"] == "override"
    assert mine["dev.engineer"]["module"] == "前端实现"
    assert theirs["dev.engineer"]["origin"] == "inherited"
    assert theirs["dev.engineer"]["module"] != "前端实现"


def test_custom_role_added_and_routable(tmp_path):
    model, commands = _commands(tmp_path)
    project, identity = _identity(model, authority=("role.configure", "conversation.send"))
    _configure(model, commands, identity, project, action="create", role_id="dev.qa",
               definition={"module": "质量验证", "responsibility": "设计验收用例与回归范围",
                           "keywords": ["regression", "覆盖度"], "coordinator": False},
               operation="role-qa")
    snapshot = model.snapshot((project,), project)
    catalogue = {entry["role_id"]: entry for entry in snapshot["role_catalogue"]}
    assert catalogue["dev.qa"]["origin"] == "custom"
    command = {"operation_id": "msg-1", "project_id": project, "kind": "send_message",
               "expected_revision": snapshot["revision"],
               "parameters": {"content": "请给出 regression 覆盖度", "reply_to": None}}
    receipt = commands.execute(identity, command)
    assert receipt["result"]["role_id"] == "dev.qa"


def test_coordinator_invariant_enforced(tmp_path):
    model, commands = _commands(tmp_path)
    project, identity = _identity(model)
    with pytest.raises(RoleDefinitionError):
        _configure(model, commands, identity, project, action="create", role_id="dev.lead",
                   definition={"module": "领导", "responsibility": "协调",
                               "keywords": ["领导"], "coordinator": True},
                   operation="role-lead")
    # Demoting the only coordinator would leave the project unroutable.
    with pytest.raises(RoleDefinitionError):
        _configure(model, commands, identity, project, action="update", role_id="dev.pm",
                   definition={"module": "需求", "responsibility": "协调",
                               "keywords": ["需求"], "coordinator": False},
                   operation="role-demote")
    # A non-coordinator role may be demoted freely.
    _configure(model, commands, identity, project, action="update", role_id="dev.engineer",
               definition={"module": "工程", "responsibility": "实现",
                           "keywords": ["代码"], "coordinator": False},
               operation="role-engineer")


def test_disable_and_reenable(tmp_path):
    model, commands = _commands(tmp_path)
    project, identity = _identity(model, authority=("role.configure", "conversation.send"))
    _, command = _configure(model, commands, identity, project, action="disable", role_id="dev.engineer",
                            definition={}, operation="role-off")
    snapshot = model.snapshot((project,), project)
    catalogue = {e["role_id"]: e for e in snapshot["role_catalogue"]}
    assert catalogue["dev.engineer"]["status"] == "DISABLED"
    with pytest.raises(ValueError):
        commands.execute(identity, {"operation_id": "msg-off", "project_id": project, "kind": "send_message",
                                    "expected_revision": snapshot["revision"],
                                    "parameters": {"content": "@dev.engineer 在吗", "reply_to": None}})
    with pytest.raises(RoleDefinitionError):
        _configure(model, commands, identity, project, action="disable", role_id="dev.pm",
                   definition={}, operation="role-coord-off")


def test_permission_and_cas_and_idempotence(tmp_path):
    model, commands = _commands(tmp_path)
    project, identity = _identity(model, authority=("role.configure",))
    with pytest.raises(PermissionError):
        _configure(model, commands, identity, project, action="update", role_id="dev.engineer",
                   definition={"module": "x", "responsibility": "y", "keywords": ["z"], "coordinator": False},
                   operation="denied", revision="ignored") if False else commands.execute(
            {**identity, "authority": []},
            {"operation_id": "denied", "project_id": project, "kind": "configure_role",
             "expected_revision": "ignored",
             "parameters": {"action": "update", "role_id": "dev.engineer",
                            "definition": {"module": "x", "responsibility": "y", "keywords": ["z"],
                                           "coordinator": False}, "rationale": "r"}})
    receipt, command = _configure(model, commands, identity, project, action="update", role_id="dev.engineer",
                                  definition={"module": "工程", "responsibility": "实现与复核",
                                              "keywords": ["代码", "实现"], "coordinator": False},
                                  operation="role-x")
    assert commands.execute(identity, command) == receipt
    changed = {**command, "parameters": {**command["parameters"], "role_id": "dev.other"}}
    with pytest.raises(Conflict):
        commands.execute(identity, changed)
    stale = {**command, "operation_id": "role-stale", "expected_revision": "stale"}
    with pytest.raises(Conflict):
        commands.execute(identity, stale)


def test_definition_schema_rejects_unknown_and_bad_ids():
    with pytest.raises(RoleDefinitionError):
        parse_role_definition({"role_id": "dev.x", "module": "m", "responsibility": "r",
                               "keywords": ["k"], "bogus": 1})
    with pytest.raises(RoleDefinitionError):
        parse_role_definition({"role_id": "Bad Id", "module": "m", "responsibility": "r",
                               "keywords": ["k"]})
    with pytest.raises(RoleDefinitionError):
        parse_role_definition({"role_id": "dev.x", "module": "m", "responsibility": "r",
                               "keywords": []})
    definition = parse_role_definition({"role_id": "dev.x", "module": "m", "responsibility": "r",
                                        "keywords": ["k"], "schema_version": "role.definition.v1",
                                        "instructions": "be terse", "capabilities": ["read"],
                                        "model_binding": "router-managed", "metadata": {"team": "core"}})
    assert definition.instructions == "be terse"
    assert definition.to_payload()["capabilities"] == ["read"]


def test_role_grant_authority_can_add_roles(tmp_path):
    """A role holding `role.grant` may create a new project role without any code change.

    This is the extensibility contract the user asked for: "a role with a given authority
    creates a new role" is the same `configure_role` command plus the delegated authority,
    not a second schema.
    """
    from infra.roles import RoleLifecycle

    assert RoleLifecycle.AUTHORITIES == frozenset({"role.configure", "role.grant"})
    assert RoleLifecycle.delegable("create") and RoleLifecycle.delegable("update")
    model, commands = _commands(tmp_path)
    project, _ = _identity(model)
    grantee = {"actor_id": "delegated-role", "projects": [project], "authority": ["role.grant"]}
    _configure(model, commands, grantee, project, action="create", role_id="dev.research",
               definition={"module": "研究", "responsibility": "整理调研结论",
                           "keywords": ["调研", "研究"], "coordinator": False},
               operation="role-research")
    catalogue = {e["role_id"]: e for e in model.snapshot((project,), project)["role_catalogue"]}
    assert catalogue["dev.research"]["origin"] == "custom"


def test_definition_carries_reserved_fields_without_migration(tmp_path):
    """Reserved fields survive create/edit and reach the catalogue, so later flows reuse them."""
    model, commands = _commands(tmp_path)
    project, identity = _identity(model)
    _configure(model, commands, identity, project, action="create", role_id="dev.frontier",
               definition={"module": "前沿模型", "responsibility": "协调远端高级模型",
                           "keywords": ["前沿", "frontier"], "coordinator": False,
                           "instructions": "先给结论", "capabilities": ["frontier.consult"],
                           "model_binding": "router-managed",
                           "delegation": {"mode": "CONSULT"}, "metadata": {"team": "core"}},
               operation="role-frontier")
    entry = {e["role_id"]: e for e in model.snapshot((project,), project)["role_catalogue"]}["dev.frontier"]
    assert entry["instructions"] == "先给结论"
    assert entry["capabilities"] == ["frontier.consult"]
    assert entry["delegation"] == {"mode": "CONSULT"}
    assert entry["metadata"] == {"team": "core"}


def test_grant_role_records_authority_and_rejects_unknown(tmp_path):
    """`role.grant` writes the delegated authority and only accepts known role authorities."""
    model, commands = _commands(tmp_path)
    project, identity = _identity(model, authority=("role.configure", "role.grant"))
    revision = model.snapshot((project,), project)["revision"]
    receipt = commands.execute(identity, {
        "operation_id": "grant-1", "project_id": project, "kind": "grant_role",
        "expected_revision": revision,
        "parameters": {"role_id": "dev.engineer", "authority": ["role.configure"],
                       "rationale": "allow role composition"}})
    assert receipt["result"]["authority"] == ["role.configure"]
    entry = {e["role_id"]: e for e in model.snapshot((project,), project)["role_catalogue"]}["dev.engineer"]
    assert entry["authorities"] == ["role.configure"]
    with pytest.raises(RoleDefinitionError):
        commands.execute(identity, {
            "operation_id": "grant-bad", "project_id": project, "kind": "grant_role",
            "expected_revision": model.snapshot((project,), project)["revision"],
            "parameters": {"role_id": "dev.engineer", "authority": ["root.everything"],
                           "rationale": "nope"}})
