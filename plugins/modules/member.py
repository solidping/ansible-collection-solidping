#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: member
short_description: Manage a member of a SolidPing organization
version_added: 0.3.0
description:
  - Add, update or remove a member of the organization (a SolidPing user with a role).
  - The user must already have an account on the server; invite one with the
    M(fclairamb.solidping.invitation) module first if it has not.
  - Removing a member never deletes its user account, only its membership of this organization.
  - O(uid) is the UID of the membership, not of the user account (the member carries the
    account UID as the member's C(userUid) field).
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  state:
    description:
      - V(present) adds or updates the membership, V(absent) removes it.
    type: str
    choices: [present, absent]
    default: present
  uid:
    description:
      - UID of the membership. Takes precedence over O(email) to find the member.
    type: str
  email:
    description:
      - Email of the SolidPing user. Required to add a member; finds the member when
        O(uid) is not set.
    type: str
  role:
    description:
      - Role of the member, hierarchical in that order V(owner), V(admin), V(user), V(viewer).
      - Required to add a member; on an existing member, only compared when set.
      - Only an owner may grant or change V(owner); the last owner cannot be demoted or removed.
    type: str
    choices: [owner, admin, user, viewer]
'''

EXAMPLES = r'''
- name: A member of the organization
  fclairamb.solidping.member:
    email: alice@acme.com
    role: admin

- name: Let the member write instead of read
  fclairamb.solidping.member:
    email: alice@acme.com
    role: user

- name: Remove the member (its account is kept)
  fclairamb.solidping.member:
    email: alice@acme.com
    state: absent
'''

RETURN = r'''
member:
  description:
    - The member as the server returns it (camelCase keys). In check mode, the predicted member.
    - Empty when O(state=absent). O(uid) of the member is the membership UID, its C(userUid) field
      is the UID of the user account, constant across organizations.
  returned: always
  type: dict
  sample:
    uid: 91f08d72-9712-4077-991e-6b852b5709d0
    userUid: ef1550a4-c63f-43e2-92e5-63e439481600
    email: alice@acme.com
    name: Alice
    role: user
    joinedAt: "2026-12-22T02:42:53.793973Z"
'''

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    changed_fields,
    diff_of,
    find_one,
    solidping_argument_spec,
)


def find_member(api, params):
    if params['uid']:
        return api.get_or_none(api.org_path('members', params['uid']))
    if params['email']:
        return find_one(api.list(api.org_path('members')), 'email', params['email'], 'members')
    return None


def fail_member(module, error, hints):
    """Fail on an API error, adding the hint of its status code when there is one."""
    hint = hints.get(error.status)
    message = str(error)
    if hint:
        message += '\n' + hint
    module.fail_json(msg=message, status=error.status)


def main():
    argument_spec = dict(
        state=dict(type='str', default='present', choices=['present', 'absent']),
        uid=dict(type='str'),
        email=dict(type='str'),
        role=dict(type='str', choices=['owner', 'admin', 'user', 'viewer']),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(
        argument_spec=argument_spec,
        supports_check_mode=True,
    )
    params = module.params
    if params['state'] == 'present' and not (params['uid'] or params['email']):
        module.fail_json(msg='state is present but all of the following are missing: email, uid')
    api = SolidPingAPI(module)

    hints = {
        403: 'Granting or changing the `owner` role needs an owner account: authenticate as an '
             'owner of the organization.',
        404: 'There is no SolidPing account with this email: invite the user first with the '
             'fclairamb.solidping.invitation module.',
        409: 'The server refuses the change: the email may already be a member, the last owner '
             'cannot be demoted, or the last admin cannot be removed.',
    }

    try:
        current = find_member(api, params)
        if params['uid'] and current is None and params['state'] == 'present':
            module.fail_json(msg='no member with the uid `{0}`'.format(params['uid']))

        if params['state'] == 'absent':
            if current is None:
                module.exit_json(changed=False, member={})
            if not module.check_mode:
                api.delete(api.org_path('members', current['uid']))
            module.exit_json(changed=True, member={},
                             diff=dict(before=dict(email=current.get('email'), role=current.get('role')), after={}))

        if current is None:
            if params['email'] is None:
                module.fail_json(msg='adding a member needs: email')
            if params['role'] is None:
                module.fail_json(msg='adding a member needs: role')
            body = {'email': params['email'], 'role': params['role']}
            diff = dict(before={}, after=body)
            if module.check_mode:
                module.exit_json(changed=True, member=body, diff=diff)
            member = api.request('POST', api.org_path('members'), body)
            module.exit_json(changed=True, member=member, diff=diff)

        changes = changed_fields(current, {'role': params['role']})
        if not changes:
            module.exit_json(changed=False, member=current)
        if module.check_mode:
            module.exit_json(changed=True, member=dict(current, **changes), diff=diff_of(current, changes))
        member = api.request('PATCH', api.org_path('members', current['uid']), changes)
        module.exit_json(changed=True, member=member, diff=diff_of(current, changes))
    except SolidPingError as e:
        fail_member(module, e, hints)


if __name__ == '__main__':
    main()
