"""How names compare: without regard to case or accents.

MariaDB does this through the tables' collation (utf8mb4_uca1400_ai_ci):
'ione' finds 'íone', 'a' finds 'Åström', and names sort with
'Styråran' among the other S's. The SQL never says so; it is a property
of the database.

On SQLite, install(engine) gives the same behaviour: a 'names' collation,
used by the text columns of the models, and a LIKE that compares the same
way. MariaDB needs nothing; other databases would need their own.
"""

import re
import unicodedata

from sqlalchemy import String, Text, event

# Letters that are not a base letter with an accent, so NFKD leaves them.
FOLD = str.maketrans({
    'æ': 'ae', 'œ': 'oe', 'ø': 'o', 'đ': 'd', 'ð': 'd', 'þ': 'th', 'ł': 'l', 'ß': 'ss',
})


def fold(s):
    """s as MariaDB compares it: casefolded, accents removed."""
    s = unicodedata.normalize('NFKD', s.casefold())
    return ''.join(c for c in s if not unicodedata.combining(c)).translate(FOLD)


def compare(a, b):
    fa, fb = fold(a), fold(b)
    return (fa > fb) - (fa < fb)


def like(pattern, value, escape=None):
    """SQL LIKE, comparing as fold() does; NULL when either side is NULL."""
    if pattern is None or value is None:
        return None
    regex, i = [], 0
    while i < len(pattern):
        c = pattern[i]
        if escape and c == escape and i + 1 < len(pattern):
            regex.append(re.escape(fold(pattern[i + 1])))
            i += 2
            continue
        regex.append('.*' if c == '%' else '.' if c == '_' else re.escape(fold(c)))
        i += 1
    return re.fullmatch(''.join(regex), fold(str(value)), re.DOTALL) is not None


def names_text(length=None):
    """A text column type that compares like MariaDB's on SQLite too."""
    base = String(length) if length else Text()
    return base.with_variant(String(length, collation='names') if length else Text(collation='names'), 'sqlite')


def _register(dbapi_connection, connection_record):
    dbapi_connection.create_collation('names', compare)
    dbapi_connection.create_function('like', 2, like, deterministic=True)
    dbapi_connection.create_function('like', 3, like, deterministic=True)


def install(engine):
    if engine.dialect.name == 'sqlite':
        event.listen(engine, 'connect', _register)
    return engine
