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

import pytest
from mock import MagicMock

from volttron.platform import jsonapi
from volttron.platform.agent.known_identities import VOLTTRON_CENTRAL
from volttron.platform.jsonrpc import METHOD_NOT_FOUND, UNAUTHORIZED
from volttron.platform.web.platform_web_service import PlatformWebService


def _build_service(claims):
    """ Build a PlatformWebService with the bus and the token claims mocked out.
    """
    service = PlatformWebService.__new__(PlatformWebService)
    service.get_user_claims = MagicMock(return_value=claims)
    service.vip = MagicMock()
    service.vip.rpc.return_value.get.return_value = 'dispatched'
    return service


def _post(service, peer, method, params=None):
    request = {'jsonrpc': '2.0', 'id': peer, 'method': method,
               'params': dict(params or {}, authentication='a-valid-token')}
    response = service.jsonrpc({'REQUEST_METHOD': 'POST'}, jsonapi.dumps(request))
    return jsonapi.loads(response.response[0])


@pytest.mark.web
def test_jsonrpc_rejects_non_admin_user():
    service = _build_service({'grant_type': 'access_token', 'groups': ['read-only']})

    result = _post(service, 'platform.actuator', 'set_point',
                   {'topic': 'campus/building/device/point', 'value': 1337})

    assert result['error']['code'] == UNAUTHORIZED
    service.vip.rpc.assert_not_called()


@pytest.mark.web
def test_jsonrpc_rejects_refresh_token_claims():
    # get_user_claims returns an empty claim set for anything but an access token.
    service = _build_service({})

    result = _post(service, VOLTTRON_CENTRAL, 'is_registered')

    assert result['error']['code'] == UNAUTHORIZED
    service.vip.rpc.assert_not_called()


@pytest.mark.web
@pytest.mark.parametrize('peer, method, params', [
    ('platform.actuator', 'set_point', {'topic': 'campus/building/device/point', 'value': 1337}),
    ('platform_web', 'register_path_route', {'regex': '', 'root_dir': '/'}),
    (VOLTTRON_CENTRAL, 'not_an_allowed_method', None),
])
def test_jsonrpc_rejects_peer_methods_not_allow_listed(peer, method, params):
    service = _build_service({'grant_type': 'access_token', 'groups': ['admin']})

    result = _post(service, peer, method, params)

    assert result['error']['code'] == METHOD_NOT_FOUND
    service.vip.rpc.assert_not_called()


@pytest.mark.web
def test_jsonrpc_dispatches_allow_listed_peer_method_for_admin():
    service = _build_service({'grant_type': 'access_token', 'groups': ['admin']})

    result = _post(service, VOLTTRON_CENTRAL, 'is_registered', {'address': 'tcp://127.0.0.1:22916'})

    assert result['result'] == 'dispatched'
    service.vip.rpc.assert_called_once_with(VOLTTRON_CENTRAL, 'is_registered',
                                            address='tcp://127.0.0.1:22916')
