import os.path
import json # Import the json module
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
import base64
import datetime

# --- Configuration ---
RECEIVER_EMAIL = 'fromtheeditor@telegraph.co.uk' 
OUTPUT_FILE = "extracted_emails_api.txt"

# Ensure this file is correctly named and is a "Desktop app" OAuth Client ID JSON
CREDENTIALS_FILE = "client_secret.json" 
TOKEN_FILE = "token.json" 

# Full scope name
SCOPES = ['https://www.googleapis.com/auth/gmail.readonly'] 

def authenticate_gmail():
    if os.path.exists('token.json'):
        print('Loading Credentials From File...')
        try:
            with open('token.json', 'r') as token_file:
                credentials_info = json.load(token_file)
                credentials = Credentials.from_authorized_user_info(credentials_info)

        except json.JSONDecodeError as e:
            print(f"Error decoding JSON from token.json: {e}")
            credentials = None

    else:
        credentials = None

    print(credentials.expired) 

    if credentials.expired == True:
        print('Refreshing Access Token...')
        credentials.refresh(Request())

    service =  build('gmail','v1', credentials=credentials)

    return service


# --- Email Logic (Remains the same as before) ---

def get_plain_text_body(payload):
    """Recursively extracts the plain text content."""
    
    if 'body' in payload and 'data' in payload['body']:
        data = payload['body']['data']
        return base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')

    if 'parts' in payload:
        for part in payload['parts']:
            if part.get('mimeType') == 'text/plain':
                data = part['body']['data']
                return base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
            
            if part.get('parts'):
                result = get_plain_text_body(part)
                if result:
                    return result
    
    return "Could not extract plain text body."


def retrieve_and_save_emails_api():
    
    service = authenticate_gmail()
    
    # --- 1. Calculate Date Filter (Past 2 Weeks) ---
    
    # Get the date 14 days ago (2 weeks)
    two_weeks_ago = datetime.datetime.now() - datetime.timedelta(days=14)
    
    # Format the date into the required YYYY/MM/DD string
    date_filter = two_weeks_ago.strftime("%Y/%m/%d")

    # exclude emails from spam accounts
    excluded_email_list = ['pvmadhu39@gmail.com']
    exclusion_query = " ".join([f"-from:{email}" for email in excluded_email_list])
    
    # --- 2. Construct the Full Query with Filter ---
    
    # Combine the recipient filter with the date filter: 'to:email after:YYYY/MM/DD'
    query = f"to:{RECEIVER_EMAIL} after:{date_filter} {exclusion_query}"
    
    print(f"Searching for emails sent to: {RECEIVER_EMAIL} AFTER {date_filter}. excluding {len(excluded_email_list)} sender(s)...")

    messages_to_process = []
    next_page_token = None
    
    # --- 3. Pagination Loop (Get ALL Message IDs) ---
    
    try:
        while True:
            # List messages, using the page token if available
            response = service.users().messages().list(
                userId='me', 
                q=query,             # Filters by recipient AND date
                pageToken=next_page_token,
                maxResults=500       # Fetch maximum results per request
            ).execute()
            
            # Add message IDs from the current page to the list
            if 'messages' in response:
                messages_to_process.extend(response['messages'])
                
            # Update the token for the next iteration
            next_page_token = response.get('nextPageToken')
            
            # Exit loop if there are no more pages
            if not next_page_token:
                break
        
        if not messages_to_process:
            print("No emails found matching the criteria.")
            return

        print(f"\nFound a total of {len(messages_to_process)} email(s). Extracting content...")

        # --- 4. Process and Save ALL Messages ---
        
        with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
            for i, message in enumerate(messages_to_process):
                
                # Fetch the full message content
                full_message = service.users().messages().get(
                    userId='me', 
                    id=message['id'], 
                    format='full' 
                ).execute()

                # Extract headers and body content using helper function
                headers = {h['name']: h['value'] for h in full_message['payload']['headers']}
                subject = headers.get('Subject', 'No Subject')
                sender = headers.get('From', 'Unknown Sender')
                date = headers.get('Date', 'Unknown Date')
                body_content = get_plain_text_body(full_message['payload'])
                
                # Write to file
                f.write("="*80 + "\n")
                f.write(f"Subject: {subject}\n")
                f.write(f"From: {sender}\n")
                f.write(f"Date: {date}\n")
                f.write("="*80 + "\n")
                f.write(f"{body_content}\n\n")

        print(f"\nExtraction complete! Data saved to: {OUTPUT_FILE}")

    except Exception as e:
        print(f"An API error occurred: {e}")


retrieve_and_save_emails_api()