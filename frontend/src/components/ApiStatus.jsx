import { useEffect, useState } from "react";
import { API_BASE, getHealth } from "../api/client";

/**
 * Small connection indicator. In the sidebar it only appears when the server is
 * unreachable; pass showWhenUp on the Settings page to always show the state.
 */
export default function ApiStatus({ showWhenUp = false } = {}) {
  const [state, setState] = useState("checking");
  const [database, setDatabase] = useState(null);
  useEffect(() => {
    let alive = true;
    const check = () => getHealth()
      .then((h) => { if (alive) { setState("up"); setDatabase(h?.database || null); } })
      .catch(() => { if (alive) { setState("down"); setDatabase(null); } });
    check();
    const t = setInterval(check, 30000);
    return () => { alive = false; clearInterval(t); };
  }, []);
  if (!showWhenUp && state !== "down") return null;
  const label = state === "up" ? "Server connected" : state === "down" ? "Server offline" : "Checking server";
  return (
    <span className={`api-status ${state}`} title={API_BASE} role="status">
      <i aria-hidden="true" />
      {label}
      {showWhenUp && state === "up" && database ? ` · database ${database}` : ""}
    </span>
  );
}
