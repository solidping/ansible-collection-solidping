#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: status_page_kiosk_token
short_description: Manage the kiosk token of a SolidPing status page
version_added: 0.3.0
description:
  - Mint, rotate or revoke the kiosk (TV mode) token of a status page, one long-lived, revocable,
    per-page secret granting read-only view of exactly that page. It turns a C(private) page into
    unlisted-for-this-one-screen and opens a password-locked page without the unlock cookie.
  - A page holds at most one token. The plaintext token is shown **once**, at creation or rotation.
    It is never read back from the server (which only stores its hash), so the C(token) key of
    RV(status_page_kiosk_token) is empty on every other run. Run the task with C(no_log=true) and capture the token to where the
    TV needs it.
  - Rotating revokes the old token immediately.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  state:
    description:
      - V(present) makes sure the page carries a kiosk token, V(absent) revokes it.
    type: str
    choices: [present, absent]
    default: present
  status_page:
    description:
      - The status page holding the token, by uid or slug.
      - Required. Failing to resolve it (unknown page) fails the module.
    type: str
    required: true
  rotate_token:
    description:
      - Set to V(true) to revoke the current token and mint a new one on that run.
      - This is non-idempotent by design, like the rotation flag of the
        M(fclairamb.solidping.event_feed) module; every run with V(true) rotates and reports a
        change. Set it back to V(false) after the rotation.
      - The task should run with C(no_log=true) and capture the new C(token) key of
        RV(status_page_kiosk_token).
    type: bool
    default: false
'''

EXAMPLES = r'''
- name: Mint the kiosk token of a private page
  fclairamb.solidping.status_page_kiosk_token:
    status_page: acme-wallboard
  register: kiosk
  no_log: true

- name: Store the token shown once at creation
  ansible.builtin.set_fact:
    kiosk_token: "{{ kiosk.status_page_kiosk_token.token }}"

# Paste the token once into the TV's URL:
# https://acme.com/status/acme-wallboard?kiosk=<kiosk_token>

- name: Rotate the token (non-idempotent, runs once)
  fclairamb.solidping.status_page_kiosk_token:
    status_page: acme-wallboard
    rotate_token: true
  no_log: true

- name: Revoke the token of a page
  fclairamb.solidping.status_page_kiosk_token:
    status_page: acme-wallboard
    state: absent
'''

RETURN = r'''
status_page_kiosk_token:
  description:
    - The kiosk token of the page.
    - The C(token) key is only set when the server returns it, that is at creation and on rotation;
      it is C(null) otherwise. In check mode it is C(null) too, since nothing is minted.
    - Empty (C(token) null, C(has_kiosk_token) false) when O(state=absent) revokes the token.
  returned: always
  type: dict
  sample:
    status_page: 1fb0b047-a993-46d6-a334-96493c121915
    slug: acme-wallboard
    name: Acme wallboard
    token: MnCjCYiWZj_pxnu6hrkol23fTAZtJ2XWcNp8Mlcjstg
    has_kiosk_token: true
'''

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    fail_api,
    solidping_argument_spec,
)


def main():
    argument_spec = dict(
        state=dict(type='str', default='present', choices=['present', 'absent']),
        status_page=dict(type='str', required=True),
        rotate_token=dict(type='bool', default=False),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(
        argument_spec=argument_spec,
        supports_check_mode=True,
    )
    params = module.params
    api = SolidPingAPI(module)

    try:
        page = api.resolve_status_page(params['status_page'])
        has_token = bool(page.get('hasKioskToken'))

        def result(token=None, has_kiosk_token=has_token):
            return dict(status_page=page['uid'], slug=page.get('slug'), name=page.get('name'),
                        token=token, has_kiosk_token=has_kiosk_token)

        def diff(before, after):
            # The plaintext token is never written to the diff: it is masked.
            return dict(before=dict(before), after=dict(after))

        if params['state'] == 'absent':
            if not has_token:
                module.exit_json(changed=False, status_page_kiosk_token=result(has_kiosk_token=False))
            if module.check_mode:
                module.exit_json(changed=True, status_page_kiosk_token=result(has_kiosk_token=False),
                                 diff=diff(dict(statusPageUid=page['uid'], hasKioskToken=True),
                                           dict(statusPageUid=page['uid'], hasKioskToken=False)))
            api.delete(api.org_path('status-pages', page['uid'], 'kiosk-token'))
            module.exit_json(changed=True, status_page_kiosk_token=result(has_kiosk_token=False),
                             diff=diff(dict(statusPageUid=page['uid'], hasKioskToken=True),
                                       dict(statusPageUid=page['uid'], hasKioskToken=False)))

        if params['rotate_token'] and has_token:
            if module.check_mode:
                module.exit_json(changed=True, status_page_kiosk_token=result(),
                                 diff=diff(dict(statusPageUid=page['uid'], hasKioskToken=True,
                                                token='********'),
                                           dict(statusPageUid=page['uid'], hasKioskToken=True,
                                                token='********')))
            minted = api.request('POST', api.org_path('status-pages', page['uid'], 'kiosk-token'))
            module.exit_json(changed=True,
                             status_page_kiosk_token=result(token=minted.get('token'),
                                                            has_kiosk_token=True),
                             diff=diff(dict(statusPageUid=page['uid'], hasKioskToken=True,
                                            token='********'),
                                       dict(statusPageUid=page['uid'], hasKioskToken=True,
                                            token='********')))

        if not has_token:
            if module.check_mode:
                module.exit_json(changed=True,
                                 status_page_kiosk_token=result(has_kiosk_token=True),
                                 diff=diff(dict(statusPageUid=page['uid'], hasKioskToken=False),
                                           dict(statusPageUid=page['uid'], hasKioskToken=True)))
            minted = api.request('POST', api.org_path('status-pages', page['uid'], 'kiosk-token'))
            module.exit_json(changed=True,
                             status_page_kiosk_token=result(token=minted.get('token'),
                                                            has_kiosk_token=True),
                             diff=diff(dict(statusPageUid=page['uid'], hasKioskToken=False),
                                       dict(statusPageUid=page['uid'], hasKioskToken=True)))

        module.exit_json(changed=False, status_page_kiosk_token=result())
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
