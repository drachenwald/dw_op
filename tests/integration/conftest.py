"""Integration tests: the real app and its SQL against MariaDB.

They need a database loaded from sql-init/, as docker-compose and the CI
job set up, and run when DW_OP_TEST_DB_HOST is set:

    DW_OP_TEST_DB_HOST=127.0.0.1 DW_OP_TEST_DB_PORT=3306 pytest tests/integration

DW_OP_TEST_DB_USER, DW_OP_TEST_DB_PWD and DW_OP_TEST_DB_DATABASE default
to op, op and drachdb. Without DW_OP_TEST_DB_HOST these tests are skipped.

Each test runs inside a transaction that is rolled back afterwards, so a
test can insert the rows it needs without changing the database.
"""

import os

import pytest
from sqlalchemy import create_engine, event, text

from dw_op import create_app
from dw_op import db as dw_db

HOST = os.environ.get('DW_OP_TEST_DB_HOST')


@pytest.fixture(autouse=True)
def _needs_database():
    if not HOST:
        pytest.skip('DW_OP_TEST_DB_HOST is not set')


@pytest.fixture(scope='session')
def db_config():
    return {
        'DB_HOST': HOST,
        'DB_PORT': int(os.environ.get('DW_OP_TEST_DB_PORT', '3306')),
        'DB_USER': os.environ.get('DW_OP_TEST_DB_USER', 'op'),
        'DB_PWD': os.environ.get('DW_OP_TEST_DB_PWD', 'op'),
        'DB_DATABASE': os.environ.get('DW_OP_TEST_DB_DATABASE', 'drachdb'),
    }


@pytest.fixture(scope='session')
def engine(db_config):
    # The app's own engine runs in autocommit; the tests need transactions
    # they can roll back, so they get an engine without it.
    engine = create_engine(dw_db.create_db_engine(db_config).url)
    yield engine
    engine.dispose()


@pytest.fixture
def conn(engine):
    """The test's connection, in a transaction that is rolled back."""
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()


class _KeptOpen:
    """The test connection as the app sees it: closing it does nothing."""

    def __init__(self, connection):
        self._connection = connection

    def __getattr__(self, name):
        return getattr(self._connection, name)

    def close(self):
        pass


@pytest.fixture
def app(db_config, conn, monkeypatch):
    app = create_app(dict(db_config, TESTING=True, SECRET_KEY='test'))
    monkeypatch.setattr(dw_db, 'connect_db', lambda: _KeptOpen(conn))
    return app


@pytest.fixture
def sql(conn):
    """Run SQL on the test's connection: sql('SELECT ...', name=value).

    Returns the rows as tuples, or for a statement without rows the
    number of rows changed.
    """
    def run(statement, **params):
        result = conn.execute(text(statement), params)
        return [tuple(r) for r in result] if result.returns_rows else result.rowcount
    return run


@pytest.fixture
def count_queries(engine):
    """Run request() and return the SQL statements it sent to the database.

    count_queries(lambda: client.get('/')) gives a list of statements;
    the test's own setup through sql() is not counted.
    """
    def run(request):
        statements = []

        def record(conn, cursor, statement, parameters, context, executemany):
            statements.append(statement)

        event.listen(engine, 'before_cursor_execute', record)
        try:
            response = request()
        finally:
            event.remove(engine, 'before_cursor_execute', record)
        assert response.status_code < 500, response.status_code
        return statements
    return run
