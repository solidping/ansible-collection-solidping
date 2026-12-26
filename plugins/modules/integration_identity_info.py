#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: integration_identity_info
short_description: Read the identities of a SolidPing integration
version_added: 0.3.0
description:
  - Read the identity of every organization member on one integration (their Slack user id on the
    connected workspace, for instance), optionally filtered to one member.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.info
options:
  integration:
    description:
      - The integration, given by uid or name.
    type: str
    required: true
  user:
    description:
      - Only the identity of this organization member, given by email, name or uid.
    type: str
'''

EXAMPLES = r'''
- name: Read every identity of an integration
  fclairamb.solidping.integration_identity_info:
    integration: Slack
  register: identities

- name: Print the mapped members
  ansible.builtin.debug:
    msg: "{{ item.email }}: {{ item.externalId }}"
  loop: "{{ identities.integration_identities }}"
  when: item.status == 'matched'

- name: Read the identity of one member
  fclairamb.solidping.integration_identity_info:
    integration: Slack
    user: alice@acme.com
  register: alice
'''

RETURN = r'''
integration_identities:
  description:
    - The matching identity rows, one per organization member (a V(notFound) status means the
      member has no identity on this integration).
  returned: always
  type: list
  elements: dict
  sample:
    - userUid: 0190f3a2-8d2e-7f4c-8b66-3a5a9b2c7d8e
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


def main():
    argument_spec = dict(
        integration=dict(type='str', required=True),
        user=dict(type='str'),
    )
    argument_spec.update(solidping_argument_spec())
    module = AnsibleModule(argument_spec=argument_spec, supports_check_mode=True)
    params = module.params
    api = SolidPingAPI(module)

    try:
        integration_uid = resolve_integration_uid(api, params['integration'])
        identities = (api.request('GET', api.org_path('integrations', integration_uid, 'identities'))
                      or {}).get('data') or []
        if params['user']:
            user_uid = resolve_user_uid(api, params['user'])
            identities = [row for row in identities if row.get('userUid') == user_uid]
        module.exit_json(changed=False, integration_identities=identities)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
