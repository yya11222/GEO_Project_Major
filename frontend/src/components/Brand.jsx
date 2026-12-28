import { Link } from "react-router-dom";
import { BRAND } from "../lib/constants";

/** CITELINE mark: a page of text lines with one highlighted (cited) line. */
export function LogoMark({ size = 32 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <rect width="32" height="32" rx="9" fill="#16B8A6" />
      <rect x="7" y="9" width="18" height="3" rx="1.5" fill="#101B35" />
      <rect x="7" y="14.5" width="12" height="3" rx="1.5" fill="#101B35" opacity=".55" />
      <rect x="7" y="20" width="18" height="3.4" rx="1.7" fill="#fff" />
    </svg>
  );
}

export default function Brand({ to = "/", sub = false }) {
  return (
    <Link to={to} className="brand" aria-label={`${BRAND.name} home`}>
      <LogoMark />
      <span className="brand-text">
        <span className="brand-name">{BRAND.name}</span>
        {sub && <span className="brand-sub">{BRAND.tagline}</span>}
      </span>
    </Link>
  );
}
