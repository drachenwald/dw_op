# dw_op

This repository contains the code for the Drachenwald Order of Precedence. It is a Flask app, programmed in Python.

The repository does not contain any personal information, and has only database structure, and test data in it.

## Set up your local environment (this assumes a mac terminal environment)

### Set up database

Create a sqlite file named op.sqlite with the contents of the op.sqlite.sql file, then spool that data over to MySQL. Our application's history began with sqlite, and is now using MySQL.

```shell
sqlite3 op.sqlite < op.sqlite.sql
mysql -uroot 'CREATE DATABASE drachdb;'
mysql -uroot "GRANT ALL PRIVILEGES ON drachdb.* TO 'op'@'localhost' IDENTIFIED BY 'op';"
```

So, now you have an empty local MySQL database, primed to transfer the sqlite data into.

With a virtualenv running:

```shell
python transferdb.py
```

### Start the Flask app

```shell
pip install virtualenv

virtualenv venv

source ./venv/bin/activate

pip install -r requirements.txt

flask --app viewer run
```

#### Alternative for `flask --app viewer run`:

```shell
export FLASK_APP=viewer.py
export FLASK_DEBUG=true

flask run
```

#### Code layout and tests

The app lives in the `dw_op` package. `dw_op.create_app()` builds it, and
`viewer.py` only calls that, so `viewer:app` stays the entry point. Config is
read from `config.py` in the repo root, or from the file named by the
`DW_OP_CONFIG` environment variable.

The database connection pool can be tuned in the config with `DB_POOL_SIZE`,
`DB_MAX_OVERFLOW`, `DB_POOL_TIMEOUT` and `DB_POOL_RECYCLE`; `dw_op/db.py` has the
defaults, used when they are not set. The `config.py` here reads them from
`DW_OP_DB_POOL_SIZE` and so on. `DW_OP_DB_ECHO=1` logs every SQL statement the
app runs, for debugging.

```shell
pip install -r requirements-dev.txt
pytest
```

The tables are described as SQLAlchemy ORM classes in `dw_op/models.py`, and the
pages query through them. The SQL works on MariaDB and SQLite. Names compare
without regard to case or accents, as MariaDB's collation does; `dw_op/collation.py`
gives SQLite the same behaviour. The unit tests run on an SQLite database in
memory, filled from `tests/sample_data.py`.

To run the app on SQLite, copy the database into a file and point `DW_OP_DB_URL` at it:

```shell
python -m dw_op.copy_db mysql+mysqlconnector://op:op@127.0.0.1:3306/drachdb sqlite:///op.sqlite
DW_OP_DB_URL=sqlite:///op.sqlite flask --app viewer run
```

`python -m dw_op.check_data` looks for records the app does not expect, such as a
person without an official persona, award dates that are not valid dates, or links
to records that do not exist. It only reads, from the app's database or from the
URL given, and exits with status 1 when it finds anything.

`python -m dw_op.check_schema` compares the models with a database's schema, using
Alembic (in `requirements-dev.txt`): tables, columns, types, defaults, keys and
indexes. It lists apart the links the models declare that the database has no
foreign key for, and exits with status 1 when the models and the database differ.

The tests in `tests/integration` run the app's SQL against MariaDB. They are
skipped unless `DW_OP_TEST_DB_HOST` is set, and need a database loaded from
`sql-init/`, such as the one `docker-compose up` starts:

```shell
DW_OP_TEST_DB_HOST=127.0.0.1 DW_OP_TEST_DB_PORT=3306 pytest tests/integration
```

Each test runs in a transaction that is rolled back, so the database is left
as it was.

`tests/integration/test_query_counts.py` fixes how many SQL statements each page
runs. If a change adds a query on purpose, update the number there.


## Local docker

```
docker-compose up
```

The website will be served on http://0.0.0.0:5000.

The database runs on a MariaDB instance. You can print its version like:

```shell
$ docker exec -ti dw_op-db-1  mariadb --version
mariadb from 11.1.2-MariaDB, client 15.2 for debian-linux-gnu (x86_64) using  EditLine wrapper
```



### Updating your website

<details>

<summary>What it looks like when troubleshooting</summary>

```shell
askja:dw_op hennar$ ls
__pycache__		editor.py		requirements.txt	templates
auth.py			editor.wsgi		shield.svg		transferdb.py
combo.wsgi		get_armorial.py		sql-init		viewer.py
config.py		op.sqlite.sql		start_op_ovh.sh		viewer.wsgi
docker-compose.yml	readme.md		static
askja:dw_op hennar$ cd sql-init/
askja:sql-init hennar$ ls
dev-db.sql	dev-db2.sql
askja:sql-init hennar$ bbedit dev-db.sql 
askja:sql-init hennar$ vim dev-db.sql 
askja:sql-init hennar$ ls
dev-db.sql	dev-db2.sql
askja:sql-init hennar$ docker ps
CONTAINER ID   IMAGE        COMMAND                  CREATED          STATUS          PORTS                      NAMES
7a063fbb8acf   mariadb      "docker-entrypoint.s…"   27 minutes ago   Up 27 minutes   0.0.0.0:3306->3306/tcp     dw_op_db_1
a5afb60bc967   python:3.5   "bash -c 'cd /build …"   27 minutes ago   Up 27 minutes   127.0.0.1:5000->5000/tcp   dw_op_python_1
askja:sql-init hennar$ docker exec -it dw_op_db_1 bash
root@7a063fbb8acf:/# exit
exit
askja:sql-init hennar$ ls
dev-db.sql	dev-db2.sql
askja:sql-init hennar$ cd..
-bash: cd..: command not found
askja:sql-init hennar$ cd ..
askja:dw_op hennar$ ls
__pycache__		config.py		editor.wsgi		readme.md		sql-init		templates		viewer.wsgi
auth.py			docker-compose.yml	get_armorial.py		requirements.txt	start_op_ovh.sh		transferdb.py
combo.wsgi		editor.py		op.sqlite.sql		shield.svg		static			viewer.py
askja:dw_op hennar$ docker volume ls
DRIVER    VOLUME NAME
local     dw_op2_data
local     dw_op_data
askja:dw_op hennar$ docker volume ls
DRIVER    VOLUME NAME
local     dw_op2_data
local     dw_op_data
askja:dw_op hennar$ docker volume rm dw_op_data
Error response from daemon: remove dw_op_data: volume is in use - [7a063fbb8acf3f036dbd7cfcc6b1eebb7253bfe29ec600f5b62c6d646651d46b]
askja:dw_op hennar$ docker volume rm dw_op_data
dw_op_data
askja:dw_op hennar$ 
```

</details>

### Diagnose and troubleshoot

The database container, upon not having a database, reads the files in `sql-init/` and execute that SQL.

To view the database container:

```shell
docker ps # show running containers
docker exec -it dw_op_db_1 bash # get a Bash shell into the container
```

If you wish to remove the whole dataset, so that next time you start Docker Compose, it is reinitialized from sql-init files.

```shell
docker volume rm dw_op_data
```

To interact with the database using the normal CLI interface:

```shell
$ docker exec -ti dw_op-db-1  mariadb -uop -pop
Welcome to the MariaDB monitor.  Commands end with ; or \g.
Your MariaDB connection id is 36
Server version: 11.1.2-MariaDB-1:11.1.2+maria~ubu2204 mariadb.org binary distribution

Copyright (c) 2000, 2018, Oracle, MariaDB Corporation Ab and others.

Type 'help;' or '\h' for help. Type '\c' to clear the current input statement.

MariaDB [(none)]> USE drachdb;
Reading table information for completion of table and column names
You can turn off this feature to get a quicker startup with -A

Database changed
MariaDB [drachdb]>
```

# Production information

Production runs at https://op.drachenwald.org/ on the Drachenwald VPS, from the
[drachenwald/dw-docker](https://github.com/drachenwald/dw-docker) setup:

- The `Dockerfile` builds the production image (gunicorn serving `viewer:app`). The
  GitHub Actions workflow publishes it to `ghcr.io/drachenwald/dw_op:main` on every push to
  `main`. `docker-compose.yml` and `sql-init/` in this repo are for local development only.
- `/healthz` answers `200 ok` when the app can reach its database, and `503 unavailable`
  when it can't. The image's `HEALTHCHECK` uses it, so `docker ps` shows the container as
  `healthy` or `unhealthy`.
- The database is MariaDB, in its own container (`op-db` in dw-docker).
- The production `config.py` (database password file, users, Google service account key,
  crown emails and sheets) is not in this repo or the image. dw-docker mounts it over
  `/app/config.py`. The `config.py` here is a template with development defaults.
- `get_armorial.py` runs hourly from cron on the server and fills `static/images/arms`, a
  volume in production.
- Records are edited with phpMyAdmin, also run by dw-docker.

the OP uses a google service account to send email & add recommendations to a spreadsheet. The details for this account can be found under the workspace admin accounts on https://console.cloud.google.com/
https://apps.google.com/supportwidget/articlehome?hl=en&article_url=https%3A%2F%2Fsupport.google.com%2Fa%2Fanswer%2F7378726%3Fhl%3Den&assistant_id=generic-unu&product_context=7378726&product_name=UnuFlow&trigger_context=a
