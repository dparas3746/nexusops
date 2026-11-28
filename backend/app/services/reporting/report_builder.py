from datetime import datetime, timezone
import io
from typing import Any, Dict, List
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.models.entities import (
    AnomalyResult,
    Dataset,
    ModelExperiment,
    ModelMetric,
    ModelVersion,
    OptimizationRun,
)
from app.services.analytics.domain_bi import (
    compute_customer_intelligence,
    compute_financial_intelligence,
    compute_product_intelligence,
)
from app.services.analytics.overview import compute_executive_overview


REPORT_TITLES = {
    "executive_performance": "Executive Performance Intelligence Report",
    "financial_intelligence": "Enterprise Financial Intelligence Report",
    "customer_analytics": "Customer Intelligence & Retention Report",
    "product_profitability": "Product Profitability & Inventory Report",
    "ml_evaluation": "Machine Learning Model Evaluation Report",
    "dl_evaluation": "Deep Learning (PyTorch) Evaluation Report",
    "business_anomaly": "Business Anomaly Detection Audit Report",
    "decision_optimization": "OR-Tools Decision Optimization Report",
}


def build_report_payload(
    report_type: str,
    ds: Dataset,
    df: pd.DataFrame,
    db: Session,
    org_id: str,
) -> Dict[str, Any]:
    title = REPORT_TITLES.get(report_type, "NexusOps Business Intelligence Report")
    sections: List[Dict[str, Any]] = []
    flat_rows: List[Dict[str, Any]] = []
    recommendations: List[str] = []

    if report_type == "executive_performance":
        ov = compute_executive_overview(df)
        kpis = ov.get("kpis", {})
        sections.append(
            {
                "heading": "Executive KPI Summary",
                "rows": [
                    ["Total Revenue", f"{kpis.get('total_revenue', 0):,.2f}"],
                    ["Total Profit", f"{kpis['total_profit']:,.2f}" if kpis.get("total_profit") is not None else "Unavailable (no cost data)"],
                    ["Gross Margin %", f"{kpis['gross_profit_margin_pct']}%" if kpis.get("gross_profit_margin_pct") is not None else "N/A"],
                    ["Total Orders", str(kpis.get("total_orders", 0))],
                    ["Average Order Value", f"{kpis.get('average_order_value', 0):,.2f}"],
                    ["Active Customers", str(kpis.get("active_customers", 0))],
                    ["Retention Rate", f"{kpis.get('customer_retention_rate_pct')}%" if kpis.get("customer_retention_rate_pct") is not None else "N/A"],
                    ["Historical Avg CLV", f"{kpis.get('historical_customer_lifetime_value')}"],
                ],
            }
        )
        cats = ov.get("charts", {}).get("revenue_by_category", [])
        if cats:
            sections.append(
                {
                    "heading": "Top Categories by Revenue",
                    "rows": [["Category", "Revenue", "Share %", "Orders"]] + [
                        [c["category"], f"{c['revenue']:,.2f}", f"{c['share_pct']}%", str(c["orders"])] for c in cats[:8]
                    ],
                }
            )
            flat_rows = cats
        leak = kpis.get("revenue_leakage", {})
        recommendations = [
            f"Address estimated revenue leakage of {leak.get('estimated_leakage_value', 0):,.2f} across {leak.get('flagged_records', 0)} flagged orders.",
            "Focus budget optimization on top-margin categories identified in the breakdown above.",
        ]

    elif report_type == "financial_intelligence":
        fin = compute_financial_intelligence(df)
        s = fin.get("summary", {})
        sections.append(
            {
                "heading": "Financial Performance Overview",
                "rows": [
                    ["Total Revenue", f"{s.get('total_revenue', 0):,.2f}"],
                    ["Total Profit", f"{s['total_profit']:,.2f}" if s.get("total_profit") is not None else "Unavailable"],
                    ["Total Expenses", f"{s['total_expenses']:,.2f}" if s.get("total_expenses") is not None else "Unavailable"],
                    ["Gross Margin %", f"{s['gross_margin_pct']}%" if s.get("gross_margin_pct") is not None else "N/A"],
                    ["Negative Margin Orders", str(s.get("negative_margin_orders", "N/A"))],
                ],
            }
        )
        flat_rows = fin.get("by_region", []) or fin.get("by_category", [])
        if flat_rows:
            sections.append(
                {
                    "heading": "Regional Financial Breakdown",
                    "rows": [["Region/Category", "Revenue", "Profit", "Margin %"]] + [
                        [r.get("region") or r.get("category"), f"{r['revenue']:,.2f}", str(r.get("profit", "N/A")), str(r.get("margin_pct", "N/A"))]
                        for r in flat_rows[:10]
                    ],
                }
            )
        recommendations = ["Review discount bands exceeding 25% where margin erosion or negative-margin transactions occur."]

    elif report_type == "customer_analytics":
        cust = compute_customer_intelligence(df)
        s = cust.get("summary", {})
        sections.append(
            {
                "heading": "Customer Portfolio Summary",
                "rows": [
                    ["Total Customers", str(s.get("total_customers", 0))],
                    ["Repeat Customers", str(s.get("repeat_customers", 0))],
                    ["Repeat Purchase Rate", f"{s.get('repeat_rate_pct', 0)}%"],
                    ["Avg Historical Spend", f"{s.get('avg_historical_spend', 0):,.2f}"],
                    ["Observed Churn Rate", f"{s['observed_churn_rate_pct']}%" if s.get("observed_churn_rate_pct") is not None else "Not available in dataset"],
                ],
            }
        )
        flat_rows = cust.get("top_customers", [])
        recommendations = ["Prioritize retention budget toward high-spend customers showing elevated support tickets or lengthening order gaps."]

    elif report_type == "product_profitability":
        prod = compute_product_intelligence(df)
        prods = prod.get("products", [])
        sections.append(
            {
                "heading": "Top Products by Revenue & Margin",
                "rows": [["Product", "Category", "Revenue", "Margin %", "Inventory Status"]] + [
                    [p["product"], p["category"], f"{p['revenue']:,.2f}", str(p.get("margin_pct", "N/A")), p["inventory_status"]]
                    for p in prods[:12]
                ],
            }
        )
        flat_rows = prods
        recommendations = ["Initiate OR-Tools reorder optimization for SKUs flagged as 'Reorder Risk'."]

    elif report_type in ("ml_evaluation", "dl_evaluation"):
        paradigm = "ml" if report_type == "ml_evaluation" else "dl"
        exps = (
            db.query(ModelExperiment)
            .filter(ModelExperiment.organization_id == org_id, ModelExperiment.paradigm == paradigm)
            .order_by(ModelExperiment.created_at.desc())
            .limit(15)
            .all()
        )
        rows_tbl = [["Experiment", "Task", "Algorithm", "Duration (s)", "Key Test Metric"]]
        for e in exps:
            mv = db.query(ModelVersion).filter(ModelVersion.experiment_id == e.id).first()
            metrics = db.query(ModelMetric).filter(ModelMetric.model_version_id == mv.id).all() if mv else []
            test_m = {m.metric_name: m.metric_value for m in metrics if m.split in ("test", "validation", "full")}
            m_str = ", ".join(f"{k}={v}" for k, v in list(test_m.items())[:3]) or "N/A"
            rows_tbl.append([e.name, e.task_type, e.algorithm, str(e.training_duration_sec), m_str])
            flat_rows.append({"name": e.name, "task_type": e.task_type, "algorithm": e.algorithm, **test_m})
        sections.append({"heading": f"{paradigm.upper()} Model Evaluation Ledger", "rows": rows_tbl})
        recommendations = ["Validate top-performing models via SHAP feature attribution before promoting to production stage."]

    elif report_type == "business_anomaly":
        anoms = (
            db.query(AnomalyResult)
            .filter(AnomalyResult.organization_id == org_id, AnomalyResult.dataset_id == ds.id, AnomalyResult.is_anomaly.is_(True))
            .order_by(AnomalyResult.anomaly_score.desc())
            .limit(25)
            .all()
        )
        rows_tbl = [["Record Ref", "Detector", "Score", "Threshold", "Explanation"]]
        for a in anoms:
            rows_tbl.append([a.record_ref, a.detector, str(a.anomaly_score), str(a.threshold), a.explanation_text[:90]])
            flat_rows.append({"record_ref": a.record_ref, "detector": a.detector, "score": a.anomaly_score, "threshold": a.threshold})
        sections.append({"heading": "Flagged Statistical Anomalies (Analyst Review Required)", "rows": rows_tbl})
        recommendations = ["Review flagged transactions individually; statistical anomalies indicate unusual patterns rather than confirmed fraud."]

    elif report_type == "decision_optimization":
        runs = (
            db.query(OptimizationRun)
            .filter(OptimizationRun.organization_id == org_id)
            .order_by(OptimizationRun.created_at.desc())
            .limit(10)
            .all()
        )
        rows_tbl = [["Type", "Solver Status", "Objective Value", "Created At"]]
        for r in runs:
            rows_tbl.append([r.optimization_type, r.solver_status, f"{r.objective_value:,.2f}", r.created_at.strftime("%Y-%m-%d %H:%M")])
            flat_rows.append({"type": r.optimization_type, "status": r.solver_status, "objective": r.objective_value})
        sections.append({"heading": "OR-Tools Optimization Run History", "rows": rows_tbl})
        recommendations = ["Compare recommended allocations against current spend using the Scenario Simulator prior to execution."]

    return {
        "title": title,
        "report_type": report_type,
        "dataset_name": ds.name,
        "dataset_id": ds.id,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "sections": sections,
        "recommendations": recommendations,
        "flat_rows": flat_rows or [{"report": title, "dataset": ds.name, "status": "generated"}],
    }


def render_pdf_bytes(payload: Dict[str, Any]) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, topMargin=0.6 * inch, bottomMargin=0.6 * inch)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("NexusTitle", parent=styles["Heading1"], fontSize=18, textColor=colors.HexColor("#0F172A"), spaceAfter=6)
    h2_style = ParagraphStyle("NexusH2", parent=styles["Heading2"], fontSize=13, textColor=colors.HexColor("#1D4ED8"), spaceBefore=12, spaceAfter=6)
    meta_style = ParagraphStyle("NexusMeta", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#475569"), spaceAfter=10)
    body_style = ParagraphStyle("NexusBody", parent=styles["Normal"], fontSize=10, textColor=colors.HexColor("#1E293B"), spaceAfter=4)

    story = [
        Paragraph("NEXUSOPS — ENTERPRISE DECISION INTELLIGENCE", meta_style),
        Paragraph(payload["title"], title_style),
        Paragraph(
            f"Dataset: {payload['dataset_name']} ({payload['dataset_id']}) | Generated: {payload['generated_at']}",
            meta_style,
        ),
        Spacer(1, 6),
    ]

    for sec in payload.get("sections", []):
        story.append(Paragraph(sec["heading"], h2_style))
        rows = sec.get("rows", [])
        if rows:
            t = Table(rows, repeatRows=1)
            t.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                        ("PADDING", (0, 0), (-1, -1), 5),
                    ]
                )
            )
            story.append(t)
            story.append(Spacer(1, 8))

    if payload.get("recommendations"):
        story.append(Paragraph("Actionable Business Recommendations", h2_style))
        for rec in payload["recommendations"]:
            story.append(Paragraph(f"• {rec}", body_style))

    story.append(Spacer(1, 10))
    story.append(
        Paragraph(
            "Note: All analytics, ML/DL metrics, SHAP attributions, and optimization outputs are computed directly from the referenced dataset and trained artifacts.",
            meta_style,
        )
    )

    doc.build(story)
    return buf.getvalue()


def render_csv_bytes(payload: Dict[str, Any]) -> bytes:
    df = pd.DataFrame(payload.get("flat_rows", []))
    return df.to_csv(index=False).encode("utf-8")

