#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: api_token
short_description: Manage a SolidPing personal access token
version_added: 0.3.0
description:
  - Create or revoke a personal access token (PAT) of the account that authenticates the module,
    for the organization it connects to. The API lists the caller's own tokens only; the module
    manages one token of the identity the O(token) option authenticates with.
  - The token value (C(pat_...)) authenticates the SolidPing REST API (and the MCP endpoint, when
    scoped) like the password of its owner, minus the role; a scoped token reaches only its scopes.
  - The token value is shown **once**, at creation; it is never read back from the server, so the
    C(token) key of RV(api_token) is empty on every other run. Capture the create output into a
    secret store, and run the task with C(no_log=true) so the secret does not land in the logs.
  - The API has no update endpoint; changing O(name), O(expires_at) or O(scopes) replaces the
    token (the old one is revoked, a new value is minted).
  - Names need not be unique; when O(name) matches several tokens, pass O(uid) to pick one.
  - The live sessions (refresh tokens) of the caller are ignored, never managed nor revoked.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  state:
    description:
      - V(present) creates or replaces the token, V(absent) revokes it.
    type: str
    choices: [present, absent]
    default: present
  uid:
    description:
      - UID of an existing token. Takes precedence over O(name) to find the token.
    type: str
  name:
    description:
      - Display name of the token. Required to create a token.
      - Changing it replaces the token (the API has no update endpoint).
    type: str
  scopes:
    description:
      - Scopes the token is restricted to, among V(mcp), V(mcp:read), V(evidence:read) and
        V(knowledge:write). At creation, omitting the option (or setting an empty list) mints a
        full-access token, i.e. it inherits the role of its owner.
      - On an existing token, omitting the option leaves its scopes untouched; pass an explicit
        empty list (V([])) to widen it to full access.
      - V(evidence:read) stands alone, and V(knowledge:write) goes with V(mcp:read) only; any
        other combination is refused by the server.
      - Changing it replaces the token.
    type: list
    elements: str
  expires_at:
    description:
      - Expiry of the token, as an RFC 3339 timestamp. The server accepts any date, in the past
        included — an expired token stops authenticating. When the token itself authenticates the
        module, a new token may not outlive it.
      - On an existing token, omitting the option leaves its expiry untouched; pass an empty
        string (V("")) to remove the expiry.
      - Changing it replaces the token.
    type: str
'''

EXAMPLES = r'''
- name: Create a personal access token
  fclairamb.solidping.api_token:
    name: Acme CI
  register: token
  no_log: true

- name: Store the value shown once at creation
  ansible.builtin.set_fact:
    ci_token: "{{ token.api_token.token }}"

- name: Create a scoped token (reaches the MCP endpoint, read-only, and knowledge writes)
  fclairamb.solidping.api_token:
    name: Acme AI agent (read-only MCP)
    scopes: [mcp:read, knowledge:write]
  register: token
  no_log: true

- name: Give a token an expiry, e.g. for a one-off integration
  fclairamb.solidping.api_token:
    name: Acme evidence collector
    scopes: [evidence:read]
    expires_at: "2027-12-31T23:59:59Z"
  register: token
  no_log: true

- name: Revoke a token
  fclairamb.solidping.api_token:
    name: Acme CI
    state: absent
'''

RETURN = r'''
api_token:
  description:
    - The token as the server returns it, without its computed fields.
    - The C(token) key is only set when the server returns the value, that is at creation and on
      replacement; it is C(null) otherwise. In check mode it is C(null) too, since nothing is
      minted.
    - Empty when O(state=absent).
  returned: always
  type: dict
  sample:
    uid: 57a510ce-4ef3-4407-897a-f2ef044d0c13
    token: pat_a0d201f8bea3d0891dea219a78d6c7ea9bdeceb50b47250d
    name: Acme AI agent
    createdAt: "2026-12-22T02:42:51.915246226Z"
'''

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    diff_of,
    fail_api,
    find_one,
    same_set,
    same_timestamp,
    same_value,
    solidping_argument_spec,
)


def main():
    argument_spec = dict(
        state=dict(type='str', default='present', choices=['present', 'absent']),
        uid=dict(type='str'),
        name=dict(type='str'),
        scopes=dict(type='list', elements='str'),
        expires_at=dict(type='str'),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(
        argument_spec=argument_spec,
        required_one_of=[('uid', 'name')],
        supports_check_mode=True,
    )
    params = module.params
    api = SolidPingAPI(module)

    try:
        # `type=pat` leaves the live sessions (refresh tokens) of the caller out; the type is
        # filtered again client-side, in case the server is older than the query parameter.
        tokens = [t for t in api.list(api.org_path('tokens'), query={'type': 'pat'})
                  if t.get('type') == 'pat']
        current = find_one(tokens, 'uid', params['uid'], 'API tokens') if params['uid'] \
            else find_one(tokens, 'name', params['name'], 'API tokens')

        if params['state'] == 'absent':
            if current is None:
                module.exit_json(changed=False, api_token={})
            if not module.check_mode:
                api.delete('/api/v1/auth/tokens/{0}'.format(current['uid']))
            module.exit_json(changed=True, api_token={}, diff=dict(before=current, after={}))

        if params['name'] is None:
            module.fail_json(msg='a name is required to manage an existing API token: pass `name` '
                                 '(and `uid` to pick the token)')

        # The token value is shown once and never read back: it is never compared.
        if current is None:
            body = {'name': params['name']}
            if params['scopes']:
                body['scopes'] = params['scopes']
            if params['expires_at']:
                body['expiresAt'] = params['expires_at']
            diff = dict(before={}, after=dict(body, token='********'))
            if module.check_mode:
                module.exit_json(changed=True, api_token=dict(body, token=None), diff=diff)
            created = api.request('POST', api.org_path('tokens'), body)
            module.exit_json(changed=True, api_token=dict(body, **created), diff=diff)

        changes = {}
        if not same_value(params['name'], current.get('name')):
            changes['name'] = params['name']
        # Only the options the task sets are compared: omitting scopes/expires_at leaves the
        # existing token's scopes/expiry untouched (an explicit [] widens to full access, an
        # explicit "" removes the expiry).
        if params['scopes'] is not None and not same_set(params['scopes'] or [], current.get('scopes')):
            changes['scopes'] = params['scopes']
        if params['expires_at'] is not None \
                and not same_timestamp(params['expires_at'] or None, current.get('expiresAt')):
            changes['expiresAt'] = params['expires_at'] or None

        if not changes:
            module.exit_json(changed=False, api_token=dict(current, token=None))

        if module.check_mode:
            predicted = dict(current, token=None)
            predicted.update(changes)
            module.exit_json(changed=True, api_token=predicted,
                             diff=diff_of(current, dict(changes, token='********')))

        # The API has no update endpoint: every change replaces the token. Carry over the
        # unmentioned scopes/expiry of the current token so an omitted option is not lost.
        body = {'name': params['name']}
        scopes = params['scopes'] if params['scopes'] is not None else current.get('scopes')
        if scopes:
            body['scopes'] = scopes
        expires = params['expires_at'] if params['expires_at'] is not None \
            else current.get('expiresAt')
        if expires:
            body['expiresAt'] = expires
        api.delete('/api/v1/auth/tokens/{0}'.format(current['uid']))
        try:
            created = api.request('POST', api.org_path('tokens'), body)
        except SolidPingError as e:
            fail_api(module, e, hint='revoking the old token succeeded but creating the new one '
                                     'failed: the token is gone, run the task again (check the '
                                     'scopes first)' if e.status == 400 else None)
        module.exit_json(changed=True, api_token=dict(body, **created),
                         diff=diff_of(current, dict(changes, token='********')))
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
