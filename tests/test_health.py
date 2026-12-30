"""/healthz, with the fake database."""


def test_ok_when_the_database_answers(client, db):
    db.on('SELECT 1', [(1,)])

    response = client.get('/healthz')

    assert response.status_code == 200
    assert response.get_data(as_text=True) == 'ok\n'
    assert response.mimetype == 'text/plain'
    assert response.headers['Cache-Control'] == 'no-store'


def test_unavailable_without_saying_why(client, monkeypatch):
    def broken():
        raise RuntimeError('connection refused by db.internal:3306')
    monkeypatch.setattr('dw_op.db.connect_db', broken)

    response = client.get('/healthz')

    assert response.status_code == 503
    assert response.get_data(as_text=True) == 'unavailable\n'


def test_needs_no_login(client, db):
    db.on('SELECT 1', [(1,)])

    assert client.get('/healthz').status_code == 200
