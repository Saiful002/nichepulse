"""SignalIntel HTML Report Preview Renderer, ReportLab PDF Generator & PDF Quality Validator."""

from __future__ import annotations

import html
import io
import re
from typing import Any

from reportlab.graphics.charts.barcharts import HorizontalBarChart
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.core.config import Settings

BRAND_TEAL = colors.HexColor("#0F766E")
BRAND_DARK = colors.HexColor("#0F172A")
SLATE_MUTED = colors.HexColor("#475569")
SLATE_BORDER = colors.HexColor("#CBD5E1")
SLATE_BG = colors.HexColor("#F8FAFC")


def _esc(val: Any) -> str:
    return html.escape(str(val or ""), quote=True)


def _render_svg_bar_chart(title: str, items: list[tuple[str, float]], unit: str = "") -> str:
    """Render an inline, XSS-safe SVG horizontal bar chart when sufficient data exists."""
    if not items:
        return ""
    max_val = max(v for _, v in items) or 1.0
    row_h = 28
    height = 36 + len(items) * row_h
    bars = []
    for idx, (label, val) in enumerate(items[:8]):
        y = 28 + idx * row_h
        w = max(4, int((val / max_val) * 280))
        safe_lbl = _esc(label[:30])
        val_txt = _esc(f"{val:g}{unit}")
        bars.append(
            f'<text x="0" y="{y + 14}" font-size="11" fill="#334155">{safe_lbl}</text>'
            f'<rect x="170" y="{y + 2}" width="{w}" height="16" rx="4" fill="#0f766e" />'
            f'<text x="{176 + w}" y="{y + 14}" font-size="11" font-weight="600" fill="#0f172a">{val_txt}</text>'
        )
    return (
        f'<div class="chart-box"><div class="chart-title">{_esc(title)}</div>'
        f'<svg viewBox="0 0 520 {height}" width="100%" role="img" aria-label="{_esc(title)}">'
        + "".join(bars)
        + "</svg></div>"
    )


def render_report_html(snapshot: dict[str, Any]) -> str:
    """Render a responsive, print-friendly, XSS-safe SignalIntel HTML report preview (M06.33)."""
    meta = snapshot.get("metadata", {})
    kpis = snapshot.get("kpis", {})
    exec_sum = snapshot.get("executive_summary", {})
    sections = [s for s in snapshot.get("sections", []) if s.get("enabled", True)]
    insights = snapshot.get("insights", [])
    trends = snapshot.get("trends", [])
    pricing_by_ccy = snapshot.get("pricing_by_currency", {})
    sentiments = snapshot.get("sentiment_analyses", [])
    opportunities = snapshot.get("opportunities", [])
    recommendations = snapshot.get("recommendations", [])
    evidence_refs = snapshot.get("evidence_references", [])
    coverage = snapshot.get("data_coverage", {})
    hist = snapshot.get("historical_comparison", {})

    toc_links = "".join(
        f'<li><a href="#sec-{_esc(s["key"])}">{_esc(s["title"])}</a></li>' for s in sections
    )

    body_blocks: list[str] = []

    for sec in sections:
        key = sec["key"]
        title = sec["title"]
        include_charts = sec.get("include_charts", True)
        sec_html = f'<section id="sec-{_esc(key)}" class="section"><h2>{_esc(title)}</h2>'

        if key == "executive_summary":
            sec_html += f'<h3>{_esc(exec_sum.get("headline", "Executive Summary"))}</h3>'
            sec_html += f'<p class="lead">{_esc(exec_sum.get("overview", ""))}</p>'
            if meta.get("introduction_note"):
                sec_html += f'<div class="callout"><strong>Introduction:</strong> {_esc(meta["introduction_note"])}</div>'
            if meta.get("executive_notes"):
                sec_html += f'<div class="callout"><strong>Executive Notes:</strong> {_esc(meta["executive_notes"])}</div>'
            findings = exec_sum.get("key_findings", [])
            if findings:
                sec_html += "<h4>Key Findings</h4><ul>"
                for f in findings:
                    sec_html += (
                        f'<li><strong>{_esc(f.get("title"))}</strong> '
                        f'<span class="badge">{_esc(f.get("importance", "medium"))}</span>: '
                        f'{_esc(f.get("summary"))}</li>'
                    )
                sec_html += "</ul>"
            actions = exec_sum.get("recommended_actions", [])
            if actions:
                sec_html += "<h4>Next Steps to Investigate</h4><ul>"
                for a in actions:
                    sec_html += f"<li>{_esc(a)}</li>"
                sec_html += "</ul>"

        elif key == "market_overview":
            sec_html += (
                f"<p>Period-over-period comparison: Current period observed "
                f'<strong>{hist.get("current_period_insights", 0)}</strong> insights and '
                f'<strong>{hist.get("current_period_changes", 0)}</strong> detected changes '
                f'(previous period: {hist.get("previous_period_insights", 0)} insights, '
                f'{hist.get("previous_period_changes", 0)} changes).</p>'
            )
            if include_charts and snapshot.get("insights_by_category_counts"):
                chart_items = [
                    (k.replace("_", " ").title(), float(v))
                    for k, v in snapshot["insights_by_category_counts"].items()
                ]
                sec_html += _render_svg_bar_chart(
                    "Insights by Category (Observed Count)", chart_items
                )
            if trends:
                sec_html += "<table><thead><tr><th>Trend</th><th>Classification</th><th>Support</th><th>Summary</th></tr></thead><tbody>"
                for t in trends:
                    sec_html += (
                        f'<tr><td><strong>{_esc(t["title"])}</strong></td>'
                        f'<td>{_esc(t["classification"])}</td>'
                        f'<td>{_esc(t["evidence_support_level"].replace("_", " "))}</td>'
                        f'<td>{_esc(t["summary"])}</td></tr>'
                    )
                sec_html += "</tbody></table>"
            else:
                sec_html += '<p class="muted">No multi-period market trends met the observation threshold in this period.</p>'

        elif key == "competitor_activity":
            comp_ins = [i for i in insights if i["category"] == "competitor_strategy"]
            if comp_ins:
                for i in comp_ins:
                    sec_html += (
                        f'<div class="card"><h4>{_esc(i["title"])}</h4>'
                        f'<p>{_esc(i["summary"])}</p></div>'
                    )
            else:
                sec_html += (
                    '<p class="muted">No competitor strategy signals recorded in this window.</p>'
                )

        elif key == "product_launches":
            launch_ins = [i for i in insights if i["category"] == "product_launch"]
            if launch_ins:
                for i in launch_ins:
                    sec_html += (
                        f'<div class="card"><h4>{_esc(i["title"])}</h4>'
                        f'<p>{_esc(i["summary"])}</p></div>'
                    )
            else:
                sec_html += (
                    '<p class="muted">No new product discoveries recorded in this period.</p>'
                )

        elif key == "pricing_analysis":
            if pricing_by_ccy:
                for ccy, rows in pricing_by_ccy.items():
                    sec_html += f"<h4>Observed Prices ({_esc(ccy)} — Same-Currency Only)</h4>"
                    if include_charts and len(rows) >= 1:
                        chart_items = [
                            (
                                f'{r["competitor_name"]}: {r["product_name"][:18]}',
                                float(r["current_price"]),
                            )
                            for r in rows[:8]
                        ]
                        sec_html += _render_svg_bar_chart(
                            f"Observed Product Prices ({ccy})", chart_items, f" {ccy}"
                        )
                    sec_html += "<table><thead><tr><th>Competitor</th><th>Product</th><th>Price</th><th>Availability</th></tr></thead><tbody>"
                    for r in rows:
                        price_txt = f"{r['current_price']:.2f} {ccy}"
                        sec_html += (
                            f'<tr><td>{_esc(r["competitor_name"])}</td>'
                            f'<td>{_esc(r["product_name"])}</td>'
                            f"<td>{_esc(price_txt)}</td>"
                            f'<td>{_esc(r["availability_status"])}</td></tr>'
                        )
                    sec_html += "</tbody></table>"
            else:
                sec_html += '<p class="muted">No verified product price observations available in this period.</p>'

        elif key == "customer_sentiment":
            if sentiments:
                for s in sentiments:
                    sec_html += (
                        f'<div class="card"><p>Reviewed sample size: <strong>{s["review_count"]}</strong> '
                        f'(Positive: {s["positive_count"]}, Neutral: {s["neutral_count"]}, '
                        f'Negative: {s["negative_count"]}).</p>'
                        f'<p class="warn">{_esc(" ".join(s.get("limitations", [])))}</p></div>'
                    )
            else:
                sec_html += '<p class="muted">Insufficient authorized customer review data for sentiment or complaint analysis.</p>'

        elif key == "product_opportunities":
            if opportunities:
                if include_charts:
                    chart_items = [(o["title"][:28], float(o["score"])) for o in opportunities[:6]]
                    sec_html += _render_svg_bar_chart(
                        "Opportunity Scores (0-100)", chart_items, "/100"
                    )
                for o in opportunities:
                    sec_html += (
                        f'<div class="card"><h4>{_esc(o["title"])} '
                        f'<span class="badge">{o["score"]}/100 ({_esc(o["classification"])})</span></h4>'
                        f'<p>{_esc(o["description"])}</p>'
                        f'<p class="muted"><strong>Gap:</strong> {_esc(o.get("competitor_gap", "N/A"))} | '
                        f'<strong>Direction:</strong> {_esc(o.get("suggested_solution", "N/A"))}</p></div>'
                    )
            else:
                sec_html += '<p class="muted">No product opportunities scored in this period.</p>'

        elif key == "advertising_supplier":
            ad_sup = [i for i in insights if i["category"] in ("advertising", "supplier")]
            if ad_sup:
                for i in ad_sup:
                    sec_html += f'<div class="card"><h4>{_esc(i["title"])}</h4><p>{_esc(i["summary"])}</p></div>'
            else:
                sec_html += '<p class="muted">No authorized public advertising library or supplier directory observations available.</p>'

        elif key == "strategic_recommendations":
            if recommendations:
                for r in recommendations:
                    acts = "".join(f"<li>{_esc(a)}</li>" for a in r.get("suggested_actions", []))
                    sec_html += (
                        f'<div class="card"><h4>{_esc(r["title"])} '
                        f'<span class="badge">{_esc(r["priority"])}</span></h4>'
                        f'<p>{_esc(r["description"])}</p>'
                        + (f"<ul>{acts}</ul>" if acts else "")
                        + "</div>"
                    )
            else:
                sec_html += (
                    '<p class="muted">No strategic recommendations generated for this period.</p>'
                )

        elif key == "sources_methodology":
            sec_html += (
                f'<div class="callout"><strong>Scope &amp; Coverage:</strong> '
                f'{_esc(coverage.get("scope_disclaimer", ""))}<br/>'
                f'Monitored Competitors: <strong>{coverage.get("monitored_competitors", 0)}</strong> &middot; '
                f'Approved Sources: <strong>{coverage.get("approved_sources", 0)}</strong> &middot; '
                f'Valid Observations: <strong>{coverage.get("valid_observations", 0)}</strong> &middot; '
                f'Missing Categories: <strong>{_esc(", ".join(coverage.get("missing_evidence_categories", [])) or "None")}</strong></div>'
            )
            if evidence_refs:
                sec_html += "<h4>Traceable Evidence References</h4><table><thead><tr><th>Claim</th><th>Source URL</th><th>Observed</th></tr></thead><tbody>"
                for ev in evidence_refs[:30]:
                    sec_html += (
                        f'<tr><td>{_esc(ev["supported_claim"])}</td>'
                        f'<td><a href="{_esc(ev["source_url"])}" target="_blank" rel="noreferrer">{_esc(ev["source_url"])}</a></td>'
                        f'<td>{_esc(ev["observed_at"][:10])}</td></tr>'
                    )
                sec_html += "</tbody></table>"

        sec_html += "</section>"
        body_blocks.append(sec_html)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{_esc(meta.get("report_title", "SignalIntel Report"))} — SignalIntel</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; color: #0f172a; background: #f8fafc; margin: 0; padding: 24px; line-height: 1.6; }}
  .container {{ max-width: 960px; margin: 0 auto; background: #ffffff; border: 1px solid #e2e8f0; border-radius: 14px; overflow: hidden; }}
  .cover {{ background: linear-gradient(135deg, #0f172a 0%, #0f766e 100%); color: #ffffff; padding: 36px 40px; }}
  .brand {{ font-size: 13px; letter-spacing: 0.12em; text-transform: uppercase; opacity: 0.85; font-weight: 700; }}
  .cover h1 {{ margin: 10px 0 6px; font-size: 28px; }}
  .cover-meta {{ font-size: 13px; opacity: 0.9; display: flex; flex-wrap: wrap; gap: 16px; margin-top: 14px; }}
  .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; padding: 24px 40px; background: #f8fafc; border-bottom: 1px solid #e2e8f0; }}
  .kpi {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 14px; }}
  .kpi-label {{ font-size: 11px; text-transform: uppercase; color: #64748b; font-weight: 600; }}
  .kpi-val {{ font-size: 22px; font-weight: 700; color: #0f172a; margin-top: 4px; }}
  .toc {{ padding: 20px 40px; border-bottom: 1px solid #e2e8f0; }}
  .toc ul {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 6px 18px; padding-left: 18px; margin: 8px 0 0; font-size: 13px; }}
  .toc a {{ color: #0f766e; text-decoration: none; }}
  .content {{ padding: 24px 40px 40px; }}
  .section {{ margin-bottom: 32px; page-break-inside: avoid; }}
  .section h2 {{ font-size: 18px; border-bottom: 2px solid #0f766e; padding-bottom: 6px; margin-bottom: 14px; }}
  .card {{ border: 1px solid #e2e8f0; border-radius: 10px; padding: 14px 16px; margin-bottom: 12px; background: #fff; }}
  .card h4 {{ margin: 0 0 6px; font-size: 14px; }}
  .callout {{ background: #f0fdfa; border-left: 4px solid #0f766e; padding: 12px 16px; border-radius: 6px; font-size: 13px; margin: 12px 0; }}
  .badge {{ display: inline-block; background: #e2e8f0; color: #0f172a; border-radius: 999px; padding: 2px 8px; font-size: 11px; font-weight: 600; text-transform: capitalize; }}
  .chart-box {{ border: 1px solid #e2e8f0; border-radius: 10px; padding: 14px; margin: 14px 0; background: #fcfcfd; }}
  .chart-title {{ font-size: 12px; font-weight: 700; color: #334155; margin-bottom: 8px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; margin: 12px 0; }}
  th, td {{ border: 1px solid #e2e8f0; padding: 8px 10px; text-align: left; vertical-align: top; }}
  th {{ background: #f1f5f9; font-weight: 600; }}
  .muted {{ color: #64748b; font-size: 13px; }}
  .warn {{ color: #92400e; font-size: 12px; }}
  footer {{ padding: 18px 40px; border-top: 1px solid #e2e8f0; font-size: 12px; color: #64748b; display: flex; justify-content: space-between; flex-wrap: wrap; gap: 8px; }}
</style>
</head>
<body>
  <div class="container">
    <header class="cover">
      <div class="brand">SignalIntel &middot; Turn Market Signals Into Business Intelligence.</div>
      <h1>{_esc(meta.get("report_title", "Market Intelligence Report"))}</h1>
      <div class="cover-meta">
        <span><strong>Workspace:</strong> {_esc(meta.get("workspace_name"))}</span>
        <span><strong>Market:</strong> {_esc(meta.get("market"))}</span>
        <span><strong>Period:</strong> {_esc(str(meta.get("period_start", ""))[:10])} to {_esc(str(meta.get("period_end", ""))[:10])} ({_esc(meta.get("timezone", "UTC"))})</span>
        <span><strong>Generated:</strong> {_esc(str(meta.get("generated_at", ""))[:10])}</span>
      </div>
    </header>
    <div class="kpis">
      <div class="kpi"><div class="kpi-label">Insights Analyzed</div><div class="kpi-val">{kpis.get("total_insights", 0)}</div></div>
      <div class="kpi"><div class="kpi-label">Competitors</div><div class="kpi-val">{kpis.get("monitored_competitors", 0)}</div></div>
      <div class="kpi"><div class="kpi-label">Products Observed</div><div class="kpi-val">{kpis.get("products_observed", 0)}</div></div>
      <div class="kpi"><div class="kpi-label">Opportunities</div><div class="kpi-val">{kpis.get("opportunities_count", 0)}</div></div>
      <div class="kpi"><div class="kpi-label">Recommendations</div><div class="kpi-val">{kpis.get("recommendations_count", 0)}</div></div>
    </div>
    <nav class="toc">
      <strong>Table of Contents</strong>
      <ul>{toc_links}</ul>
    </nav>
    <main class="content">
      {"".join(body_blocks)}
    </main>
    <footer>
      <span>SignalIntel — {_esc(meta.get("confidentiality", "Confidential"))}</span>
      <span>Report Type: {_esc(meta.get("report_type", "").replace("_", " ").title())}</span>
    </footer>
  </div>
</body>
</html>"""


def _pdf_bar_chart(title: str, labels: list[str], values: list[float]) -> Drawing:
    drawing = Drawing(460, 150)
    drawing.add(String(0, 136, title, fontName="Helvetica-Bold", fontSize=10, fillColor=BRAND_DARK))
    bc = HorizontalBarChart()
    bc.x = 135
    bc.y = 15
    bc.height = 110
    bc.width = 300
    bc.data = [values]
    bc.categoryAxis.categoryNames = [lbl[:24] for lbl in labels]
    bc.categoryAxis.labels.fontSize = 8
    bc.valueAxis.valueMin = 0
    bc.valueAxis.labels.fontSize = 8
    bc.bars[0].fillColor = BRAND_TEAL
    drawing.add(bc)
    return drawing


def render_report_pdf(snapshot: dict[str, Any], settings: Settings) -> tuple[bytes, int]:
    """Generate a professional SignalIntel PDF using ReportLab (M06.26-M06.32)."""
    meta = snapshot.get("metadata", {})
    kpis = snapshot.get("kpis", {})
    exec_sum = snapshot.get("executive_summary", {})
    sections = [s for s in snapshot.get("sections", []) if s.get("enabled", True)]
    insights = snapshot.get("insights", [])
    trends = snapshot.get("trends", [])
    pricing_by_ccy = snapshot.get("pricing_by_currency", {})
    sentiments = snapshot.get("sentiment_analyses", [])
    opportunities = snapshot.get("opportunities", [])
    recommendations = snapshot.get("recommendations", [])
    evidence_refs = snapshot.get("evidence_references", [])
    coverage = snapshot.get("data_coverage", {})

    buf = io.BytesIO()
    page_counter = {"count": 0}

    def _on_page(canvas, doc) -> None:
        page_counter["count"] = max(page_counter["count"], doc.page)
        canvas.saveState()
        if doc.page > 1:
            canvas.setStrokeColor(SLATE_BORDER)
            canvas.setLineWidth(0.5)
            canvas.line(
                0.75 * inch,
                letter[1] - 0.65 * inch,
                letter[0] - 0.75 * inch,
                letter[1] - 0.65 * inch,
            )
            canvas.setFont("Helvetica-Bold", 8)
            canvas.setFillColor(BRAND_TEAL)
            canvas.drawString(0.75 * inch, letter[1] - 0.55 * inch, "SignalIntel")
            canvas.setFont("Helvetica", 8)
            canvas.setFillColor(SLATE_MUTED)
            canvas.drawRightString(
                letter[0] - 0.75 * inch,
                letter[1] - 0.55 * inch,
                str(meta.get("report_title", ""))[:65],
            )
            # Footer
            canvas.line(0.75 * inch, 0.65 * inch, letter[0] - 0.75 * inch, 0.65 * inch)
            canvas.drawString(
                0.75 * inch,
                0.48 * inch,
                f"Confidential | Period: {str(meta.get('period_start', ''))[:10]} to {str(meta.get('period_end', ''))[:10]}",
            )
            canvas.drawRightString(letter[0] - 0.75 * inch, 0.48 * inch, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        topMargin=0.85 * inch,
        bottomMargin=0.85 * inch,
        title=str(meta.get("report_title", "SignalIntel Report")),
        author="SignalIntel",
    )

    styles = getSampleStyleSheet()
    cover_brand = ParagraphStyle(
        "CoverBrand",
        parent=styles["Normal"],
        fontSize=12,
        textColor=BRAND_TEAL,
        fontName="Helvetica-Bold",
        spaceAfter=10,
    )
    cover_title = ParagraphStyle(
        "CoverTitle",
        parent=styles["Title"],
        fontSize=24,
        leading=29,
        textColor=BRAND_DARK,
        alignment=0,
        spaceAfter=10,
    )
    cover_sub = ParagraphStyle(
        "CoverSub", parent=styles["Normal"], fontSize=11, textColor=SLATE_MUTED, spaceAfter=20
    )
    h1 = ParagraphStyle(
        "H1",
        parent=styles["Heading1"],
        fontSize=15,
        textColor=BRAND_DARK,
        spaceBefore=14,
        spaceAfter=6,
        keepWithNext=True,
    )
    h2 = ParagraphStyle(
        "H2",
        parent=styles["Heading2"],
        fontSize=11.5,
        textColor=BRAND_TEAL,
        spaceBefore=8,
        spaceAfter=4,
        keepWithNext=True,
    )
    body = ParagraphStyle(
        "Body",
        parent=styles["Normal"],
        fontSize=9.5,
        leading=14,
        textColor=BRAND_DARK,
        spaceAfter=6,
    )
    muted = ParagraphStyle(
        "Muted",
        parent=styles["Normal"],
        fontSize=8.5,
        leading=12,
        textColor=SLATE_MUTED,
        spaceAfter=6,
    )

    story: list[Any] = []

    # Cover Page (M06.27)
    story.append(Spacer(1, 0.8 * inch))
    story.append(Paragraph("SIGNALINTEL", cover_brand))
    story.append(
        Paragraph(_esc(meta.get("report_title", "Market Intelligence Report")), cover_title)
    )
    story.append(Paragraph("Turn Market Signals Into Business Intelligence.", cover_sub))

    cover_rows = [
        ["Workspace / Business", str(meta.get("business_name", ""))],
        ["Report Category", str(meta.get("report_type", "")).replace("_", " ").title()],
        ["Target Market", str(meta.get("market", ""))],
        [
            "Reporting Period",
            f"{str(meta.get('period_start', ''))[:10]} to {str(meta.get('period_end', ''))[:10]} ({meta.get('timezone', 'UTC')})",
        ],
        ["Generated On", str(meta.get("generated_at", ""))[:10]],
        ["Classification", str(meta.get("confidentiality", "Confidential"))],
    ]
    cover_tbl = Table(cover_rows, colWidths=[1.8 * inch, 4.9 * inch])
    cover_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), SLATE_BG),
                ("TEXTCOLOR", (0, 0), (0, -1), SLATE_MUTED),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9.5),
                ("GRID", (0, 0), (-1, -1), 0.5, SLATE_BORDER),
                ("PADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(cover_tbl)
    story.append(Spacer(1, 0.35 * inch))

    kpi_tbl = Table(
        [
            ["Insights", "Competitors", "Products", "Opportunities", "Recommendations"],
            [
                str(kpis.get("total_insights", 0)),
                str(kpis.get("monitored_competitors", 0)),
                str(kpis.get("products_observed", 0)),
                str(kpis.get("opportunities_count", 0)),
                str(kpis.get("recommendations_count", 0)),
            ],
        ],
        colWidths=[1.34 * inch] * 5,
    )
    kpi_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), BRAND_TEAL),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 8.5),
                ("FONTSIZE", (0, 1), (-1, 1), 13),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("GRID", (0, 0), (-1, -1), 0.5, SLATE_BORDER),
                ("PADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(kpi_tbl)
    story.append(PageBreak())

    # Sections
    for sec in sections:
        key = sec["key"]
        title = sec["title"]
        include_charts = sec.get("include_charts", True)
        story.append(Paragraph(_esc(title), h1))

        if key == "executive_summary":
            story.append(Paragraph(_esc(exec_sum.get("headline", "Executive Summary")), h2))
            story.append(Paragraph(_esc(exec_sum.get("overview", "")), body))
            for f in exec_sum.get("key_findings", []):
                story.append(
                    Paragraph(
                        f"<b>{_esc(f.get('title'))}</b> ({_esc(f.get('importance', 'medium'))}): "
                        f"{_esc(f.get('summary'))}",
                        body,
                    )
                )
            if exec_sum.get("recommended_actions"):
                story.append(Paragraph("Recommended Next Steps", h2))
                for act in exec_sum["recommended_actions"]:
                    story.append(Paragraph(f"&bull; {_esc(act)}", body))

        elif key == "market_overview":
            cat_counts = snapshot.get("insights_by_category_counts", {})
            if include_charts and cat_counts:
                lbls = [k.replace("_", " ").title() for k in cat_counts]
                vals = [float(v) for v in cat_counts.values()]
                story.append(
                    KeepTogether([_pdf_bar_chart("Insights by Category", lbls[:6], vals[:6])])
                )
                story.append(Spacer(1, 0.1 * inch))
            if trends:
                for t in trends:
                    story.append(
                        Paragraph(
                            f"<b>{_esc(t['title'])}</b> ({_esc(t['classification'])}): {_esc(t['summary'])}",
                            body,
                        )
                    )
            else:
                story.append(Paragraph("No market trends met the threshold in this period.", muted))

        elif key == "competitor_activity":
            items = [i for i in insights if i["category"] == "competitor_strategy"]
            if items:
                for i in items:
                    story.append(
                        Paragraph(f"<b>{_esc(i['title'])}</b>: {_esc(i['summary'])}", body)
                    )
            else:
                story.append(Paragraph("No competitor strategy insights in this period.", muted))

        elif key == "product_launches":
            items = [i for i in insights if i["category"] == "product_launch"]
            if items:
                for i in items:
                    story.append(
                        Paragraph(f"<b>{_esc(i['title'])}</b>: {_esc(i['summary'])}", body)
                    )
            else:
                story.append(Paragraph("No product launches observed in this period.", muted))

        elif key == "pricing_analysis":
            if pricing_by_ccy:
                for ccy, rows in pricing_by_ccy.items():
                    story.append(Paragraph(f"Observed Product Pricing ({_esc(ccy)})", h2))
                    tbl_data = [["Competitor", "Product", f"Price ({ccy})", "Status"]]
                    for r in rows[:15]:
                        tbl_data.append(
                            [
                                str(r["competitor_name"])[:24],
                                str(r["product_name"])[:38],
                                f"{r['current_price']:.2f}",
                                str(r["availability_status"]),
                            ]
                        )
                    ptbl = Table(
                        tbl_data,
                        colWidths=[1.5 * inch, 3.0 * inch, 1.0 * inch, 1.2 * inch],
                        repeatRows=1,
                    )
                    ptbl.setStyle(
                        TableStyle(
                            [
                                ("BACKGROUND", (0, 0), (-1, 0), SLATE_BG),
                                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                                ("GRID", (0, 0), (-1, -1), 0.4, SLATE_BORDER),
                                ("PADDING", (0, 0), (-1, -1), 5),
                            ]
                        )
                    )
                    story.append(ptbl)
                    story.append(Spacer(1, 0.1 * inch))
            else:
                story.append(Paragraph("No verified pricing observations in this period.", muted))

        elif key == "customer_sentiment":
            if sentiments:
                for s in sentiments:
                    story.append(
                        Paragraph(
                            f"Reviews analyzed: {s['review_count']} "
                            f"(+{s['positive_count']} / ={s['neutral_count']} / -{s['negative_count']}). "
                            f"{_esc(' '.join(s.get('limitations', [])))}",
                            body,
                        )
                    )
            else:
                story.append(
                    Paragraph("Insufficient authorized review data for sentiment analysis.", muted)
                )

        elif key == "product_opportunities":
            if opportunities:
                if include_charts:
                    lbls = [o["title"] for o in opportunities[:6]]
                    vals = [float(o["score"]) for o in opportunities[:6]]
                    story.append(
                        KeepTogether([_pdf_bar_chart("Opportunity Scores (0-100)", lbls, vals)])
                    )
                for o in opportunities:
                    story.append(
                        Paragraph(
                            f"<b>{_esc(o['title'])}</b> — Score {o['score']}/100 ({_esc(o['classification'])}): "
                            f"{_esc(o['description'])}",
                            body,
                        )
                    )
            else:
                story.append(
                    Paragraph("No product opportunities identified in this period.", muted)
                )

        elif key == "advertising_supplier":
            items = [i for i in insights if i["category"] in ("advertising", "supplier")]
            if items:
                for i in items:
                    story.append(
                        Paragraph(f"<b>{_esc(i['title'])}</b>: {_esc(i['summary'])}", body)
                    )
            else:
                story.append(
                    Paragraph(
                        "No authorized advertising or supplier observations available.", muted
                    )
                )

        elif key == "strategic_recommendations":
            if recommendations:
                for r in recommendations:
                    story.append(
                        Paragraph(
                            f"<b>{_esc(r['title'])}</b> ({_esc(r['priority'])}): {_esc(r['description'])}",
                            body,
                        )
                    )
            else:
                story.append(Paragraph("No strategic recommendations generated.", muted))

        elif key == "sources_methodology":
            story.append(Paragraph(_esc(coverage.get("scope_disclaimer", "")), body))
            story.append(
                Paragraph(
                    f"Monitored Competitors: {coverage.get('monitored_competitors', 0)} | "
                    f"Approved Sources: {coverage.get('approved_sources', 0)} | "
                    f"Valid Observations: {coverage.get('valid_observations', 0)} | "
                    f"Missing Categories: {', '.join(coverage.get('missing_evidence_categories', [])) or 'None'}",
                    muted,
                )
            )
            for ev in evidence_refs[:20]:
                story.append(
                    Paragraph(
                        f"&bull; <b>{_esc(ev['supported_claim'])}</b> — {_esc(ev['source_url'])} ({_esc(ev['observed_at'][:10])})",
                        muted,
                    )
                )

    doc.build(story, onFirstPage=_on_page, onLaterPages=_on_page)
    pdf_bytes = buf.getvalue()
    return pdf_bytes, max(1, page_counter["count"])


def validate_pdf_bytes(
    pdf_bytes: bytes, *, page_count: int, settings: Settings
) -> tuple[bool, str | None]:
    """Validate generated PDF structural integrity, page count, and file size limits (M06.32)."""
    if not pdf_bytes or len(pdf_bytes) < 500:
        return False, "Generated PDF is empty or unexpectedly small."
    if not pdf_bytes.startswith(b"%PDF-"):
        return False, "Generated file is missing valid %PDF- header."
    if b"%%EOF" not in pdf_bytes[-1024:]:
        return False, "Generated PDF is missing %%EOF trailer."
    max_bytes = settings.report_max_pdf_size_mb * 1024 * 1024
    if len(pdf_bytes) > max_bytes:
        return (
            False,
            f"Generated PDF exceeds maximum size limit ({settings.report_max_pdf_size_mb} MB).",
        )
    if page_count < 1 or page_count > settings.report_max_pages:
        return (
            False,
            f"Generated PDF page count ({page_count}) is outside allowed bounds (1..{settings.report_max_pages}).",
        )
    # Verify basic page object presence
    if not re.search(rb"/Type\s*/Page\b", pdf_bytes):
        return False, "Generated PDF contains no valid page objects."
    return True, None
