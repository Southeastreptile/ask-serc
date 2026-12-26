import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import Chip from "@mui/material/Chip";
import Avatar from "@mui/material/Avatar";
import tenant, { AVATAR_URL } from "../tenant";

export default function WelcomeMessage({ onSuggestionClick }) {
  return (
    <Box sx={{ display: "flex", gap: 1.5, mb: 2 }}>
      <Avatar
        src={AVATAR_URL}
        alt={tenant.ambassador.name}
        sx={{ width: 120, height: 120, bgcolor: "secondary.main", fontSize: 20 }}
      >
        {tenant.ambassador.emoji}
      </Avatar>
      <Box>
        <Box
          sx={{
            bgcolor: "background.paper",
            border: 1,
            borderColor: "divider",
            borderRadius: "12px 12px 12px 2px",
            px: 2,
            py: 1.5,
            maxWidth: 480,
          }}
        >
          <Typography variant="body1" sx={{ fontSize: 18, lineHeight: 1.7 }}>
            {tenant.ui.welcome}
          </Typography>
        </Box>
        <Box sx={{ display: "flex", flexWrap: "wrap", gap: 1, mt: 1.5 }}>
          {tenant.ui.starters.map((q) => (
            <Chip
              key={q}
              label={q}
              variant="outlined"
              onClick={() => onSuggestionClick(q)}
              sx={{
                borderColor: "divider",
                color: "text.secondary",
                fontSize: 15,
                "&:hover": { bgcolor: "background.paper" },
              }}
            />
          ))}
        </Box>
      </Box>
    </Box>
  );
}
