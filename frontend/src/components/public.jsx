import { useState } from "react";
import { Link } from "react-router-dom";
import { Menu, X } from "lucide-react";
import Brand from "./Brand";

const LINKS = [
  { to: "/#how", label: "How it works" },
  { to: "/#compare", label: "GEO vs SEO" },
  { to: "/#features", label: "Features" },
];

export function PublicNav() {
  const [open, setOpen] = useState(false);
  return (
    <header className="pnav">
      <div className="container pnav-in">
        <Brand to="/" />
        <nav className={`pnav-links ${open ? "open" : ""}`} aria-label="Main">
          {LINKS.map((l) => <Link key={l.label} to={l.to} onClick={() => setOpen(false)}>{l.label}</Link>)}
          <Link to="/dashboard" onClick={() => setOpen(false)}>Dashboard</Link>
          <Link to="/analyze" className="btn btn-sm pnav-cta" onClick={() => setOpen(false)}>Analyze Website</Link>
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
          <Link to="/#how">How it works</Link>
          <Link to="/#compare">GEO vs SEO</Link>
          <Link to="/#features">Features</Link>
          <Link to="/dashboard">Dashboard</Link>
          <Link to="/analyze">Analyze Website</Link>
        </nav>
      </div>
      <div className="container pfoot-base">CITELINE analyzes public pages against the signals that shape citation in generative AI search. Scores are research estimates, not guarantees of ranking or citation.</div>
    </footer>
  );
}
