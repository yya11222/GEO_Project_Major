import { Link } from "react-router-dom";
import {
  ArrowRight, BarChart3, BookOpen, Check, Globe, Layers, Lightbulb, Link2,
  Network, Quote, ScanSearch, ShieldCheck, Sparkles, Target, TrendingUp, Users,
} from "lucide-react";
import { SIGNALS } from "../lib/constants";
import UrlForm from "../components/UrlForm";
import { PublicFooter, PublicNav } from "../components/public";

const AREA_ICONS = {
  answer_relevance: Network, statistics: BarChart3, quotations: Quote,
  source_citations: Link2, readability: BookOpen,
};

const STEPS = [
  { icon: Globe, title: "Enter a URL", text: "Paste any public page and, if you like, the topic you want it to be found for." },
  { icon: ScanSearch, title: "We analyze the page", text: "CITELINE retrieves the passage an answer engine would read, scores five evidence signals, estimates citation probability and finds real top-ranking pages for the topic." },
  { icon: Lightbulb, title: "Benchmark and improve", text: "Compare against competitors, follow prioritized recommendations and track how scores change over time." },
];

const COMPARE_ROWS = [
  {
    area: "Main goal",
    seo: "Rank a page in a list of links people scan and click.",
    geo: "Get quoted or cited as the answer inside an AI-generated response.",
  },
  {
    area: "What earns visibility",
    seo: "Keywords, backlinks, technical health and click-through rate.",
    geo: "Passages that answer the question directly, with statistics, quotations, cited sources and clear wording.",
  },
  {
    area: "Unit of optimization",
    seo: "Usually the page, its metadata and its place in the index.",
    geo: "The page and the individual passages an LLM can lift, verify and attribute.",
  },
  {
    area: "How success is measured",
    seo: "Positions, impressions and clicks in search consoles.",
    geo: "How often the page is cited for relevant questions — and how likely citation is.",
  },
  {
    area: "Where CITELINE fits",
    seo: "Not a rank tracker. It reads the page itself, not search positions.",
    geo: "Scores five passage-evidence signals, estimates citation probability and benchmarks real competitors for the same topic.",
  },
];

const FEATURES = [
  {
    icon: Layers, tag: "Scoring",
    title: "Five evidence signals, measured on the right passage",
    text: "Answer relevance, statistics, quotations, inline source citations and readability - measured on the passage an answer engine actually retrieves. Weights are fitted on real citation labels (relevance and readability carry the validated weight today; the other three are published-evidence diagnostics), and every report shows the raw evidence behind each one.",
  },
  {
    icon: Target, tag: "Machine learning",
    title: "Citation probability, explained",
    text: "An XGBoost model estimates citation likelihood and shows which features pushed it up or down. Model quality metrics are surfaced openly, not hidden.",
  },
  {
    icon: Users, tag: "Competitive intelligence",
    title: "Real competitor discovery",
    text: "CITELINE searches for top-ranking pages about the same topic, filters out noise, then compares them with your page using one scoring pipeline and one topic.",
  },
  {
    icon: Sparkles, tag: "Recommendations",
    title: "Advice tied to your numbers",
    text: "Prioritized issues, fixes and reasons for AI citation. Gemini writes them when available; a measured rule-based fallback keeps reports useful when it is not.",
  },
  {
    icon: TrendingUp, tag: "Workspace",
    title: "Dashboard, history and trends",
    text: "Aggregate statistics, average category profiles, recent analyses and score trends across every page saved to your history.",
  },
  {
    icon: ShieldCheck, tag: "Trust",
    title: "Evidence, not black boxes",
    text: "Every report exposes the retrieved passage, its statistics, quotations and inline citations per 100 words, plus page-level trust diagnostics. No mock data, and the scoring weights are fitted and validated on real citation labels.",
  },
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

      <section className="sec" id="compare">
        <div className="container">
          <div className="sec-head center">
            <span className="eyebrow">GEO vs SEO</span>
            <h2>SEO earns a position. GEO earns the answer.</h2>
            <p>Search engine optimization and generative engine optimization share a goal — being found — but the signals that decide visibility are different. CITELINE measures the ones that matter when an AI writes the response.</p>
          </div>

          <div className="compare-card">
            <div className="compare-head" aria-hidden="true">
              <span>Question</span><span>Classic SEO</span><span className="geo">Generative Engine Optimization</span>
            </div>
            <table className="compare-table">
              <caption className="sr-only">How classic SEO and GEO differ</caption>
              <thead className="sr-only"><tr><th>Question</th><th>Classic SEO</th><th>GEO</th></tr></thead>
              <tbody>
                {COMPARE_ROWS.map((row) => (
                  <tr key={row.area}>
                    <th scope="row">{row.area}</th>
                    <td>{row.seo}</td>
                    <td className="geo"><Check size={15} aria-hidden="true" /><span>{row.geo}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="geo-callout">
            <span className="geo-callout-ico"><Target size={20} aria-hidden="true" /></span>
            <p><strong>The practical difference:</strong> a page can rank well in classic search and still be a poor source for an AI answer if it lacks extractable facts, clear structure or credible references. CITELINE shows you exactly where your page stands on those signals.</p>
          </div>
        </div>
      </section>

      <section className="sec sec-alt" id="features">
        <div className="container">
          <div className="sec-head center">
            <span className="eyebrow">Platform</span>
            <h2>One workspace, from URL to action plan.</h2>
            <p>Everything a content or SEO team needs to understand AI search visibility and improve it — connected to real analysis, real search results and a real database.</p>
          </div>
          <div className="feature-grid">
            {FEATURES.map(({ icon: Icon, tag, title, text }) => (
              <article className="feature-card" key={title}>
                <div className="feature-top">
                  <span className="feature-ico"><Icon size={20} aria-hidden="true" /></span>
                  <span className="feature-tag">{tag}</span>
                </div>
                <h3>{title}</h3>
                <p>{text}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section className="sec" id="how">
        <div className="container">
          <div className="sec-head center"><span className="eyebrow">How it works</span><h2>From a single URL to a clear plan</h2></div>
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
          <span className="eyebrow on-dark">Start with one page</span>
          <h2>Find out where your pages stand in AI search.</h2>
          <p>GEO score, citation estimate, competitors and recommendations in one report.</p>
          <Link className="btn btn-lg" to="/analyze">Analyze Website <ArrowRight size={18} aria-hidden="true" /></Link>
        </div>
      </section>

      <PublicFooter />
    </div>
  );
}
