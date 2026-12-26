import { useState } from "react";
import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import Avatar from "@mui/material/Avatar";
import IconButton from "@mui/material/IconButton";
import Tooltip from "@mui/material/Tooltip";
import ContentCopyIcon from "@mui/icons-material/ContentCopy";
import CheckIcon from "@mui/icons-material/Check";
import ReactMarkdown from "react-markdown";
import FeedbackButtons from "./FeedbackButtons";
import tenant, { AVATAR_URL } from "../tenant";

export default function MessageBubble({ message }) {
  const isUser = message.role === "user";
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    navigator.clipboard.writeText(message.content).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    });
  };

  return (
    <Box
      sx={{
        display: "flex",
        flexDirection: isUser ? "row-reverse" : "row",
        gap: 1.5,
        mb: 2,
      }}
    >
      {!isUser && (
        <Avatar
          src={AVATAR_URL}
          alt={tenant.ambassador.name}
          sx={{ width: 72, height: 72, bgcolor: "secondary.main", fontSize: 18, flexShrink: 0 }}
        >
          {tenant.ambassador.emoji}
        </Avatar>
      )}
      <Box sx={{ maxWidth: "75%" }}>
        <Box
          sx={{
            bgcolor: isUser ? "primary.main" : "background.paper",
            color: isUser ? "primary.contrastText" : "text.primary",
            border: isUser ? "none" : 1,
            borderColor: "divider",
            borderRadius: isUser ? "12px 12px 2px 12px" : "12px 12px 12px 2px",
            px: 2,
            py: 1.5,
            "& p": { margin: 0, lineHeight: 1.7, fontSize: 18 },
            "& p + p": { mt: 1 },
          }}
        >
          {isUser ? (
            <Typography variant="body1" sx={{ fontSize: 18 }}>{message.content}</Typography>
          ) : (
            <ReactMarkdown>{message.content}</ReactMarkdown>
          )}
        </Box>
        {!isUser && message.sources?.length > 0 && (
          <Box sx={{ mt: 0.75, px: 1, display: "flex", flexWrap: "wrap", gap: 0.5, alignItems: "center" }}>
            <Typography variant="caption" color="text.disabled" sx={{ fontSize: 11, mr: 0.25 }}>
              Source:
            </Typography>
            {message.sources.map((s, i) => (
              s.uri ? (
                <Box
                  key={i}
                  component="a"
                  href={s.uri}
                  target="_blank"
                  rel="noopener noreferrer"
                  sx={{
                    fontSize: 11,
                    color: "text.secondary",
                    textDecoration: "underline",
                  }}
                >
                  {s.title}
                </Box>
              ) : (
                <Typography key={i} variant="caption" color="text.secondary" sx={{ fontSize: 11 }}>
                  {s.title}
                </Typography>
              )
            ))}
          </Box>
        )}
        {!isUser && (
          <Box sx={{ display: "flex", alignItems: "center", gap: 0.5, mt: 0.25 }}>
            <Tooltip title={copied ? "Copied!" : "Copy response"} placement="bottom">
              <IconButton
                onClick={handleCopy}
                size="small"
                sx={{
                  color: copied ? "success.main" : "text.disabled",
                  p: 0.5,
                  "&:hover": { color: "text.secondary" },
                }}
              >
                {copied ? (
                  <CheckIcon sx={{ fontSize: 15 }} />
                ) : (
                  <ContentCopyIcon sx={{ fontSize: 15 }} />
                )}
              </IconButton>
            </Tooltip>
            {message.messageId && <FeedbackButtons messageId={message.messageId} />}
          </Box>
        )}
      </Box>
    </Box>
  );
}
