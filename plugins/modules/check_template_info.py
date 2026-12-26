#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: check_template_info
short_description: Read the shared check templates of a SolidPing instance
version_added: 0.3.0
description:
  - Read one shared check template (by O(slug)), or the check templates of the instance that are
    set to V(listed) on M(fclairamb.solidping.check_template).
  - These are public reads of a SolidPing instance. The module still takes the usual connection
    options (O(url), O(token), O(org)). The token is sent but the endpoints do not require it, and
    the organization is the connected O(org). A private template, an unknown slug, and every read
    when the operator turned template sharing off all answer the same "not found". To read a
    template of another instance, point the connection at that instance's URL and organization.
  - A template document carries a C(template) object whose C(hash) is the hash of the template's
    type, config and period. A check created from the template reports its own hash in
    C(templateSource), to compare.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.info
options:
  slug:
    description:
      - Slug of the template to read. Omitted, every V(listed) template is returned.
    type: str
  q:
    description:
      - Only the templates whose name, slug or description matches this text (case-insensitive).
    type: str
  type:
    description:
      - Only the templates of this check type (V(http), V(tcp), ...).
    type: str
  limit:
    description:
      - At most this many templates (the server defaults to 50, at most 200).
    type: int
notes:
  - The reads go to the public endpoints C(GET /api/v1/check-templates) and
    C(GET /api/v1/orgs/{org}/check-templates/{slug}) using the connected organization C(org) - the
    token is sent but not needed, and the template must be V(link) or V(listed) to be readable.
'''

EXAMPLES = r'''
- name: Read a shared template of the connected organization
  fclairamb.solidping.check_template_info:
    slug: login
  register: r

- name: Print its hash, to compare with the templateSource of a check
  ansible.builtin.debug:
    msg: "{{ r.check_template.template.hash }}"

- name: List every listed template of the instance
  fclairamb.solidping.check_template_info:
    q: login
  register: r
'''

RETURN = r'''
check_template:
  description:
    - The template document of the template read by O(slug) - the check definition plus a
      C(template) object (C(ref), C(hash), C(name), C(description), C(type), C(expectedSecrets),
      C(updatedAt)).
  returned: when O(slug) is set
  type: dict
  sample:
    version: 2
    organization: acme
    checks:
      - name: Login page
        slug: login
        type: http
        config:
          url: https://sso.acme.com/protocol/openid-connect/auth
    template:
      ref: acme/login
      hash: d5835b3ab086c1b5a6ec67c69413711589cc206f0c9fd949afa41cb6a01d2b4d
      name: Login page
check_templates:
  description:
    - The listed templates of the instance, as metadata entries.
  returned: when O(slug) is not set
  type: list
  elements: dict
  sample:
    - ref: acme/login
      hash: d5835b3ab086c1b5a6ec67c69413711589cc206f0c9fd949afa41cb6a01d2b4d
      name: Login page
      type: http
'''

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.six.moves.urllib.parse import quote

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    fail_api,
    solidping_argument_spec,
)


def main():
    argument_spec = dict(
        slug=dict(type='str'),
        q=dict(type='str'),
        type=dict(type='str'),
        limit=dict(type='int'),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(argument_spec=argument_spec, supports_check_mode=True)
    params = module.params
    api = SolidPingAPI(module)

    try:
        if params['slug']:
            org = api.org
            path = '/api/v1/orgs/{0}/check-templates/{1}'.format(quote(org, safe=''),
                                                                 quote(params['slug'], safe=''))
            module.exit_json(changed=False, check_template=api.request('GET', path))

        query = dict((k, params[k]) for k in ('q', 'type', 'limit') if params[k] is not None)
        data = api.request('GET', '/api/v1/check-templates', query=query) or {}
        module.exit_json(changed=False, check_templates=data.get('data') or [])
    except SolidPingError as e:
        fail_api(module, e)


if __name__ == '__main__':
    main()
