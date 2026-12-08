import pytest

from dw_op import create_app
from dw_op.auth import User


def test_create_app_applies_test_config(app):
    assert app.testing
    assert app.config['SECRET_KEY'] == 'test'


def test_create_app_reads_repo_config_by_default(app):
    # config.py in the repo root supplies the DB settings and users.
    assert app.config['DB_USER']
    assert isinstance(app.config['USERS']['admin'], User)


def test_create_app_reads_config_file_from_env(tmp_path, monkeypatch):
    cfg = tmp_path / 'other_config.py'
    cfg.write_text("DB_HOST = 'elsewhere'\nUSERS = ()\n")
    monkeypatch.setenv('DW_OP_CONFIG', str(cfg))

    app = create_app()

    assert app.config['DB_HOST'] == 'elsewhere'
    assert app.config['USERS'] == {}


def test_each_app_gets_its_own_secret_key():
    assert create_app().config['SECRET_KEY'] != create_app().config['SECRET_KEY']


@pytest.mark.parametrize('endpoint', [
    'front', 'privacy', 'persona', 'person', 'awards', 'date', 'award',
    'crown', 'op', 'reigns', 'armorial', 'search', 'recommend', 'backlog',
    'login', 'logout', 'api_tables', 'api_table', 'api_table_id',
    'show_posthorn_editor', 'show_signet_editor', 'static',
])
def test_endpoint_names_unchanged(app, endpoint):
    assert endpoint in app.view_functions


def test_privacy_page_renders_without_database(client):
    response = client.get('/privacy')
    assert response.status_code == 200


def test_paragraphize_filter(app):
    paragraphize = app.jinja_env.filters['paragraphize']
    assert paragraphize('one\n\ntwo') == '<p>one</p>\n\n<p>two</p>'


def test_login_required_redirects_anonymous_users(client):
    response = client.get('/signet/backlog')
    assert response.status_code == 302
    assert '/editor/login?next=' in response.headers['Location']


def test_disable_auth_is_read_at_request_time(app, client, monkeypatch):
    app.config['DISABLE_AUTH'] = True
    # With auth off the view runs, and fails on the missing database:
    # the catch-all error handler turns that into a 500 page.
    response = client.get('/signet/backlog')
    assert response.status_code == 500
