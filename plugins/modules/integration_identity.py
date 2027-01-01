#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: integration_identity
short_description: Manage the identity of a member on a SolidPing integration
version_added: 0.3.0
description:
  - Map an organization member to their identity on an integration — their Slack user id on the
    connected workspace, for instance — so channel alerts can mention them (C(<@id>)) instead of
    paging. The mapping is written by an administrator; a re-run of the auto-match never overwrites it.
  - Identities are only available on Slack integrations and on Discord integrations in bot mode
    (settings carrying both C(guild_id) and C(channel_id)); the server refuses the other ones. Both
    are created by installing the SolidPing app or bot from the dashboard, never by the API.
  - The external id may be claimed by at most one member per integration, so mapping a workspace
    user another member already owns fails with 409.
  - The member must already exist; this module does not manage members. Removing the mapping never
    touches the member itself.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  state:
    description:
      - V(present) creates or updates the mapping, V(absent) clears it.
    type: str
    choices: [present, absent]
    default: present
  integration:
    description:
      - The integration, given by uid or name. Discord integrations must be in bot mode.
    type: str
    required: true
  user:
    description:
      - The organization member to map, given by email, name or uid (the member user uid, not the
        membership uid).
    type: str
    required: true
  external_id:
    description:
      - Workspace user id to map the member to (a Slack user id, rendered as C(<@id>) in mentions).
      - Required to create or update the mapping.
    type: str
  display_name:
    description:
      - Display name shown for the member's workspace identity.
      - Provide an empty string to clear it; when omitted, it is left as it is.
    type: str
'''

EXAMPLES = r'''
- name: Map Alice to her Slack user
  fclairamb.solidping.integration_identity:
    integration: Slack
    user: alice@acme.com
    external_id: U123ABC
    display_name: Alice

- name: Change only the display name
  fclairamb.solidping.integration_identity:
    integration: Slack
    user: alice@acme.com
    external_id: U123ABC
    display_name: Alice (on call)

- name: Clear the display name
  fclairamb.solidping.integration_identity:
    integration: Slack
    user: alice@acme.com
    external_id: U123ABC
    display_name: ""

- name: Remove the mapping
  fclairamb.solidping.integration_identity:
    integration: Slack
    user: alice@acme.com
    state: absent
'''

RETURN = r'''
integration_identity:
  description:
    - The member's identity row on the integration, as the server returns it. In check mode,
      the predicted row.
    - On O(state=absent) it is the current row when there was nothing to remove, and an
      empty dict once the mapping was removed.
  returned: always
  type: dict
  sample:
    userUid: 0190f3a2-8d2e-7f4c-8b66-3a5a9b2c7d8e
    email: alice@acme.com
    status: matched
    externalId: U123ABC
    displayName: Alice
    source: manual
'''

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    fail_api,
    find_one,
    resolve_user_uid,
    same_value,
    solidping_argument_spec,
)


def resolve_integration_uid(api, ref):
    """Uid of an integration given by uid or name."""
    channel = api.get_or_none(api.org_path('channels', ref))
    if channel is not None and channel.get('uid'):
        return channel['uid']
    channel = find_one(api.list(api.org_path('channels')), 'name', ref, 'channels')
    if channel is None:
        raise SolidPingError('no integration with the uid or name `{0}`'.format(ref), status=404)
    return channel['uid']


def find_identity(api, integration_uid, user_uid):
    """The member's row of the identity list, None when it has no mapping."""
    identities = api.request('GET', api.org_path('integrations', integration_uid, 'identities'))
    for row in (identities or {}).get('data') or []:
        if row.get('userUid') == user_uid:
            return row
    return None


def desired_body(params, current):
    """The PUT body: the external id, and the display name the task manages.

    The server clears the display name when the body omits it, so an omitted option
    sends the current value back and an empty string clears it.
    """
    body = {'externalId': params['external_id']}
    display = params['display_name']
    if display is None:
        display = (current or {}).get('displayName')
    if display:
        body['displayName'] = display
    return body


def main():
    argument_spec = dict(
        state=dict(type='str', default='present', choices=['present', 'absent']),
        integration=dict(type='str', required=True),
        user=dict(type='str', required=True),
        external_id=dict(type='str'),
        display_name=dict(type='str'),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(
        argument_spec=argument_spec,
        required_if=[('state', 'present', ('external_id',))],
        supports_check_mode=True,
    )
    params = module.params
    # The server stores the external id and display name trimmed; compare and send them trimmed
    # so a padded value does not report a change on every run.
    if params['external_id'] is not None:
        params['external_id'] = params['external_id'].strip()
    if params['display_name'] is not None:
        params['display_name'] = params['display_name'].strip()
    api = SolidPingAPI(module)

    try:
        integration_uid = resolve_integration_uid(api, params['integration'])
        user_uid = resolve_user_uid(api, params['user'])
        current = find_identity(api, integration_uid, user_uid)
        mapped = bool(current and current.get('externalId'))

        if params['state'] == 'absent':
            if not mapped:
                module.exit_json(changed=False, integration_identity=current or {})
            if not module.check_mode:
                api.delete(api.org_path('integrations', integration_uid, 'identities', user_uid))
            module.exit_json(changed=True, integration_identity={}, diff=dict(
                before=dict(externalId=current.get('externalId'), displayName=current.get('displayName')),
                after={}))

        changes = {}
        if not mapped or not same_value(params['external_id'], current.get('externalId')):
            changes['externalId'] = params['external_id']
        if params['display_name'] is not None and \
                not same_value(params['display_name'], current.get('displayName')):
            changes['displayName'] = params['display_name']

        if not changes:
            module.exit_json(changed=False, integration_identity=current)

        after = dict(current or dict(userUid=user_uid), status='matched', source='manual')
        after.update(changes)
        diff = dict(
            before=dict((k, (current or {}).get(k)) for k in changes),
            after=dict(changes),
        )
        if module.check_mode:
            module.exit_json(changed=True, integration_identity=after, diff=diff)

        try:
            row = api.request('PUT', api.org_path('integrations', integration_uid, 'identities', user_uid),
                              desired_body(params, current))
        except SolidPingError as e:
            if e.status == 409:
                raise SolidPingError(
                    '{0}: that workspace user id is already mapped to another member of this '
                    'integration'.format(e), status=e.status, code=e.code, body=e.body)
            raise
        module.exit_json(changed=True, integration_identity=row, diff=diff)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
