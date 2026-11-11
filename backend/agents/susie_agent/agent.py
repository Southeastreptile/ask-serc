"""Susie the Box Turtle — ADK agent with dual search tools.

- Vertex AI Search: SERC knowledge base (medical, rehab, husbandry, protocols)
- Google Search: general species info, natural history, identification
"""

import os

from google.adk.agents import Agent
from google.adk.tools import VertexAiSearchTool, google_search

from agents.susie_agent.prompt import SYSTEM_PROMPT

DATASTORE_ID = os.environ.get(
    "DATASTORE_ID",
    "projects/ask-serc/locations/global/collections/default_collection"
    "/dataStores/serc-kb",
)

serc_search = VertexAiSearchTool(data_store_id=DATASTORE_ID)

root_agent = Agent(
    model=os.environ.get("GEMINI_MODEL", "gemini-3.8-flash"),
    name="susie_agent",
    description=(
        "Susie the Eastern Box Turtle — a friendly SERC ambassador who answers "
        "questions about reptile and amphibian care, rehabilitation, and conservation "
        "using SERC's knowledge base and general web knowledge."
    ),
    instruction=SYSTEM_PROMPT,
    tools=[serc_search, google_search],
)
