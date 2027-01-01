import { useState, useEffect, lazy, Suspense } from "react";
import { BrowserRouter, Routes, Route, Link } from "react-router-dom";
import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import { v4 as uuidv4 } from "uuid";
import ChatWindow from "./components/ChatWindow";
import { createSession, getMe } from "./services/api";
import tenant, { LOGO_URL } from "./tenant";

// Admin UI is only downloaded for admins. The backend enforces this too.
const AdminView = lazy(() => import("./components/AdminView"));

function AdminRoute() {
  const [state, setState] = useState("loading");
  useEffect(() => {
    getMe()
      .then((me) => setState(me.is_admin ? "ok" : "denied"))
      .catch(() => setState("denied"));
  }, []);
  if (state === "loading") return null;
  if (state === "denied") {
    return (
      <Box sx={{ textAlign: "center", py: 8 }}>
        <Typography color="text.secondary">You don't have access to this page.</Typography>
      </Box>
    );
  }
  return (
    <Suspense fallback={null}>
      <AdminView />
    </Suspense>
  );
}

function Header() {
  return (
    <Box
      component="header"
      sx={{
        position: "sticky",
        top: 0,
        zIndex: 100,
        bgcolor: "background.default",
        borderBottom: 1,
        borderColor: "divider",
        boxShadow: "0 2px 8px rgba(0,0,0,0.06)",
      }}
    >
      <Box
        sx={{
          display: "flex",
          alignItems: "center",
          height: 80,
          px: 3,
          gap: 1.5,
          maxWidth: 1200,
          mx: "auto",
        }}
      >
        <Link to="/" style={{ display: "flex", alignItems: "center", gap: 12, textDecoration: "none" }}>
          <Box
            component="img"
            src={LOGO_URL}
            alt={tenant.organization.short_name}
            sx={{ width: 64, height: 64, borderRadius: "50%" }}
          />
          <Typography variant="h4" sx={{ color: "text.primary" }}>
            {tenant.ui.header_title}
          </Typography>
        </Link>
      </Box>
    </Box>
  );
}

function Footer() {
  return (
    <Box
      component="footer"
      sx={{
        bgcolor: "background.paper",
        borderTop: 1,
        borderColor: "divider",
        py: 2,
        px: 3,
        textAlign: "center",
      }}
    >
      <Typography variant="body2" color="text.disabled" sx={{ fontSize: 14 }}>
        {tenant.organization.name}
        {[
          { label: tenant.organization.website_label, url: tenant.organization.website },
          ...(tenant.ui.footer_links || []),
        ].map((link) => (
          <span key={link.url}>
            {" "}&middot;{" "}
            <Box
              component="a"
              href={link.url}
              target="_blank"
              rel="noopener noreferrer"
              sx={{ color: "text.secondary", textDecoration: "underline" }}
            >
              {link.label}
            </Box>
          </span>
        ))}
      </Typography>
      {tenant.ui.powered_by && (
        <Typography variant="body2" color="text.disabled" sx={{ fontSize: 12, mt: 0.5 }}>
          <Box
            component="a"
            href={tenant.ui.powered_by.url}
            target="_blank"
            rel="noopener noreferrer"
            sx={{ color: "text.disabled", textDecoration: "underline" }}
          >
            {tenant.ui.powered_by.label}
          </Box>
        </Typography>
      )}
    </Box>
  );
}

export default function App() {
  const [userId] = useState(() => uuidv4());
  const [sessionId, setSessionId] = useState(null);
  const [sessionReady, setSessionReady] = useState(false);

  useEffect(() => {
    let cancelled = false;
    createSession(userId)
      .then((id) => {
        if (!cancelled) {
          setSessionId(id);
          setSessionReady(true);
        }
      })
      .catch((err) => {
        console.error("Failed to create session:", err);
        // Fall back so the UI isn't stuck loading forever
        if (!cancelled) setSessionReady(true);
      });
    return () => { cancelled = true; };
  }, [userId]);

  return (
    <BrowserRouter>
      <Box
        sx={{
          display: "flex",
          flexDirection: "column",
          minHeight: "100vh",
          bgcolor: "background.default",
        }}
      >
        <Header />
        <Box sx={{ flex: 1, display: "flex", flexDirection: "column" }}>
          <Routes>
            <Route
              path="/"
              element={
                sessionReady ? (
                  <ChatWindow userId={userId} sessionId={sessionId} />
                ) : (
                  <Box sx={{ display: "flex", justifyContent: "center", py: 6 }}>
                    <Typography color="text.secondary">Loading...</Typography>
                  </Box>
                )
              }
            />
            <Route path="/admin" element={<AdminRoute />} />
          </Routes>
        </Box>
        <Footer />
      </Box>
    </BrowserRouter>
  );
}
