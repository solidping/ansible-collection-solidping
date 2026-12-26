#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: agent_enrollment_token
short_description: Manage SolidPing agent enrollment tokens
version_added: 0.3.0
description:
  - Revoke existing agent enrollment tokens of a private region, or mint a one-shot token
    an agent can enroll with.
  - These endpoints are served by SolidPing 0.73 although the OpenAPI document does not list them.
  - Minting has no natural key - the server does not deduplicate tokens - so O(state=present)
    never mints by default. Pass O(uid) to ensure an existing token is listed, or O(mint=true)
    to explicitly mint a NEW one.
  - The token itself (V(spe_...)) is shown only once, in the mint answer; the server stores its
    hash and the API never reads it back. Keep the minted token out of logs
    (C(no_log=true) on the task) and set O(mint) back to V(false) afterwards - every run with
    O(mint=true) mints another token.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  state:
    description:
      - V(present) ensures a token is listed (O(uid)) or mints a new one (O(mint=true)),
        V(absent) revokes the token O(uid).
    type: str
    choices: [present, absent]
    default: present
  region:
    description:
      - Slug of the private region the agent will be enrolled into (without the V(@) prefix).
      - Required for O(state=present); the returned C(region) is the V(@<slug>) reference.
    type: str
  expires_in:
    description:
      - Lifetime of a minted token, as a Go duration string (V(1h), V(24h)).
      - Defaults to the server's 24h; the server caps it at 30 days.
      - Only used when minting.
    type: str
  uid:
    description:
      - UID of the enrollment token to ensure (O(state=present)) or revoke (O(state=absent)).
      - Required for O(state=absent).
    type: str
  mint:
    description:
      - With O(state=present) and no O(uid), explicitly mint a NEW token. One-shot - set it
        back to V(false) after the run, every run with V(true) mints another token.
    type: bool
    default: false
notes:
  - Minting is idempotent-unfriendly by nature. O(state=present) with O(mint=true) reports
    C(changed) every run and mints a new token each time; an enrollment token enrolls a single
    agent and the server never returns its value again.
'''

EXAMPLES = r'''
- name: Mint a one-shot enrollment token (mind the no_log - the token is shown only here)
  fclairamb.solidping.agent_enrollment_token:
    region: private-datacenter
    expires_in: 1h
    mint: true
  no_log: true
  register: token

- name: Revoke a token by uid
  fclairamb.solidping.agent_enrollment_token:
    uid: 6ba7b810-9dad-11d1-80b4-00c04fd430c8
    state: absent
'''

RETURN = r'''
agent_enrollment_token:
  description:
    - The minted token (with C(token), only set when it was just minted), or the listed token
      row (without C(token)) when O(state=present) with O(uid).
    - Empty when O(state=absent) revoked it, or the row that remains when the token was already
      gone. In check mode, the predicted mint (no C(uid) and no C(token)).
  returned: always
  type: dict
  sample:
    uid: 6ba7b810-9dad-11d1-80b4-00c04fd430c8
    token: spe_6ac25127857538d3200b31d49da01800cd70d70ef15cece0ab9f204157538578
    region: "@private-datacenter"
    expiresAt: "2026-12-23T02:42:44.106883Z"
    expires_at: "2026-12-23T02:42:44.106883Z"
    status: pending
'''

import re

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    fail_api,
    find_one,
    mask_secrets,
    solidping_argument_spec,
)

DURATION_RE = r'^([0-9]+(\.[0-9]+)?(ns|us|µs|ms|s|m|h))+$'
SNAKE_KEYS = {
    'expiresAt': 'expires_at',
    'createdAt': 'created_at',
    'usedAt': 'used_at',
    'usedByAgentUid': 'used_by_agent_uid',
}


def token_row(row):
    """The token row with snake_case aliases of its timestamps and references."""
    out = dict(row)
    for camel, snake in SNAKE_KEYS.items():
        if row.get(camel) is not None:
            out[snake] = row[camel]
    return out


def find_token(api, uid):
    return find_one(api.list(api.org_path('agent-enrollment-tokens')), 'uid', uid, 'agent enrollment tokens')


def main():
    argument_spec = dict(
        state=dict(type='str', default='present', choices=['present', 'absent']),
        region=dict(type='str'),
        expires_in=dict(type='str'),
        uid=dict(type='str'),
        mint=dict(type='bool', default=False),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(argument_spec=argument_spec, supports_check_mode=True)
    params = module.params
    api = SolidPingAPI(module)

    try:
        if params['state'] == 'absent':
            if not params['uid']:
                module.fail_json(msg='state=absent requires the `uid` of the enrollment token to revoke')
            current = find_token(api, params['uid'])
            if current is None:
                module.exit_json(changed=False, agent_enrollment_token={})
            diff = dict(before=mask_secrets(token_row(current), ['token']), after={})
            if not module.check_mode:
                api.delete(api.org_path('agent-enrollment-tokens', params['uid']))
            module.exit_json(changed=True, agent_enrollment_token={}, diff=diff)

        if not params['region']:
            module.fail_json(msg='state=present requires the `region` the agent will be enrolled into')
        if params['expires_in'] is not None and not re.match(DURATION_RE, params['expires_in']):
            module.fail_json(msg='expires_in must be a Go duration string like `1h` or `24h` '
                                 '(units ns, us, ms, s, m, h; there is no day unit, use 720h for 30 days)')

        if params['uid']:
            current = find_token(api, params['uid'])
            if current is None:
                module.fail_json(
                    msg='no agent enrollment token with the uid `{0}`: it may have been revoked, used or '
                        'expired. Mint a new one with `mint: true` (one-shot: set mint back to false '
                        'afterwards, use no_log: true, the token is shown only once)'.format(params['uid']))
            module.exit_json(changed=False, agent_enrollment_token=token_row(current))

        if not params['mint']:
            module.fail_json(
                msg='state=present does not mint by default: minting is a one-shot action with no natural '
                    'key, so pass the `uid` of an existing token to ensure it is listed, or `mint: true` to '
                    'explicitly mint a NEW token (one-shot: set mint back to false afterwards, use '
                    'no_log: true on the task, the token is shown only once)')

        body = dict(regionSlug=params['region'])
        if params['expires_in']:
            body['expiresIn'] = params['expires_in']
        predicted = dict(region='@{0}'.format(params['region']))
        if params['expires_in']:
            predicted['expires_in'] = params['expires_in']
        if module.check_mode:
            # Read-only probe so a wrong region fails in check mode too (the API
            # has no GET-by-slug for private regions).
            if find_one(api.list(api.org_path('private-regions')), 'slug', params['region'],
                        'private regions') is None:
                module.fail_json(
                    msg='no private region with the slug `{0}`: create it with the private_region '
                        'module first'.format(params['region']))
            diff = dict(before={}, after=mask_secrets(predicted, ['token']))
            module.exit_json(changed=True, agent_enrollment_token=dict(predicted, uid=None), diff=diff)
        minted = api.request('POST', api.org_path('agent-enrollment-tokens'), body)
        diff = dict(before={}, after=mask_secrets(token_row(minted), ['token']))
        module.exit_json(changed=True, agent_enrollment_token=token_row(minted), diff=diff)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
