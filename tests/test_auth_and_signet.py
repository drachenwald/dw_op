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
    db.on('scroll_status_id != 4', [('Aelfwynn', 'Award of Arms', 'Erik & Ingrid', '2020-05-01', 'Coronation', 'Assigned', 'Anna Scribe')], columns='persona award crown date event status scribe')

    response = logged_in.get('/signet/backlog')

    assert response.status_code == 200
    assert 'Anna Scribe' in response.get_data(as_text=True)
    assert db.params_for('scroll_status_id != 4') == [{}]


def test_signet_editor_page_renders(logged_in):
    # The page renders; the JSON API it calls does not work on MySQL.
    assert logged_in.get('/signet/editor').status_code == 200
