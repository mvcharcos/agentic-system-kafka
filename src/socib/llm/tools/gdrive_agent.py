import os
import logging
from langchain_core.tools import tool
from googleapiclient.discovery import build
from google.oauth2.service_account import Credentials
from socib.llm.annotations import singleton
from socib.llm.agents.agent import BaseAgent
from socib.config.config import CACHE_PATH, LOGGING
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

SCOPES = ['https://www.googleapis.com/auth/drive.readonly']
SERVICE_ACCOUNT_FILE = os.getenv("GDRIVE_SERVICE_ACCOUNT_FILE")


logging.config.dictConfig(LOGGING)
logger = logging.getLogger(__name__)

@singleton
class GoogleDriveAgent(BaseAgent):
    def __init__(self):
        super().__init__(name="gdrive_agent")
        service_account = False
        if service_account:
            creds = Credentials.from_service_account_file(SERVICE_ACCOUNT_FILE, scopes=SCOPES)  # This is for service account
        else:
            flow = InstalledAppFlow.from_client_secrets_file(SERVICE_ACCOUNT_FILE, SCOPES)
            creds = flow.run_local_server(port=0)

        self.service = build('drive', 'v3', credentials=creds)

    # def list_documents(self, mime_type='application/vnd.google-apps.document'):
    #     results = self.service.files().list(
    #         q=f"mimeType='{mime_type}'",
    #         pageSize=100,
    #         fields="files(id, name)").execute()
    #     return results.get('files', [])

    def list_documents(self, mime_type: str = None, max_files: int = 0) -> list[dict]:
        """
        Lists up to `max_files` documents in Google Drive, handling pagination.

        Args:
            mime_type (str, optional): Filter by mimeType (e.g., 'application/vnd.google-apps.document').
            max_files (int): Maximum number of files to retrieve.

        Returns:
            list[dict]: List of file metadata dictionaries (id, name, mimeType).
        """
        logger.debug("[GoogleDriveAgent] Starting list_documents with pagination")

        query = "trashed=false"
        if mime_type:
            query += f" and mimeType='{mime_type}'"

        files = []
        page_token = None

        while True:
            response = self.service.files().list(
                q=query,
                spaces='drive',
                fields="nextPageToken, files(id, name, mimeType)",
                pageSize=100,
                pageToken=page_token
            ).execute()

            batch = response.get("files", [])
            files.extend(batch)
            logger.debug(f"[GoogleDriveAgent] Retrieved {len(batch)} files (total so far: {len(files)})")

            if max_files and len(files) >= max_files:
                break

            page_token = response.get("nextPageToken")
            if not page_token:
                break

        if max_files:
            return files[:max_files]  # Just in case we over-collected
        else:
            return files

    def get_file_content(self, file_id: str) -> str:
        try:
            request = self.service.files().export_media(fileId=file_id, mimeType='text/plain')
            response = request.execute()
            return response.decode("utf-8")
        except Exception as e:
            logger.error(f"[get_file_content] Failed to fetch file {file_id}: {e}")
            return f"Error retrieving file: {e}"


@tool
def list_docs():
    """Lists Google Docs in the user's drive."""
    doc_list = GoogleDriveAgent.instance().list_documents()
    return doc_list

@tool
def get_doc_content(file_id: str):
    """Fetches content of a Google Doc given its file ID."""
    return GoogleDriveAgent.instance().get_file_content(file_id)


# Main Workflow
if __name__ == "__main__":
    agent = GoogleDriveAgent.instance()
    agent.start_llm()
    agent.connect_streaming()
    agent.run_agent(use_memory=False)
