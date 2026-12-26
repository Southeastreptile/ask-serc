import React from "react";
import ReactDOM from "react-dom/client";
import { ThemeProvider } from "@mui/material/styles";
import CssBaseline from "@mui/material/CssBaseline";
import App from "./App";
import theme from "./theme";
import tenant from "./tenant";

// Page title, colors and fonts come from the rescue's settings.
document.title = tenant.app_title;
document.querySelector('meta[name="description"]')?.setAttribute("content", tenant.ui.description);
document.querySelector('meta[name="theme-color"]')?.setAttribute("content", tenant.theme.background);
if (tenant.theme.fonts_url) {
  const fonts = document.createElement("link");
  fonts.rel = "stylesheet";
  fonts.href = tenant.theme.fonts_url;
  document.head.appendChild(fonts);
}

const root = ReactDOM.createRoot(document.getElementById("root"));
root.render(
  <React.StrictMode>
    <ThemeProvider theme={theme}>
      <CssBaseline />
      <App />
    </ThemeProvider>
  </React.StrictMode>
);
