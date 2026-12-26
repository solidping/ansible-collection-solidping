#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: private_region_key
short_description: Manage the shared region key of a SolidPing private region
version_added: 0.3.0
description:
  - Set, rotate or remove the shared region key of a private region (key mode V(shared)), the
    hybrid age key agents use to unseal the secrets of their checks.
  - These endpoints are served by SolidPing 0.73 although the OpenAPI document does not list them.
  - This module generates no key. The operator generates the hybrid age keypair offline
    (C(solidping agent region-key generate) or the dashboard) and passes only the PUBLIC
    C(recipient) (V(age1pq1...)). The secret identity stays with the operator and is given to the
    agents (C(SP_AGENT_REGION_KEYS)). The server refuses classic (non-hybrid) recipients.
  - Rotating to a different recipient makes the existing secrets unsealable by the agents until
    they receive the new identity.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  state:
    description:
      - V(present) sets or rotates the region key, V(absent) removes it (back to a key per agent).
    type: str
    choices: [present, absent]
    default: present
  region:
    description:
      - Slug of the private region owning the key (one shared key per region).
      - Required.
    type: str
    required: true
  recipient:
    description:
      - Public hybrid age recipient (V(age1pq1...)) to register on the region.
      - Required for O(state=present). When a key is already registered with the same recipient,
        nothing is sent to the server.
    type: str
  force:
    description:
      - Register the key even when the active agents of the region do not advertise it yet
        (the server otherwise answers 409 C(REGION_KEY_NOT_DISTRIBUTED)). Their checks fail until
        they receive the new identity and restart.
      - Only sent when writing the key.
    type: bool
    default: false
notes:
  - The current key state is read from the private-regions list (the API has no GET-by-slug for
    the key) - C(regionKey) (C(recipient), C(fingerprint), C(createdAt)), C(keyMode),
    C(agentsWithRegionKey), C(checksNeedingReseal) and C(regionKeyClassic).
'''

EXAMPLES = r'''
- name: A shared region key generated offline
  fclairamb.solidping.private_region_key:
    region: private-datacenter
    recipient: age1pq1smrr8ax38fxnnfm77jexs5jyy7kgk9zh5sr24d9evnpfwf6jccd62hg

- name: Rotate it even though the agents do not advertise the new key yet
  fclairamb.solidping.private_region_key:
    region: private-datacenter
    recipient: age1pq1qy78w5mzwjkt9ka2tx3wvhzxfn3vmqvq7rnnj0t8n9t6yc2svqzv
    force: true

- name: Remove it (back to a key per agent)
  fclairamb.solidping.private_region_key:
    region: private-datacenter
    state: absent
'''

RETURN = r'''
private_region_key:
  description:
    - The region key state - C(region), C(keyMode), C(recipient), C(fingerprint), C(createdAt),
      C(agentsWithRegionKey), C(checksNeedingReseal) and C(regionKeyClassic) when the server
      returns it. Empty when the key is absent.
    - In check mode, the predicted key (the fingerprint and creation time are only known after
      the write).
  returned: always
  type: dict
  sample:
    region: "@private-datacenter"
    keyMode: shared
    recipient: age1pq1smrr8ax38fxnnfm77jexs5jyy7kgk9zh5sr24d9evnpfwf6jccd62hg
    fingerprint: 66d5126469bb34a4
    createdAt: "2026-12-22T02:43:17.761987Z"
    agentsWithRegionKey: 2
    checksNeedingReseal: 0
'''

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    diff_of,
    fail_api,
    find_one,
    same_value,
    solidping_argument_spec,
)


def find_region(api, slug):
    return find_one(api.list(api.org_path('private-regions')), 'slug', slug, 'private regions')


def key_state(region):
    """The module view of the key state of a region row."""
    key = region.get('regionKey') or {}
    return dict(
        region=region.get('region') or '@{0}'.format(region['slug']),
        keyMode=region.get('keyMode'),
        recipient=key.get('recipient'),
        fingerprint=key.get('fingerprint'),
        createdAt=key.get('createdAt'),
        agentsWithRegionKey=region.get('agentsWithRegionKey'),
        checksNeedingReseal=region.get('checksNeedingReseal'),
        regionKeyClassic=region.get('regionKeyClassic'),
    )


def fail_region_key(module, error):
    """Add the `force` hint to the 409 REGION_KEY_NOT_DISTRIBUTED answer."""
    if getattr(error, 'status', None) == 409:
        error = SolidPingError(
            '{0}: pass `force: true` to register the key anyway - give the new identity to the '
            'agents (SP_AGENT_REGION_KEYS) and restart them, their checks fail until then'
            .format(error), status=409, code=getattr(error, 'code', None), body=error.body)
    fail_api(module, error)


def main():
    argument_spec = dict(
        state=dict(type='str', default='present', choices=['present', 'absent']),
        region=dict(type='str', required=True),
        recipient=dict(type='str'),
        force=dict(type='bool', default=False),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(argument_spec=argument_spec, supports_check_mode=True)
    params = module.params
    api = SolidPingAPI(module)

    try:
        current = find_region(api, params['region'])
        if current is None:
            module.fail_json(msg='no private region with the slug `{0}`: create it with the '
                                 'private_region module first'.format(params['region']))
        state = key_state(current)

        if params['state'] == 'absent':
            if state['recipient'] is None:
                module.exit_json(changed=False, private_region_key=state)
            before = dict(state)
            empty = dict(region=state['region'], keyMode=None, recipient=None, fingerprint=None,
                         createdAt=None, agentsWithRegionKey=None, checksNeedingReseal=None,
                         regionKeyClassic=None)
            if module.check_mode:
                state = empty
            else:
                api.delete(api.org_path('private-regions', params['region'], 'region-key'))
                state = key_state(find_region(api, params['region']))
            return module.exit_json(
                changed=True, private_region_key=state, diff=dict(before=before, after={}))

        if not params['recipient']:
            module.fail_json(msg='state=present requires the public hybrid age `recipient` '
                                 '(age1pq1...) of a key generated offline '
                                 '(solidping agent region-key generate)')

        if same_value(params['recipient'], state['recipient']):
            module.exit_json(changed=False, private_region_key=state)

        body = dict(recipient=params['recipient'])
        if params['force']:
            body['force'] = True
        predicted = dict(state, recipient=params['recipient'], fingerprint=None, createdAt=None,
                         keyMode='shared')
        diff = diff_of(state, dict(recipient=params['recipient']))
        if module.check_mode:
            return module.exit_json(changed=True, private_region_key=predicted, diff=diff)
        try:
            api.request('PUT', api.org_path('private-regions', params['region'], 'region-key'), body)
        except SolidPingError as e:
            fail_region_key(module, e)
        state = key_state(find_region(api, params['region']))
        module.exit_json(changed=True, private_region_key=state, diff=diff)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
