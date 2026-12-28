import { AlertTriangle, Info, Loader2 } from "lucide-react";
import { scoreTone, toneLabel } from "../lib/format";

export function Pill({ tone = "none", children }) {
  return <span className={`pill ${tone}`}>{children}</span>;
}
export function ScorePill({ value }) {
  const t = scoreTone(value);
  return <Pill tone={t}>{toneLabel[t]}</Pill>;
}
/** variant: success | warning | error | teal | violet | neutral | planned */
export function Badge({ variant = "neutral", children }) {
  return <span className={`badge ${variant}`}>{children}</span>;
}

export function Card({ title, description, aside, children, flush = false, className = "" }) {
  return (
    <section className={`card ${className}`}>
      {(title || aside) && (
        <header className="card-head">
          <div>{title && <h2>{title}</h2>}{description && <p>{description}</p>}</div>
          {aside && <div className="card-aside">{aside}</div>}
        </header>
      )}
      <div className={flush ? "card-body flush" : "card-body"}>{children}</div>
    </section>
  );
}

export function PageHeader({ title, description, actions }) {
  return (
    <div className="page-head">
      <div><h1>{title}</h1>{description && <p>{description}</p>}</div>
      {actions && <div className="page-actions">{actions}</div>}
    </div>
  );
}

export function EmptyState({ icon: Icon, title, children, actions }) {
  return (
    <div className="state">
      {Icon && <div className="state-icon"><Icon size={26} aria-hidden="true" /></div>}
      <h2>{title}</h2>
      <p>{children}</p>
      {actions && <div className="state-actions">{actions}</div>}
    </div>
  );
}

export function ErrorState({ title = "Something went wrong", message, actions }) {
  return (
    <div className="state error" role="alert">
      <div className="state-icon"><AlertTriangle size={26} aria-hidden="true" /></div>
      <h2>{title}</h2>
      <p>{message}</p>
      {actions && <div className="state-actions">{actions}</div>}
    </div>
  );
}

export function Callout({ tone = "info", children }) {
  const Icon = tone === "info" ? Info : AlertTriangle;
  return (
    <div className={`callout ${tone}`}>
      <Icon size={18} aria-hidden="true" />
      <div>{children}</div>
    </div>
  );
}

export function Spinner({ size = 16 }) {
  return <Loader2 size={size} className="spin" aria-hidden="true" />;
}

export function Skeleton({ w = "100%", h = 16, style }) {
  return <div className="skel" style={{ width: w, height: h, ...style }} />;
}

export function LoadingReport() {
  return (
    <div role="status" aria-live="polite">
      <p className="loading-note"><Spinner /> Reading and scoring the page. The first analysis can take up to a minute.</p>
      <div className="row-2-1">
        <Skeleton h={300} style={{ borderRadius: 14 }} />
        <Skeleton h={300} style={{ borderRadius: 14 }} />
      </div>
      <div className="row-2" style={{ marginTop: 20 }}>
        <Skeleton h={260} style={{ borderRadius: 14 }} />
        <Skeleton h={260} style={{ borderRadius: 14 }} />
      </div>
    </div>
  );
}
