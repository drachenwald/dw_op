import collections

import pytest
import werkzeug.security
from sqlalchemy import TextClause

from dw_op import create_app


@pytest.fixture
def app():
    return create_app({
        'TESTING': True,
        'SECRET_KEY': 'test',
        'DB_HOST': 'no-database-in-unit-tests.invalid',
        'USERS': (
            ('signet', werkzeug.security.generate_password_hash('secret'), 'Signet', 'signet@example.org'),
        ),
    })


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def logged_in(client):
    with client.session_transaction() as session:
        session['username'] = 'signet'
    return client


class FakeCursor:
    def __init__(self, db):
        self.db = db
        self._rows = []

    def execute(self, query, params=()):
        self.db.queries.append((query, tuple(params)))
        self._rows = self.db.rows_for(query)

    def fetchall(self):
        return list(self._rows)


class FakeDB:
    """Stands in for the database connection.

    It answers both ways the app runs SQL: db.query() (SQLAlchemy
    execute with named parameters) and get_db().cursor() (%s parameters).

    db.on('fragment', rows) makes any query containing 'fragment' return
    rows; the first matching rule wins, and unmatched queries return no
    rows. With columns='id name', the rows can also be read by those
    column labels (row.name), as real rows can. Every query run is kept in db.queries as (sql, params): a dict
    for named parameters, a tuple for cursor ones.
    """

    def __init__(self):
        self.rules = []
        self.queries = []
        self.closed = False

    def on(self, fragment, rows, columns=None):
        if columns:
            row = collections.namedtuple('Row', columns)
            rows = [row(*r) for r in rows]
        self.rules.append((fragment, rows))
        return self

    def rows_for(self, query):
        for fragment, rows in self.rules:
            if fragment in query:
                return rows
        return []

    def params_for(self, fragment):
        return [params for query, params in self.queries if fragment in query]

    def cursor(self):
        return FakeCursor(self)

    # SQLAlchemy Connection: db.query() calls execute(); get_db() returns .connection.
    def execute(self, statement, params):
        sql = str(statement)
        if not isinstance(statement, TextClause):  # a Core select(): its own parameters
            params = dict(statement.compile().params, **params)
        self.queries.append((sql, dict(params)))
        return list(self.rows_for(sql))

    @property
    def connection(self):
        return self

    def close(self):
        self.closed = True


@pytest.fixture
def db(monkeypatch):
    fake = FakeDB()
    monkeypatch.setattr('dw_op.db.connect_db', lambda: fake)
    return fake
