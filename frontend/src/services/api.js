import axios from "axios";

const APP_NAME = "susie_agent";

const api = axios.create({
  baseURL: process.env.REACT_APP_API_BASE_URL || "http://localhost:8000",
  timeout: 60000,
});

// Phrases Susie uses when she can't answer
const NO_ANSWER_PHRASES = [
  "i don't have that information",
  "don't have that information in my shell",
  "i'll let the serc team know",
  "i'm really just an expert on scaly",
  "you might want to check with a different source",
  "i don't have enough information",
  "my notes don't cover",
];

function wasAnswered(text) {
  const lower = text.toLowerCase();
  return !NO_ANSWER_PHRASES.some((phrase) => lower.includes(phrase));
}

/**
 * Create an ADK session for a user.
 * Returns the ADK session id.
 */
export async function createSession(userId) {
  const { data } = await api.post(
    `/apps/${APP_NAME}/users/${userId}/sessions`,
    { state: {} }
  );
  return data.id;
}

/**
 * Send a message to Susie via ADK /run endpoint.
 * Returns { response, gapId, wasAnswered }.
 */
export async function sendMessage(userId, sessionId, message) {
  const { data: events } = await api.post("/run", {
    app_name: APP_NAME,
    user_id: userId,
    session_id: sessionId,
    new_message: {
      role: "user",
      parts: [{ text: message }],
    },
  });

  // Find the final text response from the agent events
  let responseText = "";
  for (const event of events) {
    const parts = event?.content?.parts;
    if (parts) {
      const textParts = parts.filter((p) => p.text).map((p) => p.text);
      if (textParts.length > 0) {
        responseText = textParts.join("");
      }
    }
  }

  if (!responseText) {
    responseText =
      "Oh my shell, something went wrong on my end! Please try asking again in a moment.";
  }

  const answered = wasAnswered(responseText);

  // Log the knowledge gap in the background
  let gapId = null;
  try {
    const { data: gapData } = await api.post("/api/track-gap", {
      session_id: sessionId,
      question: message,
      response: responseText,
      was_answered: answered,
    });
    gapId = gapData.gap_id;
  } catch (err) {
    console.warn("Gap tracking failed:", err);
  }

  return { response: responseText, gapId, wasAnswered: answered };
}

export async function submitFeedback(messageId, feedback, notes = null) {
  const { data } = await api.post("/api/feedback", {
    message_id: messageId,
    feedback,
    notes,
  });
  return data;
}

export async function getGaps({
  reviewed,
  flagged,
  wasAnswered,
  limit = 50,
  offset = 0,
} = {}) {
  const params = { limit, offset };
  if (reviewed !== undefined) params.reviewed = reviewed;
  if (flagged !== undefined) params.flagged = flagged;
  if (wasAnswered !== undefined) params.was_answered = wasAnswered;
  const { data } = await api.get("/api/gaps", { params });
  return data;
}

export async function updateGap(gapId, updates) {
  const { data } = await api.patch(`/api/gaps/${gapId}`, updates);
  return data;
}
