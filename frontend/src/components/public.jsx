import { useState } from "react";
import { Link } from "react-router-dom";
import { Menu, X } from "lucide-react";
import { BRAND } from "../lib/constants";
import Brand from "./Brand";

const LINKS = [
  { to: "/", label: "Home" },
  { to: "/#how", label: "How it works" },
];

export function PublicNav() {
  const [open, setOpen] = useState(false);
  return (
    <header className="pnav">
      <div className="container pnav-in">
        <Brand to="/" />
        <nav className={`pnav-links ${open ? "open" : ""}`} aria-label="Main">
          {LINKS.map((l) => <Link key={l.label} to={l.to} onClick={() => setOpen(false)}>{l.label}</Link>)}
          <Link to="/overview" className="btn btn-sm pnav-cta" onClick={() => setOpen(false)}>Analyze Website</Link>
        </nav>
        <button className="icon-btn pnav-toggle" aria-label={open ? "Close menu" : "Open menu"} aria-expanded={open} onClick={() => setOpen((o) => !o)}>
          {open ? <X size={20} /> : <Menu size={20} />}
        </button>
      </div>
    </header>
  );
}

export function PublicFooter() {
  return (
    <footer className="pfoot">
      <div className="container pfoot-in">
        <Brand to="/" />
        <nav className="pfoot-links" aria-label="Footer">
          {LINKS.map((l) => <Link key={l.label} to={l.to}>{l.label}</Link>)}
          <Link to="/overview">Analyze Website</Link>
        </nav>
      </div>
      <div className="container pfoot-base">
        <span>© {new Date().getFullYear()} {BRAND.name}. All rights reserved.</span>
      </div>
    </footer>
  );
}
