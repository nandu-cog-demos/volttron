import sys
import types


stubbed_modules = set()
for name in (
    "dnp3_python",
    "dnp3_python.dnp3station",
    "dnp3_python.dnp3station.outstation_new",
    "pydnp3",
):
    if name not in sys.modules:
        try:
            __import__(name)
        except ImportError:
            sys.modules[name] = types.ModuleType(name)
            stubbed_modules.add(name)

if "dnp3_python.dnp3station.outstation_new" in stubbed_modules:
    sys.modules["dnp3_python.dnp3station.outstation_new"].MyOutStationNew = object

if "pydnp3" in stubbed_modules:
    class Analog:
        def __init__(self, value):
            self.value = value

    class AnalogOutputStatus:
        def __init__(self, value):
            self.value = value

    class Binary:
        def __init__(self, value):
            self.value = value

    class BinaryOutputStatus:
        def __init__(self, value):
            self.value = value

    sys.modules["pydnp3"].opendnp3 = types.SimpleNamespace(
        Analog=Analog,
        AnalogOutputStatus=AnalogOutputStatus,
        Binary=Binary,
        BinaryOutputStatus=BinaryOutputStatus,
    )

import pytest

from services.core.DNP3OutstationAgent.dnp3_outstation_agent.agent import (
    DNP3_OUTSTATION_CAPABILITY,
    Dnp3Agent,
)
from volttron.platform.vip.agent.decorators import annotations


class FakeApp:
    def __init__(self):
        self.db_handler = types.SimpleNamespace(
            db={
                "Analog": {str(index): None for index in range(10)},
                "AnalogOutputStatus": {str(index): None for index in range(10)},
                "Binary": {str(index): None for index in range(10)},
                "BinaryOutputStatus": {str(index): None for index in range(10)},
            }
        )
        self.calls = []

    def apply_update(self, point, index):
        self.calls.append((point, index))
        groups = {
            "Analog": "Analog",
            "AnalogOutputStatus": "AnalogOutputStatus",
            "Binary": "Binary",
            "BinaryOutputStatus": "BinaryOutputStatus",
        }
        group = groups[type(point).__name__]
        self.db_handler.db[group][str(index)] = point.value


@pytest.fixture
def fake_self():
    fake = types.SimpleNamespace(outstation_application=FakeApp())
    fake._validate_point_index = types.MethodType(Dnp3Agent._validate_point_index, fake)
    return fake


def test_guarded_rpcs_require_capability():
    guarded_methods = (
        "reset_outstation",
        "display_outstation_db",
        "get_outstation_config",
        "apply_update_analog_input",
        "apply_update_analog_output",
        "apply_update_binary_input",
        "apply_update_binary_output",
        "update_outstation",
    )
    for name in guarded_methods:
        assert DNP3_OUTSTATION_CAPABILITY in annotations(
            getattr(Dnp3Agent, name), set, "rpc.allow_capabilities"
        )


def test_unguarded_rpcs():
    for name in ("rpc_dummy", "is_outstation_connected"):
        assert not annotations(
            getattr(Dnp3Agent, name), set, "rpc.allow_capabilities"
        )


@pytest.mark.parametrize(
    "method_name, group, value",
    [
        ("apply_update_analog_input", "Analog", 1.0),
        ("apply_update_analog_output", "AnalogOutputStatus", 1.0),
        ("apply_update_binary_input", "Binary", True),
        ("apply_update_binary_output", "BinaryOutputStatus", True),
    ],
)
def test_apply_update_validates_point_index(method_name, group, value, fake_self):
    method = getattr(Dnp3Agent, method_name)
    for index in (-1, 10, 3.5, True, "0"):
        with pytest.raises((IndexError, TypeError)):
            method(fake_self, value, index)
        assert fake_self.outstation_application.calls == []

    assert method(fake_self, value, 0) == fake_self.outstation_application.db_handler.db
    assert method(fake_self, value, 9) == fake_self.outstation_application.db_handler.db
    assert [index for _, index in fake_self.outstation_application.calls] == [0, 9]
    assert fake_self.outstation_application.db_handler.db[group]["0"] == value
    assert fake_self.outstation_application.db_handler.db[group]["9"] == value


@pytest.mark.parametrize(
    "method_name, value",
    [
        ("apply_update_analog_input", "1.0"),
        ("apply_update_binary_input", 1),
    ],
)
def test_apply_update_validates_value_type(method_name, value, fake_self):
    with pytest.raises(TypeError):
        getattr(Dnp3Agent, method_name)(fake_self, value, 0)
    assert fake_self.outstation_application.calls == []
