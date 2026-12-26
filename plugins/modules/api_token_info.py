#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: api_token_info
short_description: Read the personal access tokens of a SolidPing account
version_added: 0.3.0
description:
  - Read the personal access tokens (PATs) of the account that authenticates the module, for the
    organization it connects to, or one of them (by O(uid) or O(name)).
  - The live sessions (refresh tokens) of the caller are excluded; the module asks the server for
    personal access tokens only, and filters out any other type it may still answer.
  - The token values are never returned by the API. They are only shown once, at creation
    (see M(fclairamb.solidping.api_token)).
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.info
options:
  uid:
    description:
      - UID of the token to read. Mutually exclusive with O(name).
    type: str
  name:
    description:
      - Name of the token to read. Mutually exclusive with O(uid).
      - Names need not be unique; a token is identified by its uid.
    type: str
'''

EXAMPLES = r'''
- name: Read all the personal access tokens of the account
  fclairamb.solidping.api_token_info:
  register: tokens

- name: Read one token by name
  fclairamb.solidping.api_token_info:
    name: Acme CI
  register: tokens

- name: Read one token by uid
  fclairamb.solidping.api_token_info:
    uid: 57a510ce-4ef3-4407-897a-f2ef044d0c13
  register: tokens
'''

RETURN = r'''
api_tokens:
  description:
    - The tokens matching the lookup. Without O(uid) or O(name), all of them.
    - Each token carries its C(scopes) (absent on a full-access token), C(createdAt),
      C(lastUsedAt), C(expiresAt) and C(orgSlug), and never carries a value.
  returned: always
  type: list
  elements: dict
  sample:
    - uid: 57a510ce-4ef3-4407-897a-f2ef044d0c13
      name: Acme AI agent
      type: pat
      orgSlug: acme
      createdAt: "2026-12-22T02:42:51.915246Z"
      scopes:
        - mcp:read
        - knowledge:write
'''

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    fail_api,
    find_one,
    solidping_argument_spec,
)


def main():
    argument_spec = dict(
        uid=dict(type='str'),
        name=dict(type='str'),
    )
    argument_spec.update(solidping_argument_spec())
    module = AnsibleModule(argument_spec=argument_spec, mutually_exclusive=[('uid', 'name')],
                           supports_check_mode=True)
    params = module.params
    api = SolidPingAPI(module)

    try:
        # `type=pat` leaves the live sessions (refresh tokens) of the caller out; the type is
        # filtered again client-side, in case the server is older than the query parameter.
        tokens = [t for t in api.list(api.org_path('tokens'), query={'type': 'pat'})
                  if t.get('type', 'pat') == 'pat']
        ref = params['uid'] or params['name']
        if ref:
            token = find_one(tokens, 'uid', params['uid'], 'API tokens') if params['uid'] \
                else find_one(tokens, 'name', params['name'], 'API tokens')
            tokens = [token] if token is not None else []
        module.exit_json(changed=False, api_tokens=tokens)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
