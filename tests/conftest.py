import pytest
import werkzeug.security
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from dw_op import collation, create_app
from dw_op.models import Base
from tests import sample_data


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


class Database:
    """The test's database: SQLite in memory, built from the models.

    It holds tests/sample_data.py. db.add(...) inserts more rows,
    db.execute(...) runs SQL on it, and db.statements lists the SQL the
    app sent, from the first request on.
    """

    def __init__(self, engine, connection):
        self.engine = engine
        self.connection = connection
        self.statements = []
        self.closed = 0

    def add(self, *objects):
        with Session(bind=self.connection) as session:
            session.add_all(objects)
            session.commit()

    def execute(self, statement, **params):
        result = self.connection.execute(text(statement) if isinstance(statement, str) else statement, params)
        self.connection.commit()
        return result


@pytest.fixture
def db(monkeypatch):
    engine = collation.install(create_engine('sqlite://', poolclass=StaticPool))
    Base.metadata.create_all(engine)
    connection = engine.connect()
    with Session(bind=connection) as session:
        sample_data.load(session)
        session.commit()
    database = Database(engine, connection)

    def closed():
        database.closed += 1
    monkeypatch.setattr(connection, 'close', closed)  # the app's close after a request
    monkeypatch.setattr('dw_op.db.connect_db', lambda: connection)
    event.listen(engine, 'before_cursor_execute',
                 lambda conn, cursor, statement, params, context, many: database.statements.append(statement))
    yield database
    engine.dispose()
