import { Link } from "react-router-dom";
import { ArrowRight, BarChart3, BookOpen, Globe, Lightbulb, Link2, ListTree, Network, ScanSearch, ShieldCheck, Users } from "lucide-react";
import { SIGNALS } from "../lib/constants";
import UrlForm from "../components/UrlForm";
import { PublicFooter, PublicNav } from "../components/public";

const AREA_ICONS = {
  structure: ListTree, readability: BookOpen, semantic_relevance: Network, credibility: ShieldCheck,
  factual_density: BarChart3, entity_coverage: Users, citation_quality: Link2,
};

const STEPS = [
  { icon: Globe, title: "Enter a URL", text: "Paste the address of any public page and, if you like, the topic you want it to be found for." },
  { icon: ScanSearch, title: "We analyze the content", text: "CITELINE reads the page and scores its structure, readability, semantic relevance, credibility, factual density, entity coverage and citations." },
  { icon: Lightbulb, title: "Review insights and fixes", text: "See your GEO score, compare against competitors and follow prioritized recommendations." },
];

export default function Landing() {
  return (
    <div className="landing" id="top">
      <section className="hero">
        <div className="hero-bg" aria-hidden="true" />
        <PublicNav />
        <div className="container hero-in">
          <div className="hero-copy">
            <h1>See how generative AI search engines read your website.</h1>
            <p className="hero-lede">CITELINE scores your pages on the signals AI search engines use to find, understand and cite content, then shows you what to fix first.</p>
            <div className="hero-form"><UrlForm variant="hero" /></div>
          </div>

          <aside className="measure" aria-label="What every report measures">
            <h2>Every report measures</h2>
            <ul>
              {SIGNALS.map((s) => {
                const Icon = AREA_ICONS[s.key];
                return (
                  <li key={s.key}>
                    <span className="measure-ico"><Icon size={18} aria-hidden="true" /></span>
                    <div><strong>{s.label}</strong><p>{s.blurb}</p></div>
                  </li>
                );
              })}
            </ul>
          </aside>
        </div>
      </section>

      <section className="sec sec-alt" id="how">
        <div className="container">
          <div className="sec-head center"><h2>How it works</h2></div>
          <ol className="flow">
            {STEPS.map(({ icon: Icon, title, text }, i) => (
              <li key={title}>
                <div className="flow-node"><span className="flow-n">{i + 1}</span><Icon size={22} aria-hidden="true" /></div>
                <h3>{title}</h3>
                <p>{text}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section className="cta">
        <div className="container cta-in">
          <h2>Find out where your pages stand.</h2>
          <p>Analyze a page in a few seconds.</p>
          <Link className="btn btn-lg" to="/overview">Analyze Website <ArrowRight size={18} aria-hidden="true" /></Link>
        </div>
      </section>

      <PublicFooter />
    </div>
  );
}
