#!/usr/bin/python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, Florent Clairambault
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

from __future__ import absolute_import, division, print_function

__metaclass__ = type

DOCUMENTATION = r'''
module: org_profile
short_description: Manage the profile of a SolidPing organization
version_added: 0.3.0
description:
  - Update the profile of the organization O(org) - its display name and its logo. An organization
    always has a profile, so there is no C(state) option.
  - The logo is either an external O(logo_url) or an uploaded O(logo_file_base64), never both.
  - Omitted options leave the server values as they are.
  - The C(slug) of the organization is read-only here. Renaming it moves every URL of the
    organization and a personal access token cannot even carry the rename out on 0.73.0
    (the server applies it, then answers an error). Rename it from the dashboard, as a person.
  - Organization owners only.
author:
  - Florent Clairambault (@fclairamb)
extends_documentation_fragment:
  - fclairamb.solidping.solidping
  - fclairamb.solidping.solidping.actiongroup
  - fclairamb.solidping.solidping.resource
options:
  name:
    description:
      - Display name shown across the dashboard and the public status pages. 1 to 100 characters,
        not blank. Omitted, the name is left as the server has it.
    type: str
  logo_url:
    description:
      - Logo of the organization, as an absolute V(http) or V(https) URL of at most 2048 characters.
        To set an image file instead, use O(logo_file_base64); the server then serves it at a
        read-only V(/pub/assets/{uid}) path returned in RV(org_profile).
      - The empty string V("") removes the logo.
    type: str
  logo_file_base64:
    description:
      - Base64-encoded bytes of a logo to upload, e.g. V("iVBORw0KGgo..."). The server accepts PNG,
        JPEG, WebP, GIF and SVG images up to 1 MB, and the profile it answers then serves the image
        at a fresh V(/pub/assets/{uid}) path. The bytes are compared against the logo currently
        uploaded, so a task with the same image does not re-upload it.
    type: str
  logo_file_content_type:
    description:
      - Content type of O(logo_file_base64).
    type: str
    default: image/png
    choices: [image/png, image/jpeg, image/webp, image/gif, image/svg+xml]
'''

EXAMPLES = r'''
- name: Name the organization
  fclairamb.solidping.org_profile:
    url: https://solidping.acme.com
    org: acme
    token: "{{ solidping_token }}"
    name: Acme Corporation

- name: Point the logo at an external image
  fclairamb.solidping.org_profile:
    url: https://solidping.acme.com
    org: acme
    token: "{{ solidping_token }}"
    logo_url: https://acme.com/brand/logo.png

- name: Upload a logo
  fclairamb.solidping.org_profile:
    url: https://solidping.acme.com
    org: acme
    token: "{{ solidping_token }}"
    logo_file_base64: "{{ lookup('ansible.builtin.file', 'logo.png') | b64encode }}"
    logo_file_content_type: image/png

- name: Remove the logo
  fclairamb.solidping.org_profile:
    url: https://solidping.acme.com
    org: acme
    token: "{{ solidping_token }}"
    logo_url: ""
'''

RETURN = r'''
org_profile:
  description:
    - The profile of the organization as the server returns it. In check mode, the predicted profile.
  returned: always
  type: dict
  contains:
    uid:
      description: Uid of the organization.
      type: str
      returned: always
      sample: 00000000-0000-0000-0000-000000000001
    slug:
      description: URL slug of the organization. Read-only here.
      type: str
      returned: always
      sample: acme
    name:
      description: Display name of the organization.
      type: str
      returned: always
      sample: Acme Corporation
    logoUrl:
      description:
        - Logo of the organization - an absolute URL or the V(/pub/assets/{uid}) path of an uploaded
          image - or V(null) when there is none.
      type: str
      returned: always
      sample: https://acme.com/brand/logo.png
'''

import base64
import binascii
import hashlib
import uuid

from ansible.module_utils.basic import AnsibleModule

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import (
    SolidPingAPI,
    SolidPingError,
    fail_api,
    same_value,
    solidping_argument_spec,
)

ASSET_PREFIX = '/pub/assets/'
MAX_LOGO_BYTES = 1024 * 1024
UPLOAD_CONTENT_TYPES = ('image/png', 'image/jpeg', 'image/webp', 'image/gif', 'image/svg+xml')


def is_uploaded(logo_url):
    """Whether a logo URL points at an uploaded asset rather than an external image."""
    return logo_url is not None and logo_url.startswith(ASSET_PREFIX) and len(logo_url) > len(ASSET_PREFIX)


def upload_logo(api, content_type, data):
    """POST the logo as multipart/form-data. Returns the profile the server answers."""
    boundary = '----solidpingansible' + uuid.uuid4().hex
    lines = [
        '--{0}'.format(boundary),
        'Content-Disposition: form-data; name="logo"; filename="logo"',
        'Content-Type: {0}'.format(content_type),
        '',
    ]
    body = '\r\n'.join(lines).encode('utf-8') + b'\r\n' + data + \
        '\r\n--{0}--\r\n'.format(boundary).encode('utf-8')
    return api.request('POST', api.org_path('logo'), data=body,
                       content_type='multipart/form-data; boundary={0}'.format(boundary))


def main():
    argument_spec = dict(
        name=dict(type='str'),
        logo_url=dict(type='str'),
        logo_file_base64=dict(type='str', no_log=True),
        logo_file_content_type=dict(type='str', default='image/png', choices=list(UPLOAD_CONTENT_TYPES)),
    )
    argument_spec.update(solidping_argument_spec())

    module = AnsibleModule(
        argument_spec=argument_spec,
        supports_check_mode=True,
        mutually_exclusive=[('logo_url', 'logo_file_base64')],
    )
    params = module.params
    api = SolidPingAPI(module)

    try:
        name = params['name']
        if name is not None and (not name.strip() or len(name) > 100):
            module.fail_json(msg='name must be 1 to 100 characters, not blank')

        logo_url = params['logo_url']
        if logo_url is not None and logo_url != '' and len(logo_url) > 2048:
            module.fail_json(msg='logo_url holds at most 2048 characters')
        if logo_url is not None and logo_url != '' and \
                not logo_url.startswith(('http://', 'https://')):
            module.fail_json(msg='logo_url must be an absolute http(s) URL; to upload an image use '
                                 'logo_file_base64 (a /pub/assets/{uid} path is read-only output)')

        logo_bytes = None
        if params['logo_file_base64'] is not None:
            try:
                logo_bytes = base64.standard_b64decode(params['logo_file_base64'])
            except (binascii.Error, TypeError, ValueError):
                module.fail_json(msg='logo_file_base64 is not valid base64')
            if not logo_bytes:
                module.fail_json(msg='logo_file_base64 holds no bytes')
            if len(logo_bytes) > MAX_LOGO_BYTES:
                module.fail_json(msg='the logo image holds more than 1 MB')

        # The profile is read off /auth/me: it is the only read of it.
        me = api.request('GET', '/api/v1/auth/me')
        current = me.get('organization') or {}
        if not current:
            module.fail_json(msg='GET /api/v1/auth/me: the answer holds no organization')

        changes = {}
        if name is not None and not same_value(name, current.get('name')):
            changes['name'] = name

        clear_logo = False
        upload = None
        predicted_logo_url = current.get('logoUrl')
        if logo_bytes is not None:
            # An uploaded logo is compared by hash: a task with the same image does not re-upload it.
            current_url = current.get('logoUrl')
            unchanged = False
            if is_uploaded(current_url):
                data = api.fetch_bytes(current_url)
                if data is not None and hashlib.sha256(data).digest() == hashlib.sha256(logo_bytes).digest():
                    unchanged = True
            if not unchanged:
                upload = (params['logo_file_content_type'], logo_bytes)
                # Each upload mints a fresh /pub/assets/{uid} path: predict one in check mode only,
                # the real result carries the path the server returned.
                predicted_logo_url = ASSET_PREFIX + 'uploaded-in-check-mode' \
                    if module.check_mode else None
        elif logo_url is not None:
            if logo_url == '':
                predicted_logo_url = None
                if not same_value(None, current.get('logoUrl')):
                    clear_logo = True
            else:
                predicted_logo_url = logo_url
                if not same_value(logo_url, current.get('logoUrl')):
                    changes['logoUrl'] = logo_url

        logo_changed = upload is not None or clear_logo or 'logoUrl' in changes
        if not changes and not logo_changed:
            module.exit_json(changed=False, org_profile=current)

        before = {}
        after = {}
        if 'name' in changes:
            before['name'] = current.get('name')
            after['name'] = name
        if logo_changed:
            before['logoUrl'] = current.get('logoUrl')
            after['logoUrl'] = predicted_logo_url

        if module.check_mode:
            predicted = dict(current)
            if 'name' in changes:
                predicted['name'] = name
            if logo_changed:
                predicted['logoUrl'] = predicted_logo_url
            module.exit_json(changed=True, org_profile=predicted, diff=dict(before=before, after=after))

        # A slug rename fails after being applied on 0.73.0, so it is never sent.
        updated = api.request('PATCH', api.org_path().rstrip('/'), changes) if changes else current
        if upload is not None:
            content_type, data = upload
            updated = upload_logo(api, content_type, data)
        elif clear_logo:
            updated = api.request('DELETE', api.org_path('logo'))

        if logo_changed:
            after['logoUrl'] = updated.get('logoUrl')
        module.exit_json(changed=True, org_profile=updated, diff=dict(before=before, after=after))
    except SolidPingError as e:
        msg = str(e)
        if getattr(e, 'status', None) == 403:
            msg += '\nOnly an organization owner can change the profile.'
        fail_api(module, SolidPingError(msg, status=getattr(e, 'status', None), code=getattr(e, 'code', None)))


if __name__ == '__main__':
    main()
