"""Sync Google Drive files to GCS and index into Discovery Engine.

Flow:
1. List files in Google Drive folder
2. Download new/updated files to GCS
3. Register each file in Discovery Engine via GCS URI
   (Discovery Engine parses PDFs, DOCX, etc. natively)
4. Clean up deleted files
"""

import hashlib
import io
import json
import os
import re
import logging
import urllib.request

import functions_framework
from google.cloud import storage
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload
from google.auth import default
import google.auth.transport.requests

logger = logging.getLogger(__name__)

def _require_env(name):
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"{name} must be set on the sync function")
    return value


# Each rescue's deployment sets these; nothing rescue-specific is hardcoded.
DRIVE_FOLDER_ID = _require_env("DRIVE_FOLDER_ID")
GCS_BUCKET = _require_env("GCS_BUCKET")
GCP_PROJECT_ID = _require_env("GCP_PROJECT_ID")
DATA_STORE_ID = _require_env("VERTEX_SEARCH_DATA_STORE_ID")
DATA_STORE_LOCATION = os.environ.get("VERTEX_SEARCH_LOCATION", "global")

GOOGLE_DOC_TYPES = {
    "application/vnd.google-apps.document": "text/plain",
    "application/vnd.google-apps.spreadsheet": "text/csv",
    "application/vnd.google-apps.presentation": "text/plain",
}

# File types Discovery Engine can parse natively
INDEXABLE_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text/plain",
    "text/markdown",
    "text/csv",
    "text/html",
}

SKIP_TYPES = {
    "image/png",
    "image/jpeg",
    "image/gif",
    "image/webp",
    "video/mp4",
    "application/vnd.google-apps.folder",
}

# Map file extensions to MIME types for Discovery Engine
MIME_MAP = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".md": "text/plain",
    ".csv": "text/csv",
    ".html": "text/html",
}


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
                # Also works when the rescue keeps documents in a shared drive.
                supportsAllDrives=True,
                includeItemsFromAllDrives=True,
            )
            .execute()
        )
        for f in resp.get("files", []):
            if f["mimeType"] == "application/vnd.google-apps.folder":
                files.extend(_list_drive_files(service, f["id"]))
            else:
                files.append(f)
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return files


def _download_file(service, file_id, mime_type):
    """Download a file from Google Drive. Exports Google Docs as plain text."""
    buf = io.BytesIO()
    if mime_type in GOOGLE_DOC_TYPES:
        request = service.files().export_media(
            fileId=file_id, mimeType=GOOGLE_DOC_TYPES[mime_type]
        )
    else:
        request = service.files().get_media(fileId=file_id, supportsAllDrives=True)
    downloader = MediaIoBaseDownload(buf, request)
    done = False
    while not done:
        _, done = downloader.next_chunk()
    buf.seek(0)
    return buf


def _drive_doc_id(file_id):
    """Search-index ID for a Drive file. Based on Drive's unique file ID, so two files
    with the same name never collide."""
    return "d" + hashlib.sha256(file_id.encode()).hexdigest()[:40]


def _blob_name(file_id, name):
    """Where the copy is stored. The file name stays at the end so its extension
    (which decides how it is read) is kept."""
    return f"docs/{file_id}/{name}"


def _doc_id_for_blob(blob_name):
    """Search-index ID for a stored copy, for both the current and the old layout."""
    rest = blob_name.removeprefix("docs/")
    file_id, sep, _ = rest.partition("/")
    if sep:
        return _drive_doc_id(file_id)
    return _make_doc_id(rest)  # old layout: docs/<name>


def _make_doc_id(filename):
    """Old-layout document ID from a filename. Only used to clean up old copies."""
    doc_id = re.sub(r"[^a-zA-Z0-9-]", "-", filename.rsplit(".", 1)[0])
    doc_id = re.sub(r"-+", "-", doc_id).strip("-").lower()
    return doc_id[:63]


def _get_mime_type(filename, original_mime):
    """Determine the MIME type for Discovery Engine indexing."""
    ext = os.path.splitext(filename)[1].lower()
    return MIME_MAP.get(ext, original_mime)


def _index_document(doc_id, title, gcs_uri, mime_type, credentials):
    """Register a document in Discovery Engine, pointing to its GCS URI.

    Discovery Engine parses the raw file (PDF, DOCX, etc.) natively.
    """
    auth_req = google.auth.transport.requests.Request()
    credentials.refresh(auth_req)
    token = credentials.token

    payload = json.dumps({
        "id": doc_id,
        "jsonData": json.dumps({"title": title}),
        "content": {
            "uri": gcs_uri,
            "mimeType": mime_type,
        },
    })

    base_url = (
        f"https://discoveryengine.googleapis.com/v1/projects/{GCP_PROJECT_ID}"
        f"/locations/{DATA_STORE_LOCATION}/collections/default_collection"
        f"/dataStores/{DATA_STORE_ID}/branches/default_branch"
        f"/documents"
    )

    # Try PATCH first (update existing doc)
    patch_url = f"{base_url}/{doc_id}"
    req = urllib.request.Request(patch_url, data=payload.encode(), method="PATCH")
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Content-Type", "application/json")
    req.add_header("x-goog-user-project", GCP_PROJECT_ID)

    try:
        urllib.request.urlopen(req)
        return True
    except urllib.error.HTTPError as e:
        error_body = e.read().decode()
        if e.code == 404:
            # Doc doesn't exist — create it
            create_url = f"{base_url}?documentId={doc_id}"
            req2 = urllib.request.Request(
                create_url, data=payload.encode(), method="POST"
            )
            req2.add_header("Authorization", f"Bearer {token}")
            req2.add_header("Content-Type", "application/json")
            req2.add_header("x-goog-user-project", GCP_PROJECT_ID)
            try:
                urllib.request.urlopen(req2)
                return True
            except urllib.error.HTTPError as e2:
                logger.warning(
                    f"Index create failed for {doc_id}: {e2.read().decode()[:200]}"
                )
                return False
        logger.warning(f"Index update failed for {doc_id}: {error_body[:200]}")
        return False


def _delete_document(doc_id, credentials):
    """Delete a document from Discovery Engine."""
    auth_req = google.auth.transport.requests.Request()
    credentials.refresh(auth_req)
    token = credentials.token

    url = (
        f"https://discoveryengine.googleapis.com/v1/projects/{GCP_PROJECT_ID}"
        f"/locations/{DATA_STORE_LOCATION}/collections/default_collection"
        f"/dataStores/{DATA_STORE_ID}/branches/default_branch"
        f"/documents/{doc_id}"
    )
    req = urllib.request.Request(url, method="DELETE")
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("x-goog-user-project", GCP_PROJECT_ID)
    try:
        urllib.request.urlopen(req)
        return True
    except urllib.error.HTTPError:
        return False


@functions_framework.http
def sync_drive_to_gcs(request):
    """Sync Google Drive files to GCS and register in Discovery Engine."""
    force = request.args.get("force", "").lower() == "true"

    # GCP credentials for Cloud Storage and Discovery Engine
    gcp_credentials, _ = default(scopes=["https://www.googleapis.com/auth/cloud-platform"])

    # Drive: the function's own identity, read-only. The rescue shares its folder with
    # that account as a Viewer, so it can read that folder and nothing else.
    drive_credentials, _ = default(scopes=["https://www.googleapis.com/auth/drive.readonly"])

    drive_service = build("drive", "v3", credentials=drive_credentials)
    storage_client = storage.Client(credentials=gcp_credentials)
    bucket = storage_client.bucket(GCS_BUCKET)

    drive_files = _list_drive_files(drive_service, DRIVE_FOLDER_ID)
    gcs_modified = {blob.name: blob.updated for blob in bucket.list_blobs()}

    synced = 0
    skipped = 0
    indexed = 0
    failed = 0
    deleted = 0
    drive_blob_names = set()

    for f in drive_files:
        mime_type = f["mimeType"]
        name = f["name"]

        if mime_type in SKIP_TYPES:
            continue

        # Export Google Docs as plain text
        if mime_type in GOOGLE_DOC_TYPES and not name.lower().endswith(
            (".txt", ".csv")
        ):
            name = f"{name}.txt"

        blob_name = _blob_name(f["id"], name)
        doc_id = _drive_doc_id(f["id"])
        drive_blob_names.add(blob_name)

        # Check if file needs updating
        drive_modified = f["modifiedTime"]
        if not force and blob_name in gcs_modified:
            gcs_time = gcs_modified[blob_name].isoformat()
            if drive_modified <= gcs_time:
                skipped += 1
                continue

        # Download and upload to GCS
        try:
            file_bytes = _download_file(drive_service, f["id"], mime_type)
        except Exception as e:
            logger.warning(f"Download failed for {name}: {e}")
            failed += 1
            continue

        blob = bucket.blob(blob_name)
        blob.upload_from_file(file_bytes)
        synced += 1

        # Register in Discovery Engine (pointing to GCS URI — no text extraction)
        gcs_uri = f"gs://{GCS_BUCKET}/{blob_name}"
        index_mime = _get_mime_type(name, mime_type)
        title = name.rsplit(".", 1)[0]

        if _index_document(doc_id, title, gcs_uri, index_mime, gcp_credentials):
            indexed += 1
        else:
            failed += 1

    # Clean up files removed from Drive
    for blob_name in gcs_modified:
        if blob_name.startswith("docs/") and blob_name not in drive_blob_names:
            bucket.blob(blob_name).delete()
            _delete_document(_doc_id_for_blob(blob_name), gcp_credentials)
            deleted += 1

    return {
        "status": "sync_complete",
        "total_drive_files": len(drive_files),
        "files_synced": synced,
        "files_skipped": skipped,
        "documents_indexed": indexed,
        "failed": failed,
        "deleted": deleted,
    }, 200
