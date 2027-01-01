# -*- coding: utf-8 -*-
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)

# The life of a mapping runs here against a fake server. Only the Slack and Discord bot installs
# create an integration that holds identities, so the integration target cannot create one.

from __future__ import absolute_import, division, print_function

__metaclass__ = type

import pytest

from ansible_collections.fclairamb.solidping.plugins.module_utils.solidping import SolidPingError
from ansible_collections.fclairamb.solidping.plugins.modules import integration_identity, integration_identity_info

ALICE = dict(userUid='u1', email='alice@acme.com', name='Alice')
BOB = dict(userUid='u2', email='bob@acme.com', name='Bob')


class FakeAPI(object):
    """One Slack integration and two members, with the identity rules of the server."""

    def __init__(self):
        self.mapped = {}
        self.writes = []

    def org_path(self, *segments):
        return '/'.join(segments)

    def get_or_none(self, path):
        return dict(uid='i1', name='Slack') if path == 'channels/i1' else None

    def list(self, path):
        return {'channels': [dict(uid='i1', name='Slack')], 'members': [ALICE, BOB]}[path]

    def row(self, member):
        row = dict(userUid=member['userUid'], email=member['email'], status='notFound')
        row.update(self.mapped.get(member['userUid']) or {})
        return row

    def request(self, method, path, body=None):
        if method == 'GET':
            assert path == 'integrations/i1/identities'
            return dict(data=[self.row(m) for m in (ALICE, BOB)])
        assert method == 'PUT'
        self.writes.append((method, path, body))
        user = path.rsplit('/', 1)[-1]
        for other, identity in self.mapped.items():
            if other != user and identity['externalId'] == body['externalId']:
                raise SolidPingError('PUT: conflict', status=409)
        # An omitted display name is cleared.
        self.mapped[user] = dict(body, status='matched', source='manual')
        return self.row(ALICE if user == 'u1' else BOB)

    def delete(self, path):
        self.writes.append(('DELETE', path, None))
        del self.mapped[path.rsplit('/', 1)[-1]]


class Exit(Exception):
    def __init__(self, result):
        super(Exit, self).__init__(str(result))
        self.result = result


@pytest.fixture(name='api')
def fixture_api():
    return FakeAPI()


@pytest.fixture(name='run')
def fixture_run(api, monkeypatch):
    """Runs a module with the given options and returns its result."""
    def run(module, check_mode=False, **options):
        class FakeModule(object):
            def __init__(self, argument_spec, **dummy):
                self.params = dict((k, v.get('default')) for k, v in argument_spec.items())
                self.params.update(options)
                self.check_mode = check_mode

            def exit_json(self, **kwargs):
                raise Exit(kwargs)

            def fail_json(self, **kwargs):
                raise Exit(dict(kwargs, failed=True))

        monkeypatch.setattr(module, 'AnsibleModule', FakeModule)
        monkeypatch.setattr(module, 'SolidPingAPI', lambda dummy: api)
        with pytest.raises(Exit) as e:
            module.main()
        return e.value.result
    return run


@pytest.fixture(name='identity')
def fixture_identity(run):
    def identity(**options):
        return run(integration_identity, **dict(dict(integration='Slack', user='alice@acme.com'), **options))
    return identity


def test_create(api, identity):
    wanted = dict(external_id='U1', display_name='acme admin')
    predicted = identity(check_mode=True, **wanted)
    assert predicted['changed']
    assert predicted['integration_identity']['externalId'] == 'U1'
    assert predicted['integration_identity']['displayName'] == 'acme admin'
    assert api.writes == []

    created = identity(**wanted)
    assert created['changed']
    assert created['integration_identity'] == dict(
        userUid='u1', email='alice@acme.com', status='matched', source='manual',
        externalId='U1', displayName='acme admin')
    assert api.writes == [('PUT', 'integrations/i1/identities/u1', dict(externalId='U1', displayName='acme admin'))]

    assert not identity(**wanted)['changed']
    assert not identity(integration='i1', external_id=' U1 ', display_name=' acme admin ')['changed']
    assert len(api.writes) == 1


def test_update(api, identity):
    identity(external_id='U1', display_name='acme admin')
    wanted = dict(external_id='U2', display_name='on-call admin')
    predicted = identity(check_mode=True, **wanted)
    assert predicted['changed']
    assert predicted['integration_identity']['externalId'] == 'U2'
    assert len(api.writes) == 1

    updated = identity(**wanted)
    assert updated['changed']
    assert updated['diff'] == dict(before=dict(externalId='U1', displayName='acme admin'),
                                   after=dict(externalId='U2', displayName='on-call admin'))
    assert updated['integration_identity']['externalId'] == 'U2'
    assert updated['integration_identity']['displayName'] == 'on-call admin'
    assert not identity(**wanted)['changed']


def test_display_name_is_kept_when_omitted_and_cleared_when_empty(identity):
    identity(external_id='U1', display_name='acme admin')
    assert identity(external_id='U2')['integration_identity']['displayName'] == 'acme admin'

    cleared = identity(external_id='U2', display_name='')
    assert cleared['changed']
    assert cleared['integration_identity']['externalId'] == 'U2'
    assert 'displayName' not in cleared['integration_identity']
    assert not identity(external_id='U2', display_name='')['changed']


def test_remove(api, identity):
    identity(external_id='U1')
    assert identity(state='absent', check_mode=True)['changed']
    assert 'u1' in api.mapped

    removed = identity(state='absent')
    assert removed['changed']
    assert removed['integration_identity'] == {}
    assert api.mapped == {}
    assert not identity(state='absent')['changed']


def test_external_id_of_another_member(identity):
    identity(external_id='U1')
    refused = identity(user='bob@acme.com', external_id='U1')
    assert refused['failed']
    assert refused['status'] == 409
    assert 'already mapped to another member' in refused['msg']


def test_unknown_integration(identity):
    refused = identity(integration='Nope', external_id='U1')
    assert refused['failed']
    assert refused['status'] == 404


def test_info(run, identity):
    identity(external_id='U1')
    every = run(integration_identity_info, integration='Slack')
    assert not every['changed']
    assert [(r['email'], r['status']) for r in every['integration_identities']] == [
        ('alice@acme.com', 'matched'), ('bob@acme.com', 'notFound')]

    one = run(integration_identity_info, integration='Slack', user='alice@acme.com')
    assert [r['externalId'] for r in one['integration_identities']] == ['U1']
