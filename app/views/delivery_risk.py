"""Page 2: AI Delivery Risk Prediction — Chronological Evaluation & Live Scorer."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.data_access import load_json_artifact
from app.theme import (
    CRIMSON,
    NAVY,
    TEAL,
    render_kpi_card,
    render_page_header,
    style_fig,
)
from src.ml.predict import predict_delivery_risk


def render() -> None:
    render_page_header(
        "AI Delivery Risk Prediction",
        "Leakage-free chronological classification pipeline predicting late delivery probability at order placement time.",
    )

    meta = load_json_artifact("model_metadata.json")
    if not meta:
        st.error("Model metadata not found. Run `python scripts/run_training.py` first.")
        return

    champ = meta["champion_model"]
    champ_test = meta["model_results"][champ]["test_metrics_05"]
    champ_tuned = meta["model_results"][champ]["test_metrics_tuned"]
    split = meta["split_strategy"]

    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        render_kpi_card("Champion Model", champ.replace("_", " ").title(), "Selected on Validation set", "navy")
    with k2:
        render_kpi_card("Test ROC-AUC", f"{champ_test['roc_auc']:.4f}", f"PR-AUC: {champ_test['pr_auc']:.4f}", "teal")
    with k3:
        render_kpi_card("Test F1 (t=0.50)", f"{champ_test['f1']:.4f}", f"Tuned F1: {champ_tuned['f1']:.4f}", "")
    with k4:
        render_kpi_card("Brier Score", f"{champ_test['brier_score']:.4f}", f"ECE: {champ_test['ece']:.4f}", "amber")
    with k5:
        render_kpi_card("Test Cohort", f"{split['test_rows']:,}", f"Late rate: {split['test_late_rate_pct']}%", "navy")

    # Interactive Live Prediction Scorer (Top-level interactive experience)
    st.markdown("### Live Order Risk Scorer")
    st.markdown(
        """
        <div class="nx-callout">
            Enter order-placement attributes below to receive an estimated late delivery probability, risk tier,
            local SHAP feature attributions, and recommended operational actions.
            <strong>All predictions are model estimates, not guarantees.</strong>
        </div>
        """,
        unsafe_allow_html=True,
    )

    opts = meta.get("feature_options", {})
    with st.form("risk_scorer_form"):
        c1, c2, c3, c4 = st.columns(4)
        shipping_mode = c1.selectbox("Shipping Mode", opts.get("shipping_mode", ["Standard Class", "Second Class", "First Class", "Same Day"]))
        market = c2.selectbox("Market", opts.get("market", ["Europe", "LATAM", "Pacific Asia", "USCA", "Africa"]))
        order_region = c3.selectbox("Order Region", opts.get("order_region", ["Western Europe"]))
        customer_segment = c4.selectbox("Customer Segment", opts.get("customer_segment", ["Consumer", "Corporate", "Home Office"]))

        c5, c6, c7, c8 = st.columns(4)
        payment_type = c5.selectbox("Payment Type", opts.get("payment_type", ["DEBIT", "TRANSFER", "CASH", "PAYMENT"]))
        department_name = c6.selectbox("Department", opts.get("department_name", ["Fan Shop"]))
        category_name = c7.selectbox("Category", opts.get("category_name", ["Cleats"]))
        customer_country = c8.selectbox("Customer Country", opts.get("customer_country", ["United States", "Puerto Rico"]))

        c9, c10, c11, c12 = st.columns(4)
        unit_price = c9.number_input("Unit Price ($)", min_value=1.0, max_value=10000.0, value=199.99, step=10.0)
        quantity = c10.number_input("Quantity", min_value=1, max_value=50, value=1, step=1)
        discount_pct = c11.slider("Discount Rate (%)", min_value=0, max_value=50, value=10, step=1)
        order_date_input = c12.text_input("Order Timestamp", value="2017-10-15 14:00:00")

        submitted = st.form_submit_button("Predict Late Delivery Risk", type="primary")

    if submitted:
        payload = {
            "shipping_mode": shipping_mode,
            "market": market,
            "order_region": order_region,
            "customer_segment": customer_segment,
            "payment_type": payment_type,
            "department_name": department_name,
            "category_name": category_name,
            "customer_country": customer_country,
            "customer_state_clean": "CA",
            "unit_price": float(unit_price),
            "quantity": int(quantity),
            "discount_rate": float(discount_pct) / 100.0,
            "order_date": order_date_input,
        }
        try:
            pred = predict_delivery_risk(payload)
            prob_pct = pred["late_delivery_probability_pct"]
            accent = "crimson" if prob_pct >= 75 else "amber" if prob_pct >= 50 else "teal"

            rc1, rc2 = st.columns([1, 1.5])
            with rc1:
                render_kpi_card(
                    "Estimated Late Delivery Probability",
                    f"{prob_pct:.1f}%",
                    f"Risk Tier: {pred['risk_classification']} | Model: {pred['model_used']}",
                    accent,
                )
                st.markdown("**Suggested Operational Actions:**")
                for act in pred["suggested_actions"]:
                    st.markdown(f"- {act}")
                st.caption(pred["disclaimer"])

            with rc2:
                factors = pred["major_contributing_factors"]
                if factors:
                    fdf = pd.DataFrame(factors).sort_values("shap_contribution", ascending=True)
                    fig_loc = go.Figure(
                        go.Bar(
                            y=[f"{r['feature']} = {r['value']}" for _, r in fdf.iterrows()],
                            x=fdf["shap_contribution"],
                            orientation="h",
                            marker_color=[CRIMSON if v > 0 else TEAL for v in fdf["shap_contribution"]],
                            text=[f"{v:+.3f}" for v in fdf["shap_contribution"]],
                            textposition="outside",
                        )
                    )
                    fig_loc.update_layout(xaxis_title="SHAP Log-Odds Contribution (+ raises risk, − lowers risk)", hovermode="y")
                    st.plotly_chart(style_fig(fig_loc, "Local Factor Contributions (This Order)", 310), use_container_width=True)
        except Exception as exc:
            st.error(f"Prediction error: {exc}")

    # Model Evaluation & Benchmark Comparison
    st.markdown("### Chronological Model Benchmark (Unseen Future Test Set)")
    rows = []
    for mname, mres in meta["model_results"].items():
        tm = mres["test_metrics_05"]
        rows.append(
            {
                "Model": mname.replace("_", " ").title(),
                "Val ROC-AUC": mres["val_metrics_05"]["roc_auc"],
                "Test ROC-AUC": tm["roc_auc"],
                "Test PR-AUC": tm["pr_auc"],
                "Precision": tm["precision"],
                "Recall": tm["recall"],
                "F1 (0.50)": tm["f1"],
                "Tuned Thr": mres["val_tuned_threshold"],
                "F1 (Tuned)": mres["test_metrics_tuned"]["f1"],
                "Brier Score": tm["brier_score"],
                "Log Loss": tm["log_loss"],
                "ECE": tm["ece"],
            }
        )
    st.dataframe(pd.DataFrame(rows).sort_values("Test ROC-AUC", ascending=False), use_container_width=True, hide_index=True)

    # Diagnostic Curves: ROC, PR, Calibration
    c_roc, c_pr, c_cal = st.columns(3)
    with c_roc:
        fig_roc = go.Figure()
        for mname, mres in meta["model_results"].items():
            rc = mres["test_metrics_05"]["roc_curve"]
            fig_roc.add_trace(go.Scatter(x=rc["fpr"], y=rc["tpr"], mode="lines", name=mname.replace("_", " ").title()))
        fig_roc.add_trace(go.Scatter(x=[0, 1], y=[0, 1], mode="lines", name="Random", line=dict(dash="dash", color="#94A3B8")))
        fig_roc.update_layout(xaxis_title="False Positive Rate", yaxis_title="True Positive Rate")
        st.plotly_chart(style_fig(fig_roc, "ROC Curves (Test Set)", 320), use_container_width=True)

    with c_pr:
        fig_pr = go.Figure()
        for mname, mres in meta["model_results"].items():
            pc = mres["test_metrics_05"]["pr_curve"]
            fig_pr.add_trace(go.Scatter(x=pc["recall"], y=pc["precision"], mode="lines", name=mname.replace("_", " ").title()))
        fig_pr.update_layout(xaxis_title="Recall", yaxis_title="Precision")
        st.plotly_chart(style_fig(fig_pr, "Precision-Recall Curves", 320), use_container_width=True)

    with c_cal:
        fig_cal = go.Figure()
        for mname, mres in meta["model_results"].items():
            cc = mres["test_metrics_05"]["calibration_curve"]
            fig_cal.add_trace(go.Scatter(x=cc["mean_predicted"], y=cc["fraction_positive"], mode="lines+markers", name=mname.replace("_", " ").title()))
        fig_cal.add_trace(go.Scatter(x=[0, 1], y=[0, 1], mode="lines", name="Perfect", line=dict(dash="dash", color="#94A3B8")))
        fig_cal.update_layout(xaxis_title="Mean Predicted Prob.", yaxis_title="Observed Late Fraction")
        st.plotly_chart(style_fig(fig_cal, "Calibration Curve", 320), use_container_width=True)

    # Confusion Matrix + SLA Ablation + Business Error Cost
    cm_col, abl_col = st.columns([1, 1.3])
    with cm_col:
        cm = champ_test["confusion_matrix"]
        fig_cm = go.Figure(
            data=go.Heatmap(
                z=[[cm["tn"], cm["fp"]], [cm["fn"], cm["tp"]]],
                x=["Pred: On-Time (0)", "Pred: Late (1)"],
                y=["Actual: On-Time (0)", "Actual: Late (1)"],
                colorscale=[[0, "#EFF6FF"], [1, NAVY]],
                text=[[f"TN: {cm['tn']:,}", f"FP: {cm['fp']:,}"], [f"FN: {cm['fn']:,}", f"TP: {cm['tp']:,}"]],
                texttemplate="%{text}",
                showscale=False,
            )
        )
        st.plotly_chart(style_fig(fig_cm, f"Confusion Matrix — {champ} (t=0.50)", 300), use_container_width=True)

    with abl_col:
        abl = meta["sla_ablation_test"]
        st.markdown(
            f"""
            <div class="nx-callout warn">
                <strong>SLA Ablation Test (Scientific Rigor):</strong><br/>
                Without <code>shipping_mode</code>, <code>days_for_shipment_scheduled</code>, or <code>is_priority_shipping</code>,
                Logistic Regression test ROC-AUC drops to <strong>{abl['metrics']['roc_auc']:.4f}</strong>
                (PR-AUC: <strong>{abl['metrics']['pr_auc']:.4f}</strong>).<br/>
                {abl['interpretation']}
            </div>
            """,
            unsafe_allow_html=True,
        )
        err = meta["business_error_cost"]
        st.markdown(f"**Business Cost of False Positives:** {err['false_positive']}")
        st.markdown(f"**Business Cost of False Negatives:** {err['false_negative']}")

    with st.expander("Leakage Prevention Audit — Excluded Features"):
        excl_rows = [{"Column": k, "Reason Excluded": v} for k, v in meta["excluded_leakage_features"].items()]
        st.dataframe(pd.DataFrame(excl_rows), use_container_width=True, hide_index=True)
