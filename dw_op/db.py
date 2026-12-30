"""Database connection, one per app context.

Connections come from a SQLAlchemy engine, which keeps a pool of them.
They are read-only: nothing the app does today writes to the database,
so the database refuses any statement that would.

The database is MariaDB, from the DB_* settings, or whatever DB_URL
names, such as sqlite:///op.sqlite.

session() gives the request's ORM session, on the same connection.

New code runs SQL with query() and query_value(), which take named
parameters (:name). Code not yet moved over uses get_db().cursor() with
%s parameters; both share the same connection.
"""

import threading

from flask import current_app, g
from sqlalchemy import URL, bindparam, create_engine, event, text
from sqlalchemy.orm import Session

from dw_op import collation

_engine_lock = threading.Lock()

# Engine settings, used when the config does not set them.
ENGINE_DEFAULTS = {
    'DB_POOL_SIZE': 5,         # connections kept open
    'DB_MAX_OVERFLOW': 10,     # extra connections allowed when all are busy
    'DB_POOL_TIMEOUT': 30,     # seconds to wait for a free connection
    'DB_POOL_RECYCLE': 3600,   # seconds before a connection is replaced
    'DB_ECHO': False,          # log every SQL statement
}


def create_db_engine(config):
    settings = {key: config.get(key, default) for key, default in ENGINE_DEFAULTS.items()}
    url = config.get('DB_URL') or URL.create(
        'mysql+mysqlconnector',
        username=config['DB_USER'],
        password=config['DB_PWD'],
        host=config['DB_HOST'],
        port=config.get('DB_PORT'),  # optional; the default is 3306
        database=config['DB_DATABASE'],
    )
    engine = create_engine(
        url,
        isolation_level='AUTOCOMMIT',  # as before: every statement commits
        pool_pre_ping=True,            # replace connections the server has closed
        pool_size=settings['DB_POOL_SIZE'],
        max_overflow=settings['DB_MAX_OVERFLOW'],
        pool_timeout=settings['DB_POOL_TIMEOUT'],
        pool_recycle=settings['DB_POOL_RECYCLE'],
        echo=settings['DB_ECHO'],
    )
    collation.install(engine)
    event.listen(engine, 'connect', _read_only_hook(READ_ONLY[engine.dialect.name]))
    return engine


READ_ONLY = {
    'mysql': 'SET SESSION TRANSACTION READ ONLY',  # MySQL and MariaDB
    'sqlite': 'PRAGMA query_only = ON',
    'postgresql': 'SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY',
}


def _read_only_hook(statement):
    # Runs for every new connection, also those the pool opens to replace
    # one the server closed.
    def set_read_only(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute(statement)
        cursor.close()
    return set_read_only


def get_engine():
    """The app's engine, created on first use from the DB_* settings."""
    engine = current_app.extensions.get('dw_op_db')
    if engine is None:
        with _engine_lock:
            engine = current_app.extensions.get('dw_op_db')
            if engine is None:
                engine = current_app.extensions['dw_op_db'] = create_db_engine(current_app.config)
    return engine


class DatabaseUnavailable(RuntimeError):
    """The database could not be reached. The original error is the cause."""


def connect_db():
    try:
        return get_engine().connect()
    except Exception as e:
        raise DatabaseUnavailable('Could not connect to the database') from e

def get_conn():
    """The request's SQLAlchemy connection."""
    conn = getattr(g, '_database', None)
    if conn is None:
        conn = g._database = connect_db()
    return conn


def get_db():
    """The request's DB-API connection, for code that uses a cursor."""
    return get_conn().connection


def session():
    """The request's ORM session, on the request's connection."""
    s = getattr(g, '_session', None)
    if s is None:
        s = g._session = Session(bind=get_conn())
    return s


def query(sql, **params):
    """Run sql with named parameters; returns the rows.

    A row works like a tuple (row[0]) and by column label (row.name). Give
    every column a unique label: with two columns called name, row.name
    is the last one.

    A list or tuple parameter is expanded, for use as `IN :name`.

    sql can also be a SQLAlchemy Core statement, such as select(...),
    which carries its own parameters.
    """
    if not isinstance(sql, str):
        return list(get_conn().execute(sql, params))
    stmt = text(sql)
    lists = [name for name, value in params.items() if isinstance(value, (list, tuple))]
    if lists:
        stmt = stmt.bindparams(*(bindparam(name, expanding=True) for name in lists))
    return list(get_conn().execute(stmt, params))


def query_value(sql, **params):
    return query(sql, **params)[0][0]


def close_db(exception):
    # Hands the connection back to the pool.
    s = g.pop('_session', None)
    if s is not None:
        s.close()
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()


def do_query(cursor, query, *params):
    cursor.execute(query, params)
    return [tuple(r) for r in cursor.fetchall()]

def do_query_value(cursor, query, *params):
    return do_query(cursor, query, *params)[0][0]


def init_app(app):
    app.teardown_appcontext(close_db)
