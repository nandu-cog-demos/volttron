import os
from types import SimpleNamespace
from unittest import mock

import gevent
import pytest

from volttron.platform import jsonrpc
from volttron.platform.agent.known_identities import AUTH
from volttron.platform.auth.auth_file import AuthFile
from volttron.platform.jsonrpc import RemoteError
from volttron.platform.vip.agent import RPC
from volttron.platform.vip.agent.subsystems.rpc import RPC as RPCSubsystem

_DUMMY_ENTRY = {"credentials": "/never-matches-anything/", "user_id": "rpc_capability_test",
                "comments": "added by test_auth_rpc_capabilities"}

_AUTH_MUTATIONS = [
    ("auth_file.add", (_DUMMY_ENTRY,)),
    ("auth_file.update_by_index", (_DUMMY_ENTRY, 0)),
    ("auth_file.remove_by_credentials", ("/never-matches-anything/",)),
    ("auth_file.remove_by_index", (10000,)),
    ("auth_file.remove_by_indices", ([10000],)),
    ("auth_file.set_roles", ({"admin": ["allow_auth_modifications"]},)),
    ("auth_file.set_groups", ({"admins": ["admin"]},)),
    ("add_rpc_authorizations", ("dynamic_agent", "some_method", [""])),
    ("delete_rpc_authorizations", ("dynamic_agent", "some_method", [""])),
]


@pytest.fixture(scope="module")
def unprivileged_agent(volttron_instance):
    if not volttron_instance.auth_enabled:
        pytest.skip("capabilities are only enforced when auth is enabled")
    agent = volttron_instance.build_agent(identity="unprivileged_auth_caller")
    gevent.sleep(1)
    yield agent
    agent.core.stop()


@pytest.mark.auth
@pytest.mark.parametrize("method, args", _AUTH_MUTATIONS)
def test_auth_mutation_requires_capability(unprivileged_agent, method, args):
    with pytest.raises(RemoteError) as error:
        unprivileged_agent.vip.rpc.call(AUTH, method, *args).get(timeout=10)
    assert "requires capabilities" in error.value.message
    assert "allow_auth_modifications" in error.value.message


@pytest.mark.auth
def test_auth_mutation_allowed_with_capability(volttron_instance):
    if not volttron_instance.auth_enabled:
        pytest.skip("capabilities are only enforced when auth is enabled")
    entry = {"credentials": "/never-matches-admin-test/", "user_id": "rpc_capability_admin_test"}
    admin = volttron_instance.dynamic_agent
    admin.vip.rpc.call(AUTH, "auth_file.add", entry).get(timeout=10)
    auth_file = AuthFile(os.path.join(volttron_instance.volttron_home, "auth.json"))
    assert any(e.user_id == entry["user_id"] for e in auth_file.read_allow_entries())
    admin.vip.rpc.call(AUTH, "auth_file.remove_by_credentials",
                       entry["credentials"]).get(timeout=10)


@pytest.mark.auth
def test_update_id_rpc_authorizations_rejects_other_identity(unprivileged_agent):
    with pytest.raises(RemoteError) as error:
        unprivileged_agent.vip.rpc.call(AUTH, "update_id_rpc_authorizations", "dynamic_agent",
                                        {"injected_method": [""]}).get(timeout=10)
    assert "not authorized" in error.value.message


@pytest.mark.auth
def test_update_id_rpc_authorizations_allows_own_identity(unprivileged_agent):
    result = unprivileged_agent.vip.rpc.call(AUTH, "update_id_rpc_authorizations",
                                             "unprivileged_auth_caller",
                                             {"own_method": ["own_cap"]}).get(timeout=10)
    assert result == {"own_method": ["own_cap"]}


def _rpc_subsystem(capabilities):
    owner = SimpleNamespace(vip=SimpleNamespace(auth=mock.Mock()))
    owner.vip.auth.get_capabilities.return_value = capabilities
    core = mock.MagicMock()
    core.messagebus = "zmq"
    rpc = RPCSubsystem(core, owner, mock.MagicMock())
    rpc.context = SimpleNamespace(vip_message=SimpleNamespace(user="caller"))
    return rpc


@pytest.mark.auth
def test_programmatic_export_enforces_allow_annotation():
    @RPC.allow("needed_cap")
    def guarded():
        return "ran"

    rpc = _rpc_subsystem({})
    rpc.export(guarded, "guarded")
    with pytest.raises(jsonrpc.Error):
        rpc._exports["guarded"]()

    rpc = _rpc_subsystem({"needed_cap": None})
    rpc.export(guarded, "guarded")
    assert rpc._exports["guarded"]() == "ran"
