import React from "react";
import { createRoot } from "react-dom/client";
import "./monaco-workers";
import App from "./App";
import "./style.css";

createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
