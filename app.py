import streamlit as st
import pandas as pd
import numpy as np
import altair as alt

# ─── Page config ────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Olist E-Commerce Dashboard",
    page_icon="🛒",
    layout="wide",
)

# ─── Custom CSS ─────────────────────────────────────────────────────────────
st.markdown("""
<style>
    .main { background-color: #0f1117; }
    .block-container { padding-top: 2rem; padding-bottom: 2rem; }
    h1 { color: #F5A623; font-size: 2.2rem !important; }
    h2 { color: #F5A623; font-size: 1.3rem !important; border-bottom: 1px solid #2a2d3a; padding-bottom: 0.4rem; }
    .metric-card {
        background: #1c1f2e;
        border-radius: 10px;
        padding: 1rem 1.4rem;
        border-left: 4px solid #F5A623;
    }
    .stMetric label { color: #aaa !important; font-size: 0.8rem !important; }
    .stMetric .metric-value { color: #fff !important; font-size: 1.8rem !important; }
    .focus-label {
        background: #F5A623;
        color: #0f1117;
        font-weight: 700;
        font-size: 0.7rem;
        padding: 2px 8px;
        border-radius: 4px;
        display: inline-block;
        margin-bottom: 6px;
        letter-spacing: 1px;
    }
</style>
""", unsafe_allow_html=True)

# ─── Data loading ────────────────────────────────────────────────────────────
@st.cache_data
def load_data():
    orders = pd.read_csv(
        "data/olist_orders_dataset.csv",
        parse_dates=[
            "order_purchase_timestamp",
            "order_approved_at",
            "order_delivered_customer_date",
            "order_estimated_delivery_date",
        ],
    )
    items     = pd.read_csv("data/olist_order_items_dataset.csv")
    reviews   = pd.read_csv("data/olist_order_reviews_dataset.csv")
    customers = pd.read_csv("data/olist_customers_dataset.csv")
    products  = pd.read_csv("data/olist_products_dataset.csv")
    payments  = pd.read_csv("data/olist_order_payments_dataset.csv")
    cat_trans = pd.read_csv("data/product_category_name_translation.csv")

    # Enrich products with English category names
    products = products.merge(cat_trans, on="product_category_name", how="left")

    # Compute delivery delay (days)
    delivered = orders[orders["order_status"] == "delivered"].copy()
    delivered["delay_days"] = (
        delivered["order_delivered_customer_date"]
        - delivered["order_estimated_delivery_date"]
    ).dt.days
    delivered["actual_days"] = (
        delivered["order_delivered_customer_date"]
        - delivered["order_purchase_timestamp"]
    ).dt.days

    # Merge reviews
    review_score = reviews.groupby("order_id")["review_score"].mean().reset_index()
    delivered = delivered.merge(review_score, on="order_id", how="left")

    # Merge customers (for state)
    delivered = delivered.merge(
        customers[["customer_id", "customer_state"]], on="customer_id", how="left"
    )

    # Merge items + products (for category)
    items_prod = items.merge(
        products[["product_id", "product_category_name_english"]], on="product_id", how="left"
    )
    order_category = (
        items_prod.groupby("order_id")["product_category_name_english"]
        .first()
        .reset_index()
        .rename(columns={"product_category_name_english": "category"})
    )
    delivered = delivered.merge(order_category, on="order_id", how="left")

    return orders, delivered, items, reviews, customers, products, payments

orders, delivered, items, reviews, customers, products, payments = load_data()

# ─── Sidebar filters ─────────────────────────────────────────────────────────
st.sidebar.image("https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/Olist_logo.svg/320px-Olist_logo.svg.png", width=140)
st.sidebar.markdown("### Filtres")

# Date range
min_date = delivered["order_purchase_timestamp"].min().date()
max_date = delivered["order_purchase_timestamp"].max().date()
date_range = st.sidebar.date_input(
    "Période", value=(min_date, max_date), min_value=min_date, max_value=max_date
)
if isinstance(date_range, tuple) and len(date_range) == 2:
    d_start, d_end = pd.Timestamp(date_range[0]), pd.Timestamp(date_range[1])
else:
    d_start, d_end = pd.Timestamp(min_date), pd.Timestamp(max_date)

# State filter
all_states = sorted(delivered["customer_state"].dropna().unique())
selected_states = st.sidebar.multiselect("États brésiliens", all_states, default=all_states)

# Apply filters
mask = (
    (delivered["order_purchase_timestamp"] >= d_start)
    & (delivered["order_purchase_timestamp"] <= d_end)
    & (delivered["customer_state"].isin(selected_states))
)
df = delivered[mask].copy()

# ─── Header ──────────────────────────────────────────────────────────────────
st.markdown("# 🛒 Olist E-Commerce — Brazil 2016–2018")
st.markdown(
    "**Question analytique :** La qualité de livraison détermine-t-elle la satisfaction client, "
    "et comment varie-t-elle selon les catégories de produits et les régions ?"
)
st.markdown("---")

# ─── KPI row ─────────────────────────────────────────────────────────────────
k1, k2, k3, k4 = st.columns(4)
k1.metric("Commandes livrées", f"{len(df):,}")
k2.metric("Score moyen", f"{df['review_score'].mean():.2f} ⭐")
k3.metric("Délai médian", f"{df['actual_days'].median():.0f} jours")
on_time_pct = (df["delay_days"] <= 0).mean() * 100
k4.metric("Livraisons à temps", f"{on_time_pct:.1f}%")

st.markdown("---")

# ══════════════════════════════════════════════════════════════════════════════
# ACTE 1 — Tendance temporelle
# ══════════════════════════════════════════════════════════════════════════════
st.markdown("## 📈 Acte 1 — Évolution des ventes dans le temps")

monthly = (
    df.set_index("order_purchase_timestamp")
    .resample("ME")["order_id"]
    .count()
    .reset_index()
    .rename(columns={"order_purchase_timestamp": "month", "order_id": "orders"})
)

chart_trend = (
    alt.Chart(monthly)
    .mark_area(
        line={"color": "#F5A623", "strokeWidth": 2},
        color=alt.Gradient(
            gradient="linear",
            stops=[
                alt.GradientStop(color="#F5A62344", offset=0),
                alt.GradientStop(color="#F5A62300", offset=1),
            ],
            x1=1, x2=1, y1=1, y2=0,
        ),
    )
    .encode(
        x=alt.X("month:T", title="Mois", axis=alt.Axis(format="%b %Y")),
        y=alt.Y("orders:Q", title="Nombre de commandes"),
        tooltip=[
            alt.Tooltip("month:T", title="Mois", format="%b %Y"),
            alt.Tooltip("orders:Q", title="Commandes"),
        ],
    )
    .properties(height=220)
    .configure_view(strokeWidth=0)
    .configure_axis(
        grid=True, gridColor="#2a2d3a", labelColor="#aaa", titleColor="#aaa"
    )
    .configure(background="#0f1117")
)
st.altair_chart(chart_trend, use_container_width=True)

# ══════════════════════════════════════════════════════════════════════════════
# ACTE 2 — Distribution géographique
# ══════════════════════════════════════════════════════════════════════════════
st.markdown("## 🗺️ Acte 2 — Distribution géographique des commandes")

state_stats = (
    df.groupby("customer_state")
    .agg(
        orders=("order_id", "count"),
        avg_score=("review_score", "mean"),
        avg_delay=("delay_days", "mean"),
    )
    .reset_index()
    .sort_values("orders", ascending=False)
    .head(20)
)

col_geo1, col_geo2 = st.columns(2)

with col_geo1:
    chart_states = (
        alt.Chart(state_stats)
        .mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4)
        .encode(
            x=alt.X("orders:Q", title="Nombre de commandes"),
            y=alt.Y("customer_state:N", sort="-x", title="État"),
            color=alt.Color(
                "avg_score:Q",
                scale=alt.Scale(scheme="orangered", reverse=True),
                title="Score moyen",
            ),
            tooltip=[
                alt.Tooltip("customer_state:N", title="État"),
                alt.Tooltip("orders:Q", title="Commandes"),
                alt.Tooltip("avg_score:Q", title="Score moyen", format=".2f"),
                alt.Tooltip("avg_delay:Q", title="Délai moyen (j)", format=".1f"),
            ],
        )
        .properties(height=340, title="Top 20 états par volume de commandes")
        .configure_view(strokeWidth=0)
        .configure_axis(labelColor="#aaa", titleColor="#aaa", gridColor="#2a2d3a")
        .configure(background="#0f1117")
        .configure_title(color="#F5A623")
    )
    st.altair_chart(chart_states, use_container_width=True)

with col_geo2:
    chart_scatter_geo = (
        alt.Chart(state_stats)
        .mark_circle(opacity=0.85)
        .encode(
            x=alt.X("avg_delay:Q", title="Délai moyen vs estimation (jours)"),
            y=alt.Y("avg_score:Q", title="Score moyen client", scale=alt.Scale(domain=[2.5, 5])),
            size=alt.Size("orders:Q", legend=None),
            color=alt.Color(
                "avg_score:Q",
                scale=alt.Scale(scheme="orangered", reverse=True),
                legend=None,
            ),
            tooltip=[
                alt.Tooltip("customer_state:N", title="État"),
                alt.Tooltip("avg_delay:Q", title="Délai moyen (j)", format=".1f"),
                alt.Tooltip("avg_score:Q", title="Score moyen", format=".2f"),
                alt.Tooltip("orders:Q", title="Commandes"),
            ],
        )
        .properties(height=340, title="Délai vs Satisfaction par état")
        .configure_view(strokeWidth=0)
        .configure_axis(labelColor="#aaa", titleColor="#aaa", gridColor="#2a2d3a")
        .configure(background="#0f1117")
        .configure_title(color="#F5A623")
    )
    st.altair_chart(chart_scatter_geo, use_container_width=True)

# ══════════════════════════════════════════════════════════════════════════════
# ACTE 3 — FOCUS CHART : Heatmap Délai × Score par catégorie
# ══════════════════════════════════════════════════════════════════════════════
st.markdown("## ⭐ Acte 3 — Focus Chart : Délai de livraison & Satisfaction client")

st.markdown('<span class="focus-label">FOCUS CHART</span>', unsafe_allow_html=True)
st.markdown(
    "**Insight :** Les retards de livraison dégradent systématiquement le score client — "
    "mais l'amplitude varie fortement selon la catégorie de produit."
)

# Bin delay into buckets
df2 = df.dropna(subset=["delay_days", "review_score", "category"]).copy()
df2["delay_bin"] = pd.cut(
    df2["delay_days"],
    bins=[-60, -14, -7, 0, 7, 14, 60],
    labels=["≤ -14j", "-14 à -7j", "-7 à 0j", "0 à +7j", "+7 à +14j", "> +14j"],
)

# Top 12 categories by volume
top_cats = df2["category"].value_counts().head(12).index.tolist()
df2 = df2[df2["category"].isin(top_cats)]

heatmap_data = (
    df2.groupby(["category", "delay_bin"], observed=True)["review_score"]
    .mean()
    .reset_index()
    .rename(columns={"review_score": "avg_score"})
)

# Count per cell for opacity / tooltip
count_data = (
    df2.groupby(["category", "delay_bin"], observed=True)["review_score"]
    .count()
    .reset_index()
    .rename(columns={"review_score": "n"})
)
heatmap_data = heatmap_data.merge(count_data, on=["category", "delay_bin"])

delay_order = ["≤ -14j", "-14 à -7j", "-7 à 0j", "0 à +7j", "+7 à +14j", "> +14j"]

focus_chart = (
    alt.Chart(heatmap_data)
    .mark_rect(stroke="#0f1117", strokeWidth=1.5, cornerRadius=3)
    .encode(
        x=alt.X(
            "delay_bin:O",
            sort=delay_order,
            title="Écart livraison réelle vs estimation",
            axis=alt.Axis(labelAngle=0, labelColor="#ccc", titleColor="#aaa"),
        ),
        y=alt.Y(
            "category:N",
            sort=alt.EncodingSortField(field="avg_score", op="mean", order="descending"),
            title=None,
            axis=alt.Axis(labelColor="#ddd"),
        ),
        color=alt.Color(
            "avg_score:Q",
            scale=alt.Scale(
                domain=[1, 3, 5],
                range=["#d62728", "#ffaa00", "#2ecc71"],
            ),
            title="Score moyen",
            legend=alt.Legend(titleColor="#aaa", labelColor="#aaa"),
        ),
        opacity=alt.Opacity(
            "n:Q",
            scale=alt.Scale(range=[0.4, 1.0]),
            legend=None,
        ),
        tooltip=[
            alt.Tooltip("category:N", title="Catégorie"),
            alt.Tooltip("delay_bin:O", title="Délai"),
            alt.Tooltip("avg_score:Q", title="Score moyen", format=".2f"),
            alt.Tooltip("n:Q", title="Nb commandes"),
        ],
    )
    .properties(
        height=400,
        title=alt.TitleParams(
            text="Les retards détruisent la satisfaction — mais pas de la même façon selon la catégorie",
            color="#F5A623",
            fontSize=14,
            anchor="start",
        ),
    )
)

# Annotation : vertical rule at "0 à +7j" (crossing point)
rule = (
    alt.Chart(pd.DataFrame({"delay_bin": ["0 à +7j"]}))
    .mark_rule(color="#ffffff", strokeDash=[4, 4], strokeWidth=1.5, opacity=0.5)
    .encode(x=alt.X("delay_bin:O", sort=delay_order))
)

final_chart = (
    (focus_chart + rule)
    .configure_view(strokeWidth=0)
    .configure(background="#0f1117")
)

st.altair_chart(final_chart, use_container_width=True)

st.caption(
    "Lecture : chaque cellule = score moyen pour une combinaison (catégorie × tranche de délai). "
    "Opacité proportionnelle au nombre de commandes. "
    "La ligne pointillée marque le seuil 'livraison légèrement en retard'."
)

# ══════════════════════════════════════════════════════════════════════════════
# ACTE 4 — Modes de paiement
# ══════════════════════════════════════════════════════════════════════════════
st.markdown("## 💳 Acte 4 — Profils de paiement")

pay_orders = df[["order_id"]].merge(payments, on="order_id", how="left")
pay_agg = (
    pay_orders.groupby("payment_type")
    .agg(count=("order_id", "count"), total=("payment_value", "sum"))
    .reset_index()
    .sort_values("count", ascending=False)
)
pay_agg["payment_type"] = pay_agg["payment_type"].str.replace("_", " ").str.title()

col_p1, col_p2 = st.columns(2)

with col_p1:
    chart_pay = (
        alt.Chart(pay_agg)
        .mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4, color="#F5A623")
        .encode(
            x=alt.X("count:Q", title="Nombre de commandes"),
            y=alt.Y("payment_type:N", sort="-x", title=None),
            tooltip=[
                alt.Tooltip("payment_type:N", title="Mode"),
                alt.Tooltip("count:Q", title="Commandes"),
                alt.Tooltip("total:Q", title="Total (BRL)", format=",.0f"),
            ],
        )
        .properties(height=200, title="Volume par mode de paiement")
        .configure_view(strokeWidth=0)
        .configure_axis(labelColor="#aaa", titleColor="#aaa", gridColor="#2a2d3a")
        .configure(background="#0f1117")
        .configure_title(color="#F5A623")
    )
    st.altair_chart(chart_pay, use_container_width=True)

with col_p2:
    # Installments distribution (credit card only)
    cc = pay_orders[pay_orders["payment_type"] == "credit_card"].copy()
    inst = cc["payment_installments"].value_counts().reset_index()
    inst.columns = ["installments", "count"]
    inst = inst[inst["installments"] <= 12].sort_values("installments")

    chart_inst = (
        alt.Chart(inst)
        .mark_bar(color="#F5A623", opacity=0.85)
        .encode(
            x=alt.X("installments:O", title="Nombre de versements (carte)"),
            y=alt.Y("count:Q", title="Commandes"),
            tooltip=[
                alt.Tooltip("installments:O", title="Versements"),
                alt.Tooltip("count:Q", title="Commandes"),
            ],
        )
        .properties(height=200, title="Distribution des versements (carte de crédit)")
        .configure_view(strokeWidth=0)
        .configure_axis(labelColor="#aaa", titleColor="#aaa", gridColor="#2a2d3a")
        .configure(background="#0f1117")
        .configure_title(color="#F5A623")
    )
    st.altair_chart(chart_inst, use_container_width=True)

# ─── Footer ──────────────────────────────────────────────────────────────────
st.markdown("---")
st.caption(
    "Source : Brazilian E-Commerce Public Dataset by Olist — Kaggle · "
    "PSL Master IASD — Dataviz Workshop 2026"
)
