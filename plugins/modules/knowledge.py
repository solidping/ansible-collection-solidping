#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: knowledge
short_description: Manage a SolidPing knowledge entry
version_added: 0.3.0
description:
  - >-
    Create, update or delete a knowledge entry: the context of the organization, a check group
    or a check, a short note, or a runbook that tells what to do when an incident fires.
  - The effective context is what the AI agents read; the runbooks are matched to incidents
    by their O(trigger).
  - >-
    A context has no title and is the only kind with O(fields) (at most one per scope); a note
    and a runbook need O(title), and only a runbook carries O(trigger).
  - >-
    The entry is identified by O(uid), or by its O(scope_type), O(scope_uid), O(kind) and, for
    a note or a runbook, O(title) (several notes and runbooks may share a title).
  - >-
    A change of O(scope_type), O(scope_uid) or O(kind) replaces the entry (delete and create):
    they cannot be updated in place. Renaming a note or a runbook without passing O(uid) looks
    like a new entry, since the title is how it is found.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  state:
    description:
      - V(present) creates or updates the entry, V(absent) deletes it.
    type: str
    choices: [present, absent]
    default: present
  uid:
    description:
      - UID of an existing entry. Takes precedence over the scope, kind and title to find it.
    type: str
  scope_type:
    description:
      - What the entry describes. Required to create, and to find the entry without O(uid)
        (except with O(scope_type=org), where it may be omitted when the organization has a
        single entry of O(kind)).
      - A change replaces the entry.
    type: str
    choices: [org, group, check]
  scope_uid:
    description:
      - UID or slug of the check group or check. Required when O(scope_type) is V(group) or
        V(check), refused for V(org).
      - A change replaces the entry.
    type: str
  kind:
    description:
      - Kind of the entry. Required to create, and to find the entry without O(uid).
      - A change replaces the entry.
    type: str
    choices: [context, note, runbook]
  title:
    description:
      - Title of a note or a runbook (required to create one, up to 200 characters). Refused
        for a context. Used to find the entry without O(uid); a change updates it in place.
    type: str
  body:
    description:
      - Markdown text. Up to 16 KB for a context, 2 KB for a note, 32 KB for a runbook; the
        server refuses bodies that look like they hold a secret.
      - Required to create.
    type: str
  fields:
    description:
      - >-
        Typed fields of a context (refused for the other kinds). Written as a whole when
        provided: a sub-field left out is cleared, and an empty dict clears every field.
        When omitted, the fields of the entry are left as they are.
    type: dict
    suboptions:
      owner:
        description:
          - Who owns the scope (an email address, a team name, ...).
        type: str
      access:
        description:
          - How to reach the scope (SSH host, bastion, console).
        type: str
      logs:
        description:
          - Where the logs are.
        type: str
      criticality:
        description:
          - Criticality of the scope.
        type: str
        choices: [low, medium, high, critical]
  trigger:
    description:
      - >-
        When a runbook applies (refused for the other kinds). Every filled key must match and
        all keys must hold; an entry without a trigger always applies. Written as a whole when
        provided: a key left out is cleared, and an empty dict clears the trigger.
        When omitted, the trigger of the entry is left as it is.
    type: dict
    suboptions:
      check_types:
        description:
          - Types of the checks the runbook applies to (V(http), V(tcp), ...).
        type: list
        elements: str
      failure_reason_contains:
        description:
          - Words matched in the failure reason, case-insensitively.
        type: list
        elements: str
      labels:
        description:
          - C(key:value) labels the check must all carry.
        type: list
        elements: str
      'on':
        description:
          - Status the runbook reacts to.
        type: str
        choices: [incident, degraded, any]
  status:
    description:
      - V(active) or V(archived). An archived entry is kept but no longer shown to agents.
      - New entries default to V(active). On an existing entry, omitting the option leaves its
        status untouched.
    type: str
    choices: [active, archived]
'''

EXAMPLES = r'''
- name: The context of the organization, with typed fields
  fclairamb.solidping.knowledge:
    scope_type: org
    kind: context
    body: SolidPing runs at acme.com; the on-call rotation follows the platform team schedule.
    fields:
      owner: platform@acme.com
      criticality: critical

- name: A note about a check
  fclairamb.solidping.knowledge:
    scope_type: check
    scope_uid: api
    kind: note
    title: Deploy window
    body: Deploys happen on Tuesdays at 14:00 UTC; brief failures around that time are expected.

- name: A runbook, matched to incidents by its trigger
  fclairamb.solidping.knowledge:
    scope_type: check
    scope_uid: api
    kind: runbook
    title: API 5xx spike
    body: 1. Check the latest deployment. 2. Roll back if it is newer than an hour.
    trigger:
      on: incident
      check_types: [http]
      failure_reason_contains: [500, internal]
      labels: [service:api]

- name: Archive it
  fclairamb.solidping.knowledge:
    uid: 5e842232-ee3e-49c1-8ce0-4d476d6427e1
    status: archived

- name: Clear the fields of the context
  fclairamb.solidping.knowledge:
    scope_type: org
    kind: context
    fields: {}

- name: Delete it
  fclairamb.solidping.knowledge:
    scope_type: check
    scope_uid: api
    kind: runbook
    title: API 5xx spike
    state: absent
'''

RETURN = r'''
knowledge:
  description:
    - The entry as the server returns it. In check mode, the predicted entry.
    - Empty when O(state=absent).
  returned: always
  type: dict
  sample:
    uid: 5e842232-ee3e-49c1-8ce0-4d476d6427e1
    scopeType: org
    kind: context
    body: SolidPing runs at acme.com
    fields:
      owner: platform@acme.com
      criticality: critical
    status: active
    authorType: user
    authorName: alice@acme.com
    version: 1
    canEdit: true
    createdAt: '2026-01-02T03:04:05.678Z'
    updatedAt: '2026-01-02T03:04:05.678Z'
'''

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    diff_of,
    fail_api,
    same_set,
    same_value,
    solidping_argument_spec,
)

FIELD_KEYS = ('owner', 'access', 'logs', 'criticality')
TRIGGER_KEYS = (
    ('check_types', 'checkTypes'),
    ('failure_reason_contains', 'failureReasonContains'),
    ('labels', 'labels'),
)


def resolve_scope_uid(api, module, scope_type, scope_uid):
    """The canonical uid of the scope, None for the organization."""
    if scope_type == 'org':
        if scope_uid:
            module.fail_json(msg='scope_uid is not used when scope_type is org')
        return None
    if not scope_uid:
        module.fail_json(msg='scope_uid is required when scope_type is {0}'.format(scope_type))
    if scope_type == 'group':
        return api.resolve_check_group_uid(scope_uid)
    return api.resolve_check_uid(scope_uid)


def validate_kind_rules(module, kind, params, creating):
    """The kind-dependent rules the server refuses, checked locally for clear errors."""
    if kind == 'context':
        if params['title']:
            module.fail_json(msg='a knowledge entry of kind context cannot carry a title; '
                                 'use kind note or runbook for a titled entry')
        if params['fields'] is None and creating:
            pass  # fields are optional
    else:
        if params['fields'] is not None:
            module.fail_json(msg='fields is refused for a knowledge entry of kind {0}; '
                                 'only a context has fields'.format(kind))
        if (creating or params['title'] is not None) and not params['title']:
            module.fail_json(msg='a knowledge entry of kind {0} needs a title'.format(kind))
    if kind != 'runbook' and params['trigger'] is not None:
        module.fail_json(msg='trigger is refused for a knowledge entry of kind {0}; '
                             'only a runbook has a trigger'.format(kind))


def fields_payload(fields):
    """The `fields` dict of the task, as the API takes it (only the suboptions provided)."""
    return dict((k, fields[k]) for k in FIELD_KEYS if fields.get(k) is not None)


def trigger_payload(trigger):
    """The `trigger` dict of the task, as the API takes it (only the suboptions provided)."""
    out = dict((api_key, trigger[opt]) for opt, api_key in TRIGGER_KEYS if trigger.get(opt) is not None)
    if trigger.get('on') is not None:
        out['on'] = trigger['on']
    return out


def dict_differs(desired, current):
    """Whether the provided dict (written as a whole) differs from the server's dict.

    The provided keys are compared by value; the keys of the server's dict the task no
    longer writes are cleared, so any of them holding a value counts as a change too.
    """
    current = current or {}
    for key, value in desired.items():
        if isinstance(value, list):
            if not same_set(value, current.get(key)):
                return True
        elif not same_value(value, current.get(key)):
            return True
    for key, value in current.items():
        if key in desired:
            continue
        if value not in (None, '', [], {}):
            return True
    return False


def find_entry(api, module, params):
    """The entry to manage, by uid or by scope, kind and title. None when there is none."""
    if params['uid']:
        return api.get_or_none(api.org_path('knowledge', params['uid']))
    if params['scope_type'] is None or params['kind'] is None:
        module.fail_json(msg='finding a knowledge entry without uid needs scope_type and kind')
    scope_uid = resolve_scope_uid(api, module, params['scope_type'], params['scope_uid'])
    query = {'scopeType': params['scope_type'], 'kind': params['kind']}
    if scope_uid:
        query['scopeUid'] = scope_uid
    entries = api.list(api.org_path('knowledge'), query)
    matches = []
    for entry in entries:
        if entry.get('scopeType') != params['scope_type'] or entry.get('kind') != params['kind']:
            continue
        if params['scope_type'] != 'org' and entry.get('scopeUid') != scope_uid:
            continue
        if params['kind'] in ('note', 'runbook') and params['title'] is not None \
                and entry.get('title') != params['title']:
            continue
        matches.append(entry)
    if len(matches) > 1:
        module.fail_json(msg='{0} knowledge entries match scope_type {1}, kind {2}{3}: pass uid to pick '
                             'one'.format(len(matches), params['scope_type'], params['kind'],
                                          ', title {0}'.format(params['title'])
                                          if params['title'] is not None else ''))
    return matches[0] if matches else None


def create_body(api, module, params, scope_uid):
    """The POST body of a new entry (without `status`, set with a PATCH when archived)."""
    if params['body'] is None:
        module.fail_json(msg='creating a knowledge entry needs body')
    validate_kind_rules(module, params['kind'], params, creating=True)
    body = {
        'scopeType': params['scope_type'],
        'kind': params['kind'],
        'body': params['body'],
    }
    if scope_uid:
        body['scopeUid'] = scope_uid
    if params['kind'] != 'context':
        body['title'] = params['title']
    if params['fields'] is not None and params['kind'] == 'context':
        body['fields'] = fields_payload(params['fields'])
    if params['trigger'] is not None and params['kind'] == 'runbook':
        body['trigger'] = trigger_payload(params['trigger'])
    return body


def replace_needed(api, module, params, current):
    """Whether the immutable scope or kind of the entry changed (delete and create then)."""
    current_type = current.get('scopeType')
    if params['scope_type'] is not None and params['scope_type'] != current_type:
        return True
    if params['kind'] is not None and params['kind'] != current.get('kind'):
        return True
    desired_type = params['scope_type'] or current_type
    # scope_uid may be given without scope_type: resolve it against the entry's own type.
    desired_scope = params['scope_uid'] if params['scope_uid'] is not None \
        else current.get('scopeUid')
    if desired_type != 'org':
        if resolve_scope_uid(api, module, desired_type, desired_scope) != current.get('scopeUid'):
            return True
    return False


def update_changes(params, current, kind):
    """The PATCH body: the provided options that differ from the entry."""
    changes = {}
    if params['body'] is not None and not same_value(params['body'], current.get('body')):
        changes['body'] = params['body']
    if params['title'] is not None and kind != 'context' \
            and not same_value(params['title'], current.get('title')):
        changes['title'] = params['title']
    if params['fields'] is not None and kind == 'context':
        desired = fields_payload(params['fields'])
        if dict_differs(desired, current.get('fields')):
            changes['fields'] = desired
    if params['trigger'] is not None and kind == 'runbook':
        desired = trigger_payload(params['trigger'])
        if dict_differs(desired, current.get('trigger')):
            changes['trigger'] = desired
    if params['status'] is not None and params['status'] != current.get('status'):
        changes['status'] = params['status']
    return changes


def main():
    argument_spec = dict(
        state=dict(type='str', default='present', choices=['present', 'absent']),
        uid=dict(type='str'),
        scope_type=dict(type='str', choices=['org', 'group', 'check']),
        scope_uid=dict(type='str'),
        kind=dict(type='str', choices=['context', 'note', 'runbook']),
        title=dict(type='str'),
        body=dict(type='str'),
        fields=dict(type='dict', options=dict(
            owner=dict(type='str'),
            access=dict(type='str'),
            logs=dict(type='str'),
            criticality=dict(type='str', choices=['low', 'medium', 'high', 'critical']),
        )),
        trigger=dict(type='dict', options=dict(
            check_types=dict(type='list', elements='str'),
            failure_reason_contains=dict(type='list', elements='str'),
            labels=dict(type='list', elements='str'),
            on=dict(type='str', choices=['incident', 'degraded', 'any']),
        )),
        status=dict(type='str', choices=['active', 'archived']),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(argument_spec=argument_spec, supports_check_mode=True)
    params = module.params
    api = SolidPingAPI(module)

    try:
        if params['scope_type'] == 'org' and params['scope_uid']:
            module.fail_json(msg='scope_uid is not used when scope_type is org')
        current = find_entry(api, module, params)
        if params['uid'] and current is None and params['state'] == 'present':
            module.fail_json(msg='no knowledge entry with the uid `{0}`'.format(params['uid']))

        if params['state'] == 'absent':
            if current is None:
                module.exit_json(changed=False, knowledge={})
            if not module.check_mode:
                api.delete(api.org_path('knowledge', current['uid']))
            module.exit_json(changed=True, knowledge={},
                             diff=dict(before=dict(uid=current.get('uid'), kind=current.get('kind'),
                                                   title=current.get('title')), after={}))

        # The kind rules hold for the kind of the entry (given, or read back).
        kind = params['kind'] or (current or {}).get('kind')
        if kind:
            validate_kind_rules(module, kind, params, creating=current is None)

        if current is None:
            if params['scope_type'] is None or params['kind'] is None:
                module.fail_json(msg='creating a knowledge entry needs scope_type and kind')
            scope_uid = resolve_scope_uid(api, module, params['scope_type'], params['scope_uid'])
            body = create_body(api, module, params, scope_uid)
            predicted = dict(body, uid=None, status=params['status'] or 'active', version=1)
            diff = dict(before={}, after=predicted)
            if module.check_mode:
                module.exit_json(changed=True, knowledge=predicted, diff=diff)
            entry = api.request('POST', api.org_path('knowledge'), body)
            # The create endpoint has no status: an archived entry is archived right after.
            if params['status'] == 'archived' and entry.get('status') != 'archived':
                entry = api.request('PATCH', api.org_path('knowledge', entry['uid']),
                                    {'status': 'archived'})
            module.exit_json(changed=True, knowledge=entry, diff=diff)

        if replace_needed(api, module, params, current):
            # scope_type, scope_uid and kind are immutable: delete and create.
            scope_uid = resolve_scope_uid(api, module, params['scope_type'] or current.get('scopeType'),
                                          params['scope_uid'] or current.get('scopeUid'))
            body = create_body(api, module, params, scope_uid)
            predicted = dict(body, uid=None, status=params['status'] or 'active', version=1)
            diff = dict(before=dict(uid=current.get('uid'), kind=current.get('kind'),
                                    title=current.get('title')), after=predicted)
            if not module.check_mode:
                api.delete(api.org_path('knowledge', current['uid']))
                entry = api.request('POST', api.org_path('knowledge'), body)
                if params['status'] == 'archived' and entry.get('status') != 'archived':
                    entry = api.request('PATCH', api.org_path('knowledge', entry['uid']),
                                        {'status': 'archived'})
                module.exit_json(changed=True, knowledge=entry, diff=diff)
            module.exit_json(changed=True, knowledge=predicted, diff=diff)

        changes = update_changes(params, current, kind)

        if not changes:
            module.exit_json(changed=False, knowledge=current)

        diff = diff_of(current, changes)
        predicted = dict(current, **changes)
        if module.check_mode:
            module.exit_json(changed=True, knowledge=predicted, diff=diff)

        entry = api.request('PATCH', api.org_path('knowledge', current['uid']), changes)
        module.exit_json(changed=True, knowledge=entry, diff=diff)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
