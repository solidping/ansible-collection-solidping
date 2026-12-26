#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: agent_token_info
short_description: Read the AI agent (A2A) integration tokens of a SolidPing channel
version_added: 0.3.0
description:
  - Read the MCP tokens of an AI agent (A2A) integration channel, optionally filtered by O(uid).
  - The tokens never carry their secret, which is shown once, at creation
    (see M(fclairamb.solidping.agent_token)).
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.info
options:
  channel:
    description:
      - UID or name of the AI agent (A2A) integration channel whose tokens to read.
    type: str
    required: true
  uid:
    description:
      - UID of the token to read. When omitted, all the tokens of O(channel).
    type: str
'''

EXAMPLES = r'''
- name: Read the tokens of an AI agent channel
  fclairamb.solidping.agent_token_info:
    channel: AI agent (A2A)
  register: tokens

- name: Read one token by uid
  fclairamb.solidping.agent_token_info:
    channel: AI agent (A2A)
    uid: 7039cf1f-233d-442b-af59-423fd89fa5da
  register: tokens
'''

RETURN = r'''
agent_tokens:
  description:
    - The tokens matching the lookup, without their secret. Filtered by O(uid), at most one.
  returned: always
  type: list
  elements: dict
  sample:
    - uid: 7039cf1f-233d-442b-af59-423fd89fa5da
      name: acme investigator
      createdAt: "2026-12-22T02:42:56.952647Z"
      lastActiveAt: "2026-12-22T03:00:00.000000Z"
mcp_url:
  description:
    - URL of the MCP endpoint the agents of the channel connect to.
  returned: always
  type: str
  sample: http://localhost:4000/api/v1/mcp
'''

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    fail_api,
    solidping_argument_spec,
)


def resolve_channel(api, ref):
    """The a2a channel given by uid or name."""
    channel = api.get_or_none(api.org_path('channels', ref))
    if channel is None:
        for channel in api.list(api.org_path('channels')):
            if channel.get('name') == ref:
                break
        else:
            channel = None
    if channel is None:
        raise SolidPingError('no channel with the uid or name `{0}`'.format(ref), status=404)
    if channel.get('type') != 'a2a':
        raise SolidPingError(
            'the channel `{0}` is of type `{1}`: agent tokens belong to `a2a` (AI agent) integration '
            'channels'.format(channel.get('name'), channel.get('type')))
    return channel


def main():
    argument_spec = dict(
        channel=dict(type='str', required=True),
        uid=dict(type='str'),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(
        argument_spec=argument_spec,
        supports_check_mode=True,
    )
    params = module.params
    api = SolidPingAPI(module)

    try:
        channel = resolve_channel(api, params['channel'])
        answer = api.request('GET', api.org_path('channels', channel['uid'], 'agent-tokens')) or {}
        tokens = answer.get('data') or []
        if params['uid']:
            tokens = [token for token in tokens if token.get('uid') == params['uid']]
        module.exit_json(changed=False, agent_tokens=tokens, mcp_url=answer.get('mcpUrl'))
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
