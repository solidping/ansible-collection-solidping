#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: knowledge_info
short_description: Read SolidPing knowledge entries
version_added: 0.3.0
description:
  - Read one knowledge entry (by O(uid)), or every entry of the organization, optionally
    filtered by O(scope_type), O(scope_uid) and O(kind).
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.info
options:
  uid:
    description:
      - UID of the entry to read. Returns it alone (an empty list when it does not exist).
    type: str
  scope_type:
    description:
      - Only the entries of this scope (V(org), V(group) or V(check)).
    type: str
    choices: [org, group, check]
  scope_uid:
    description:
      - UID or slug of the check group or check to read the entries of. Needs O(scope_type).
    type: str
  kind:
    description:
      - Only the entries of this kind (V(context), V(note) or V(runbook)).
    type: str
    choices: [context, note, runbook]
'''

EXAMPLES = r'''
- name: Read every knowledge entry
  fclairamb.solidping.knowledge_info:
  register: entries

- name: Read the context of the organization
  fclairamb.solidping.knowledge_info:
    scope_type: org
    kind: context
  register: context

- name: Read the runbooks of a check
  fclairamb.solidping.knowledge_info:
    scope_type: check
    scope_uid: api
    kind: runbook
  register: runbooks

- name: Print the runbook titles
  ansible.builtin.debug:
    msg: "{{ item.title }}"
  loop: "{{ runbooks.knowledge }}"
'''

RETURN = r'''
knowledge:
  description:
    - The matching entries, each with its C(scopeType), C(scopeUid), C(kind), C(title), C(body),
      C(fields), C(trigger), C(status), author metadata, C(version), C(canEdit) and timestamps.
  returned: always
  type: list
  elements: dict
  sample:
    - uid: 5e842232-ee3e-49c1-8ce0-4d476d6427e1
      scopeType: org
      kind: context
      body: SolidPing runs at acme.com
      status: active
      version: 1
      canEdit: true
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
        uid=dict(type='str'),
        scope_type=dict(type='str', choices=['org', 'group', 'check']),
        scope_uid=dict(type='str'),
        kind=dict(type='str', choices=['context', 'note', 'runbook']),
    )
    argument_spec.update(solidping_argument_spec())
    module = AnsibleModule(argument_spec=argument_spec, supports_check_mode=True)
    params = module.params
    api = SolidPingAPI(module)

    try:
        if params['scope_uid'] and not params['scope_type']:
            module.fail_json(msg='scope_uid needs scope_type')
        if params['scope_type'] == 'org' and params['scope_uid']:
            module.fail_json(msg='scope_uid is not used when scope_type is org')
        if params['uid']:
            entry = api.get_or_none(api.org_path('knowledge', params['uid']))
            entries = [entry] if entry is not None else []
        else:
            query = {}
            if params['scope_type']:
                query['scopeType'] = params['scope_type']
            if params['scope_uid']:
                query['scopeUid'] = params['scope_uid']
            if params['kind']:
                query['kind'] = params['kind']
            entries = api.list(api.org_path('knowledge'), query or None)
        module.exit_json(changed=False, knowledge=entries)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
