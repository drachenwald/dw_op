"""MySQL/MariaDB connection, one per app context.

Connections come from a SQLAlchemy engine, which keeps a pool of them.
They are read-only: nothing the app does today writes to the database,
so MariaDB refuses any statement that would.

New code runs SQL with query() and query_value(), which take named
parameters (:name). Code not yet moved over uses get_db().cursor() with
%s parameters; both share the same connection.
"""

import threading

from flask import current_app, g
from sqlalchemy import URL, bindparam, create_engine, event, text

_engine_lock = threading.Lock()


def create_db_engine(config):
    url = URL.create(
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
        pool_recycle=3600,
    )
    event.listen(engine, 'connect', _set_read_only)
    return engine


def _set_read_only(dbapi_connection, connection_record):
    # Runs for every new connection, also those the pool opens to replace
    # one the server closed.
    cursor = dbapi_connection.cursor()
    cursor.execute('SET SESSION TRANSACTION READ ONLY')
    cursor.close()


def get_engine():
    """The app's engine, created on first use from the DB_* settings."""
    engine = current_app.extensions.get('dw_op_db')
    if engine is None:
        with _engine_lock:
            engine = current_app.extensions.get('dw_op_db')
            if engine is None:
                engine = current_app.extensions['dw_op_db'] = create_db_engine(current_app.config)
    return engine


def connect_db():
    try:
        return get_engine().connect()
    except Exception as e:
        raise ("error: %s - %s - %s" % (current_app.config['DB_HOST'], current_app.config['DB_DATABASE'], e))

def get_conn():
    """The request's SQLAlchemy connection."""
    conn = getattr(g, '_database', None)
    if conn is None:
        conn = g._database = connect_db()
    return conn


def get_db():
    """The request's DB-API connection, for code that uses a cursor."""
    return get_conn().connection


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
