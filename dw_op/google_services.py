"""Calls to Google: the recommendation tracker sheets and Gmail.

Everything that talks to Google is in this module, so tests can replace
these two functions and run the recommend form without the network.
"""

import base64
from email.message import EmailMessage

from google.oauth2 import service_account
from googleapiclient.discovery import build

SHEETS_SCOPES = ['https://www.googleapis.com/auth/cloud-platform', 'https://www.googleapis.com/auth/spreadsheets']
GMAIL_SCOPES = ['https://www.googleapis.com/auth/gmail.send', 'https://www.googleapis.com/auth/gmail.compose']

# The tab new recommendations are appended to, in each Crown's sheet.
STAGING_TAB = 'staging'

# The mailbox the service account sends as.
SENDER = 'recommendations@drachenwald.sca.org'


def append_to_sheets(cred_info, sheet_ids, rows):
    """Append rows to the staging tab of each sheet.

    Returns the number of rows the last sheet reports as added, or None
    when there are no sheets.
    """
    credentials = service_account.Credentials.from_service_account_info(info=cred_info, scopes=SHEETS_SCOPES)
    service = build('sheets', 'v4', credentials=credentials)

    updated_rows = None
    for sheet_id in sheet_ids:
        sheet = service.spreadsheets()

        sheet.values().get(spreadsheetId=sheet_id, range=STAGING_TAB).execute()

        req = sheet.values().append(
            spreadsheetId=sheet_id,
            range=STAGING_TAB + "!A1",
            valueInputOption="RAW",
            insertDataOption="INSERT_ROWS",
            body={
                "majorDimension": "ROWS",
                "values": rows,
            },
        )
        response = req.execute()
        updated_rows = response['updates']['updatedRows']

    return updated_rows


def send_recommendation_email(cred_info, to, cc, body):
    """Send the recommendation email from SENDER."""
    credentials = service_account.Credentials.from_service_account_info(info=cred_info, scopes=GMAIL_SCOPES)
    service = build('gmail', 'v1', credentials=credentials.with_subject(SENDER))

    message = EmailMessage()
    message.set_content(body)
    message['To'] = to
    message['Cc'] = cc
    message['From'] = cred_info["client_email"]
    message['Subject'] = 'Recommendation'

    encoded_message = base64.urlsafe_b64encode(message.as_bytes()).decode()
    # pylint: disable=E1101
    service.users().messages().send(userId="me", body={'raw': encoded_message}).execute()
