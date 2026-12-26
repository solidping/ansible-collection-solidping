#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: status_page_endpoint_subscriber_info
short_description: Read the subscribers of a SolidPing status page
version_added: 0.3.0
description:
  - Read the subscribers of a status page, operator-registered webhook and Slack endpoints
    included, plus the email subscribers of the public double opt-in.
  - The C(endpoint) of an endpoint subscriber is a MASKED hint (scheme, host and the first four
    characters of the last path segment); the full URL is stored encrypted and never returned.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.info
options:
  status_page:
    description:
      - Status page whose subscribers to read, by UID or slug. Required.
    type: str
    required: true
  channel:
    description:
      - Only the subscribers on this delivery channel (C(webhook), C(slack) or C(email)).
    type: str
    choices: [webhook, slack, email]
  uid:
    description:
      - UID of the subscriber to read.
    type: str
'''

EXAMPLES = r'''
- name: Read the subscribers of a page
  fclairamb.solidping.status_page_endpoint_subscriber_info:
    status_page: acme
  register: subscribers

- name: Read the webhook subscribers only
  fclairamb.solidping.status_page_endpoint_subscriber_info:
    status_page: acme
    channel: webhook
  register: webhooks
'''

RETURN = r'''
subscribers:
  description:
    - The subscribers of the page, as the server returns them (endpoint URLs are masked).
  returned: always
  type: list
  elements: dict
  sample:
    - uid: 55e6dc70-bd26-4e7d-9736-d766f1cef7f2
      channel: webhook
      endpoint: https://www.acme.com/…/hook…
      scope: page
      confirmed: true
      createdAt: "2026-12-22T02:42:56Z"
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
        status_page=dict(type='str', required=True),
        channel=dict(type='str', choices=['webhook', 'slack', 'email']),
        uid=dict(type='str'),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(argument_spec=argument_spec, supports_check_mode=True)
    params = module.params
    api = SolidPingAPI(module)

    try:
        page = api.resolve_status_page(params['status_page'])
        subscribers = api.list(api.org_path('status-pages', page['uid'], 'subscribers'))
        if params['uid']:
            subscribers = [s for s in subscribers if s.get('uid') == params['uid']]
        if params['channel']:
            subscribers = [s for s in subscribers if s.get('channel') == params['channel']]
        module.exit_json(changed=False, subscribers=subscribers)
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
