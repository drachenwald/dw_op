#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""Entry point: gunicorn viewer:app, flask --app viewer run."""

from dw_op import create_app

app = create_app()

if __name__ == '__main__':
    app.run()
