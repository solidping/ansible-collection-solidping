#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: invitation_info
short_description: Read the pending invitations of a SolidPing organization
version_added: 0.3.0
description:
  - Read one pending invitation (by O(uid) or O(email)), or every pending invitation of the organization.
  - The invitation token and invite URL are shown once, at creation, and never returned again.
    Read the pending invitations to check an invitation is waiting, not to get its link.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.info
options:
  uid:
    description:
      - UID of the invitation to read.
    type: str
  email:
    description:
      - Email the invitation is addressed to.
    type: str
'''

EXAMPLES = r'''
- name: Read every pending invitation
  fclairamb.solidping.invitation_info:
  register: invitations

- name: Print who is still invited
  ansible.builtin.debug:
    msg: "{{ item.email }}: {{ item.role }}, expires {{ item.expiresAt }}"
  loop: "{{ invitations.invitations }}"
'''

RETURN = r'''
invitations:
  description:
    - The matching pending invitations. An invitation read by O(uid) or O(email) gives a one-item
      list, a missing one an empty list.
  returned: always
  type: list
  elements: dict
  sample:
    - uid: bba532da-1705-4291-9cbd-d83023c0f863
      email: carol@acme.com
      role: viewer
      expiresAt: "2026-12-22T03:42:49.332274Z"
      createdAt: "2026-12-22T02:42:49.332274Z"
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
        email=dict(type='str'),
    )
    argument_spec.update(solidping_argument_spec())
    module = AnsibleModule(argument_spec=argument_spec, mutually_exclusive=[('uid', 'email')],
                           supports_check_mode=True)
    params = module.params
    api = SolidPingAPI(module)

    try:
        invitations = api.list(api.org_path('invitations'))
        ref = params['uid'] or params['email']
        if ref:
            key = 'uid' if params['uid'] else 'email'
            invitation = find_one(invitations, key, ref, 'invitations')
            invitations = [invitation] if invitation is not None else []
        module.exit_json(changed=False, invitations=invitations)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
