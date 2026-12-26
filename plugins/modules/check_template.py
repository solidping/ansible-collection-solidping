#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: check_template
short_description: Manage a SolidPing check template
version_added: 0.3.0
description:
  - Create, update or delete a check template of a SolidPing organization.
  - A template is a reusable check definition (type, config, period) other checks are created from,
    and that can stay linked to them. It is a check row the server keeps disabled and labelled
    C(solidping-template) - it never runs and is not monitored.
  - Two creation paths, mutually exclusive.
  - From a definition (preferred), with O(type) and O(config) (optionally O(period), O(name), O(slug),
    O(description)) - the module creates a short-lived disabled scratch check from them, saves it as
    a template and deletes the scratch check.
  - From an existing check, with O(source_check) - its uid or slug. The check is saved as a template
    (an independent copy; the source keeps running).
  - A template holds no secret - secret values written in O(config) are dropped by the server, and a
    later update that carries one is refused. Write the secrets on the checks made from the template
    (see the C(config_sensitive) option of the M(fclairamb.solidping.check) module).
  - Checks are created from a template with the C(template) option of the M(fclairamb.solidping.check)
    module.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  state:
    description:
      - V(present) creates or updates the template, V(absent) deletes it.
    type: str
    choices: [present, absent]
    default: present
  uid:
    description:
      - UID of an existing template. Takes precedence over O(slug) to find it.
    type: str
  slug:
    description:
      - URL-friendly identifier, unique in the organization. Identifies the template unless O(uid) is set.
      - Omitted at creation, the server derives it (C(<slug>-template) on the O(source_check) path,
        from the name on the definition path). Pass the returned C(slug) or C(uid) on later runs so
        the module finds the template again instead of creating another one.
      - Changing O(slug) or O(type) replaces the template (delete it and create it again).
    type: str
  name:
    description:
      - Display name. Defaults to the slug on the definition path, and to C(<name> (template)) on the
        O(source_check) path.
    type: str
  description:
    description:
      - What the template is for. An empty string clears it.
    type: str
  type:
    description:
      - Check type, for example V(http), V(tcp), V(dns). Required on the definition path (with
        O(config)); taken from the source check on the O(source_check) path.
      - Conflicts with O(source_check). Changing it replaces the template.
    type: str
  config:
    description:
      - Type-specific configuration, for example the C(url) of an V(http) check. Required on the
        definition path (with O(type)). Conflicts with O(source_check).
      - Only the keys written in the task are compared with the server, so defaults the server adds
        never show as a change.
    type: dict
  period:
    description:
      - Interval between two runs, as C(HH:MM:SS), for example V(00:05:00). Defaults to the server
        default (one minute), or the source check's period on the O(source_check) path.
    type: str
  source_check:
    description:
      - UID or slug of an existing check to save as a template (the check keeps running).
      - Conflicts with O(type) and O(config). Only applies at creation - it is ignored on an update
        of an existing template.
    type: str
  visibility:
    description:
      - Who can read the template. V(private) (members of its organization, the default), V(link)
        (anyone with its address, without signing in) or V(listed) (as V(link), and returned by the
        public list of shared templates, read by M(fclairamb.solidping.check_template_info)).
      - V(listed) needs a super admin. The M(fclairamb.solidping.check_template_info) module reads
        V(link) and V(listed) templates.
    type: str
    choices: [private, link, listed]
notes:
  - The scratch check of the definition path is created disabled and deleted right away; in check mode
    nothing is created. It has a deterministic slug (C(<slug[:32]>-scratch)) when O(slug) is set, so a
    leftover from a failed run is deleted before the retry.
'''

EXAMPLES = r'''
- name: A check template, from a definition
  fclairamb.solidping.check_template:
    slug: login
    name: Login page
    description: Signs in on the SSO of acme.com and expects a redirect.
    type: http
    period: "00:05:00"
    config:
      url: https://sso.acme.com/protocol/openid-connect/auth

- name: A template from an existing check, readable by anyone with its address
  fclairamb.solidping.check_template:
    source_check: website
    slug: website-template
    visibility: link

- name: Update the config of a template
  fclairamb.solidping.check_template:
    slug: login
    config:
      url: https://sso.acme.com/protocol/openid-connect/auth2

- name: Remove a template
  fclairamb.solidping.check_template:
    slug: login
    state: absent
'''

RETURN = r'''
check_template:
  description:
    - The template check row as the server returns it, with its C(template) object (the visibility,
      the C(expectedSecrets)). In check mode, the predicted template.
    - Empty when O(state=absent).
  returned: always
  type: dict
  sample:
    uid: 0b6f7c1e-2d4a-4c8e-9a51-7f3f2c1d9e00
    slug: login
    name: Login page
    type: http
    enabled: false
    period: "00:05:00"
    config:
      url: https://sso.acme.com/protocol/openid-connect/auth
    template:
      visibility: private
'''

import random

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    changed_fields,
    compact,
    diff_of,
    fail_api,
    solidping_argument_spec,
    subset_matches,
)

COMPARATORS = {
    'config': subset_matches,
}


def scratch_slug(params):
    """The slug of the short-lived scratch check of the definition path."""
    if params['slug']:
        return params['slug'][:32] + '-scratch'
    suffix = ''.join(random.choice('0123456789abcdef') for i in range(6))
    return 'it-tpl-{0}'.format(suffix)


def predicted_template(params, visibility=None):
    """The template as it will read once created from a definition."""
    visibility = visibility or params['visibility'] or 'private'
    out = {
        'slug': params['slug'],
        'name': params['name'] or params['slug'],
        'description': params['description'],
        'type': params['type'],
        'config': params['config'],
        'enabled': False,
        'template': {'visibility': visibility},
        'labels': {'solidping-template': visibility},
    }
    if params['period']:
        out['period'] = params['period']
    return compact(out)


def desired_update(params):
    """API keys of an existing template the task manages (None = not managed)."""
    return {
        'name': params['name'],
        'description': params['description'],
        'period': params['period'],
        'config': params['config'],
    }


def create_template(module, api, params, check_mode):
    """The two creation paths. Returns the template row (predicted in check mode)."""
    overrides = compact({'name': params['name'], 'slug': params['slug'],
                         'description': params['description']})

    if params['source_check']:
        source = api.get_or_none(api.org_path('checks', params['source_check']))
        if source is None:
            module.fail_json(msg='no check with the uid or slug `{0}` (source_check)'.format(
                params['source_check']))
        if not check_mode:
            return api.request('POST', api.org_path('checks', source['uid'], 'template'), overrides)
        # Prediction from the source check, without creating anything.
        slug = params['slug'] or (source.get('slug') or '') + '-template'
        out = {
            'slug': slug,
            'name': params['name'] or '{0} (template)'.format(source.get('name') or slug),
            'description': (params['description'] if params['description'] is not None
                            else source.get('description')),
            'type': source.get('type'),
            'config': source.get('config'),
            'period': params['period'] or source.get('period'),
            'enabled': False,
            'template': {'visibility': params['visibility'] or 'private'},
            'labels': {'solidping-template': params['visibility'] or 'private'},
        }
        return compact(out)

    # Definition path: a disabled scratch check, saved as a template, deleted.
    predicted = predicted_template(params)
    if check_mode:
        return predicted
    scratch = scratch_slug(params)
    body = {
        'type': params['type'],
        'enabled': False,
        'name': params['name'] or params['slug'],
        'slug': scratch,
        'config': params['config'],
    }
    if params['period']:
        body['period'] = params['period']
    # A leftover scratch check of a failed run would collide on the slug.
    api.delete(api.org_path('checks', scratch))
    created = api.request('POST', api.org_path('checks'), body)
    try:
        tpl = api.request('POST', api.org_path('checks', created['uid'], 'template'), overrides)
    except SolidPingError:
        try:
            api.delete(api.org_path('checks', created['uid']))
        except SolidPingError:
            module.warn('the scratch check `{0}` could not be deleted after the failure; '
                        'delete it by hand before retrying'.format(scratch))
        raise
    api.delete(api.org_path('checks', created['uid']))
    return tpl


def main():
    argument_spec = dict(
        state=dict(type='str', default='present', choices=['present', 'absent']),
        uid=dict(type='str'),
        slug=dict(type='str'),
        name=dict(type='str'),
        description=dict(type='str'),
        type=dict(type='str'),
        config=dict(type='dict'),
        period=dict(type='str'),
        source_check=dict(type='str'),
        visibility=dict(type='str', choices=['private', 'link', 'listed']),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(
        argument_spec=argument_spec,
        mutually_exclusive=[('source_check', 'type'), ('source_check', 'config')],
        supports_check_mode=True,
    )
    params = module.params
    api = SolidPingAPI(module)

    try:
        ref = params['uid'] or params['slug']
        current = api.get_or_none(api.org_path('checks', ref)) if ref else None
        if current is not None and not current.get('template'):
            module.fail_json(msg='the check `{0}` is not a template'.format(current.get('slug')))

        if params['state'] == 'absent':
            if not ref:
                module.fail_json(msg='state=absent needs uid or slug to identify the template')
            if current is None:
                module.exit_json(changed=False, check_template={})
            if not module.check_mode:
                api.delete(api.org_path('checks', current['uid']))
            module.exit_json(changed=True, check_template={}, diff=dict(before=current, after={}))

        if not params['source_check'] and (params['type'] is None or params['config'] is None) \
                and current is None:
            module.fail_json(msg='creating a template needs `type` and `config` (definition path), '
                                 'or `source_check`')

        if current is None:
            created = create_template(module, api, params, module.check_mode)
            result = dict(created)
            changed = True
            # The visibility the server defaults to (private) only moves when asked.
            if params['visibility'] and params['visibility'] != \
                    (created.get('template') or {}).get('visibility'):
                if not module.check_mode:
                    result = api.request('PUT', api.org_path('checks', result['uid'],
                                                             'template', 'visibility'),
                                         dict(visibility=params['visibility']))
                result['template'] = dict(result.get('template') or {}, visibility=params['visibility'])
            module.exit_json(changed=changed, check_template=result,
                             diff=dict(before={}, after=dict(result)))

        # Existing template: a slug or type change replaces it (delete + create).
        if any(params[opt] is not None and params[opt] != current.get(opt) for opt in ('slug', 'type')):
            if not params['source_check'] and (params['type'] is None or params['config'] is None):
                module.fail_json(msg='changing the slug or type replaces the template: pass `type` and '
                                     '`config` (definition path), or `source_check`')
            if not module.check_mode:
                api.delete(api.org_path('checks', current['uid']))
            created = create_template(module, api, params, module.check_mode)
            module.exit_json(changed=True, check_template=dict(created),
                             diff=dict(before=current, after=dict(created)))

        changes = changed_fields(current, desired_update(params), COMPARATORS)
        visibility_change = params['visibility'] is not None and params['visibility'] != \
            (current.get('template') or {}).get('visibility')

        if not changes and not visibility_change:
            module.exit_json(changed=False, check_template=dict(current))

        result = dict(current, **changes)
        if visibility_change:
            result['template'] = dict(current.get('template') or {}, visibility=params['visibility'])
        diff = diff_of(current, changes)
        if module.check_mode:
            module.exit_json(changed=True, check_template=result, diff=diff)

        if changes:
            result = api.request('PATCH', api.org_path('checks', current['uid']), changes)
        if visibility_change:
            result = api.request('PUT', api.org_path('checks', current['uid'], 'template', 'visibility'),
                                 dict(visibility=params['visibility']))
        module.exit_json(changed=True, check_template=dict(result), diff=diff)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
