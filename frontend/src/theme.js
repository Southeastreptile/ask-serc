import { createTheme } from "@mui/material/styles";
import tenant from "./tenant";

const t = tenant.theme;
const heading = { fontFamily: t.heading_font, fontWeight: 300 };

const theme = createTheme({
  palette: {
    background: {
      default: t.background,
      paper: t.surface,
    },
    text: {
      primary: t.text,
      secondary: t.text_secondary,
      disabled: t.text_disabled,
    },
    divider: t.divider,
    primary: {
      main: t.text,
      contrastText: t.background,
    },
    secondary: {
      main: t.accent,
    },
  },
  typography: {
    fontFamily: t.body_font,
    h1: heading,
    h2: heading,
    h3: heading,
    h4: heading,
    h5: heading,
    h6: heading,
    fontSize: 15,
  },
  shape: {
    borderRadius: 2,
  },
  components: {
    MuiButton: {
      styleOverrides: {
        root: {
          borderRadius: 999,
          textTransform: "none",
          fontFamily: t.body_font,
          fontSize: 13,
          letterSpacing: "0.04em",
          padding: "10px 28px",
        },
      },
    },
  },
});

export default theme;
