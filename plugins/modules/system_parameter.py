#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: system_parameter
short_description: Manage a system parameter of a SolidPing instance
version_added: 0.3.0
description:
  - Create, update or delete a server-wide parameter of a self-hosted instance, read by checks as
    C(${param:key}). Unlike the organization parameter of M(fclairamb.solidping.org_parameter), it
    is instance-wide and not scoped to an organization.
  - Requires a super admin token.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  state:
    description:
      - V(present) creates or updates the parameter, V(absent) deletes it.
    type: str
    choices: [present, absent]
    default: present
  key:
    description:
      - Name of the parameter, 64 characters maximum, lowercase, starting with a letter
        (letters, digits, underscores, dots and hyphens after it).
      - Renaming a parameter is not possible, a task that changes O(key) creates a new parameter;
        remove the old one with an explicit C(state=absent) task.
    type: str
    required: true
  value:
    description:
      - Content of the parameter (8192 bytes maximum), sent to the API as a plain JSON string.
      - Required to create a parameter. On an update, it is sent only when O(value_update=always),
        when O(secret) changes, or when the parameter is not secret and the value differs from
        the server one.
    type: str
  secret:
    description:
      - Whether the value is stored encrypted; every read then answers with the mask V("******").
      - When creating, an omitted O(secret) defaults to V(false). When updating, an omitted O(secret)
        keeps the current flag of the parameter. Changing the flag rewrites the value, so it
        requires O(value).
    type: bool
  value_update:
    description:
      - V(on_create) sends O(value) only when the parameter is created or its O(secret) flag changes.
        V(always) sends it on every run, which then always reports a change (rotation) and warns that
        C(${param:KEY}) consumers re-read it.
    type: str
    choices: [on_create, always]
    default: on_create
notes:
  - Deleting (or rotating) a parameter referenced as C(${param:KEY}) makes every referencing check
    fail with C(unresolved secret reference) on its next run, hence the module warning.
  - The system endpoints are instance-wide and refuse a non-super-admin token with C(403).
  - Unlike a secret organization parameter, a secret system parameter answers every read with the
    mask V("******") instead of dropping the C(value) key, so the module cannot compare its value
    with the server one and only sends it on create, on a O(secret) change or with
    O(value_update=always).
'''

EXAMPLES = r'''
- name: A secret system parameter
  fclairamb.solidping.system_parameter:
    key: webhook.signing_secret
    value: "{{ webhook_signing_secret }}"
    secret: true
  no_log: true

- name: Rotate it on every run
  fclairamb.solidping.system_parameter:
    key: webhook.signing_secret
    value: "{{ webhook_signing_secret }}"
    secret: true
    value_update: always
  no_log: true

- name: A plain system parameter
  fclairamb.solidping.system_parameter:
    key: site.name
    value: acme monitoring
    secret: false

- name: Remove it
  fclairamb.solidping.system_parameter:
    key: site.name
    state: absent
'''

RETURN = r'''
system_parameter:
  description:
    - The parameter as the server returns it. In check mode, the predicted parameter.
    - The C(value) of a secret parameter is the mask V("******"), the server never returns it.
    - Empty when O(state=absent).
  returned: always
  type: dict
  sample:
    key: site.name
    value: acme monitoring
    secret: false
    updatedAt: "2026-11-05T10:00:00.000000Z"
'''

import re

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.six.moves.urllib.parse import quote

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    same_value,
    solidping_argument_spec,
)

KEY_RE = re.compile(r'^[a-z][a-z0-9_.-]{0,63}$')
MAX_VALUE_BYTES = 8192
MASK = '******'


def is_secret_parameter(parameter):
    """Whether a parameter row is secret: the `secret` flag decides, the mask is only a fallback
    when a response ever omits the flag (a plain value may legitimately be the mask text)."""
    param = parameter or {}
    if param.get('secret') is not None:
        return bool(param.get('secret'))
    return param.get('value') == MASK


def masked(parameter):
    """Copy of a parameter with its value replaced by the server mask, but only when it is (or
    becomes) a secret: a plain value is readable and shown as-is in the diff."""
    if is_secret_parameter(parameter):
        out = dict(parameter or {})
        if out.get('value') is not None:
            out['value'] = MASK
        return out
    return parameter


def super_admin_hint(e):
    """Message of an API error, with the super-admin hint on a 403."""
    message = str(e)
    if getattr(e, 'status', None) == 403:
        message += ' (the system endpoints are instance-wide: a super admin token is required)'
    return message


def main():
    argument_spec = dict(
        state=dict(type='str', default='present', choices=['present', 'absent']),
        key=dict(type='str', required=True, no_log=True),
        value=dict(type='str', no_log=True),
        secret=dict(type='bool'),
        value_update=dict(type='str', default='on_create', choices=['on_create', 'always'], no_log=False),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(argument_spec=argument_spec, supports_check_mode=True)
    params = module.params
    api = SolidPingAPI(module)
    key = params['key']

    try:
        if not KEY_RE.match(key):
            module.fail_json(msg='the parameter key must match ^[a-z][a-z0-9_.-]{{0,63}}$ (lowercase, '
                                 'starting with a letter, 64 characters maximum), got `{0}`'.format(key))
        if params['value'] is not None and len(params['value'].encode('utf-8')) > MAX_VALUE_BYTES:
            module.fail_json(msg='the value of `{0}` is larger than {1} bytes'.format(key, MAX_VALUE_BYTES))

        path = '/api/v1/system/parameters/' + quote(key, safe='')
        current = api.get_or_none(path)

        if params['state'] == 'absent':
            if current is None:
                module.exit_json(changed=False, system_parameter={})
            if not module.check_mode:
                api.delete(path)
            module.warn('the system parameter `{0}` was deleted: the checks referencing '
                        '${{param:{key0}}} will fail with `unresolved secret reference` on their next '
                        'run'.format(key, key0=key))
            module.exit_json(changed=True, system_parameter={},
                             diff=dict(before=masked(current), after={}))

        # A secret parameter answers every read with the mask: its value cannot be compared
        # with the server one, only the `secret` flag and (when readable) the value can.
        is_secret = is_secret_parameter(current)

        changes = {}
        rotate = False
        if current is None:
            if params['value'] is None:
                module.fail_json(msg='creating the system parameter `{0}` needs: value'.format(key))
            effective_secret = bool(params['secret'])
            changes = {'value': params['value'], 'secret': effective_secret}
        else:
            effective_secret = params['secret'] if params['secret'] is not None else is_secret
            if bool(effective_secret) != is_secret:
                changes['secret'] = bool(effective_secret)
            if is_secret:
                # The value is masked: sent again only on an explicit rotation.
                if params['value'] is not None and params['value_update'] == 'always':
                    changes['value'] = params['value']
                    rotate = True
            elif params['value'] is not None and not same_value(params['value'], current.get('value')):
                changes['value'] = params['value']
            if 'secret' in changes and 'value' not in changes:
                if params['value'] is None:
                    module.fail_json(msg='changing the `secret` flag of `{0}` needs `value`: the server '
                                         'cannot keep the stored one'.format(key))
                changes['value'] = params['value']

        if not changes:
            module.exit_json(changed=False, system_parameter=current)

        body = dict(changes)
        if current is not None:
            # Always send the effective secret: an absent flag would turn a secret parameter
            # into a plain one (the server default of the flag is false).
            body['secret'] = bool(effective_secret)
        diff = dict(before=masked(current or {}), after=masked(dict((current or {}), **changes)))
        if module.check_mode:
            predicted = dict(current or {})
            predicted['key'] = key
            predicted.update(changes)
            module.exit_json(changed=True, system_parameter=masked(predicted), diff=diff)
        updated = api.request('PUT', path, body)
        if rotate:
            module.warn('the secret of `{0}` was rotated: the checks referencing ${{param:{key0}}} re-read '
                        'it on their next run'.format(key, key0=key))
        module.exit_json(changed=True, system_parameter=updated, diff=diff)
    except SolidPingError as e:
        module.fail_json(msg=super_admin_hint(e), status=getattr(e, 'status', None))


if __name__ == '__main__':
    main()
