import { useEffect, useState } from "react";
import { API_BASE, getHealth } from "../api/client";

export default function ApiStatus() {
  const [state, setState] = useState("checking");
  useEffect(() => {
    let alive = true;
    const check = () => getHealth().then(() => alive && setState("up")).catch(() => alive && setState("down"));
    check();
    const t = setInterval(check, 30000);
    return () => { alive = false; clearInterval(t); };
  }, []);
  if (state !== "down") return null;
  const label = state === "up" ? "Server connected" : state === "down" ? "Server offline" : "Checking server";
  return (
    <span className={`api-status ${state}`} title={API_BASE} role="status">
      <i aria-hidden="true" />{label}
    </span>
  );
}
