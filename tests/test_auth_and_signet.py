"""Login, logout, the Signet backlog and the (broken) editor pages."""


def test_login_page(client):
    assert client.get('/login').status_code == 200


def test_login_with_good_password_goes_to_front_page(client):
    response = client.post('/login', data={'username': 'signet', 'password': 'secret'})

    assert response.status_code == 302
    assert response.headers['Location'] == '/'
    with client.session_transaction() as session:
        assert session['username'] == 'signet'


def test_login_follows_next(client):
    response = client.post('/login?next=/signet/backlog', data={'username': 'signet', 'password': 'secret'})

    assert response.headers['Location'] == '/signet/backlog'


def test_login_with_bad_password(client):
    response = client.post('/login', data={'username': 'signet', 'password': 'wrong'})

    assert response.status_code == 200
    assert 'Invalid username or password!' in response.get_data(as_text=True)


def test_logout_goes_to_login_page(logged_in):
    response = logged_in.get('/logout')

    assert response.headers['Location'] == '/login'
    with logged_in.session_transaction() as session:
        assert 'username' not in session


def test_backlog_needs_login(client):
    response = client.get('/signet/backlog')

    assert response.status_code == 302
    assert '/editor/login?next=' in response.headers['Location']


def test_backlog(logged_in, db):
    html = logged_in.get('/signet/backlog').get_data(as_text=True)

    assert 'Anna Scribe' in html and 'Assigned' in html
    assert 'Duke Bjorn' not in html  # scroll done
    assert 'Aelfric' not in html  # no scribe


def test_signet_editor_page_renders(logged_in):
    # The page renders; the JSON API it calls does not work on MySQL.
    assert logged_in.get('/signet/editor').status_code == 200
