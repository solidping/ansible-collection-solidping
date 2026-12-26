#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: check
short_description: Manage a SolidPing monitoring check
version_added: 0.1.0
description:
  - Create, update or delete a check (HTTP, TCP, DNS, heartbeat, ...) of a SolidPing organization.
  - The check is identified by O(slug), or by O(uid) to rename its slug.
  - Only the options set in the task are compared with the server, so defaults the server adds never
    show as a change. Inside O(config), only the keys written in the task are compared.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  state:
    description:
      - V(present) creates or updates the check, V(absent) deletes it.
    type: str
    choices: [present, absent]
    default: present
  slug:
    description:
      - URL-friendly identifier, unique in the organization. Identifies the check unless O(uid) is set.
      - Required to create a check.
    type: str
  uid:
    description:
      - UID of an existing check. Takes precedence over O(slug) to find the check.
    type: str
  name:
    description:
      - Display name. Derived from the target by the server when omitted at creation.
    type: str
  description:
    description:
      - What the check monitors. An empty string clears it.
    type: str
  type:
    description:
      - Check type, for example V(http), V(tcp), V(icmp), V(dns), V(ssl), V(heartbeat) or V(domain).
      - Required to create a check, unless it is created from a template (O(template) or
        O(template_document)) - the type then comes from the template. It cannot change afterwards,
        delete the check and create it again.
    type: str
  config:
    description:
      - Type-specific configuration, for example the C(url) of an V(http) check.
      - Required to create a check, unless it is created from a template - the config is then merged
        over the template's (objects key by key, scalars and arrays replaced), so only what differs
        goes here.
    type: dict
  config_sensitive:
    description:
      - Secret configuration keys (passwords, tokens), merged over O(config) when the check is written.
      - The server never returns them, so they cannot be compared. See O(secrets_update).
    type: dict
  secrets_update:
    description:
      - V(on_create) sends O(config_sensitive) only when the check is created (and when O(config) changes
        anyway). V(always) sends it on every run, which then always reports a change.
    type: str
    choices: [on_create, always]
    default: on_create
  enabled:
    description:
      - Whether the check runs. A new check is enabled unless this is V(false).
    type: bool
  period:
    description:
      - Interval between two runs, as C(HH:MM:SS), for example V(00:01:00).
    type: str
  regions:
    description:
      - Region slugs the check runs from. Setting it pins the check to these regions.
    type: list
    elements: str
  placement:
    description:
      - V(pinned) (O(regions) never moves) or V(auto) (the scheduler picks O(region_count) healthy regions).
    type: str
    choices: [pinned, auto]
  region_count:
    description:
      - Automatic placement only, how many regions run the check.
    type: int
  labels:
    description:
      - Key-value labels, used to filter checks and to feed status page section selectors.
      - Replaces every label of the check. An empty dict removes them.
    type: dict
  check_group:
    description:
      - UID or slug of the check group of the check. An empty string removes it from its group.
    type: str
  escalation_policy_uid:
    description:
      - UID of the escalation policy of the check. An empty string goes back to the inherited policy.
    type: str
  degraded_enabled:
    description:
      - Whether the check can be in the degraded state, between up and down.
    type: bool
    version_added: 0.2.0
  degraded_failures:
    description:
      - Failed runs, among the last O(degraded_failures_window), that make the check degraded.
    type: int
    version_added: 0.2.0
  degraded_failures_window:
    description:
      - Number of recent runs O(degraded_failures) counts in.
    type: int
    version_added: 0.2.0
  degraded_slow:
    description:
      - Slow runs, among the last O(degraded_slow_window), that make the check degraded.
    type: int
    version_added: 0.2.0
  degraded_slow_window:
    description:
      - Number of recent runs O(degraded_slow) counts in.
    type: int
    version_added: 0.2.0
  slow_threshold_ms:
    description:
      - Duration in milliseconds above which a run is slow.
    type: int
    version_added: 0.2.0
  fail_quorum:
    description:
      - Regions that must fail before an incident opens. V(default) (the server default), V(all), V(majority),
        or a number of regions from 1 to 100.
    type: str
    version_added: 0.2.0
  flap_backoff_factor:
    description:
      - Factor the recovery delay grows by each time the check flaps.
    type: int
    version_added: 0.2.0
  flapping_window_seconds:
    description:
      - Window, in seconds, in which state changes count as flapping.
    type: int
    version_added: 0.2.0
  max_recovery_multiplier:
    description:
      - Upper bound of the recovery delay growth.
    type: int
    version_added: 0.2.0
  region_pool:
    description:
      - Regions the automatic placement (O(placement=auto)) picks from. An empty list allows every region.
    type: list
    elements: str
    version_added: 0.2.0
  region_spread:
    description:
      - Offset between the runs of the regions, as V(HH:MM:SS). An empty string runs them together.
    type: str
    version_added: 0.2.0
  reminder_interval_seconds:
    description:
      - Notify again every this many seconds while an incident stays open and unacknowledged. V(0) turns
        reminders off, otherwise 900 to 86400. Omitted, the check keeps its value (the organization default
        when never set).
    type: int
    version_added: 0.2.0
  traceroute_on_failure:
    description:
      - Capture a traceroute when a network failure opens an incident. V(inherit) follows the organization
        setting.
    type: str
    choices: [inherit, 'on', 'off']
    version_added: 0.2.0
  dependencies:
    description:
      - Outgoing dependencies of the check, the checks it depends on. Only outgoing edges can be declared
        here; a check that depends on this one declares the edge in its own O(dependencies).
      - Every entry has O(dependencies[].parent), the UID or slug of the parent check, O(dependencies[].kind),
        V(hard) or V(soft), and an optional O(dependencies[].description).
      - Omitting the option leaves the dependencies untouched (unmanaged, never a drift). Setting it - even
        to V([]) - reconciles them exactly, comparing by parent check slug missing edges are created, changed
        edges are updated, extra edges are deleted. V([]) removes every dependency.
      - The server warns when a hard parent cannot detect an outage within the confirmation margin of the
        check; the module surfaces these warnings with a warning message.
    type: list
    elements: dict
    suboptions:
      parent:
        description:
          - UID or slug of the parent check this check depends on.
        type: str
        required: true
      kind:
        description:
          - V(hard) fails this check when the parent fails, V(soft) only delays the confirmation.
        type: str
        choices: [hard, soft]
        required: true
      description:
        description:
          - Note attached to the dependency. An empty string clears it.
        type: str
    version_added: 0.2.0
  channels:
    description:
      - Notification channels that receive the alerts of the check, given by UID or name.
      - Omitting the option leaves the routing untouched (unmanaged, never a drift). Setting it - even to
        V([]) - replaces the routing exactly. V([]) detaches every channel. Only notify-capable channels
        (webhook, email, chat) can be attached, not event-source integrations.
    type: list
    elements: str
    version_added: 0.2.0
  template:
    description:
      - Create the check from a check template (see M(fclairamb.solidping.check_template)) -
        C(<org>/<slug>) of a template of this instance (the type, the period and the config of the
        template are the base of the check; O(config) merges over the template's), or the https URL of
        a template document served by another instance - a URL needs O(template_document) and
        O(template_hash).
      - Conflicts with O(type) at creation (the type comes from the template). Changing it replaces the
        check (delete it and create it again from the template). On an existing check, a O(template)
        that does not match what the check was made from replaces it too.
    type: str
    version_added: 0.3.0
  template_document:
    description:
      - The template document to create the check from, as returned by
        M(fclairamb.solidping.check_template_info) for a template of another instance. Needs
        O(template_hash), which the server verifies against the document it receives.
      - Conflicts with a O(template) reference written as C(<org>/<slug>), and with O(type). Changing
        it replaces the check.
    type: dict
    version_added: 0.3.0
  template_hash:
    description:
      - The hash returned with the template document (the C(template.hash) of
        M(fclairamb.solidping.check_template_info)). Required with O(template_document).
    type: str
    version_added: 0.3.0
  template_linked:
    description:
      - Whether the check stays linked to its template - the server then updates it when the template
        propagates. Defaults to V(true) for a template of the organization (the server default when the
        option is omitted), V(false) otherwise.
      - Setting it to V(false) detaches the check from the template in place - the check keeps a frozen
        copy of the template (see C(templateSource) in the return values) and the template no longer
        reaches it. Setting it back to V(true) after a detach is refused - there is no attach API,
        create the check again.
    type: bool
    version_added: 0.3.0
'''

EXAMPLES = r'''
- name: Monitor the website every minute
  fclairamb.solidping.check:
    url: https://solidping.acme.com
    org: acme
    token: "{{ solidping_token }}"
    slug: website
    name: Website
    type: http
    config:
      url: https://www.acme.com
    period: "00:01:00"
    labels:
      env: prod

- name: Check an API with a bearer token kept out of the logs
  fclairamb.solidping.check:
    slug: api
    type: http
    config:
      url: https://api.acme.com/health
    config_sensitive:
      headers:
        Authorization: "Bearer {{ api_token }}"
  no_log: true

- name: Make the check depend on its database, and route its alerts
  fclairamb.solidping.check:
    slug: website
    dependencies:
      - parent: database
        kind: hard
        description: Fails with the database
    channels:
      - on-call-webhook

- name: Remove an old check
  fclairamb.solidping.check:
    slug: legacy-website
    state: absent

- name: Create a check from a template, staying linked to it
  fclairamb.solidping.check:
    slug: login-staging
    template: acme/login
    config:
      url: https://sso.staging.acme.com/protocol/openid-connect/auth

- name: Detach a check from its template (it keeps a frozen copy)
  fclairamb.solidping.check:
    slug: login-staging
    template_linked: false
'''

RETURN = r'''
check:
  description:
    - The check as the server returns it. In check mode, the predicted check.
    - Empty when O(state=absent).
  returned: always
  type: dict
  sample:
    uid: 0b6f7c1e-2d4a-4c8e-9a51-7f3f2c1d9e00
    slug: website
    name: Website
    type: http
    config:
      url: https://www.acme.com
    enabled: true
    period: "00:01:00"
    labels:
      env: prod
    dependencies:
      - parent: database
        kind: hard
        description: Fails with the database
    channels:
      - 32e0f424-438d-46d0-baaa-1260e023dbba
    templateSource:
      kind: linked
      ref: acme/login
      hash: d5835b3ab086c1b5a6ec67c69413711589cc206f0c9fd949afa41cb6a01d2b4d
  contains:
    dependencies:
      description:
        - The outgoing dependencies of the check, compared by parent check slug.
      returned: when O(dependencies) is set
      type: list
      elements: dict
      contains:
        parent:
          description: Slug of the parent check.
          type: str
          sample: database
        kind:
          description: V(hard) or V(soft).
          type: str
          sample: hard
        description:
          description: Note attached to the dependency, empty when there is none.
          type: str
          sample: Fails with the database
    channels:
      description:
        - UIDs of the notification channels of the check, as the server read them back.
      returned: when O(channels) is set
      type: list
      elements: str
      sample:
        - 32e0f424-438d-46d0-baaa-1260e023dbba
    templateSource:
      description:
        - The template the check was made from, as the server wrote it. Absent on an ordinary check.
      returned: when the check was created from a template
      type: dict
      sample:
        kind: linked
        ref: acme/login
        hash: d5835b3ab086c1b5a6ec67c69413711589cc206f0c9fd949afa41cb6a01d2b4d
      contains:
        kind:
          description:
            - V(linked) while the template still reaches the check, V(source) once detached or created
              unlinked.
          type: str
          sample: linked
        ref:
          description:
            - The template, as C(<org>/<slug>) or an https URL.
          type: str
          sample: acme/login
        hash:
          description:
            - The hash of the template's type, config and period at creation.
          type: str
        state:
          description:
            - V(upToDate) when the check's hash equals the template's current one, V(behind) otherwise,
              V(orphan) when the template no longer exists. Only present on a read.
          type: str
          sample: upToDate
'''

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    changed_fields,
    compact,
    diff_of,
    fail_api,
    find_one,
    mask_secrets,
    same_set,
    same_value,
    solidping_argument_spec,
    subset_matches,
)


def build_desired(api, params):
    """API keys the task manages (None = not managed)."""
    group = params['check_group']
    if group:
        group = api.resolve_check_group_uid(group)
    return {
        'slug': params['slug'],
        'name': params['name'],
        'description': params['description'],
        'enabled': params['enabled'],
        'period': params['period'],
        'regions': params['regions'],
        'placement': params['placement'],
        'regionCount': params['region_count'],
        'labels': params['labels'],
        'checkGroupUid': group,
        'escalationPolicyUid': params['escalation_policy_uid'],
        'config': params['config'],
        'degradedEnabled': params['degraded_enabled'],
        'degradedFailures': params['degraded_failures'],
        'degradedFailuresWindow': params['degraded_failures_window'],
        'degradedSlow': params['degraded_slow'],
        'degradedSlowWindow': params['degraded_slow_window'],
        'slowThresholdMs': params['slow_threshold_ms'],
        'failQuorum': fail_quorum_value(params['fail_quorum']),
        'flapBackoffFactor': params['flap_backoff_factor'],
        'flappingWindowSeconds': params['flapping_window_seconds'],
        'maxRecoveryMultiplier': params['max_recovery_multiplier'],
        'regionPool': params['region_pool'],
        'regionSpread': params['region_spread'],
        'reminderIntervalSeconds': params['reminder_interval_seconds'],
        'tracerouteOnFailure': params['traceroute_on_failure'],
    }


def fail_quorum_value(value):
    """The O(fail_quorum) to send: a keyword, or a number of regions."""
    if value is None:
        return None
    if value.isdigit():
        return int(value)
    return value


def same_quorum(desired, current):
    """The server omits the quorum when it is the default."""
    if current is None or current == '':
        current = 'default'
    return same_value(desired, current)


COMPARATORS = {
    'config': subset_matches,
    'regions': same_set,
    'regionPool': same_set,
    'failQuorum': same_quorum,
}


def desired_dependencies(api, params, module):
    """The O(dependencies) option resolved to {parent slug: {uid, kind, description}}.

    One GET per parent yields both its uid and its slug. None when the option
    is omitted: the dependencies are unmanaged.
    """
    if params['dependencies'] is None:
        return None
    out = {}
    for dep in params['dependencies']:
        parent = api.get_or_none(api.org_path('checks', dep['parent']))
        if parent is None:
            module.fail_json(msg='no check with the uid or slug `{0}` (dependencies[].parent)'.format(dep['parent']))
        if parent['slug'] in out:
            module.fail_json(msg='`dependencies` contains the parent check `{0}` more than once'.format(dep['parent']))
        out[parent['slug']] = dict(uid=parent['uid'], kind=dep['kind'], description=dep.get('description') or '')
    return out


def dependency_ops(desired, current_edges):
    """The reconciliation of desired edges (slug -> value) to the server edges.

    Returns `{add, patch, delete}`: slugs to create, edges (uid, slug, kind,
    description) to update and edges (uid, slug) to remove. The comparison is
    by parent slug and content, the edge uids never matter.
    """
    by_slug = dict((edge['parentCheck']['slug'], edge) for edge in current_edges or [])
    ops = dict(add=[], patch=[], delete=[])
    for slug in sorted(desired):
        want = desired[slug]
        edge = by_slug.pop(slug, None)
        if edge is None:
            ops['add'].append(slug)
        elif edge.get('kind') != want['kind'] or (edge.get('description') or '') != want['description']:
            ops['patch'].append(dict(uid=edge['uid'], slug=slug, kind=want['kind'], description=want['description']))
    for slug in sorted(by_slug):
        ops['delete'].append(dict(uid=by_slug[slug]['uid'], slug=slug))
    return ops


def dependencies_of(edges):
    """The O(dependencies) RETURN list: content only, the edge uids stay internal."""
    return [dict(parent=edge['parentCheck']['slug'], kind=edge.get('kind'),
                 description=edge.get('description') or '')
            for edge in edges or []]


def predicted_dependencies(desired):
    """The dependencies as they will read once the desired edges are applied."""
    return [dict(parent=slug, kind=desired[slug]['kind'], description=desired[slug]['description'])
            for slug in sorted(desired)]


def fail_dependency(module, error, action, slug):
    """Fail with the hints the dependency endpoints need."""
    msg = str(error)
    if error.code == 'DEPENDENCY_CROSS_ORG':
        msg += ': the parent check `{0}` was not found or belongs to another organization; ' \
               'reference the parent check by its slug'.format(slug)
    elif action == 'add' and error.status == 500:
        msg += ': known server issue - this dependency was previously deleted and the server cannot ' \
               're-create it; omit `dependencies` (unmanage) instead of clearing them'
    module.fail_json(msg=msg, status=getattr(error, 'status', None), code=getattr(error, 'code', None))


def read_dependencies(api, check_uid, module):
    """The outgoing dependency edges of a check, surfacing the server warnings."""
    data = api.request('GET', api.org_path('checks', check_uid, 'dependencies')).get('data') or {}
    for warning in data.get('warnings') or []:
        module.warn(warning.get('message') or warning.get('code') or 'dependency warning')
    return data.get('dependsOn') or []


def apply_dependencies(module, api, check_uid, desired, ops):
    """Create, update and delete the dependency edges. Returns the server state."""
    base = api.org_path('checks', check_uid, 'dependencies')
    for slug in ops['add']:
        want = desired[slug]
        try:
            api.request('POST', base, dict(parentCheckUid=want['uid'], kind=want['kind'],
                                           description=want['description']))
        except SolidPingError as e:
            if e.status == 409:
                # The server says the edge already exists: re-read the edges
                # and adopt the existing one instead of failing. Adopting
                # means patching it when the content differs, leaving it
                # alone when it already matches.
                edges = read_dependencies(api, check_uid, module)
                existing = None
                for edge in edges or []:
                    if edge.get('parentCheck', {}).get('slug') == slug:
                        existing = edge
                        break
                if existing is not None:
                    if existing.get('kind') != want['kind'] or (existing.get('description') or '') != want['description']:
                        api.request('PATCH', base + '/' + existing['uid'],
                                    dict(kind=want['kind'], description=want['description']))
                    continue
            fail_dependency(module, e, 'add', slug)
    for op in ops['patch']:
        try:
            api.request('PATCH', base + '/' + op['uid'], dict(kind=op['kind'], description=op['description']))
        except SolidPingError as e:
            fail_dependency(module, e, 'update', op['slug'])
    for op in ops['delete']:
        try:
            api.delete(base + '/' + op['uid'])
        except SolidPingError as e:
            fail_dependency(module, e, 'remove', op['slug'])
    return read_dependencies(api, check_uid, module)


def resolve_channel_ref(api, ref):
    """Uid of a notification channel given by uid or name."""
    channels = api.list(api.org_path('channels'))
    match = find_one(channels, 'name', ref, 'channels')
    if match is not None:
        return match['uid']
    if find_one(channels, 'uid', ref, 'channels') is None:
        raise SolidPingError('no notification channel with the uid or name `{0}`'.format(ref), status=404)
    return ref


def desired_channels(api, refs):
    """The O(channels) option resolved to uids. None when omitted: unmanaged."""
    if refs is None:
        return None
    out = []
    for ref in refs:
        uid = resolve_channel_ref(api, ref)
        if uid not in out:
            out.append(uid)
    return out


def read_channels(api, check_uid):
    """The uids of the channels the check notifies."""
    data = api.request('GET', api.org_path('checks', check_uid, 'integrations')) or {}
    return [channel.get('uid') for channel in (data.get('data') or []) if channel.get('uid')]


def set_channels(module, api, check_uid, uids):
    """Replace the notification routing of the check. Returns the read-back uids."""
    try:
        api.request('PUT', api.org_path('checks', check_uid, 'integrations'), dict(connectionUids=uids))
    except SolidPingError as e:
        module.fail_json(
            msg=str(e) + ': only notify-capable channels (webhook, email, chat) can be attached; reference '
                         'them as a `notification_channel` uid or name',
            status=getattr(e, 'status', None), code=getattr(e, 'code', None))
    return read_channels(api, check_uid)


def is_template_url(ref):
    """Whether a O(template) value is the URL of a template document of another instance."""
    return ref.startswith('https://') or ref.startswith('http://')


def detach_link(api, check_uid, fallback):
    """Detach a linked check from its template. Already detached (409) reads the check back."""
    try:
        return api.request('DELETE', api.org_path('checks', check_uid, 'template-link'))
    except SolidPingError as e:
        if e.status == 409:
            return api.get_or_none(api.org_path('checks', check_uid)) or fallback
        raise


def predicted_template_source(params):
    """The templateSource a create from a template will write (no state: it comes on a read)."""
    if params['template'] is not None:
        kind = 'source' if params['template_linked'] is False else 'linked'
        return dict(kind=kind, ref=params['template'])
    document = params['template_document'] or {}
    return dict(kind='source', ref=(document.get('template') or {}).get('ref'),
                hash=params['template_hash'])


def add_template_fields(body, params):
    """Add the template identification (template ref, or document+hash) and the linked flag."""
    if params['template'] is not None:
        body['template'] = params['template']
        if is_template_url(params['template']):
            body['document'] = params['template_document']
            body['hash'] = params['template_hash']
    elif params['template_document'] is not None:
        body['document'] = params['template_document']
        body['hash'] = params['template_hash']
    if params['template_linked'] is not None:
        body['linked'] = params['template_linked']
    return body


def recreate_body(current, desired, params, secrets):
    """The body of the from-template create that replaces a check made from another template.

    The task values win; every option it does not manage keeps the value the check already had
    (regions, placement, groups, escalation, degraded/flapping behaviour, reminders, ...). The
    reserved template labels are left out, the server writes its own. The config is not carried
    over: the new template supplies its own base and only the task's overrides merge over it.
    """
    body = dict((k, v) for k, v in desired.items() if v is not None)
    placement_group = ('regions', 'placement', 'regionCount', 'regionPool', 'regionSpread')
    for key, value in desired.items():
        if key == 'config' or key in placement_group or value is not None:
            continue
        if current.get(key) is not None:
            body[key] = current.get(key)
    # The response always carries an effective `regions` list, even under automatic placement;
    # copying both back is refused (INVALID_PLACEMENT). Preserve the placement the way the check
    # actually ran when the task manages none of its options.
    if all(params[opt] is None for opt in ('regions', 'placement', 'region_count',
                                           'region_pool', 'region_spread')):
        placement = current.get('placement') or 'auto'
        body['placement'] = placement
        if placement == 'pinned':
            if current.get('regions'):
                body['regions'] = current.get('regions')
        elif current.get('regionCount') is not None:
            body['regionCount'] = current.get('regionCount')
        if current.get('regionPool') is not None:
            body['regionPool'] = current.get('regionPool')
        if current.get('regionSpread') is not None:
            body['regionSpread'] = current.get('regionSpread')
    if params['config'] is not None or secrets:
        body['config'] = dict(params['config'] or {}, **secrets)
    labels = params['labels'] if params['labels'] is not None else dict(current.get('labels') or {})
    body['labels'] = dict((k, v) for k, v in labels.items() if not k.startswith('solidping-template'))
    add_template_fields(body, params)
    return compact(body)


def main():
    argument_spec = dict(
        state=dict(type='str', default='present', choices=['present', 'absent']),
        slug=dict(type='str'),
        uid=dict(type='str'),
        name=dict(type='str'),
        description=dict(type='str'),
        type=dict(type='str'),
        config=dict(type='dict'),
        config_sensitive=dict(type='dict', no_log=True),
        secrets_update=dict(type='str', default='on_create', choices=['on_create', 'always'], no_log=False),
        enabled=dict(type='bool'),
        period=dict(type='str'),
        regions=dict(type='list', elements='str'),
        placement=dict(type='str', choices=['pinned', 'auto']),
        region_count=dict(type='int'),
        labels=dict(type='dict'),
        check_group=dict(type='str'),
        escalation_policy_uid=dict(type='str'),
        degraded_enabled=dict(type='bool'),
        degraded_failures=dict(type='int'),
        degraded_failures_window=dict(type='int'),
        degraded_slow=dict(type='int'),
        degraded_slow_window=dict(type='int'),
        slow_threshold_ms=dict(type='int'),
        fail_quorum=dict(type='str'),
        flap_backoff_factor=dict(type='int'),
        flapping_window_seconds=dict(type='int'),
        max_recovery_multiplier=dict(type='int'),
        region_pool=dict(type='list', elements='str'),
        region_spread=dict(type='str'),
        reminder_interval_seconds=dict(type='int'),
        traceroute_on_failure=dict(type='str', choices=['inherit', 'on', 'off']),
        dependencies=dict(type='list', elements='dict', no_log=False),
        channels=dict(type='list', elements='str', no_log=False),
        template=dict(type='str'),
        template_document=dict(type='dict'),
        template_hash=dict(type='str'),
        template_linked=dict(type='bool'),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(
        argument_spec=argument_spec,
        required_one_of=[('slug', 'uid')],
        supports_check_mode=True,
    )
    params = module.params
    api = SolidPingAPI(module)

    from_template = params['template'] is not None or params['template_document'] is not None
    if params['template_document'] is not None and params['template_hash'] is None:
        module.fail_json(msg='`template_document` needs `template_hash` (the hash returned with the '
                             'template document)')
    if params['template'] is not None and params['template_document'] is not None \
            and not is_template_url(params['template']):
        module.fail_json(msg='`template_document` goes with a `template` URL, not with an '
                             '`<org>/<slug>` reference')
    if params['template'] is not None and is_template_url(params['template']) \
            and (params['template_document'] is None or params['template_hash'] is None):
        module.fail_json(msg='an https `template` URL needs `template_document` and '
                             '`template_hash` (the document and hash served by the other instance)')
    if from_template and params['type'] is not None:
        module.fail_json(msg='`type` comes from the template: do not set `type` together with '
                             '`template` or `template_document`')

    try:
        ref = params['uid'] or params['slug']
        current = api.get_or_none(api.org_path('checks', ref))
        if params['uid'] and current is None and params['state'] == 'present':
            module.fail_json(msg='no check with the uid `{0}`'.format(params['uid']))

        if params['state'] == 'absent':
            if current is None:
                module.exit_json(changed=False, check={})
            if not module.check_mode:
                api.delete(api.org_path('checks', current['uid']))
            module.exit_json(changed=True, check={}, diff=dict(before=current, after={}))

        desired = build_desired(api, params)
        secrets = params['config_sensitive'] or {}
        secret_keys = list(secrets)

        # Tails managed only when the option is set: omitted = unmanaged, no
        # read and no write. Resolving them before any write fails fast.
        dep_desired = desired_dependencies(api, params, module)
        chan_desired = desired_channels(api, params['channels'])

        if current is None:
            if from_template:
                # The type and the base config come from the template; the task
                # config (and the secrets) merge over it.
                body = dict((k, v) for k, v in desired.items() if v is not None)
                if params['config'] is not None or secrets:
                    body['config'] = dict(params['config'] or {}, **secrets)
                add_template_fields(body, params)
                predicted = dict(body)
                predicted['templateSource'] = predicted_template_source(params)
            else:
                missing = [opt for opt in ('type', 'config') if params[opt] is None]
                if missing:
                    module.fail_json(msg='creating a check needs: {0} (or create it from a template '
                                         'with `template` or `template_document`)'.format(
                                             ', '.join(missing)))
                body = dict((k, v) for k, v in desired.items() if v is not None)
                body['type'] = params['type']
                body['config'] = dict(params['config'], **secrets)
                predicted = dict(body)
            after = dict(predicted)
            if 'config' in after:
                after['config'] = mask_secrets(after['config'], secret_keys)
            diff = dict(before={}, after=after)
            if dep_desired is not None:
                predicted['dependencies'] = predicted_dependencies(dep_desired)
                diff['after']['dependencies'] = predicted_dependencies(dep_desired)
            if chan_desired is not None:
                predicted['channels'] = list(chan_desired)
                diff['after']['channels'] = sorted(chan_desired)
            if module.check_mode:
                module.exit_json(changed=True, check=predicted, diff=diff)
            created = api.request('POST', api.org_path('checks', 'from-template') if from_template
                                  else api.org_path('checks'), body)
            result = dict(created)
            if dep_desired is not None:
                result['dependencies'] = dependencies_of(apply_dependencies(
                    module, api, created['uid'], dep_desired, dependency_ops(dep_desired, [])))
            if chan_desired is not None:
                result['channels'] = set_channels(module, api, created['uid'], chan_desired)
            module.exit_json(changed=True, check=result, diff=diff)

        if params['type'] is not None and params['type'] != current.get('type'):
            module.fail_json(msg='the type of the check `{0}` is `{1}`: a check cannot change type, '
                                 'delete it and create it again'.format(current.get('slug'), current.get('type')))

        template_source = current.get('templateSource')
        if params['template'] is not None and is_template_url(params['template']):
            # The server normalizes the ref of a URL template: compare the hash instead.
            ref_matches = template_source is not None \
                and template_source.get('hash') == params['template_hash']
        elif params['template'] is not None:
            ref_matches = template_source is not None \
                and template_source.get('ref') == params['template']
        else:
            ref_matches = True
        replacing = (
            (params['template'] is not None and not ref_matches)
            or (params['template_document'] is not None and
                (template_source is None or template_source.get('hash') != params['template_hash']))
        )
        if replacing:
            # The template it was made from (or its hash) changed: the check is
            # replaced - deleted and created again from the new template.
            body = recreate_body(current, desired, params, secrets)
            predicted = dict(body)
            predicted['templateSource'] = predicted_template_source(params)
            after = dict(predicted)
            if 'config' in after:
                after['config'] = mask_secrets(after['config'], secret_keys)
            diff = dict(before=current, after=after)
            if module.check_mode:
                module.exit_json(changed=True, check=predicted, diff=diff)
            api.delete(api.org_path('checks', current['uid']))
            created = api.request('POST', api.org_path('checks', 'from-template'), body)
            result = dict(created)
            if dep_desired is not None:
                result['dependencies'] = dependencies_of(apply_dependencies(
                    module, api, created['uid'], dep_desired, dependency_ops(dep_desired, [])))
            if chan_desired is not None:
                result['channels'] = set_channels(module, api, created['uid'], chan_desired)
            module.exit_json(changed=True, check=result, diff=diff)

        changes = changed_fields(current, desired, COMPARATORS)
        if secrets and (params['secrets_update'] == 'always' or 'config' in changes):
            changes['config'] = dict(params['config'] or {}, **secrets)
        if 'config' in changes and params['config'] is None:
            # Only secrets to send: start from the server config so nothing else moves.
            changes['config'] = dict(current.get('config') or {}, **secrets)
        if 'config' in changes and template_source:
            # A PATCH replaces the whole config: keep the keys the template brought.
            changes['config'] = dict(current.get('config') or {}, **changes['config'])

        detach = params['template_linked'] is False and template_source is not None \
            and template_source.get('kind') == 'linked'
        if params['template_linked'] is True and template_source is not None \
                and template_source.get('kind') == 'source':
            module.fail_json(msg='the check `{0}` is not linked to its template anymore (kind `source`): '
                                 'there is no attach API, create the check again'.format(current.get('slug')))

        # Tails: read the managed ones and compute their reconciliation (this
        # is also the check-mode prediction), write nothing yet.
        dep_ops = None
        deps_before = None
        tail_changed = False
        if dep_desired is not None:
            deps_before = read_dependencies(api, current['uid'], module)
            dep_ops = dependency_ops(dep_desired, deps_before)
            tail_changed = any(dep_ops.values())
        chan_before = None
        chan_changed = False
        if chan_desired is not None:
            chan_before = read_channels(api, current['uid'])
            chan_changed = not same_set(chan_desired, chan_before)
            tail_changed = tail_changed or chan_changed

        if not changes and not tail_changed and not detach:
            result = dict(current)
            if dep_desired is not None:
                result['dependencies'] = dependencies_of(deps_before)
            if chan_desired is not None:
                result['channels'] = chan_before
            module.exit_json(changed=False, check=result)

        diff = diff_of(current, changes)
        if 'config' in changes:
            diff['after']['config'] = mask_secrets(changes['config'], secret_keys)
        if dep_ops is not None and any(dep_ops.values()):
            diff['before']['dependencies'] = dependencies_of(deps_before)
            diff['after']['dependencies'] = predicted_dependencies(dep_desired)
        if chan_changed:
            diff['before']['channels'] = sorted(chan_before)
            diff['after']['channels'] = sorted(chan_desired)
        if detach:
            diff['before']['templateSource'] = dict(template_source)
            diff['after']['templateSource'] = dict(template_source, kind='source')

        result = dict(current, **changes)
        if dep_desired is not None:
            result['dependencies'] = (predicted_dependencies(dep_desired) if dep_ops and any(dep_ops.values())
                                      else dependencies_of(deps_before))
        if chan_desired is not None:
            result['channels'] = list(chan_desired) if chan_changed else chan_before
        if detach:
            result['templateSource'] = dict(template_source, kind='source')
        if module.check_mode:
            module.exit_json(changed=True, check=result, diff=diff)

        if changes:
            result = api.request('PATCH', api.org_path('checks', current['uid']), changes)
        else:
            result = dict(current)
        if detach:
            result = detach_link(api, current['uid'], result)
        if dep_desired is not None:
            if dep_ops and any(dep_ops.values()):
                result['dependencies'] = dependencies_of(
                    apply_dependencies(module, api, current['uid'], dep_desired, dep_ops))
            else:
                result['dependencies'] = dependencies_of(deps_before)
        if chan_desired is not None:
            result['channels'] = set_channels(module, api, current['uid'], chan_desired) if chan_changed \
                else chan_before
        module.exit_json(changed=True, check=result, diff=diff)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
