import logging

import vertexai
from vertexai.generative_models import GenerativeModel, Part, Content

import config
from prompts.susie import SYSTEM_PROMPT

logger = logging.getLogger(__name__)

_model: GenerativeModel | None = None


def _get_model() -> GenerativeModel:
    global _model
    if _model is None:
        credentials = config.get_credentials()
        vertexai.init(
            project=config.GCP_PROJECT_ID,
            credentials=credentials,
        )
        _model = GenerativeModel(
            config.GEMINI_MODEL,
            system_instruction=SYSTEM_PROMPT,
        )
    return _model


def generate_response(
    query: str,
    context_chunks: list[str],
    conversation_history: list[dict],
) -> str:
    model = _get_model()

    context_block = "\n\n---\n\n".join(context_chunks) if context_chunks else "(No relevant documents found.)"

    history: list[Content] = []
    for msg in conversation_history:
        role = "user" if msg["role"] == "user" else "model"
        history.append(Content(role=role, parts=[Part.from_text(msg["content"])]))

    user_prompt = (
        f"Context documents:\n{context_block}\n\n"
        f"User question: {query}"
    )
    history.append(Content(role="user", parts=[Part.from_text(user_prompt)]))

    try:
        response = model.generate_content(
            history,
            generation_config={
                "temperature": 0.3,
                "max_output_tokens": 512,
            },
        )
        return response.text
    except Exception:
        logger.exception("Gemini generation failed")
        return (
            "Oh my shell, something went wrong on my end! "
            "Please try asking again in a moment."
        )
