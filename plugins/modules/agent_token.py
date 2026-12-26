#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: agent_token
short_description: Manage a SolidPing AI agent (A2A) integration token
version_added: 0.3.0
description:
  - Create, replace or revoke an MCP token of an AI agent (A2A) integration channel, the credential
    an external AI agent uses to reach the organization through the Model Context Protocol endpoint.
  - Creating the first token of a channel provisions the agent service account. The token carries
    the V(mcp:read) and V(knowledge:write) scopes.
  - The token is shown **once**, at creation, and never read back from the server. Run the create
    task with C(no_log=true) and capture RV(agent_token) into a secret store; on every other run
    the C(token) and C(scopes) keys of RV(agent_token) are empty.
  - The API has no update endpoint, so changing O(name) revokes the token and mints a new one
    (pass O(uid) so the module finds the token to replace). A token always lives on one channel.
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
  channel:
    description:
      - UID or name of the AI agent (A2A) integration channel the token belongs to.
      - The channel must be of type V(a2a).
    type: str
    required: true
  uid:
    description:
      - UID of an existing token. Takes precedence over O(name) to find the token, and lets the
        module replace it when O(name) changes (two tokens of a channel may share a name).
    type: str
  name:
    description:
      - Display name of the token. Required to create a token, and the lookup key among the
        tokens of O(channel) when O(uid) is not set. Changing it replaces the token (see the
        module description).
    type: str
'''

EXAMPLES = r'''
- name: Create the MCP token of an AI agent channel
  fclairamb.solidping.agent_token:
    channel: AI agent (A2A)
    name: acme investigator
  register: token
  no_log: true

- name: Store the token shown once at creation
  ansible.builtin.set_fact:
    agent_pat: "{{ token.agent_token.token }}"

- name: Rename a token (pass uid, the old one is revoked and a new secret is minted)
  fclairamb.solidping.agent_token:
    channel: AI agent (A2A)
    uid: "{{ token.agent_token.uid }}"
    name: acme investigator v2
  no_log: true

- name: Revoke a token
  fclairamb.solidping.agent_token:
    channel: AI agent (A2A)
    uid: "{{ token.agent_token.uid }}"
    state: absent
'''

RETURN = r'''
agent_token:
  description:
    - The token as the server returns it. The C(token) and C(scopes) keys are only set when the
      server returns them, that is at creation (or replacement); they are C(null) otherwise. In
      check mode C(token) is C(null) too, since nothing is minted.
    - Empty when O(state=absent).
  returned: always
  type: dict
  sample:
    uid: 7039cf1f-233d-442b-af59-423fd89fa5da
    name: acme investigator
    token: pat_62ea5d0283b2ab152258a8240ab97a58b70c5c642b3f02c5
    scopes:
      - mcp:read
      - knowledge:write
    mcpUrl: http://localhost:4000/api/v1/mcp
    createdAt: "2026-12-22T02:42:56.952647Z"
'''

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    fail_api,
    find_one,
    mask_secrets,
    same_value,
    solidping_argument_spec,
)

SECRET_KEYS = ['token']


def resolve_channel(api, ref):
    """The a2a channel given by uid or name."""
    channel = api.get_or_none(api.org_path('channels', ref))
    if channel is None:
        channel = find_one(api.list(api.org_path('channels')), 'name', ref, 'channels')
    if channel is None:
        raise SolidPingError('no channel with the uid or name `{0}`'.format(ref), status=404)
    if channel.get('type') != 'a2a':
        raise SolidPingError(
            'the channel `{0}` is of type `{1}`: agent tokens belong to `a2a` (AI agent) integration '
            'channels'.format(channel.get('name'), channel.get('type')))
    return channel


def list_tokens(api, channel_uid):
    """The tokens of a channel, with the MCP URL of the agent."""
    answer = api.request('GET', api.org_path('channels', channel_uid, 'agent-tokens')) or {}
    return answer.get('data') or [], answer.get('mcpUrl')


def find_token(api, channel_uid, params):
    """The token of the channel matching O(uid) or O(name), None when there is none."""
    tokens, mcp_url = list_tokens(api, channel_uid)
    if params['uid']:
        for token in tokens:
            if token.get('uid') == params['uid']:
                return token, mcp_url
        return None, mcp_url
    return find_one(tokens, 'name', params['name'], 'agent tokens of the channel'), mcp_url


def main():
    argument_spec = dict(
        state=dict(type='str', default='present', choices=['present', 'absent']),
        channel=dict(type='str', required=True),
        uid=dict(type='str'),
        name=dict(type='str'),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(
        argument_spec=argument_spec,
        required_one_of=[('name', 'uid')],
        supports_check_mode=True,
    )
    params = module.params
    api = SolidPingAPI(module)

    try:
        channel = resolve_channel(api, params['channel'])
        current, mcp_url = find_token(api, channel['uid'], params)

        if params['state'] == 'absent':
            if current is None:
                module.exit_json(changed=False, agent_token={})
            if not module.check_mode:
                api.delete(api.org_path('channels', channel['uid'], 'agent-tokens', current['uid']))
            module.exit_json(changed=True, agent_token={},
                             diff=dict(before=dict(uid=current.get('uid'), name=current.get('name')), after={}))

        if params['name'] is None:
            module.fail_json(msg='managing an agent token needs `name` (pass `uid` to pick one of several '
                                 'tokens sharing a name)')

        if current is not None and not same_value(params['name'], current.get('name')):
            # No update endpoint: revoke the token and mint a new one.
            diff = dict(before=mask_secrets(dict(current), SECRET_KEYS), after=dict(name=params['name']))
            if module.check_mode:
                module.exit_json(changed=True, agent_token=dict(current, name=params['name'], token=None,
                                 scopes=None), diff=diff)
            api.delete(api.org_path('channels', channel['uid'], 'agent-tokens', current['uid']))
            created = api.request('POST', api.org_path('channels', channel['uid'], 'agent-tokens'),
                                  dict(name=params['name']))
            module.exit_json(changed=True, agent_token=created, diff=diff)

        if current is None:
            diff = dict(before={}, after=dict(channel=channel['uid'], name=params['name']))
            if module.check_mode:
                module.exit_json(changed=True,
                                 agent_token=dict(name=params['name'], token=None, scopes=None, mcpUrl=mcp_url),
                                 diff=diff)
            created = api.request('POST', api.org_path('channels', channel['uid'], 'agent-tokens'),
                                  dict(name=params['name']))
            module.exit_json(changed=True, agent_token=created, diff=diff)

        module.exit_json(changed=False, agent_token=current)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
