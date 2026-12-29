"""
GEO System - PostgreSQL layer (Data Management Module)
-----------------------------------------------------------
Implements the PostgreSQL database named in the proposal (Section 4.4) and the
data stores from DFD-1 (Content Repository, GEO Metrics database, Citation
Pattern database, Report database). Connection comes from DATABASE_URL in .env.

Dataset tables (for the XGBoost citation-probability model)
    pages          Content Repository: one row per fetched page
    page_features  GEO Metrics database: query-independent features per page
    queries        the questions used for labelling
    samples        Citation Pattern database: per (query, page) relevance + label
    dataset (view) the joined table the ML models train on

Application tables
    analyses       saved dashboard reports (Report database)
"""

import csv
import json
import os

import psycopg
from dotenv import load_dotenv

SCHEMA = """
CREATE TABLE IF NOT EXISTS pages (
    page_id      SERIAL PRIMARY KEY,
    url          TEXT UNIQUE NOT NULL,
    domain       TEXT,
    title        TEXT,
    word_count   INTEGER,
    fetched_at   TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS page_features (
    page_id                     INTEGER PRIMARY KEY REFERENCES pages(page_id) ON DELETE CASCADE,
    structure_score             REAL,
    readability_flesch          REAL,
    credibility                 REAL,
    ad_density_percent          REAL,
    has_author                  SMALLINT,
    has_meta_description        SMALLINT,
    has_structured_data         SMALLINT,
    image_alt_coverage_percent  REAL,
    entity_density              REAL,
    factual_density             REAL,
    external_links              INTEGER,
    authoritative_links         INTEGER
);

CREATE TABLE IF NOT EXISTS queries (
    query_id  SERIAL PRIMARY KEY,
    text      TEXT UNIQUE NOT NULL
);

CREATE TABLE IF NOT EXISTS samples (
    query_id            INTEGER NOT NULL REFERENCES queries(query_id) ON DELETE CASCADE,
    page_id             INTEGER NOT NULL REFERENCES pages(page_id) ON DELETE CASCADE,
    semantic_relevance  REAL,
    runs                INTEGER NOT NULL,
    cited_runs          INTEGER NOT NULL,
    cited_rate          REAL,
    cited               SMALLINT,
    labeled_at          TIMESTAMPTZ DEFAULT now(),
    PRIMARY KEY (query_id, page_id),
    CHECK (cited_runs >= 0 AND cited_runs <= runs)
);

ALTER TABLE page_features ADD COLUMN IF NOT EXISTS entity_density REAL;
ALTER TABLE page_features ADD COLUMN IF NOT EXISTS factual_density REAL;
ALTER TABLE page_features ADD COLUMN IF NOT EXISTS external_links INTEGER;
ALTER TABLE page_features ADD COLUMN IF NOT EXISTS authoritative_links INTEGER;

DROP VIEW IF EXISTS dataset;
CREATE VIEW dataset AS
SELECT q.text AS query, p.url,
       f.structure_score, f.readability_flesch, s.semantic_relevance, f.credibility,
       f.ad_density_percent, p.word_count, f.has_author, f.has_meta_description,
       f.has_structured_data, f.image_alt_coverage_percent,
       f.entity_density, f.factual_density, f.external_links, f.authoritative_links,
       s.runs, s.cited_runs, s.cited_rate, s.cited
FROM samples s
JOIN queries q USING (query_id)
JOIN pages p USING (page_id)
JOIN page_features f USING (page_id);

CREATE TABLE IF NOT EXISTS analyses (
    id SERIAL PRIMARY KEY,
    url TEXT NOT NULL,
    domain TEXT,
    target_query TEXT NOT NULL DEFAULT '',
    overall_geo_score REAL NOT NULL,
    signals JSONB NOT NULL DEFAULT '{}'::jsonb,
    metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
    result JSONB NOT NULL,
    citation_probability REAL,
    recommendation_source TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS analyses_created_at_idx ON analyses (created_at DESC);
CREATE INDEX IF NOT EXISTS analyses_url_idx ON analyses (url);

-- Additive migrations for databases created before these columns existed.
ALTER TABLE analyses ADD COLUMN IF NOT EXISTS citation_probability REAL;
ALTER TABLE analyses ADD COLUMN IF NOT EXISTS recommendation_source TEXT;

CREATE TABLE IF NOT EXISTS analysis_citations (
    analysis_id   INTEGER PRIMARY KEY REFERENCES analyses(id) ON DELETE CASCADE,
    probability   REAL NOT NULL,
    model_version TEXT,
    result        JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS analysis_competitors (
    analysis_id INTEGER NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
    position    INTEGER NOT NULL,
    url         TEXT NOT NULL,
    domain      TEXT,
    title       TEXT,
    snippet     TEXT,
    provider    TEXT,
    PRIMARY KEY (analysis_id, position),
    UNIQUE (analysis_id, url)
);
CREATE INDEX IF NOT EXISTS analysis_competitors_analysis_idx ON analysis_competitors (analysis_id);
CREATE INDEX IF NOT EXISTS analysis_competitors_domain_idx ON analysis_competitors (domain);

CREATE TABLE IF NOT EXISTS analysis_recommendations (
    analysis_id    INTEGER NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
    position       INTEGER NOT NULL,
    priority       TEXT,
    issue          TEXT,
    recommendation TEXT NOT NULL,
    reason         TEXT,
    source         TEXT,
    PRIMARY KEY (analysis_id, position)
);
CREATE INDEX IF NOT EXISTS analysis_recommendations_analysis_idx ON analysis_recommendations (analysis_id);
"""


def connect():
    """Returns a connection, or None if DATABASE_URL is not set."""
    load_dotenv()
    url = os.getenv("DATABASE_URL")
    if not url:
        return None
    # Keep a short timeout so an unreachable database cannot hang the API.
    return psycopg.connect(url, connect_timeout=8)


def init_schema(conn):
    conn.execute(SCHEMA)
    conn.commit()


def save_all(conn, pages: dict, rows: list):
    """Upserts everything, so re-running the pipeline never creates duplicates."""
    page_ids, query_ids = {}, {}
    first_row_for_url = {}
    for r in rows:
        first_row_for_url.setdefault(r["url"], r)

    with conn.cursor() as cur:
        for url, p in pages.items():
            c = p["content"]
            cur.execute(
                """INSERT INTO pages (url, domain, title, word_count, fetched_at)
                   VALUES (%s,%s,%s,%s,%s)
                   ON CONFLICT (url) DO UPDATE SET domain=EXCLUDED.domain, title=EXCLUDED.title,
                       word_count=EXCLUDED.word_count, fetched_at=EXCLUDED.fetched_at
                   RETURNING page_id""",
                (url, c["domain"], c["title"], c["word_count"], p["fetched_at"]),
            )
            page_ids[url] = cur.fetchone()[0]

        for url, r in first_row_for_url.items():
            cur.execute(
                """INSERT INTO page_features (page_id, structure_score, readability_flesch,
                       credibility, ad_density_percent, has_author, has_meta_description,
                       has_structured_data, image_alt_coverage_percent,
                       entity_density, factual_density, external_links, authoritative_links)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (page_id) DO UPDATE SET
                       structure_score=EXCLUDED.structure_score,
                       readability_flesch=EXCLUDED.readability_flesch,
                       credibility=EXCLUDED.credibility,
                       ad_density_percent=EXCLUDED.ad_density_percent,
                       has_author=EXCLUDED.has_author,
                       has_meta_description=EXCLUDED.has_meta_description,
                       has_structured_data=EXCLUDED.has_structured_data,
                       image_alt_coverage_percent=EXCLUDED.image_alt_coverage_percent,
                       entity_density=EXCLUDED.entity_density,
                       factual_density=EXCLUDED.factual_density,
                       external_links=EXCLUDED.external_links,
                       authoritative_links=EXCLUDED.authoritative_links""",
                (page_ids[url], r["structure_score"], r["readability_flesch"], r["credibility"],
                 r["ad_density_percent"], r["has_author"], r["has_meta_description"],
                 r["has_structured_data"], r["image_alt_coverage_percent"],
                 r.get("entity_density"), r.get("factual_density"), r.get("external_links"),
                 r.get("authoritative_links")),
            )

        for r in rows:
            if r["query"] not in query_ids:
                cur.execute(
                    """INSERT INTO queries (text) VALUES (%s)
                       ON CONFLICT (text) DO UPDATE SET text=EXCLUDED.text RETURNING query_id""",
                    (r["query"],),
                )
                query_ids[r["query"]] = cur.fetchone()[0]
            cur.execute(
                """INSERT INTO samples (query_id, page_id, semantic_relevance, runs, cited_runs,
                       cited_rate, cited, labeled_at)
                   VALUES (%s,%s,%s,%s,%s,%s,%s, now())
                   ON CONFLICT (query_id, page_id) DO UPDATE SET
                       semantic_relevance=EXCLUDED.semantic_relevance, runs=EXCLUDED.runs,
                       cited_runs=EXCLUDED.cited_runs, cited_rate=EXCLUDED.cited_rate,
                       cited=EXCLUDED.cited, labeled_at=now()""",
                (query_ids[r["query"]], page_ids[r["url"]], r["semantic_relevance"], r["runs"],
                 r["cited_runs"], r["cited_rate"], r["cited"]),
            )
    conn.commit()


def export_dataset(conn, path):
    """Writes the training table (the 'dataset' view) to CSV and returns the rows as dicts."""
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM dataset ORDER BY query, url")
        cols = [d.name for d in cur.description]
        data = cur.fetchall()
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows(data)
    return [dict(zip(cols, row)) for row in data]


# ---------------------------------------------------------------------------
# Dashboard reports (Report database)
# ---------------------------------------------------------------------------

def _finite_number(value):
    """Return value as a JSON-safe float, or None when it is not numeric."""
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return number


def save_analysis(conn, result: dict):
    """Insert one analysis plus its normalised citation/competitor/recommendation rows.

    The full payload is also stored in ``analyses.result`` so old and new reports
    can always be reopened. Child tables make the stored entities queryable and
    are written in the same transaction. Returns (id, created_at).
    """
    citation = result.get("citation_prediction")
    citation = citation if isinstance(citation, dict) else {}
    probability = _finite_number(citation.get("probability"))
    recommendation_source = result.get("recommendations_source")
    recommendations = [r for r in (result.get("recommendations") or []) if isinstance(r, dict)]
    competitors = result.get("competitors")
    competitors = competitors if isinstance(competitors, dict) else {}
    candidates = [c for c in (competitors.get("candidates") or []) if isinstance(c, dict)]
    provider = competitors.get("provider") or ("searxng" if candidates else None)

    try:
        with conn.cursor() as cur:
            cur.execute(
                """INSERT INTO analyses (url, domain, target_query, overall_geo_score,
                                         signals, metrics, result, citation_probability,
                                         recommendation_source)
                   VALUES (%s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s, %s)
                   RETURNING id, created_at""",
                (
                    result.get("url", ""),
                    (result.get("page") or {}).get("domain"),
                    result.get("target_query", ""),
                    result.get("overall_geo_score", 0),
                    json.dumps(result.get("signals") or {}),
                    json.dumps(result.get("metrics") or {}),
                    json.dumps(result),
                    probability,
                    recommendation_source,
                ),
            )
            row = cur.fetchone()
            analysis_id = row[0]

            if probability is not None:
                cur.execute(
                    """INSERT INTO analysis_citations (analysis_id, probability, model_version, result)
                       VALUES (%s, %s, %s, %s::jsonb)
                       ON CONFLICT (analysis_id) DO UPDATE SET
                           probability=EXCLUDED.probability,
                           model_version=EXCLUDED.model_version,
                           result=EXCLUDED.result""",
                    (analysis_id, probability, citation.get("model_version"),
                     json.dumps(citation)),
                )

            seen_urls = set()
            position = 0
            for candidate in candidates:
                url = str(candidate.get("url") or "").strip()
                if not url or url in seen_urls:
                    continue
                seen_urls.add(url)
                position += 1
                cur.execute(
                    """INSERT INTO analysis_competitors
                           (analysis_id, position, url, domain, title, snippet, provider)
                       VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                    (analysis_id, position, url, candidate.get("domain") or "",
                     candidate.get("title") or "", candidate.get("snippet") or "", provider),
                )

            position = 0
            for rec in recommendations:
                text = str(rec.get("recommendation") or "").strip()
                if not text:
                    continue
                position += 1
                cur.execute(
                    """INSERT INTO analysis_recommendations
                           (analysis_id, position, priority, issue, recommendation, reason, source)
                       VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                    (analysis_id, position, str(rec.get("priority") or "unknown").lower(),
                     str(rec.get("issue") or ""), text, str(rec.get("reason") or ""),
                     recommendation_source),
                )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return row[0], row[1]


def _row_to_analysis(row, columns):
    record = dict(zip(columns, row))
    if "result" in record:
        if isinstance(record["result"], str):
            record["result"] = json.loads(record["result"])
        elif record["result"] is not None:
            record["result"] = dict(record["result"])
    if isinstance(record.get("created_at"), object) and hasattr(record.get("created_at"), "isoformat"):
        record["created_at"] = record["created_at"].isoformat()
    return record


def list_analyses(conn, limit=50, include_result=False):
    limit = min(max(int(limit), 1), 200)
    with conn.cursor() as cur:
        if include_result:
            cur.execute(
                """SELECT id, url, domain, target_query, overall_geo_score,
                          signals, metrics, result, citation_probability,
                          recommendation_source, created_at
                   FROM analyses ORDER BY created_at DESC LIMIT %s""",
                (limit,),
            )
        else:
            cur.execute(
                """SELECT id, url, domain, target_query, overall_geo_score,
                          signals, metrics, citation_probability,
                          recommendation_source, created_at
                   FROM analyses ORDER BY created_at DESC LIMIT %s""",
                (limit,),
            )
        cols = [d.name for d in cur.description]
        return [_row_to_analysis(row, cols) for row in cur.fetchall()]


def get_analysis(conn, analysis_id: int):
    with conn.cursor() as cur:
        cur.execute(
            """SELECT id, url, domain, target_query, overall_geo_score,
                      signals, metrics, result, citation_probability,
                      recommendation_source, created_at
               FROM analyses WHERE id = %s""",
            (analysis_id,),
        )
        row = cur.fetchone()
        if not row:
            return None
        cols = [d.name for d in cur.description]
        return _row_to_analysis(row, cols)


def delete_analysis(conn, analysis_id: int) -> bool:
    with conn.cursor() as cur:
        cur.execute("DELETE FROM analyses WHERE id = %s", (analysis_id,))
        deleted = cur.rowcount > 0
    conn.commit()
    return deleted


def clear_analyses(conn) -> int:
    with conn.cursor() as cur:
        cur.execute("DELETE FROM analyses")
        count = cur.rowcount
    conn.commit()
    return count
