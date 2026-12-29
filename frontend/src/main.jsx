import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import { AnalysisProvider } from "./context/AnalysisContext";
import { ToastProvider } from "./context/ToastContext";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/components.css";
import "./styles/app.css";
import "./styles/landing.css";
import "./styles/features.css";

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <BrowserRouter>
      <ToastProvider>
        <AnalysisProvider>
          <App />
        </AnalysisProvider>
      </ToastProvider>
    </BrowserRouter>
  </React.StrictMode>
);
