#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: status_page_endpoint_subscriber
short_description: Manage a SolidPing status page endpoint subscriber
version_added: 0.3.0
description:
  - Register or remove a webhook or Slack delivery of a status page.
  - This is the operator-side subscription; the public visitor email double opt-in is not
    managed here.
  - The API has no update endpoint, so every change replaces the subscriber (delete + create).
  - The O(endpoint_url) is stored encrypted server-side and never returned; the API only carries a
    masked C(endpoint) hint, which this module recomputes from O(endpoint_url) to match the
    existing subscriber.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  state:
    description:
      - V(present) registers the endpoint subscriber, V(absent) removes it.
    type: str
    choices: [present, absent]
    default: present
  uid:
    description:
      - UID of an existing subscriber. Takes precedence over the O(channel) + O(endpoint_url) matching.
    type: str
  status_page:
    description:
      - Status page the endpoint is subscribed to, by UID or slug. Required.
    type: str
    required: true
  channel:
    description:
      - Delivery channel. Required when O(state=present).
    type: str
    choices: [webhook, slack]
  endpoint_url:
    description:
      - Delivery URL. Required when O(state=present). Must be C(https); a O(channel=slack)
        subscription must be an incoming-webhook URL on C(hooks.slack.com). This is a credential,
        it is never returned by the API and never shown in the diff. It is not called O(url)
        because that is the address of the SolidPing server (the C(solidping) connection option).
    type: str
  signing_secret:
    description:
      - Secret the webhook deliveries are signed with (HMAC-SHA256 in C(X-SP-Signature)).
      - Optional and create-only. Omit it and SolidPing generates one. Either way it is echoed
        exactly once, in the create result, and never readable again. It is not used for
        idempotency (the API never returns it) and never shown in the diff.
    type: str
  scope:
    description:
      - What the endpoint receives, V(page) (every notice of the page) or V(incident) (one
        incident only).
    type: str
    choices: [page, incident]
    default: page
  incident_uid:
    description:
      - UID of the incident the endpoint is scoped to. Required when O(scope=incident).
    type: str
'''

EXAMPLES = r'''
- name: Register a webhook on a status page (the signing secret is shown only here)
  fclairamb.solidping.status_page_endpoint_subscriber:
    status_page: acme
    channel: webhook
    endpoint_url: https://www.acme.com/hooks/solidping
  register: subscriber
  no_log: true

- name: Switch the delivery to Slack (replaces the webhook)
  fclairamb.solidping.status_page_endpoint_subscriber:
    status_page: acme
    uid: "{{ subscriber.status_page_endpoint_subscriber.uid }}"
    channel: slack
    endpoint_url: https://hooks.slack.com/services/<workspace>/<channel>/<webhook-token>
  no_log: true

- name: Remove the subscriber
  fclairamb.solidping.status_page_endpoint_subscriber:
    status_page: acme
    uid: "{{ subscriber.status_page_endpoint_subscriber.uid }}"
    state: absent
'''

RETURN = r'''
status_page_endpoint_subscriber:
  description:
    - The endpoint subscriber as the server returns it. In check mode, the predicted subscriber.
    - The C(endpoint) is the masked hint of the API, never the full URL.
    - Empty when O(state=absent).
  returned: always
  type: dict
  sample:
    uid: 55e6dc70-bd26-4e7d-9736-d766f1cef7f2
    channel: webhook
    endpoint: https://www.acme.com/…/hook…
    scope: page
    confirmed: true
    createdAt: "2026-12-22T02:42:56Z"
    signingSecret: NLKfbFzL16U8z4xUDEnzbGMyrGYHCsf8LwG-MxWqxsU
'''

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.six.moves.urllib.parse import urlsplit, urlunsplit

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    fail_api,
    solidping_argument_spec,
)

# Keys of the create payload that this module never compares (secret or
# create-only: the API never returns them).
SECRET_KEYS = ('url', 'signingSecret')


def normalize_url(raw):
    """The URL as the server normalizes it (whitespace stripped, https + host required,
    host lowercased, fragment dropped)."""
    url = (raw or '').strip()
    parts = urlsplit(url)
    if parts.scheme != 'https' or not parts.netloc:
        raise SolidPingError('the url must be an https URL with a host (got `{0}`)'.format(url.strip()))
    host = parts.netloc
    at = host.rfind('@')
    if at != -1:
        host = host[:at + 1] + host[at + 1:].lower()
    else:
        host = host.lower()
    return urlunsplit((parts.scheme, host, parts.path, parts.query, ''))


def mask_url(url):
    """The masked endpoint the API returns for a normalized URL: scheme, host and at most the
    first four characters of the last path segment."""
    parts = urlsplit(url)
    path = parts.path.strip('/')
    if not path:
        return parts.scheme + '://' + parts.netloc
    last = path.split('/')[-1][:4]
    return parts.scheme + '://' + parts.netloc + '/\u2026/' + last + '\u2026'


def is_endpoint_row(row):
    """Whether a subscriber row is an endpoint (webhook/Slack) and not an email subscriber."""
    return bool(row.get('endpoint'))


def desired_mask(params):
    """The masked endpoint of the desired delivery url, from the normalized url."""
    return mask_url(normalize_url(params['endpoint_url']))


def find_subscriber(api, params, page_uid):
    """The current endpoint subscriber, and whether the task identifies it by uid.

    Without O(uid), the candidates are the endpoint subscribers of the page with the same
    channel, scope and incident. The one whose masked endpoint equals the mask of O(endpoint_url) is
    preferred; a single remaining candidate is adopted as current (the mask is unexported
    server behaviour: adopting instead of re-creating keeps matching resilient to a mask
    tweak). Several candidates means the playbook must pass O(uid).
    """
    rows = [row for row in api.list(api.org_path('status-pages', page_uid, 'subscribers'))
            if is_endpoint_row(row)]
    if params['uid']:
        for row in rows:
            if row.get('uid') == params['uid']:
                return row
        return None

    scope = params['scope'] or 'page'
    incident = (params['incident_uid'] or None) if scope == 'incident' else None
    candidates = [row for row in rows
                  if row.get('channel') == params['channel']
                  and (row.get('scope') or 'page') == scope
                  and (row.get('incidentUid') or None) == incident]
    if not params.get('endpoint_url'):
        # state=absent may identify the subscriber by uid, or by a single channel/scope candidate.
        if len(candidates) == 1:
            return candidates[0]
        if len(candidates) > 1:
            raise SolidPingError(
                '{0} endpoint subscribers match channel `{1}`, scope `{2}` and incident `{3}`: '
                'pass `uid` or `endpoint_url` to pick one'.format(
                    len(candidates), params['channel'], scope, incident))
        return None
    mask = desired_mask(params)
    exact = [row for row in candidates if row.get('endpoint') == mask]
    if exact:
        return exact[0]
    if len(candidates) == 1:
        return candidates[0]
    if len(candidates) > 1:
        raise SolidPingError(
            '{0} endpoint subscribers match channel `{1}`, scope `{2}` and incident `{3}`: '
            'pass `uid` to pick one'.format(len(candidates), params['channel'], scope, incident))
    return None


def matches(params, row):
    """Whether the subscriber row already matches the task (channel, scope, incident, url mask)."""
    scope = params['scope'] or 'page'
    incident = (params['incident_uid'] or None) if scope == 'incident' else None
    return (row.get('channel') == params['channel']
            and (row.get('scope') or 'page') == scope
            and (row.get('incidentUid') or None) == incident
            and row.get('endpoint') == desired_mask(params))


def build_body(params):
    """The create payload (secrets included, the caller masks the diff)."""
    body = {
        'channel': params['channel'],
        'url': params['endpoint_url'],
    }
    if params['signing_secret']:
        body['signingSecret'] = params['signing_secret']
    if params['scope'] and params['scope'] != 'page':
        body['scope'] = params['scope']
    if params['scope'] == 'incident' and params['incident_uid']:
        body['incidentUid'] = params['incident_uid']
    return body


def public_view(row):
    """The subscriber without its secrets (for a diff or a predicted result)."""
    return dict((k, v) for k, v in (row or {}).items() if k not in SECRET_KEYS)


def main():
    argument_spec = dict(
        state=dict(type='str', default='present', choices=['present', 'absent']),
        uid=dict(type='str'),
        status_page=dict(type='str', required=True),
        channel=dict(type='str', choices=['webhook', 'slack']),
        endpoint_url=dict(type='str', no_log=True),
        signing_secret=dict(type='str', no_log=True),
        scope=dict(type='str', choices=['page', 'incident'], default='page'),
        incident_uid=dict(type='str'),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(
        argument_spec=argument_spec,
        required_if=[
            ('state', 'present', ('channel', 'endpoint_url')),
            ('scope', 'incident', ('incident_uid',)),
        ],
        supports_check_mode=True,
    )
    params = module.params
    api = SolidPingAPI(module)

    try:
        if (params['scope'] or 'page') == 'page' and params['incident_uid']:
            module.fail_json(msg='`incident_uid` needs `scope: incident`: the server ignores it on a '
                                 'page-scoped subscription')
        page = api.resolve_status_page(params['status_page'])
        current = find_subscriber(api, params, page['uid'])

        if params['state'] == 'absent':
            if current is None:
                module.exit_json(changed=False, status_page_endpoint_subscriber={})
            if not module.check_mode:
                api.delete(api.org_path('status-pages', page['uid'], 'subscribers', current['uid']))
            module.exit_json(changed=True, status_page_endpoint_subscriber={},
                             diff=dict(before=public_view(current), after={}))

        if current is not None and matches(params, current):
            module.exit_json(changed=False, status_page_endpoint_subscriber=current)

        body = build_body(params)
        before = public_view(current)
        if module.check_mode:
            predicted = dict(before)
            predicted.update({
                'channel': body['channel'],
                'endpoint': desired_mask(params),
                'scope': params['scope'],
            })
            if params['scope'] == 'incident' and params['incident_uid']:
                predicted['incidentUid'] = params['incident_uid']
            else:
                predicted.pop('incidentUid', None)
            module.exit_json(changed=True, status_page_endpoint_subscriber=predicted,
                             diff=dict(before=before, after=public_view(predicted)))

        if current is not None:
            # No update endpoint: every change replaces the subscriber.
            api.delete(api.org_path('status-pages', page['uid'], 'subscribers', current['uid']))
        try:
            created = api.request(
                'POST', api.org_path('status-pages', page['uid'], 'subscribers', 'endpoints'), body)
        except SolidPingError:
            if current is not None:
                # The replacement failed: the subscriber is gone. Say so clearly.
                raise SolidPingError(
                    'the previous subscriber ({0}) was removed but the new one could not be '
                    'created; run the task again'.format(current['uid']))
            raise

        result = created.get('data') if isinstance(created, dict) and 'data' in created else created
        if isinstance(result, dict) and params['scope'] == 'incident' and params['incident_uid'] \
                and not result.get('incidentUid'):
            # The create answer omits the incident link; carry the value the task set (the list
            # endpoint returns it, so later runs match it).
            result = dict(result, incidentUid=params['incident_uid'])
        module.exit_json(changed=True, status_page_endpoint_subscriber=result,
                         diff=dict(before=before, after=public_view(result)))
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
