import io
import os

import functions_framework
from google.cloud import storage
from google.cloud import discoveryengine_v1 as discoveryengine
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload
from google.auth import default

# Google Drive folder ID (SERC knowledge base)
DRIVE_FOLDER_ID = os.environ.get(
    "DRIVE_FOLDER_ID", "1H58LixED_CSa8EhvGuQjZIl3q7E5sMEW"
)
GCS_BUCKET = os.environ.get("GCS_BUCKET", "ask-serc-knowledge-base")


def _list_drive_files(service, folder_id):
    """Recursively list all files in a Google Drive folder."""
    files = []
    query = f"'{folder_id}' in parents and trashed = false"
    page_token = None

    while True:
        resp = (
            service.files()
            .list(
                q=query,
                fields="nextPageToken, files(id, name, mimeType, modifiedTime)",
                pageSize=100,
                pageToken=page_token,
            )
            .execute()
        )
        for f in resp.get("files", []):
            if f["mimeType"] == "application/vnd.google-apps.folder":
                # Recurse into subfolders
                files.extend(_list_drive_files(service, f["id"]))
            else:
                files.append(f)
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return files


def _download_file(service, file_id, mime_type):
    """Download a file from Google Drive. Exports Google Docs as plain text."""
    google_doc_types = {
        "application/vnd.google-apps.document": "text/plain",
        "application/vnd.google-apps.spreadsheet": "text/csv",
        "application/vnd.google-apps.presentation": "text/plain",
    }

    buf = io.BytesIO()
    if mime_type in google_doc_types:
        request = service.files().export_media(
            fileId=file_id, mimeType=google_doc_types[mime_type]
        )
    else:
        request = service.files().get_media(fileId=file_id)

    downloader = MediaIoBaseDownload(buf, request)
    done = False
    while not done:
        _, done = downloader.next_chunk()

    buf.seek(0)
    return buf


def _get_gcs_modified_times(bucket):
    """Get a dict of blob name -> last modified time for all objects in the bucket."""
    return {blob.name: blob.updated for blob in bucket.list_blobs()}


@functions_framework.http
def sync_drive_to_gcs(request):
    """Sync files from Google Drive folder to Cloud Storage bucket.

    - Downloads new or updated files from Drive
    - Removes files from GCS that no longer exist in Drive
    - Triggers a Discovery Engine re-import after sync
    """
    credentials, _ = default()
    drive_service = build("drive", "v3", credentials=credentials)
    storage_client = storage.Client()
    bucket = storage_client.bucket(GCS_BUCKET)

    # List all files in Drive folder
    drive_files = _list_drive_files(drive_service, DRIVE_FOLDER_ID)
    gcs_modified = _get_gcs_modified_times(bucket)

    synced = 0
    skipped = 0
    deleted = 0
    drive_blob_names = set()

    for f in drive_files:
        # Sanitize filename for GCS
        name = f["name"]
        if not name.lower().endswith((".md", ".txt", ".pdf", ".csv", ".docx")):
            # Add .txt extension for Google Docs exported as plain text
            if f["mimeType"].startswith("application/vnd.google-apps."):
                name = f"{name}.txt"

        blob_name = f"docs/{name}"
        drive_blob_names.add(blob_name)

        # Check if file needs updating (new or modified)
        drive_modified = f["modifiedTime"]
        if blob_name in gcs_modified:
            gcs_time = gcs_modified[blob_name].isoformat()
            if drive_modified <= gcs_time:
                skipped += 1
                continue

        # Download from Drive and upload to GCS
        content = _download_file(drive_service, f["id"], f["mimeType"])
        blob = bucket.blob(blob_name)
        blob.upload_from_file(content, content_type="text/plain")
        synced += 1

    # Remove GCS files that no longer exist in Drive
    for blob_name in gcs_modified:
        if blob_name.startswith("docs/") and blob_name not in drive_blob_names:
            bucket.blob(blob_name).delete()
            deleted += 1

    # Trigger Discovery Engine re-import
    import_status = _trigger_reimport()

    return {
        "status": "sync_complete",
        "files_synced": synced,
        "files_skipped": skipped,
        "files_deleted": deleted,
        "total_drive_files": len(drive_files),
        "reimport": import_status,
    }, 200


def _trigger_reimport():
    """Trigger a re-import of documents in Vertex AI Search."""
    project_id = os.environ.get("GCP_PROJECT_ID", "ask-serc")
    data_store_id = os.environ.get("VERTEX_SEARCH_DATA_STORE_ID", "")
    location = os.environ.get("VERTEX_SEARCH_LOCATION", "global")

    if not data_store_id:
        return "skipped — no data store ID configured"

    parent = (
        f"projects/{project_id}"
        f"/locations/{location}"
        f"/dataStores/{data_store_id}"
        f"/branches/default_branch"
    )

    client = discoveryengine.DocumentServiceClient()
    operation = client.import_documents(
        request=discoveryengine.ImportDocumentsRequest(
            parent=parent,
            gcs_source=discoveryengine.GcsSource(
                input_uris=[f"gs://{GCS_BUCKET}/docs/*"],
            ),
            reconciliation_mode=discoveryengine.ImportDocumentsRequest.ReconciliationMode.FULL,
        )
    )

    return f"import_started: {operation.operation.name}"
