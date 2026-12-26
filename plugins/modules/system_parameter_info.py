#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: system_parameter_info
short_description: Read the system parameters of a SolidPing instance
version_added: 0.3.0
description:
  - Read one server-wide parameter (by O(key)) or all of them. The value of a secret parameter is
    answered with the mask V("******"), the server never returns it.
  - Requires a super admin token.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.info
options:
  key:
    description:
      - Name of the parameter to read. All the parameters are returned when omitted.
    type: str
'''

EXAMPLES = r'''
- name: Read all the system parameters
  fclairamb.solidping.system_parameter_info:
  register: params

- name: Read one system parameter
  fclairamb.solidping.system_parameter_info:
    key: site.name
  register: param
'''

RETURN = r'''
system_parameters:
  description:
    - The parameters, as the server returns them. The C(value) of a secret parameter is the mask
      V("******").
  returned: always
  type: list
  elements: dict
  sample:
    - key: site.name
      value: acme monitoring
      secret: false
      updatedAt: "2026-11-05T10:00:00.000000Z"
env_overrides:
  description:
    - The parameters overridden by an E(SP_PARAM_*) environment variable of the server, if any.
      Such an override wins over the value stored by this collection.
  returned: when the server reports overrides
  type: list
  elements: dict
'''

from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.six.moves.urllib.parse import quote

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    solidping_argument_spec,
)


def super_admin_hint(e):
    """Message of an API error, with the super-admin hint on a 403."""
    message = str(e)
    if getattr(e, 'status', None) == 403:
        message += ' (the system endpoints are instance-wide: a super admin token is required)'
    return message


def main():
    argument_spec = dict(
        key=dict(type='str', no_log=True),
    )
    argument_spec.update(solidping_argument_spec())
    module = AnsibleModule(argument_spec=argument_spec, supports_check_mode=True)
    params = module.params
    api = SolidPingAPI(module)

    try:
        if params['key']:
            path = '/api/v1/system/parameters/' + quote(params['key'], safe='')
            parameter = api.get_or_none(path)
            parameters = [parameter] if parameter is not None else []
            env_overrides = []
        else:
            answer = api.request('GET', '/api/v1/system/parameters') or {}
            parameters = answer.get('data') or []
            env_overrides = answer.get('envOverrides') or []
        out = dict(changed=False, system_parameters=parameters)
        if env_overrides:
            out['env_overrides'] = env_overrides
        module.exit_json(**out)
    except SolidPingError as e:
        module.fail_json(msg=super_admin_hint(e), status=getattr(e, 'status', None))


if __name__ == '__main__':
    main()
