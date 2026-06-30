import React from "react";
import { createRoot } from "react-dom/client";
import { startExtensionDevReload } from "../dev/extensionReload";
import App from "./App";
import "./styles.css";

startExtensionDevReload();

createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
