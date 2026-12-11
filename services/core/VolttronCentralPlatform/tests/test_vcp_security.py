import inspect
import os
from types import SimpleNamespace
from unittest import mock

import pytest

from volttron.platform.vip.agent.decorators import annotations
import vcplatform.agent as vcp_agent
from vcplatform.agent import VolttronCentralPlatform
from vcplatform.vcconnection import VCConnection

VC_CAPABILITY = "manage_vc_platform"

_WHEEL = "data:application/octet-stream;base64,aGVsbG8="


def _exported_methods():
    return {name: member for name, member in inspect.getmembers(VCConnection, inspect.isfunction)
            if annotations(member, set, "rpc.exports")}


@pytest.mark.vcp
def test_every_vcconnection_export_requires_vc_capability():
    exported = _exported_methods()
    assert "route_to_agent_method" in exported
    for name, member in exported.items():
        assert VC_CAPABILITY in annotations(member, set, "rpc.allow_capabilities"), name


@pytest.mark.vcp
def test_generic_call_proxy_is_not_exported():
    assert "call" not in _exported_methods()


@pytest.fixture
def install_env(tmp_path, monkeypatch):
    install_tmp = tmp_path / "install"
    install_tmp.mkdir()
    monkeypatch.setattr(vcp_agent.tempfile, "mkdtemp", lambda: str(install_tmp))
    monkeypatch.setattr(vcp_agent.shutil, "rmtree", lambda *args, **kwargs: None)
    installer = mock.Mock(return_value="new-uuid")
    monkeypatch.setattr(vcp_agent, "install_agent_local", installer)
    return tmp_path, install_tmp, installer


@pytest.mark.vcp
@pytest.mark.parametrize("file_name", ["../escaped.whl", "../../escaped.whl", "sub/../../escaped.whl",
                                       "..", "a\\..\\escaped.whl"])
def test_install_agent_rejects_path_traversal(install_env, file_name):
    tmp_path, install_tmp, installer = install_env
    fake_vcp = SimpleNamespace(_vc_connection=None)

    result = VolttronCentralPlatform._install_agent(fake_vcp, {"file_name": file_name, "file": _WHEEL})

    assert "error" in result
    assert not (tmp_path / "escaped.whl").exists()
    assert not installer.called


@pytest.mark.vcp
def test_install_agent_rejects_absolute_path(install_env):
    tmp_path, install_tmp, installer = install_env
    target = tmp_path / "absolute.whl"
    fake_vcp = SimpleNamespace(_vc_connection=None)

    result = VolttronCentralPlatform._install_agent(fake_vcp, {"file_name": str(target), "file": _WHEEL})

    assert "error" in result
    assert not target.exists()
    assert not installer.called


@pytest.mark.vcp
def test_install_agent_writes_valid_wheel_inside_tmpdir(install_env):
    tmp_path, install_tmp, installer = install_env
    fake_vcp = SimpleNamespace(_vc_connection=None)

    result = VolttronCentralPlatform._install_agent(fake_vcp, {"file_name": "listener-0.1-py3-none-any.whl",
                                                               "file": _WHEEL})

    assert result == {"uuid": "new-uuid"}
    install_path = installer.call_args[0][0].install_path
    assert os.path.dirname(install_path) == os.path.realpath(install_tmp)
    with open(install_path, "rb") as f:
        assert f.read() == b"hello"
