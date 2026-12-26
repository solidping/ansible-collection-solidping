#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: member_info
short_description: Read the members of a SolidPing organization
version_added: 0.3.0
description:
  - Read one member (by O(uid), the membership UID, or O(email)), or every member of the organization,
    optionally filtered by O(role).
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.info
options:
  uid:
    description:
      - UID of the membership to read, not the UID of the user account
        (the member carries the account UID in its C(userUid) field).
    type: str
  email:
    description:
      - Email of the member to read.
    type: str
  role:
    description:
      - Only return the members with this role. A list read with O(uid) or O(email) is not filtered.
    type: str
    choices: [owner, admin, user, viewer]
'''

EXAMPLES = r'''
- name: Read every member
  fclairamb.solidping.member_info:
  register: members

- name: Print their roles
  ansible.builtin.debug:
    msg: "{{ item.email }}: {{ item.role }}"
  loop: "{{ members.members }}"
'''

RETURN = r'''
members:
  description:
    - The matching members. A member read by O(uid) or O(email) gives a one-item list,
      a missing one an empty list.
  returned: always
  type: list
  elements: dict
  sample:
    - uid: 91f08d72-9712-4077-991e-6b852b5709d0
      userUid: ef1550a4-c63f-43e2-92e5-63e439481600
      email: alice@acme.com
      name: Alice
      role: user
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
        role=dict(type='str', choices=['owner', 'admin', 'user', 'viewer']),
    )
    argument_spec.update(solidping_argument_spec())
    module = AnsibleModule(argument_spec=argument_spec, mutually_exclusive=[('uid', 'email')],
                           supports_check_mode=True)
    params = module.params
    api = SolidPingAPI(module)

    try:
        ref = params['uid'] or params['email']
        if ref:
            if params['uid']:
                member = api.get_or_none(api.org_path('members', params['uid']))
            else:
                member = find_one(api.list(api.org_path('members')), 'email', params['email'], 'members')
            members = [member] if member is not None else []
        else:
            members = api.list(api.org_path('members'))
            if params['role']:
                members = [m for m in members if m.get('role') == params['role']]
        module.exit_json(changed=False, members=members)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
