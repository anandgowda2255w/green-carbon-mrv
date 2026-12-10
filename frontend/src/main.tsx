import React from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import "@fontsource-variable/noto-sans-jp";
import "./i18n";
import "./style.css";
import Root from "./SignIn";
createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <QueryClientProvider client={new QueryClient()}>
      <Root />
    </QueryClientProvider>
  </React.StrictMode>,
);
