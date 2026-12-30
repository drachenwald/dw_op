"""The Google calls, with the Google client library replaced by mocks."""

import base64
from email import message_from_bytes
from unittest import mock

import pytest

from dw_op import google_services

CRED = {'client_email': 'svc@example.org'}


@pytest.fixture
def google(monkeypatch):
    """Replaces credentials and build(); returns the service mock per API."""
    services = {}

    def build(api, version, credentials):
        service = services[api] = mock.MagicMock(name=api)
        service.credentials = credentials
        values = service.spreadsheets.return_value.values.return_value
        values.append.return_value.execute.return_value = {'updates': {'updatedRows': 2}}
        return service

    credentials = mock.MagicMock(name='credentials')
    credentials.with_subject.side_effect = lambda subject: ('delegated', subject)
    monkeypatch.setattr(google_services, 'build', build)
    monkeypatch.setattr(google_services.service_account.Credentials, 'from_service_account_info',
                        mock.MagicMock(return_value=credentials))
    return services


def test_append_to_sheets_appends_rows_to_each_staging_tab(google):
    rows = [['Aelfwynn', 'Award of Arms'], ['Aelfwynn', 'Panache']]

    added = google_services.append_to_sheets(CRED, ['SHEET-1', 'SHEET-2'], rows)

    assert added == 2
    values = google['sheets'].spreadsheets.return_value.values.return_value
    assert [c.kwargs for c in values.append.call_args_list] == [
        {'spreadsheetId': sheet_id, 'range': 'staging!A1', 'valueInputOption': 'RAW',
         'insertDataOption': 'INSERT_ROWS', 'body': {'majorDimension': 'ROWS', 'values': rows}}
        for sheet_id in ('SHEET-1', 'SHEET-2')
    ]


def test_append_to_sheets_without_sheets_adds_nothing(google):
    assert google_services.append_to_sheets(CRED, [], [['row']]) is None
    values = google['sheets'].spreadsheets.return_value.values.return_value
    values.append.assert_not_called()


def test_send_recommendation_email(google):
    google_services.send_recommendation_email(CRED, ['crown@example.org', 'herald@example.org'], ['anna@example.org'], 'Hello')

    gmail = google['gmail']
    assert gmail.credentials == ('delegated', 'recommendations@drachenwald.sca.org')
    send = gmail.users.return_value.messages.return_value.send
    assert send.call_args.kwargs['userId'] == 'me'
    message = message_from_bytes(base64.urlsafe_b64decode(send.call_args.kwargs['body']['raw']))
    assert message['To'] == 'crown@example.org, herald@example.org'
    assert message['Cc'] == 'anna@example.org'
    assert message['From'] == 'svc@example.org'
    assert message['Subject'] == 'Recommendation'
    assert message.get_payload().strip() == 'Hello'
    send.return_value.execute.assert_called_once()
