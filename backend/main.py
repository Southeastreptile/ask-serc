"""Ask — custom agentic loop using google-genai directly (no ADK).

Rescue-specific names, wording and persona come from tenants/<TENANT>/ (see tenant.py).

Implements the same API shape as the previous ADK-based backend:
  POST /apps/{app_name}/users/{user_id}/sessions   → create session
  POST /run                                         → run agent turn
  POST /api/track-gap                               → log knowledge gap
  POST /api/feedback                                → thumbs up/down
  GET  /api/gaps                                    → admin gap list
  PATCH /api/gaps/{gap_id}                          → mark gap reviewed
"""

import asyncio
import time
import html
import json
import logging
import os
import re
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Literal

from dotenv import load_dotenv

load_dotenv()

# --- Bootstrap credentials before any Google SDK imports -------------------

_sa_json = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON")
if _sa_json and not os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"):
    _tmp = tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False)
    _tmp.write(_sa_json)
    _tmp.close()
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = _tmp.name

def _require_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"{name} must be set (see backend/.env.example)")
    return value


GCP_PROJECT_ID = _require_env("GCP_PROJECT_ID")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
LOCATION = os.environ.get("GOOGLE_CLOUD_LOCATION", "global")

os.environ.setdefault("GOOGLE_GENAI_USE_VERTEXAI", "TRUE")
os.environ.setdefault("GOOGLE_CLOUD_PROJECT", GCP_PROJECT_ID)
os.environ.setdefault("GOOGLE_CLOUD_LOCATION", LOCATION)

# --- Now safe to import Google / FastAPI -----------------------------------

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from google import genai
from google.genai import types
from google.cloud import firestore
from google.oauth2 import service_account
from pydantic import BaseModel

from auth import User, require_admin, require_user
from formatting import plain_math
from usage import try_count_question
from tenant import build_system_prompt, load_tenant

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)

# --- Rescue settings -------------------------------------------------------

TENANT = load_tenant()
ORG_SHORT = TENANT["organization"]["short_name"]
SYSTEM_PROMPT = build_system_prompt(TENANT)
logger.info(f"Tenant: {ORG_SHORT}")

# --- Vertex AI Search config -----------------------------------------------

_raw_ds = _require_env("DATASTORE_ID")
# DATASTORE_ID may be a full resource path or just the short ID
DATA_STORE_SHORT_ID = _raw_ds.split("/")[-1] if "/" in _raw_ds else _raw_ds
DATA_STORE_LOCATION = "global"

# --- Clients ---------------------------------------------------------------

# Gemini sometimes answers 429 (Google's shared capacity is busy) or stalls. Without
# limits a single call can retry for minutes, past the browser's patience. Cap each
# call and retry briefly; /run turns a final failure into a friendly reply.
_genai_client = genai.Client(
    vertexai=True,
    project=GCP_PROJECT_ID,
    location=LOCATION,
    http_options=types.HttpOptions(
        timeout=30_000,  # milliseconds per call
        retry_options=types.HttpRetryOptions(
            attempts=2,
            initial_delay=2.0,
            max_delay=8.0,
            http_status_codes=[408, 429, 500, 502, 503, 504],
        ),
    ),
)

_origins = [
    o.strip()
    for o in os.environ.get("FRONTEND_ORIGIN", "http://localhost:3000").split(",")
    if o.strip()
]

# The auto-generated docs routes have no auth dependency, so they are turned off.
app = FastAPI(title=f"{TENANT['app_title']} API", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["Content-Type"],
)

_db: firestore.Client | None = None

# Firestore deletes documents once expire_at passes (TTL policies on each collection).
SESSION_RETENTION = timedelta(days=30)   # counted from the last message
GAP_RETENTION = timedelta(days=365)


def _get_db() -> firestore.Client:
    global _db
    if _db is None:
        creds = None
        if _sa_json:
            info = json.loads(_sa_json)
            creds = service_account.Credentials.from_service_account_info(info)
        _db = firestore.Client(project=GCP_PROJECT_ID, credentials=creds)
    return _db


# --- Tool: knowledge base search --------------------------------------

def _get_gcp_token() -> str:
    """Get a short-lived GCP access token using Application Default Credentials."""
    import google.auth
    import google.auth.transport.requests
    creds, _ = google.auth.default(
        scopes=["https://www.googleapis.com/auth/cloud-platform"]
    )
    creds.refresh(google.auth.transport.requests.Request())
    return creds.token


FULL_TEXT_EXTENSIONS = (".txt", ".md")
MAX_FULL_DOCS = 3
MAX_DOC_CHARS = 30000
MAX_PASSAGES = 10


def _clean_snippet(snippet: str) -> str:
    return html.unescape(re.sub(r"</?b>", "", snippet))


def _read_gcs_text(gs_uri: str, token: str) -> str | None:
    """Download a text file from GCS; returns None on failure."""
    bucket, _, name = gs_uri.removeprefix("gs://").partition("/")
    url = (
        f"https://storage.googleapis.com/storage/v1/b/{bucket}/o/"
        f"{urllib.parse.quote(name, safe='')}?alt=media"
    )
    req = urllib.request.Request(url)
    req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.read().decode("utf-8", errors="replace")[:MAX_DOC_CHARS]
    except Exception as exc:
        logger.warning(f"Could not read {gs_uri}: {exc}")
        return None


def _discovery_search(token: str, body: dict) -> dict:
    url = (
        f"https://discoveryengine.googleapis.com/v1alpha/projects/{GCP_PROJECT_ID}"
        f"/locations/{DATA_STORE_LOCATION}/collections/default_collection"
        f"/dataStores/{DATA_STORE_SHORT_ID}/servingConfigs/default_search:search"
    )
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST")
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Content-Type", "application/json")
    req.add_header("x-goog-user-project", GCP_PROJECT_ID)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as http_err:
        detail = http_err.read().decode("utf-8", errors="replace")
        logger.error(f"Discovery Engine HTTP {http_err.code}: {detail}")
        raise


def _document_results(data: dict, token: str) -> list[dict]:
    """Document-mode hits. Top text files (SOPs) are read in full from GCS,
    because standard-edition snippets are cut short, often right before the dose."""
    results = []
    full_docs_read = 0
    for item in data.get("results", []):
        doc = item.get("document", {})
        derived = doc.get("derivedStructData", {})
        link = derived.get("link", "")
        title = (
            doc.get("structData", {}).get("title")
            or derived.get("title")
            or doc.get("id", "")
        )
        snippets = [
            _clean_snippet(s["snippet"])
            for s in derived.get("snippets", [])
            if s.get("snippet")
        ]
        content = None
        if full_docs_read < MAX_FULL_DOCS and link.lower().endswith(FULL_TEXT_EXTENSIONS):
            content = _read_gcs_text(link, token)
            if content:
                full_docs_read += 1
        if content or snippets:
            results.append({
                "doc_id": doc.get("id"),
                "title": title,
                "content": content or " ... ".join(snippets[:2]),
                "full_document": bool(content),
                "uri": link,
            })
    return results


def _passage_results(data: dict, skip_doc_ids: set) -> list[dict]:
    """Chunk-mode hits from any file type (PDF, DOCX, PPTX, ...), merged per document."""
    docs: dict[str, dict] = {}
    for item in data.get("results", []):
        chunk = item.get("chunk", {})
        doc_id = chunk.get("name", "").split("/documents/")[-1].split("/chunks")[0]
        if not doc_id or doc_id in skip_doc_ids:
            continue
        entry = docs.setdefault(doc_id, {
            "title": chunk.get("documentMetadata", {}).get("structData", {}).get("title") or doc_id,
            "chunks": {},
        })
        meta = chunk.get("chunkMetadata", {})
        for c in meta.get("previousChunks", []) + [chunk] + meta.get("nextChunks", []):
            if c.get("content"):
                entry["chunks"].setdefault(c.get("id") or c["content"][:50], c["content"])

    def _order(key: str):
        return (0, int(key)) if key.isdigit() else (1, key)

    return [
        {
            "doc_id": doc_id,
            "title": entry["title"],
            "content": "\n...\n".join(entry["chunks"][k] for k in sorted(entry["chunks"], key=_order)),
            "full_document": False,
            "uri": "",
        }
        for doc_id, entry in docs.items()
    ]


def search_knowledge_base(query: str) -> dict:
    """Search the rescue's Vertex AI Search data store for relevant documents."""
    try:
        token = _get_gcp_token()
        doc_body = {
            "query": query,
            "pageSize": 5,
            "contentSearchSpec": {"snippetSpec": {"returnSnippet": True, "maxSnippetCount": 3}},
        }
        chunk_body = {
            "query": query,
            "pageSize": MAX_PASSAGES,
            "contentSearchSpec": {
                "searchResultMode": "CHUNKS",
                "chunkSpec": {"numPreviousChunks": 1, "numNextChunks": 1},
            },
        }
        with ThreadPoolExecutor(max_workers=2) as pool:
            doc_future = pool.submit(_discovery_search, token, doc_body)
            chunk_future = pool.submit(_discovery_search, token, chunk_body)
            doc_data = doc_future.result()
            try:
                chunk_data = chunk_future.result()
            except Exception as exc:
                logger.warning(f"Passage search failed, using documents only: {exc}")
                chunk_data = {}

        doc_results = _document_results(doc_data, token)
        full_ids = {r["doc_id"] for r in doc_results if r["full_document"]}
        full_titles = {r["title"] for r in doc_results if r["full_document"]}
        passages = [
            p for p in _passage_results(chunk_data, full_ids)
            if p["title"] not in full_titles
        ]
        passage_ids = {p["doc_id"] for p in passages}
        snippet_only = [
            r for r in doc_results
            if not r["full_document"]
            and r["doc_id"] not in passage_ids
            and r["title"] not in full_titles
        ]
        results = [r for r in doc_results if r["full_document"]] + passages + snippet_only
        for r in results:
            r.pop("doc_id")

        if not results:
            logger.info(f"KB search: no results for '{query}'")
            return {"found": False, "message": f"No relevant {ORG_SHORT} documents found."}

        logger.info(f"KB search: {len(results)} results for '{query}'")
        return {"found": True, "results": results}

    except Exception as exc:
        logger.error(f"KB search error: {exc}")
        return {"found": False, "error": str(exc)}


# --- Tool definitions for Gemini -------------------------------------------

_KB_SEARCH_DECL = types.FunctionDeclaration(
    name="search_knowledge_base",
    description=(
        f"Search {ORG_SHORT}'s knowledge base for wildlife rehabilitation protocols, "
        "medical care, medications, wound care, husbandry, diet, species care sheets, "
        f"and {ORG_SHORT}-specific policies and procedures. "
        f"Use this for any medical, care, protocol, or {ORG_SHORT}-specific question."
    ),
    parameters=types.Schema(
        type=types.Type.OBJECT,
        properties={
            "query": types.Schema(
                type=types.Type.STRING,
                description=f"Search query to find relevant {ORG_SHORT} documents",
            )
        },
        required=["query"],
    ),
)

TOOLS = [
    types.Tool(function_declarations=[_KB_SEARCH_DECL]),
    types.Tool(google_search=types.GoogleSearch()),
]

TOOL_FUNCTIONS = {
    "search_knowledge_base": search_knowledge_base,
}


# --- Agentic loop ----------------------------------------------------------

def _history_to_contents(history: list[dict]) -> list[types.Content]:
    """Convert stored history dicts to genai Content objects."""
    contents = []
    for msg in history:
        contents.append(
            types.Content(
                role=msg["role"],
                parts=[types.Part(text=msg["text"])],
            )
        )
    return contents


def _run_loop(history: list[dict], user_message: str) -> tuple[str, list[dict], list]:
    """
    Run the agentic loop synchronously.

    Returns:
        response_text   — final text answer from the model
        updated_history — history list with the new exchange appended
        grounding_chunks — list of source dicts for the frontend
    """
    contents = _history_to_contents(history)
    contents.append(
        types.Content(role="user", parts=[types.Part(text=user_message)])
    )

    grounding_chunks: list[dict] = []
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        tools=TOOLS,
        thinking_config=types.ThinkingConfig(
            thinking_level=os.environ.get("GEMINI_THINKING_LEVEL", "LOW")
        ),
    )

    # Stay well inside the browser's 2-minute wait, even across several tool calls.
    deadline = time.monotonic() + 90
    for iteration in range(10):
        if time.monotonic() > deadline:
            raise TimeoutError("agent loop took longer than 90 seconds")
        response = _genai_client.models.generate_content(
            model=GEMINI_MODEL,
            contents=contents,
            config=config,
        )

        candidate = response.candidates[0]

        # Collect Google Search grounding metadata
        gm = getattr(candidate, "grounding_metadata", None)
        if gm:
            for chunk in getattr(gm, "grounding_chunks", []):
                web = getattr(chunk, "web", None)
                if web and getattr(web, "title", None):
                    grounding_chunks.append(
                        {"web": {"title": web.title, "uri": web.uri or ""}}
                    )

        # Check for function calls in the response
        function_calls = [
            part.function_call
            for part in candidate.content.parts
            if getattr(part, "function_call", None)
        ]

        if not function_calls:
            # Final text response — done
            text = plain_math("".join(
                part.text
                for part in candidate.content.parts
                if getattr(part, "text", None)
            ))
            updated_history = history + [
                {"role": "user", "text": user_message},
                {"role": "model", "text": text},
            ]
            return text, updated_history, grounding_chunks

        # Execute function calls and feed results back
        contents.append(candidate.content)
        function_response_parts = []

        for fc in function_calls:
            func = TOOL_FUNCTIONS.get(fc.name)
            if not func:
                logger.warning(f"Unknown function called: {fc.name}")
                continue

            args = dict(fc.args) if fc.args else {}
            result = func(**args)

            # Add knowledge base results to grounding_chunks for the frontend
            if fc.name == "search_knowledge_base" and result.get("found"):
                for r in result.get("results", []):
                    grounding_chunks.append({
                        "retrieved_context": {
                            "title": r["title"],
                            "uri": r.get("uri", ""),
                        }
                    })

            function_response_parts.append(
                types.Part(
                    function_response=types.FunctionResponse(
                        name=fc.name,
                        response=result,
                    )
                )
            )

        # After several tool calls, nudge the model to stop searching and answer
        if iteration >= 3:
            function_response_parts.append(
                types.Part(text=(
                    "You have now searched the knowledge base multiple times. "
                    "Please synthesize an answer from the information you have gathered so far. "
                    "Do not make any more search calls."
                ))
            )
        contents.append(types.Content(role="user", parts=function_response_parts))

    # Fallback if loop maxes out
    fallback = TENANT["assistant"]["loop_fallback"]
    return fallback, history + [
        {"role": "user", "text": user_message},
        {"role": "model", "text": fallback},
    ], grounding_chunks


# --- API endpoints ---------------------------------------------------------


class _SessionBody(BaseModel):
    state: dict | None = None


# app_name is ignored; any value works, so old and new frontends both reach this.
@app.post("/apps/{app_name}/users/{user_id}/sessions")
async def create_session(
    app_name: str,
    user_id: str,
    body: _SessionBody | None = None,
    user: User = Depends(require_user),
):
    """Create a new conversation session backed by Firestore."""
    session_id = str(uuid.uuid4())
    _get_db().collection("sessions").document(session_id).set({
        "user_id": user_id,
        "user_email": user.email,
        "created_at": datetime.now(timezone.utc),
        "history": [],
        "expire_at": datetime.now(timezone.utc) + SESSION_RETENTION,
    })
    logger.info(f"New session created: {session_id}")
    return {"id": session_id}


class _RunBody(BaseModel):
    app_name: str
    user_id: str
    session_id: str
    new_message: dict


@app.post("/run")
async def run(body: _RunBody, user: User = Depends(require_user)):
    """Run one agent turn. Returns a list of events (ADK-compatible shape)."""
    # Extract user text from the message parts
    user_text = "".join(
        p.get("text", "") if isinstance(p, dict) else getattr(p, "text", "")
        for p in body.new_message.get("parts", [])
    ).strip()

    if not user_text:
        raise HTTPException(status_code=400, detail="No message text provided")

    # Load session history from Firestore
    db = _get_db()
    session_ref = db.collection("sessions").document(body.session_id)
    session_snap = session_ref.get()
    if not session_snap.exists:
        raise HTTPException(status_code=404, detail="Session not found")
    session_data = session_snap.to_dict()
    if session_data.get("user_email") != user.email:
        raise HTTPException(status_code=404, detail="Session not found")
    history: list[dict] = session_data.get("history", [])

    # Daily limit per person keeps costs bounded. Answer in character, don't save it.
    if not await asyncio.to_thread(try_count_question, db, user.email):
        logger.warning(f"Session {body.session_id}: daily question limit reached")
        return [{
            "content": {
                "role": "model",
                "parts": [{"text": TENANT["assistant"]["limit_reply"]}],
            },
        }]

    # Run the agentic loop in a thread (blocking I/O)
    try:
        response_text, updated_history, grounding_chunks = await asyncio.to_thread(
            _run_loop, history, user_text
        )
    except Exception as exc:
        # Usually Gemini busy (429) or timed out. Reply in character instead of a 500;
        # history is left unchanged so the question can simply be asked again.
        logger.error(f"Session {body.session_id}: model call failed: {exc}")
        return [{
            "content": {
                "role": "model",
                "parts": [{"text": TENANT["assistant"]["error_reply"]}],
            },
        }]

    # Persist updated history (cap at 20 turns to control Firestore doc size)
    session_ref.set({
        "history": updated_history[-20:],
        "expire_at": datetime.now(timezone.utc) + SESSION_RETENTION,
    }, merge=True)

    logger.info(
        f"Session {body.session_id}: response ready, "
        f"{len(grounding_chunks)} source(s)"
    )

    # Return in ADK-compatible event format
    event: dict = {
        "content": {
            "role": "model",
            "parts": [{"text": response_text}],
        },
    }
    if grounding_chunks:
        event["grounding_metadata"] = {"grounding_chunks": grounding_chunks}

    return [event]


# --- Gap tracking, feedback, admin (unchanged) -----------------------------


class TrackGapRequest(BaseModel):
    session_id: str
    question: str
    response: str
    was_answered: bool


class FeedbackRequest(BaseModel):
    message_id: str
    feedback: Literal["positive", "negative"]
    notes: str | None = None


class GapUpdateRequest(BaseModel):
    reviewed: bool | None = None
    volunteer_notes: str | None = None


@app.post("/api/track-gap")
async def track_gap(req: TrackGapRequest, user: User = Depends(require_user)) -> dict:
    gap_id = uuid.uuid4().hex
    _get_db().collection("knowledge_gaps").document(gap_id).set({
        "session_id": req.session_id,
        "user_email": user.email,
        "question": req.question,
        "timestamp": datetime.now(timezone.utc),
        "was_answered": req.was_answered,
        "bot_response": req.response,
        "sources": [],
        "user_feedback": None,
        "flagged": False,
        "volunteer_notes": None,
        "reviewed": False,
        "reviewed_by": None,
        "reviewed_at": None,
        "expire_at": datetime.now(timezone.utc) + GAP_RETENTION,
    })
    return {"gap_id": gap_id}


@app.post("/api/feedback")
async def feedback(req: FeedbackRequest, user: User = Depends(require_user)) -> dict:
    db = _get_db()
    ref = db.collection("knowledge_gaps").document(req.message_id)
    snap = ref.get()
    # Users may only give feedback on their own exchanges.
    if not snap.exists or snap.to_dict().get("user_email") != user.email:
        raise HTTPException(status_code=404, detail="Not found")
    update: dict = {"user_feedback": req.feedback}
    if req.feedback == "negative":
        update["flagged"] = True
    if req.notes:
        update["volunteer_notes"] = req.notes
    ref.update(update)
    return {"status": "ok"}


@app.get("/api/gaps")
async def list_gaps(
    reviewed: bool | None = None,
    flagged: bool | None = None,
    was_answered: bool | None = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
    admin: User = Depends(require_admin),
) -> list[dict]:
    db = _get_db()
    q = db.collection("knowledge_gaps").order_by(
        "timestamp", direction=firestore.Query.DESCENDING
    )
    if reviewed is not None:
        q = q.where(filter=firestore.FieldFilter("reviewed", "==", reviewed))
    if flagged is not None:
        q = q.where(filter=firestore.FieldFilter("flagged", "==", flagged))
    if was_answered is not None:
        q = q.where(filter=firestore.FieldFilter("was_answered", "==", was_answered))
    results = []
    for doc in q.offset(offset).limit(limit).stream():
        data = doc.to_dict()
        data["id"] = doc.id
        results.append(data)
    return results


@app.patch("/api/gaps/{gap_id}")
async def update_gap(
    gap_id: str,
    req: GapUpdateRequest,
    admin: User = Depends(require_admin),
) -> dict:
    updates = req.model_dump(exclude_none=True)
    if updates:
        if updates.get("reviewed"):
            updates["reviewed_at"] = datetime.now(timezone.utc)
            updates["reviewed_by"] = admin.email
        _get_db().collection("knowledge_gaps").document(gap_id).update(updates)
    return {"status": "ok"}


@app.get("/api/me")
async def me(user: User = Depends(require_user)) -> dict:
    return {"email": user.email, "is_admin": user.is_admin}


# --- Run -------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
