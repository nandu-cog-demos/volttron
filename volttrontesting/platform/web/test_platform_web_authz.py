# -*- coding: utf-8 -*- {{{
# ===----------------------------------------------------------------------===
#
#                 Component of Eclipse VOLTTRON
#
# ===----------------------------------------------------------------------===
#
# Copyright 2023 Battelle Memorial Institute
#
# Licensed under the Apache License, Version 2.0 (the "License"); you may not
# use this file except in compliance with the License. You may obtain a copy
# of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS, WITHOUT
# WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the
# License for the specific language governing permissions and limitations
# under the License.
#
# ===----------------------------------------------------------------------===
# }}}

import jwt
import pytest
from mock import MagicMock

from volttron.platform import jsonapi
from volttron.platform.agent.known_identities import AUTH
from volttron.platform.jsonrpc import UNAUTHORIZED
from volttron.platform.web import NotAuthorized
from volttron.platform.web.platform_web_service import PlatformWebService

VC_PUBLIC_KEY = 'A' * 43


def _build_service(claims=None, claims_error=None):
    service = PlatformWebService.__new__(PlatformWebService)
    service.get_user_claims = MagicMock(return_value=claims, side_effect=claims_error)
    service.vip = MagicMock()
    service.vip.rpc.return_value.get.return_value = 'dispatched'
    return service


ADMIN = {'grant_type': 'access_token', 'groups': ['admin']}
REJECTED_CALLERS = [
    pytest.param(dict(claims_error=NotAuthorized()), '401', id='invalid-token'),
    pytest.param(dict(claims_error=jwt.ExpiredSignatureError()), '401', id='expired-token'),
    pytest.param(dict(claims={}), '401', id='refresh-token'),
    pytest.param(dict(claims={'grant_type': 'access_token', 'groups': ['vui']}), '403', id='non-admin'),
]


def _post_gs(service, peer='control', method='stop_agent'):
    request = {'jsonrpc': '2.0', 'id': peer, 'method': method,
               'params': {'uuid': 'some-agent', 'authentication': 'token'}}
    response = service.jsonrpc({'REQUEST_METHOD': 'POST'}, jsonapi.dumps(request))
    return jsonapi.loads(response.response[0])


@pytest.mark.web
@pytest.mark.parametrize('caller, _status', REJECTED_CALLERS)
def test_jsonrpc_rejects_non_admin_callers(caller, _status):
    service = _build_service(**caller)

    result = _post_gs(service)

    assert result['error']['code'] == UNAUTHORIZED
    service.vip.rpc.assert_not_called()


@pytest.mark.web
def test_jsonrpc_dispatches_for_admin():
    service = _build_service(claims=ADMIN)

    result = _post_gs(service)

    assert result['result'] == 'dispatched'
    service.vip.rpc.assert_called_once_with('control', 'stop_agent', uuid='some-agent')


def _post_allow(service, env):
    request = {'jsonrpc': '2.0', 'id': 1, 'method': 'allowvc', 'params': {'vcpublickey': VC_PUBLIC_KEY}}
    start_response = MagicMock()
    body = service._allow(env, start_response, jsonapi.dumps(request))
    return start_response.call_args[0][0], body


@pytest.mark.web
def test_discovery_allow_rejects_missing_token():
    service = _build_service(claims=ADMIN)

    status, _ = _post_allow(service, {})

    assert status.startswith('401')
    service.vip.rpc.call.assert_not_called()


@pytest.mark.web
@pytest.mark.parametrize('caller, expected_status', REJECTED_CALLERS)
def test_discovery_allow_rejects_non_admin_callers(caller, expected_status):
    service = _build_service(**caller)

    status, _ = _post_allow(service, {'HTTP_AUTHORIZATION': 'Bearer token'})

    assert status.startswith(expected_status)
    service.vip.rpc.call.assert_not_called()


@pytest.mark.web
def test_discovery_allow_adds_vc_key_for_admin():
    service = _build_service(claims=ADMIN)

    status, body = _post_allow(service, {'HTTP_AUTHORIZATION': 'Bearer token'})

    assert status.startswith('200')
    assert jsonapi.loads(body[0])['result'] == 'Added'
    service.get_user_claims.assert_called_once_with('token')
    assert service.vip.rpc.call.call_args[0][:2] == (AUTH, 'auth_file.add')
