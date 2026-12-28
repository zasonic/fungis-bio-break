"""Self-Contained 6-View Interactive HTML Pharmaceutical Evidence Dashboard (Section 21).

Renders all six required views (Research Dashboard, Pharmaceutical Profile, Study
Comparison, Failure Intelligence, Confidence Dashboard, and Model Management) offline
with zero external CDN requests, visually separating Observed Facts, Calculated
Measurements, Model Predictions, and Research Hypotheses with source-record drilldowns.
"""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from fungis_bio_break.models_hub import load_models
from fungis_bio_break.pharma.ai_runtime import probe_hardware
from fungis_bio_break.pharma.models import OUTCOME_DESCRIPTIONS
from fungis_bio_break.pharma.roles import REQUIRED_19_ROLES
from fungis_bio_break.pharma.warehouse import PharmaWarehouse

CSS_STYLES = """
:root {
  --bg: #0f172a; --panel: #1e293b; --border: #334155;
  --text: #f1f5f9; --muted: #94a3b8;
  --fact: #059669; --calc: #0284c7; --pred: #7c3aed; --hyp: #d97706;
}
* { box-sizing: border-box; }
body {
  margin: 0; font-family: system-ui, -apple-system, sans-serif;
  background: var(--bg); color: var(--text); line-height: 1.5;
}
header {
  padding: 1.25rem 2rem; border-bottom: 1px solid var(--border);
  background: #020617; display: flex; justify-content: space-between;
  align-items: center; flex-wrap: wrap; gap: 1rem;
}
header h1 { margin: 0; font-size: 1.25rem; }
nav {
  display: flex; gap: 0.5rem; padding: 0.75rem 2rem;
  background: var(--panel); border-bottom: 1px solid var(--border); flex-wrap: wrap;
}
nav button {
  background: transparent; color: var(--text); border: 1px solid var(--border);
  padding: 0.45rem 0.9rem; border-radius: 6px; cursor: pointer; font-weight: 600;
}
nav button.active { background: #2563eb; border-color: #3b82f6; }
main { padding: 1.5rem 2rem; max-width: 1440px; margin: 0 auto; }
.tab-pane { display: none; }
.tab-pane.active { display: block; }
.kpi-row {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 1rem; margin-bottom: 1.5rem;
}
.kpi { background: var(--panel); border: 1px solid var(--border); border-radius: 8px; padding: 1rem; }
.kpi .num { font-size: 1.6rem; font-weight: 700; }
.card {
  background: var(--panel); border: 1px solid var(--border);
  border-radius: 8px; padding: 1.25rem; margin-bottom: 1.25rem;
}
.grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 1rem; }
table { width: 100%; border-collapse: collapse; margin: 0.75rem 0; font-size: 0.9rem; }
th, td { text-align: left; padding: 0.55rem 0.7rem; border-bottom: 1px solid var(--border); vertical-align: top; }
th { color: var(--muted); font-weight: 600; background: rgba(15, 23, 42, 0.5); }
code { background: rgba(15, 23, 42, 0.7); padding: 0.15rem 0.35rem; border-radius: 4px; font-size: 0.84rem; }
.badge {
  display: inline-block; padding: 0.15rem 0.5rem; border-radius: 999px;
  font-size: 0.72rem; font-weight: 700; letter-spacing: 0.03em;
}
.badge.fact { background: rgba(5, 150, 105, 0.22); color: #6ee7b7; border: 1px solid var(--fact); }
.badge.calc { background: rgba(2, 132, 199, 0.22); color: #7dd3fc; border: 1px solid var(--calc); }
.badge.pred { background: rgba(124, 58, 237, 0.22); color: #c4b5fd; border: 1px solid var(--pred); }
.badge.hyp { background: rgba(217, 119, 6, 0.22); color: #fcd34d; border: 1px solid var(--hyp); }
.code-pill {
  display: inline-block; padding: 0.12rem 0.45rem; border-radius: 4px;
  font-weight: 700; font-size: 0.78rem; margin: 1px;
}
.pill-s { background: rgba(5, 150, 105, 0.3); color: #a7f3d0; }
.pill-f { background: rgba(220, 38, 38, 0.3); color: #fecaca; }
.pill-u { background: rgba(217, 119, 6, 0.3); color: #fde68a; }
.bar-bg { width: 140px; height: 10px; background: #0f172a; border-radius: 5px; overflow: hidden; }
.bar-fill { height: 100%; background: #3b82f6; }
"""


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else "—"))


def _fmt_prob(val: Any) -> str:
    if val is None:
        return "Abstained (insufficient primary evidence)"
    try:
        return f"{float(val):.2f}"
    except (TypeError, ValueError):
        return _esc(val)


def render_pharma_dashboard(warehouse: PharmaWarehouse, output_path: Path) -> Path:
    """Materialize a standalone interactive HTML dashboard from a `PharmaWarehouse` SQLite DB."""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    hw = probe_hardware()
    all_models = list(load_models().values())

    drugs = [dict(r) for r in warehouse.conn.execute("SELECT * FROM drugs ORDER BY canonical_name").fetchall()]
    origins = [dict(r) for r in warehouse.conn.execute("SELECT * FROM microbial_origins").fetchall()]
    lineages = [dict(r) for r in warehouse.conn.execute("SELECT * FROM biosynthetic_lineages").fetchall()]
    trials = [
        dict(r)
        for r in warehouse.conn.execute(
            "SELECT * FROM clinical_trials ORDER BY first_post_date DESC LIMIT 200"
        ).fetchall()
    ]
    pubs = [
        dict(r)
        for r in warehouse.conn.execute("SELECT * FROM publications ORDER BY pub_date DESC LIMIT 100").fetchall()
    ]
    reg_docs = [
        dict(r)
        for r in warehouse.conn.execute(
            "SELECT * FROM regulatory_documents ORDER BY public_date DESC LIMIT 100"
        ).fetchall()
    ]
    outcomes = [
        dict(r)
        for r in warehouse.conn.execute("SELECT * FROM outcome_classifications ORDER BY as_of_date DESC").fetchall()
    ]
    confidences = [
        dict(r)
        for r in warehouse.conn.execute("SELECT * FROM confidence_history ORDER BY recorded_at DESC").fetchall()
    ]
    challenges = [
        dict(r)
        for r in warehouse.conn.execute("SELECT * FROM conflicting_evidence ORDER BY recorded_at DESC").fetchall()
    ]
    similarities = [
        dict(r)
        for r in warehouse.conn.execute("SELECT * FROM study_similarity_scores ORDER BY computed_at DESC").fetchall()
    ]
    ev_sources = [
        dict(r)
        for r in warehouse.conn.execute(
            "SELECT * FROM evidence_sources ORDER BY ingestion_date DESC LIMIT 200"
        ).fetchall()
    ]
    predictions = [
        dict(r)
        for r in warehouse.conn.execute("SELECT * FROM prediction_records ORDER BY recorded_at DESC").fetchall()
    ]

    origins_by_drug: dict[str, list[dict[str, Any]]] = {}
    for o in origins:
        origins_by_drug.setdefault(str(o["drug_id"]), []).append(o)
    lineages_by_drug: dict[str, list[dict[str, Any]]] = {}
    for lin in lineages:
        lineages_by_drug.setdefault(str(lin["drug_id"]), []).append(lin)

    pub_rows_html = (
        "".join(
            f"<tr><td><span class='badge fact'>OBSERVED FACT</span></td>"
            f"<td><code>{_esc(p.get('pmid') or p.get('doi') or p['publication_id'])}</code></td>"
            f"<td>{_esc(p['title'])}</td><td>{_esc(p['pub_date'])}</td>"
            f"<td>{'RETRACTED' if p.get('is_retracted') else 'Active'}</td></tr>"
            for p in pubs[:20]
        )
        or "<tr><td colspan='5'>No publications ingested yet.</td></tr>"
    )

    role_rows_html = "".join(
        f"<tr><td><code>{_esc(r.role_id)}</code></td><td>{_esc(r.pod)}</td>"
        f"<td>{_esc('; '.join(r.responsibilities))}</td>"
        f"<td>{_esc(', '.join(r.performance_metrics))}</td></tr>"
        for r in REQUIRED_19_ROLES
    )

    profile_cards: list[str] = []
    for d in drugs:
        did = str(d["drug_id"])
        d_origs = origins_by_drug.get(did, [])
        d_lins = lineages_by_drug.get(did, [])
        d_trials = [t for t in trials if str(t.get("drug_id")) == did]
        d_regs = [r for r in reg_docs if str(r.get("drug_id")) == did]
        orig_txt = (
            "; ".join(f"{o['organism_name']} ({o['organism_group']}, {o['modality']})" for o in d_origs)
            or "Not specified"
        )
        lin_txt = (
            "; ".join(
                f"{lin['scaffold_class']} [BGC: {lin.get('mibig_bgc_id') or 'n/a'}, "
                f"Target: {lin.get('target_gene_or_protein') or 'n/a'}]"
                for lin in d_lins
            )
            or "Not specified"
        )
        trial_items = (
            "".join(
                f"<li><code>{_esc(t['nct_id'])}</code> ({_esc(t['phase'])}, "
                f"{_esc(t['overall_status'])}, posted {_esc(t['first_post_date'])}): "
                f"{_esc(t['title'][:130])}</li>"
                for t in d_trials[:6]
            )
            or "<li>No registered clinical trials in current warehouse slice.</li>"
        )
        reg_items = (
            "".join(
                f"<li><code>{_esc(r['application_number'])}</code> ({_esc(r['doc_type'])}, "
                f"{_esc(r['public_date'])}): {_esc(r['title'][:120])}</li>"
                for r in d_regs[:4]
            )
            or "<li>No FDA approval/SPL/enforcement records in current slice.</li>"
        )
        profile_cards.append(
            f"""
            <div class="card">
              <h3>{_esc(d["canonical_name"])} <small><code>{_esc(did)}</code></small></h3>
              <p><span class="badge fact">OBSERVED FACT</span>
                 <strong>RxCUI:</strong> {_esc(d.get("rxcui"))} |
                 <strong>ChEMBL:</strong> {_esc(d.get("chembl_id"))} |
                 <strong>InChIKey:</strong> <code>{_esc(d.get("inchikey"))}</code></p>
              <p><strong>Fungal / Bacterial Origin:</strong> {_esc(orig_txt)}</p>
              <p><strong>Biosynthetic &amp; Target Lineage:</strong> {_esc(lin_txt)}</p>
              <div class="grid-2">
                <div><h4>Clinical Trials ({len(d_trials)})</h4><ul>{trial_items}</ul></div>
                <div><h4>FDA Regulatory Records ({len(d_regs)})</h4><ul>{reg_items}</ul></div>
              </div>
            </div>
            """
        )
    profiles_html = "\n".join(profile_cards) or "<p>No pharmaceutical profiles stored yet.</p>"

    sim_rows: list[str] = []
    for s in similarities:
        dims = json.loads(s["dimensions_json"])
        avail_cnt = sum(1 for d in dims if d.get("available"))
        sim_rows.append(
            f"<tr><td><span class='badge calc'>CALCULATED</span></td>"
            f"<td><code>{_esc(s['query_study_id'])}</code></td>"
            f"<td><code>{_esc(s['reference_study_id'])}</code></td>"
            f"<td><strong>{float(s['overall_similarity']):.2f}</strong></td>"
            f"<td>{float(s['data_coverage']):.0%} ({avail_cnt}/13 dims)</td>"
            f"<td>{'Yes' if s['borrowing_justified'] else 'No (contextual only)'}</td></tr>"
        )
    sim_html = "".join(sim_rows) or (
        "<tr><td colspan='6'>Run multi-trial investigation to populate pairwise 13D comparisons.</td></tr>"
    )

    outcome_rows: list[str] = []
    for o in outcomes:
        codes = json.loads(o["codes_json"])
        code_badges = " ".join(
            f"<span class='code-pill "
            f"{'pill-f' if c.startswith('F') else ('pill-s' if c.startswith('S') else 'pill-u')}' "
            f"title='{_esc(OUTCOME_DESCRIPTIONS.get(c, c))}'>{_esc(c)}</span>"
            for c in codes
        )
        srcs = ", ".join(json.loads(o["supporting_sources_json"])[:4]) or "none"
        outcome_rows.append(
            f"<tr><td><code>{_esc(o['drug_id'])}</code></td><td>{_esc(o['indication'])}</td>"
            f"<td>{code_badges}</td><td><code>{_esc(o['failure_scope'])}</code></td>"
            f"<td>{_esc(o['rationale'])}</td><td><code>{_esc(srcs)}</code></td></tr>"
        )
    outcomes_html = "".join(outcome_rows) or "<tr><td colspan='6'>No outcome classifications recorded yet.</td></tr>"

    challenge_rows = (
        "".join(
            f"<tr><td><span class='badge hyp'>ADVERSARIAL CHALLENGE</span></td>"
            f"<td><code>{_esc(c['drug_id'])}</code></td><td>{_esc(c['category'])}</td>"
            f"<td><strong>{_esc(c['severity'].upper())}</strong></td>"
            f"<td>{_esc(c['counter_evidence_summary'])}</td>"
            f"<td><code>{_esc(c['recommended_status'])}</code></td></tr>"
            for c in challenges
        )
        or "<tr><td colspan='6'>No adversarial challenges triggered.</td></tr>"
    )

    conf_cards: list[str] = []
    for c in confidences:
        dims = json.loads(c["dimensions_json"])
        sens = json.loads(c["sensitivity_json"])
        dim_rows = ""
        for dkey, dval in dims.items():
            ci = dval.get("credible_interval_95")
            ci_str = f"[{ci[0]:.2f}, {ci[1]:.2f}]" if isinstance(ci, list) and len(ci) == 2 else "—"
            pmean = dval.get("posterior_mean")
            pct = int(round((float(pmean) if pmean is not None else 0.0) * 100))
            dim_rows += (
                f"<tr><td><code>{_esc(dkey)}</code></td>"
                f"<td>{_fmt_prob(pmean)}</td><td>{_esc(ci_str)}</td>"
                f"<td>{_esc(dval.get('effective_sample_size'))}</td>"
                f"<td><div class='bar-bg'><div class='bar-fill' style='width:{pct}%'></div></div></td></tr>"
            )
        sens_rows = "".join(
            f"<li><code>{_esc(sc['scenario_name'])}</code>: mean={_fmt_prob(sc.get('endpoint_success_mean'))} "
            f"(delta={_esc(sc.get('delta_from_primary'))}) — {_esc(sc.get('note'))}</li>"
            for sc in sens
        )
        conf_cards.append(
            f"""
            <div class="card">
              <h3>7-Dimension Bayesian Posteriors — <code>{_esc(c["drug_id"])}</code> ({_esc(c["as_of_date"])})</h3>
              <p><span class="badge pred">MODEL PREDICTION</span>
                 Stage: <strong>{_esc(c["development_stage"])}</strong> |
                 Indication: {_esc(c["indication"])} |
                 <em>LLM self-reported confidence used: False</em></p>
              <table>
                <thead>
                  <tr>
                    <th>Dimension</th><th>Posterior Mean</th><th>95% CI</th><th>ESS</th><th>Distribution</th>
                  </tr>
                </thead>
                <tbody>{dim_rows}</tbody>
              </table>
              <details>
                <summary>Stability &amp; Sensitivity Analysis (7 Scenarios)</summary>
                <ul>{sens_rows}</ul>
              </details>
            </div>
            """
        )
    conf_html = "\n".join(conf_cards) or "<p>No Bayesian confidence assessments stored yet.</p>"

    model_rows = "".join(
        f"<tr><td><code>{_esc(m.id)}</code></td><td><code>{_esc(m.hf_repo_id)}</code></td>"
        f"<td><code>{_esc(m.pinned_revision[:12])}</code></td><td>{_esc(m.runtime_tier)}</td>"
        f"<td>{_esc(m.parameter_scale)}</td><td>{_esc(m.license)}</td>"
        f"<td>{'Yes' if m.commercial_safe else 'No'}</td>"
        f"<td>{_esc(m.knowledge_cutoff or 'n/a')}</td></tr>"
        for m in all_models
    )

    prov_rows = (
        "".join(
            f"<tr><td><code>{_esc(e['evidence_source_id'])}</code></td><td>{_esc(e['upstream_source'])}</td>"
            f"<td>{_esc(e['public_date'])}</td><td><code>{_esc((e.get('raw_sha256') or 'n/a')[:16])}</code></td>"
            f"<td>{_esc(e.get('source_url') or '')}</td></tr>"
            for e in ev_sources[:40]
        )
        or "<tr><td colspan='5'>No Bronze/Silver evidence sources ingested yet.</td></tr>"
    )

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Fungi's Bio Break — Pharmaceutical Research Intelligence Explorer</title>
  <style>{CSS_STYLES}</style>
</head>
<body>
  <header>
    <div>
      <h1>Fungi's Bio Break v0.8.0 — Fungal &amp; Bacterial Pharmaceutical Research Intelligence</h1>
      <small style="color:var(--muted)">
        100% Self-Hosted / Open-Source Evidence Platform | Zero Proprietary AI APIs
      </small>
    </div>
    <div>
      <span class="badge fact">OBSERVED FACT</span>
      <span class="badge calc">CALCULATED</span>
      <span class="badge pred">MODEL PREDICTION</span>
      <span class="badge hyp">HYPOTHESIS / CHALLENGE</span>
    </div>
  </header>
  <nav id="tabs">
    <button class="active" onclick="showTab('research', this)">1. Research Dashboard</button>
    <button onclick="showTab('profiles', this)">2. Pharmaceutical Profiles ({len(drugs)})</button>
    <button onclick="showTab('comparison', this)">3. Study Comparison ({len(similarities)})</button>
    <button onclick="showTab('failures', this)">4. Failure Intelligence ({len(outcomes)})</button>
    <button onclick="showTab('confidence', this)">5. Confidence Dashboard ({len(confidences)})</button>
    <button onclick="showTab('models', this)">6. Model Management ({len(all_models)})</button>
  </nav>
  <main>
    <section id="tab-research" class="tab-pane active">
      <div class="kpi-row">
        <div class="kpi"><div class="num">{len(drugs)}</div><div>Microbial Pharma Programs</div></div>
        <div class="kpi"><div class="num">{len(trials)}</div><div>Clinical Trials (Bitemporal)</div></div>
        <div class="kpi"><div class="num">{len(reg_docs)}</div><div>FDA Approvals / SPLs / Recalls</div></div>
        <div class="kpi"><div class="num">{len(ev_sources)}</div><div>SHA-256 Provenance Sources</div></div>
        <div class="kpi"><div class="num">{len(predictions)}</div><div>Immutable Forecast Records</div></div>
        <div class="kpi"><div class="num">{len(challenges)}</div><div>Adversarial Challenges</div></div>
      </div>
      <div class="card">
        <h3>Recent Verified Publications &amp; Retraction Screen</h3>
        <table>
          <thead>
            <tr><th>Type</th><th>Identifier</th><th>Title</th><th>Public Date</th><th>Status</th></tr>
          </thead>
          <tbody>{pub_rows_html}</tbody>
        </table>
      </div>
      <div class="card">
        <h3>Bronze/Silver Cryptographic Evidence Provenance Ledger</h3>
        <table>
          <thead>
            <tr>
              <th>Evidence Source ID</th><th>Connector</th><th>Public Date</th><th>SHA-256</th><th>Primary URL</th>
            </tr>
          </thead>
          <tbody>{prov_rows}</tbody>
        </table>
      </div>
      <div class="card">
        <h3>19 Multidisciplinary Specialist Role Contracts</h3>
        <table>
          <thead><tr><th>Role ID</th><th>Pod</th><th>Responsibilities</th><th>Validation KPIs</th></tr></thead>
          <tbody>{role_rows_html}</tbody>
        </table>
      </div>
    </section>

    <section id="tab-profiles" class="tab-pane">{profiles_html}</section>

    <section id="tab-comparison" class="tab-pane">
      <div class="card">
        <h3>13-Dimension Explainable Study Similarity Matrix</h3>
        <p style="color:var(--muted)">
          Similarity scores quantify contextual overlap and never imply therapeutic equivalence or success probability.
        </p>
        <table>
          <thead>
            <tr>
              <th>Type</th><th>Query Study</th><th>Reference Study</th>
              <th>Similarity</th><th>Coverage</th><th>Borrowing Justified</th>
            </tr>
          </thead>
          <tbody>{sim_html}</tbody>
        </table>
      </div>
    </section>

    <section id="tab-failures" class="tab-pane">
      <div class="card">
        <h3>Multidimensional Outcome Taxonomy (S01-S05 / F01-F12 / U01-U05)</h3>
        <p style="color:var(--muted)">
          Missing, unpublished, or ongoing outcomes are classified U01/U02 and never treated as failures.
        </p>
        <table>
          <thead>
            <tr>
              <th>Drug</th><th>Indication</th><th>Codes</th>
              <th>Failure Scope</th><th>Rationale</th><th>Supporting Sources</th>
            </tr>
          </thead>
          <tbody>{outcomes_html}</tbody>
        </table>
      </div>
      <div class="card">
        <h3>Independent Adversarial Challenger Findings</h3>
        <table>
          <thead>
            <tr>
              <th>Type</th><th>Drug</th><th>Category</th>
              <th>Severity</th><th>Counter-Evidence</th><th>Recommended Status</th>
            </tr>
          </thead>
          <tbody>{challenge_rows}</tbody>
        </table>
      </div>
    </section>

    <section id="tab-confidence" class="tab-pane">{conf_html}</section>

    <section id="tab-models" class="tab-pane">
      <div class="card">
        <h3>Detected Local Compute Resources</h3>
        <p>
          <strong>CPUs:</strong> {hw.cpu_count} vCPU |
          <strong>Total RAM:</strong> {hw.total_ram_mib} MiB (Avail: {hw.available_ram_mib} MiB) |
          <strong>GPU:</strong> {hw.gpu_available} |
          <strong>Mode:</strong> <code>{_esc(hw.recommended_execution_mode)}</code>
        </p>
      </div>
      <div class="card">
        <h3>Revision-Pinned Self-Hosted Biological &amp; Medical AI Registry ({len(all_models)} Models)</h3>
        <table>
          <thead>
            <tr>
              <th>Model ID</th><th>HF Repo</th><th>Pinned SHA</th><th>Tier</th>
              <th>Scale</th><th>License</th><th>Comm-Safe</th><th>Cutoff</th>
            </tr>
          </thead>
          <tbody>{model_rows}</tbody>
        </table>
      </div>
    </section>
  </main>
  <script>
    function showTab(name, btn) {{
      document.querySelectorAll('.tab-pane').forEach(el => el.classList.remove('active'));
      document.querySelectorAll('#tabs button').forEach(el => el.classList.remove('active'));
      document.getElementById('tab-' + name).classList.add('active');
      btn.classList.add('active');
    }}
  </script>
</body>
</html>
"""
    output_path.write_text(doc, encoding="utf-8")
    return output_path
