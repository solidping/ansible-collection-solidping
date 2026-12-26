#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: invitation
short_description: Manage an invitation to a SolidPing organization
version_added: 0.3.0
description:
  - Invite an email to join the organization, or revoke a pending invitation.
  - The invitee opens the returned C(invite_url) (emailed too, when mail delivery is enabled) and either
    creates an account or joins with an existing one; manage its membership with the
    M(fclairamb.solidping.member) module afterwards.
  - An invitation cannot be updated. A different O(role) revokes the pending invitation and creates a
    new one (its O(uid) changes). O(expires_in) cannot be read back from the pending invitations,
    so changing it only applies when the invitation is (re)created.
  - Once accepted, the invitation disappears from the server and the next run recreates it unless the
    task is removed from the playbook.
  - The returned C(invite_url) carries the secret invitation token, shown once at creation and never
    returned again by the API. Keep the created value in a variable of the play and mark the tasks
    reading it with C(no_log=true) so the token does not end up in logs.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  state:
    description:
      - V(present) invites the email (or keeps the pending invitation), V(absent) revokes it.
    type: str
    choices: [present, absent]
    default: present
  uid:
    description:
      - UID of the invitation. Takes precedence over O(email) to find it.
    type: str
  email:
    description:
      - Email the invitation is addressed to. Required to invite; finds the invitation when
        O(uid) is not set.
    type: str
  role:
    description:
      - Role granted on acceptance. The server defaults to V(user).
      - Only compared against the pending invitation when set; a different role re-invites.
    type: str
    choices: [admin, user, viewer]
  expires_in:
    description:
      - Invitation lifetime. The server defaults to V(24h).
      - Not readable back from the pending invitations, so it only applies when the invitation is
        created, and changing it on a pending invitation has no effect until it is revoked.
    type: str
    choices: [1h, 6h, 12h, 24h, 48h, 1w]
'''

EXAMPLES = r'''
- name: Invite a user as a reader
  fclairamb.solidping.invitation:
    email: carol@acme.com
    role: viewer
  register: invite
  no_log: true

- name: Show the invite link (secret token, shown once)
  ansible.builtin.debug:
    msg: "{{ invite.invitation.invite_url }}"
  no_log: true

- name: Invite with a one-week lifetime
  fclairamb.solidping.invitation:
    email: dave@acme.com
    role: user
    expires_in: 1w
  no_log: true

- name: Revoke the invitation
  fclairamb.solidping.invitation:
    email: dave@acme.com
    state: absent
'''

RETURN = r'''
invitation:
  description:
    - The pending invitation as the server returns it. At creation, it also carries the one-time
      C(token) and C(invite_url) fields; the list of pending invitations never returns them again.
      In check mode, the predicted invitation.
    - Empty when O(state=absent).
  returned: always
  type: dict
  sample:
    uid: bba532da-1705-4291-9cbd-d83023c0f863
    token: 3cc5d60895a8abf50986c2d862d678f860932dc605de9f3f74931779fb0944cb
    email: carol@acme.com
    role: viewer
    inviteUrl: https://solidping.acme.com/d/invite/3cc5d60895a8abf50986c2d862d678f860932dc605de9f3f74931779fb0944cb
    expiresAt: "2026-12-22T03:42:49.332274Z"
'''

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    compact,
    fail_api,
    find_one,
    mask_secrets,
    same_value,
    solidping_argument_spec,
)

SECRET_KEYS = ('token', 'inviteUrl')


def find_invitation(api, params):
    if params['uid'] or params['email']:
        key, value = ('uid', params['uid']) if params['uid'] else ('email', params['email'])
        return find_one(api.list(api.org_path('invitations')), key, value, 'invitations')
    return None


def main():
    argument_spec = dict(
        state=dict(type='str', default='present', choices=['present', 'absent']),
        uid=dict(type='str'),
        email=dict(type='str'),
        role=dict(type='str', choices=['admin', 'user', 'viewer']),
        expires_in=dict(type='str', choices=['1h', '6h', '12h', '24h', '48h', '1w']),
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

    try:
        current = find_invitation(api, params)

        if params['state'] == 'absent':
            if current is None:
                module.exit_json(changed=False, invitation={})
            if not module.check_mode:
                api.delete(api.org_path('invitations', current['uid']))
            module.exit_json(changed=True, invitation={},
                             diff=dict(before=dict(email=current.get('email'), role=current.get('role')), after={}))

        if current is not None and (params['role'] is None
                                    or same_value(params['role'], current.get('role'))):
            # expires_in cannot be read back from a pending invitation: left as it is.
            module.exit_json(changed=False, invitation=current)

        if params['email'] is None:
            module.fail_json(msg='inviting an email needs: email (no pending invitation matched the uid)')

        body = compact({'email': params['email'], 'role': params['role'], 'expiresIn': params['expires_in']})
        after = dict(body)
        if current is not None:
            after['replaces'] = current['uid']
        diff = dict(before=mask_secrets(current or {}, SECRET_KEYS), after=mask_secrets(after, SECRET_KEYS))
        if module.check_mode:
            predicted = dict(current or body)
            predicted.update(compact({'email': params['email'], 'role': params['role']}))
            if current is not None:
                predicted['uid'] = None
            module.exit_json(changed=True, invitation=predicted, diff=diff)
        if current is not None:
            api.delete(api.org_path('invitations', current['uid']))
        invitation = api.request('POST', api.org_path('invitations'), body)
        module.exit_json(changed=True, invitation=invitation, diff=diff)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
