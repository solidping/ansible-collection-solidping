#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: system_regions
short_description: Manage the cloud regions of a SolidPing instance
version_added: 0.3.0
description:
  - Set the cloud region list of a self-hosted instance and the regions a check created without
    regions runs from. There is one per instance; there is no state to remove, the last state
    stays on the server when the task goes away.
  - Requires a super admin token.
  - When the C(SP_REGIONS) environment variable owns the region list on the server
    (C(managedByEnv)), the server rewrites the list at every boot and the module refuses to
    write it. Clear C(SP_REGIONS) to manage the list with Ansible.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  regions:
    description:
      - The cloud regions, in the order they are shown. O(default_regions) must only name
        regions of this list.
      - O(regions.slug) of a region, up to 63 lowercase letters, digits, dots, hyphens and
        underscores, starting with a letter or a digit. Unique, and a region cannot be removed
        while checks, jobs or live workers still use it.
      - O(regions.name) and O(regions.emoji) are optional. An omitted one keeps the stored value
        (the display name falls back to the slug when none was ever set); an empty string clears
        it. The module always sends the effective values, as the server clears what the request
        omits.
    type: list
    elements: dict
    required: true
    suboptions:
      slug:
        description: Slug of the region.
        type: str
        required: true
      name:
        description: Display name; falls back to the slug when unset.
        type: str
      emoji:
        description: Emoji shown with the region.
        type: str
  default_regions:
    description:
      - Regions a check created without regions runs from; every value must name a region of
        O(regions). An empty list means every region.
    type: list
    elements: str
    required: true
notes:
  - On SolidPing 0.73.0 the server answers C(500) when the task clears O(default_regions) while
    no default was ever stored on it (the clear fails after the region list was written, so the
    change may be half-applied). The module retries such a write by storing a default first;
    the workaround becomes unnecessary once the server is fixed.
'''

EXAMPLES = r'''
- name: The cloud regions of the instance and what a check without regions runs from
  fclairamb.solidping.system_regions:
    regions:
      - slug: default
        name: Default
        emoji: "📍"
      - slug: eu-west
        name: Europe (West)
        emoji: "🇪🇺"
    default_regions:
      - eu-west

- name: Keep the stored name and emoji of a region, add one more
  fclairamb.solidping.system_regions:
    regions:
      - slug: default
      - slug: eu-west
      - slug: "@office-paris"
    default_regions:
      - eu-west
'''

RETURN = r'''
system_regions:
  description:
    - The region configuration as the server returns it. In check mode, the predicted one.
  returned: always
  type: dict
  sample:
    regions:
      - slug: default
        name: Default
        emoji: "📍"
      - slug: eu-west
        name: Europe (West)
        emoji: "🇪🇺"
    defaultRegions: [eu-west]
    managedByEnv: false
'''

import re

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    same_set,
    same_value,
    solidping_argument_spec,
)

SLUG_RE = re.compile(r'^[a-z0-9][a-z0-9._-]{0,62}$')
CLEAR_BUG = 'failed to clear system default regions'


def super_admin_hint(e):
    """Message of an API error, with the super-admin hint on a 403."""
    message = str(e)
    if getattr(e, 'status', None) == 403:
        message += ' (the system endpoints are instance-wide: a super admin token is required)'
    return message


def normalize_regions(regions):
    """The region list with the server normalization applied (name falls back to the slug)."""
    return [dict(slug=r.get('slug'), name=r.get('name') or r.get('slug'), emoji=r.get('emoji') or '')
            for r in regions or []]


def effective_regions(desired, current_by_slug):
    """The desired region list, with omitted names and emojis filled from the stored values."""
    out = []
    for r in desired or []:
        slug = r.get('slug')
        stored = current_by_slug.get(slug) or {}
        name = r.get('name') if r.get('name') is not None else stored.get('name') or slug
        emoji = r.get('emoji') if r.get('emoji') is not None else stored.get('emoji') or ''
        # The server falls back to the slug for an unset/empty name and to an empty emoji when
        # cleared: normalize so an explicit "" compares equal to what the server stores.
        out.append(dict(slug=slug, name=name or slug, emoji=emoji or ''))
    return out


def main():
    argument_spec = dict(
        regions=dict(type='list', elements='dict', required=True, options=dict(
            slug=dict(type='str', required=True),
            name=dict(type='str'),
            emoji=dict(type='str'),
        )),
        default_regions=dict(type='list', elements='str', required=True),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(argument_spec=argument_spec, supports_check_mode=True)
    params = module.params
    api = SolidPingAPI(module)

    try:
        current = api.request('GET', '/api/v1/system/regions') or {}
        current_regions = normalize_regions(current.get('regions'))
        current_by_slug = dict((r['slug'], r) for r in current_regions)

        for r in params['regions']:
            if not SLUG_RE.match(r['slug']):
                module.fail_json(msg='the region slug must match ^[a-z0-9][a-z0-9._-]{{0,62}}$ '
                                     '(lowercase, 63 characters maximum), got `{0}`'.format(r['slug']))
        slugs = [r['slug'] for r in params['regions']]
        if len(set(slugs)) != len(slugs):
            module.fail_json(msg='the region slugs must be unique')
        unknown = [d for d in params['default_regions'] if d not in slugs]
        if unknown:
            module.fail_json(msg='every entry of default_regions must name a region of `regions`, '
                                 'unknown: {0}'.format(', '.join(unknown)))

        regions = effective_regions(params['regions'], current_by_slug)
        defaults = params['default_regions']

        changed = not (same_value(regions, current_regions) and same_set(defaults, current.get('defaultRegions')))
        if current.get('managedByEnv') and changed:
            module.fail_json(msg='the region list is managed by the environment: SP_REGIONS is set on the '
                                 'server and rewrites it at every boot, so Ansible refuses to write it. '
                                 'Clear SP_REGIONS to manage the list with Ansible.')

        if not changed:
            module.exit_json(changed=False, system_regions=current)

        diff = dict(before=dict(regions=current.get('regions'), defaultRegions=current.get('defaultRegions')),
                    after=dict(regions=regions, defaultRegions=defaults))
        if module.check_mode:
            predicted = dict(current, regions=regions, defaultRegions=defaults)
            module.exit_json(changed=True, system_regions=predicted, diff=diff)

        body = dict(regions=regions, defaultRegions=defaults)
        try:
            updated = api.request('PUT', '/api/v1/system/regions', body)
        except SolidPingError as e:
            # 0.73.0 bug: clearing the default regions fails when none was ever stored (the
            # region list was already written). Retry by storing a default first, then
            # clearing it, which the server accepts.
            if defaults or CLEAR_BUG not in str(e):
                raise
            api.request('PUT', '/api/v1/system/regions', dict(body, defaultRegions=[slugs[0]]))
            updated = api.request('PUT', '/api/v1/system/regions', body)
        module.exit_json(changed=True, system_regions=updated, diff=diff)
    except SolidPingError as e:
        module.fail_json(msg=super_admin_hint(e), status=getattr(e, 'status', None))


if __name__ == '__main__':
    main()
