from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots


ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"

INK = "#17243A"
MUTED = "#64748B"
GRID = "rgba(100, 116, 139, 0.18)"
BLUE = "#4EA1FF"
TEAL = "#3BC7B4"
GREEN = "#3BC78F"
RED = "#F56B75"
ORANGE = "#F59E72"
PERIOD_COLORS = {"Day": BLUE, "Night": TEAL}
EXPERIMENT_COLORS = {"Control": "#8B9BB1", "Free delivery": BLUE}


@dataclass(frozen=True)
class DashboardData:
    periods: pd.DataFrame
    city_profitability: pd.DataFrame
    refunds: pd.DataFrame
    experiment: pd.DataFrame
    delivered_orders: int
    night_order_share: float
    selected_order_count: int
    selected_on_time_pct: pd.Series


@dataclass(frozen=True)
class FilteredDashboardData:
    periods: pd.DataFrame
    city_profitability: pd.DataFrame
    city_activity: pd.DataFrame
    hourly: pd.DataFrame
    weekly: pd.DataFrame
    refunds: pd.DataFrame
    experiment: pd.DataFrame
    orders: pd.DataFrame
    unit_economics: pd.DataFrame
    gmv: float | None
    aov: float | None
    contribution_margin: float | None
    contribution_margin_per_order: float | None
    night_order_share: float | None
    night_repeat_rate: float | None
    on_time_pct: float | None


@st.cache_data(show_spinner="Loading verified project data…")
def load_source_data() -> tuple[
    pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame
]:
    return (
        pd.read_csv(DATA_DIR / "processed" / "delivered_orders.csv"),
        pd.read_csv(DATA_DIR / "processed" / "unit_economics_orders.csv"),
        pd.read_csv(DATA_DIR / "processed" / "refund_transactions.csv"),
        pd.read_csv(DATA_DIR / "raw" / "experiment_assignment.csv"),
        pd.read_csv(DATA_DIR / "raw" / "customers.csv"),
    )


def require_columns(frame: pd.DataFrame, columns: set[str], source: str) -> None:
    missing = columns.difference(frame.columns)
    if missing:
        raise ValueError(f"{source} is missing required columns: {', '.join(sorted(missing))}")


def since_launch(frame: pd.DataFrame) -> pd.DataFrame:
    return frame[frame["since_launch"].astype(str).str.lower().eq("true")].copy()


def prepare_dashboard_data(
    orders: pd.DataFrame,
    unit_economics: pd.DataFrame,
    refund_transactions: pd.DataFrame,
    assignments: pd.DataFrame,
    selected_periods: list[str],
) -> DashboardData:
    require_columns(
        orders,
        {
            "order_id",
            "customer_id",
            "period",
            "gmv",
            "promised_minutes",
            "delivered_minutes",
            "since_launch",
        },
        "data/processed/delivered_orders.csv",
    )
    require_columns(
        unit_economics,
        {"order_id", "customer_id", "city", "period", "contribution_margin", "since_launch"},
        "data/processed/unit_economics_orders.csv",
    )
    require_columns(
        refund_transactions,
        {"parent_order_id", "gmv"},
        "data/processed/refund_transactions.csv",
    )
    require_columns(
        assignments,
        {"customer_id", "experiment_group"},
        "data/raw/experiment_assignment.csv",
    )

    post_orders = since_launch(orders)
    post_unit = since_launch(unit_economics)
    if post_orders.empty or post_unit.empty:
        raise ValueError("No post-launch delivered orders are available for the dashboard.")

    order_summary = post_orders.groupby("period").agg(
        delivered_orders=("order_id", "count"),
        gmv=("gmv", "sum"),
    )
    unit_summary = post_unit.groupby("period").agg(
        unit_order_count=("order_id", "count"),
        total_contribution_margin=("contribution_margin", "sum"),
    )
    periods = order_summary.join(unit_summary, how="outer")
    if periods[["delivered_orders", "unit_order_count"]].isna().any().any():
        raise ValueError("Delivered-order and unit-economics period totals do not reconcile.")
    if not periods["delivered_orders"].eq(periods["unit_order_count"]).all():
        raise ValueError("Delivered-order and unit-economics order counts do not reconcile.")

    orders_with_on_time = post_orders.assign(
        on_time=post_orders["delivered_minutes"] <= post_orders["promised_minutes"]
    )
    on_time = orders_with_on_time.groupby("period")["on_time"].mean().mul(100)
    selected_orders = post_orders[post_orders["period"].isin(selected_periods)]
    selected_on_time = (
        orders_with_on_time[orders_with_on_time["period"].isin(selected_periods)]
        .groupby("period")["on_time"]
        .mean()
        .mul(100)
    )
    periods["aov"] = periods["gmv"] / periods["delivered_orders"]
    periods["contribution_margin_per_order"] = (
        periods["total_contribution_margin"] / periods["unit_order_count"]
    )
    periods["on_time_pct"] = on_time
    periods = periods.sort_index().reindex(["Day", "Night"])

    night_unit = post_unit[post_unit["period"].eq("Night")]
    city_profitability = (
        night_unit.groupby("city")
        .agg(
            night_orders=("order_id", "count"),
            total_contribution_margin=("contribution_margin", "sum"),
        )
        .reset_index()
    )
    city_profitability["contribution_margin_per_order"] = (
        city_profitability["total_contribution_margin"] / city_profitability["night_orders"]
    )
    city_profitability = city_profitability.sort_values("contribution_margin_per_order")

    refund_orders = post_orders[["order_id", "period", "gmv"]].merge(
        refund_transactions[["parent_order_id", "gmv"]],
        left_on="order_id",
        right_on="parent_order_id",
        how="left",
        suffixes=("_order", "_refund"),
    )
    refund_orders["refunded_gmv"] = refund_orders["gmv_refund"].fillna(0).abs()
    refunds = (
        refund_orders.groupby("period")
        .agg(
            gmv=("gmv_order", "sum"),
            refunded_gmv=("refunded_gmv", "sum"),
        )
        .reset_index()
    )
    refunds["refund_rate_pct"] = refunds["refunded_gmv"] / refunds["gmv"] * 100
    refunds["period"] = pd.Categorical(
        refunds["period"], categories=["Day", "Night"], ordered=True
    )
    refunds = refunds.sort_values("period")

    night_orders_by_user = (
        post_orders[post_orders["period"].eq("Night")]
        .groupby("customer_id")
        .size()
        .rename("night_orders")
    )
    night_cm_by_user = (
        night_unit.groupby("customer_id")["contribution_margin"]
        .sum()
        .rename("night_contribution_margin")
    )
    assigned_users = assignments.merge(
        night_orders_by_user, on="customer_id", how="left"
    ).merge(night_cm_by_user, on="customer_id", how="left")
    assigned_users[["night_orders", "night_contribution_margin"]] = assigned_users[
        ["night_orders", "night_contribution_margin"]
    ].fillna(0)
    experiment = (
        assigned_users.groupby("experiment_group")
        .agg(
            assigned_users=("customer_id", "nunique"),
            night_orders=("night_orders", "sum"),
            total_night_contribution_margin=("night_contribution_margin", "sum"),
        )
    )
    experiment["night_orders_per_assigned_user"] = (
        experiment["night_orders"] / experiment["assigned_users"]
    )
    experiment["contribution_margin_per_assigned_user"] = (
        experiment["total_night_contribution_margin"] / experiment["assigned_users"]
    )
    if not {"control", "free_delivery"}.issubset(experiment.index):
        raise ValueError("Both control and free-delivery experiment groups are required.")

    total_orders = int(len(post_orders))
    night_orders = int(post_orders["period"].eq("Night").sum())
    return DashboardData(
        periods=periods,
        city_profitability=city_profitability,
        refunds=refunds,
        experiment=experiment,
        delivered_orders=total_orders,
        night_order_share=night_orders / total_orders * 100,
        selected_order_count=len(selected_orders),
        selected_on_time_pct=selected_on_time,
    )


def prepare_filtered_dashboard_data(
    orders: pd.DataFrame,
    unit_economics: pd.DataFrame,
    refund_transactions: pd.DataFrame,
    assignments: pd.DataFrame,
    customers: pd.DataFrame,
    selected_periods: list[str],
    selected_cities: list[str],
    selected_groups: list[str],
    selected_hour: int | None,
    date_range: tuple[object, object],
) -> FilteredDashboardData:
    require_columns(
        orders,
        {
            "order_id", "customer_id", "city", "period", "hour", "business_date",
            "gmv", "promised_minutes", "delivered_minutes", "since_launch",
        },
        "data/processed/delivered_orders.csv",
    )
    require_columns(
        unit_economics,
        {
            "order_id", "customer_id", "city", "period", "hour", "business_date",
            "contribution_margin", "since_launch",
        },
        "data/processed/unit_economics_orders.csv",
    )
    require_columns(
        assignments,
        {"customer_id", "experiment_group"},
        "data/raw/experiment_assignment.csv",
    )
    require_columns(
        customers,
        {"customer_id", "city"},
        "data/raw/customers.csv",
    )

    post_orders = since_launch(orders)
    post_unit = since_launch(unit_economics)
    if post_orders["order_id"].duplicated().any() or post_unit["order_id"].duplicated().any():
        raise ValueError("Post-launch order IDs must be unique in both dashboard datasets.")
    if set(post_orders["order_id"]) != set(post_unit["order_id"]):
        raise ValueError("Delivered-order and unit-economics order IDs do not reconcile.")

    for frame, source in (
        (post_orders, "data/processed/delivered_orders.csv"),
        (post_unit, "data/processed/unit_economics_orders.csv"),
    ):
        parsed_dates = pd.to_datetime(frame["business_date"], errors="coerce")
        if parsed_dates.isna().any():
            raise ValueError(f"{source} contains invalid business_date values.")
        frame["business_date"] = parsed_dates.dt.date

    start_date, end_date = date_range
    if start_date > end_date:
        raise ValueError("The selected start date must be on or before the end date.")

    cohort = assignments.merge(
        customers[["customer_id", "city"]],
        on="customer_id",
        how="left",
        validate="one_to_one",
    )
    if cohort["city"].isna().any():
        raise ValueError("Every experiment assignment must have a matching customer city.")
    if not {"control", "free_delivery"}.issubset(set(cohort["experiment_group"])):
        raise ValueError("Both control and free-delivery experiment groups are required.")
    assigned_customer_ids = set(cohort["customer_id"])
    if not set(post_orders["customer_id"]).issubset(assigned_customer_ids):
        raise ValueError("Every post-launch order customer must have an experiment assignment.")
    customer_cities = cohort.set_index("customer_id")["city"]
    if not post_orders["city"].eq(post_orders["customer_id"].map(customer_cities)).all():
        raise ValueError("Order cities do not reconcile with the assigned customers' city.")

    selected_cohort = cohort[
        cohort["experiment_group"].isin(selected_groups)
        & cohort["city"].isin(selected_cities)
    ].copy()
    eligible_customer_ids = set(selected_cohort["customer_id"])

    def within_scope(frame: pd.DataFrame) -> pd.DataFrame:
        mask = (
            frame["customer_id"].isin(eligible_customer_ids)
            & frame["period"].isin(selected_periods)
            & frame["business_date"].between(start_date, end_date)
        )
        if selected_hour is not None:
            mask &= frame["hour"].eq(selected_hour)
        return frame.loc[mask].copy()

    filtered_orders = within_scope(post_orders)
    filtered_unit = within_scope(post_unit)
    if set(filtered_orders["order_id"]) != set(filtered_unit["order_id"]):
        raise ValueError("Filtered delivered-order and unit-economics rows do not reconcile.")

    order_summary = filtered_orders.groupby("period").agg(
        delivered_orders=("order_id", "count"),
        gmv=("gmv", "sum"),
    )
    unit_summary = filtered_unit.groupby("period").agg(
        unit_order_count=("order_id", "count"),
        total_contribution_margin=("contribution_margin", "sum"),
    )
    periods = order_summary.join(unit_summary, how="outer")
    if not periods.empty and (
        periods[["delivered_orders", "unit_order_count"]].isna().any().any()
        or not periods["delivered_orders"].eq(periods["unit_order_count"]).all()
    ):
        raise ValueError("Filtered delivered-order and unit-economics period totals do not reconcile.")

    if not filtered_orders.empty:
        orders_with_on_time = filtered_orders.assign(
            on_time=filtered_orders["delivered_minutes"] <= filtered_orders["promised_minutes"]
        )
        on_time_by_period = orders_with_on_time.groupby("period")["on_time"].mean().mul(100)
        periods["aov"] = periods["gmv"] / periods["delivered_orders"]
        periods["contribution_margin_per_order"] = (
            periods["total_contribution_margin"] / periods["unit_order_count"]
        )
        periods["on_time_pct"] = on_time_by_period
    else:
        periods["aov"] = pd.Series(dtype=float)
        periods["contribution_margin_per_order"] = pd.Series(dtype=float)
        periods["on_time_pct"] = pd.Series(dtype=float)
    periods = periods.sort_index().reindex(["Day", "Night"])

    night_unit = filtered_unit[filtered_unit["period"].eq("Night")]
    city_profitability = (
        night_unit.groupby("city")
        .agg(
            night_orders=("order_id", "count"),
            total_contribution_margin=("contribution_margin", "sum"),
        )
        .reset_index()
    )
    if not city_profitability.empty:
        city_profitability["contribution_margin_per_order"] = (
            city_profitability["total_contribution_margin"] / city_profitability["night_orders"]
        )
        city_profitability = city_profitability.sort_values("contribution_margin_per_order")

    city_activity = filtered_orders.groupby("city").agg(
        delivered_orders=("order_id", "count"),
        gmv=("gmv", "sum"),
    )
    city_contribution = filtered_unit.groupby("city").agg(
        total_contribution_margin=("contribution_margin", "sum"),
    )
    city_activity = city_activity.join(city_contribution, how="outer").reset_index()
    if not city_activity.empty:
        city_activity["contribution_margin_per_order"] = (
            city_activity["total_contribution_margin"] / city_activity["delivered_orders"]
        )

    hourly_orders = filtered_orders.groupby("hour").agg(
        delivered_orders=("order_id", "count"),
    )
    hourly_contribution = filtered_unit.groupby("hour").agg(
        total_contribution_margin=("contribution_margin", "sum"),
    )
    hourly = hourly_orders.join(hourly_contribution, how="outer").reset_index()

    week_orders = filtered_orders.assign(
        reporting_week=pd.to_datetime(filtered_orders["business_date"])
        .dt.to_period("W-SUN")
        .dt.start_time
        .dt.strftime("%Y-%m-%d")
    )
    week_unit = filtered_unit.assign(
        reporting_week=pd.to_datetime(filtered_unit["business_date"])
        .dt.to_period("W-SUN")
        .dt.start_time
        .dt.strftime("%Y-%m-%d")
    )
    weekly = week_orders.groupby("reporting_week").agg(
        delivered_orders=("order_id", "count"),
    ).join(
        week_unit.groupby("reporting_week").agg(
            total_contribution_margin=("contribution_margin", "sum"),
        ),
        how="outer",
    ).reset_index()

    refund_orders = filtered_orders[["order_id", "period", "gmv"]].merge(
        refund_transactions[["parent_order_id", "gmv"]],
        left_on="order_id",
        right_on="parent_order_id",
        how="left",
        suffixes=("_order", "_refund"),
    )
    refund_orders["refunded_gmv"] = refund_orders["gmv_refund"].fillna(0).abs()
    refunds = refund_orders.groupby("period").agg(
        gmv=("gmv_order", "sum"),
        refunded_gmv=("refunded_gmv", "sum"),
    ).reset_index()
    if not refunds.empty:
        refunds["refund_rate_pct"] = refunds["refunded_gmv"] / refunds["gmv"] * 100
        refunds["period"] = pd.Categorical(
            refunds["period"], categories=["Day", "Night"], ordered=True
        )
        refunds = refunds.sort_values("period")

    night_orders = filtered_orders[filtered_orders["period"].eq("Night")]
    night_cm = night_unit.groupby("customer_id")["contribution_margin"].sum()
    night_order_counts = night_orders.groupby("customer_id").size()
    night_repeat_rate = None
    if not night_order_counts.empty:
        night_repeat_rate = (
            night_order_counts.ge(2).sum() / night_order_counts.ge(1).sum() * 100
        )

    experiment = pd.DataFrame()
    hour_periods = (
        set(post_orders.loc[post_orders["hour"].eq(selected_hour), "period"])
        if selected_hour is not None
        else {"Night"}
    )
    hour_is_night = selected_hour is None or "Night" in hour_periods
    if "Night" in selected_periods and hour_is_night and not selected_cohort.empty:
        assigned_users = selected_cohort.merge(
            night_order_counts.rename("night_orders"),
            on="customer_id",
            how="left",
        ).merge(
            night_cm.rename("night_contribution_margin"),
            on="customer_id",
            how="left",
        )
        assigned_users[["night_orders", "night_contribution_margin"]] = assigned_users[
            ["night_orders", "night_contribution_margin"]
        ].fillna(0)
        experiment = assigned_users.groupby("experiment_group").agg(
            assigned_users=("customer_id", "nunique"),
            night_orders=("night_orders", "sum"),
            total_night_contribution_margin=("night_contribution_margin", "sum"),
        )
        experiment["night_orders_per_assigned_user"] = (
            experiment["night_orders"] / experiment["assigned_users"]
        )
        experiment["contribution_margin_per_assigned_user"] = (
            experiment["total_night_contribution_margin"] / experiment["assigned_users"]
        )

    gmv = float(filtered_orders["gmv"].sum()) if not filtered_orders.empty else None
    contribution_margin = (
        float(filtered_unit["contribution_margin"].sum()) if not filtered_unit.empty else None
    )
    order_count = len(filtered_orders)
    on_time_pct = None
    if order_count:
        on_time_pct = float(
            (
                filtered_orders["delivered_minutes"] <= filtered_orders["promised_minutes"]
            ).mean()
            * 100
        )
    night_share = (
        float(night_orders.shape[0] / order_count * 100) if order_count else None
    )

    return FilteredDashboardData(
        periods=periods,
        city_profitability=city_profitability,
        city_activity=city_activity,
        hourly=hourly,
        weekly=weekly,
        refunds=refunds,
        experiment=experiment,
        orders=filtered_orders,
        unit_economics=filtered_unit,
        gmv=gmv,
        aov=gmv / order_count if gmv is not None and order_count else None,
        contribution_margin=contribution_margin,
        contribution_margin_per_order=(
            contribution_margin / order_count
            if contribution_margin is not None and order_count
            else None
        ),
        night_order_share=night_share,
        night_repeat_rate=night_repeat_rate,
        on_time_pct=on_time_pct,
    )


def format_inr(value: float, *, show_positive_sign: bool = False) -> str:
    sign = "−" if value < 0 else ("+" if show_positive_sign and value > 0 else "")
    return f"{sign}₹{abs(value):,.2f}"


def format_optional_inr(value: float | None, *, show_positive_sign: bool = False) -> str:
    if value is None or pd.isna(value):
        return "—"
    return format_inr(float(value), show_positive_sign=show_positive_sign)


def format_optional_pct(value: float | None) -> str:
    return "—" if value is None or pd.isna(value) else f"{value:.2f}%"


def format_metric_value(metric: str, value: float) -> str:
    if metric == "delivered_orders":
        return f"{value:,.0f}"
    if metric == "aov":
        return format_inr(value)
    if metric == "contribution_margin_per_order":
        return format_inr(value, show_positive_sign=True)
    if metric == "on_time_pct":
        return f"{value:.2f}%"
    raise ValueError(f"Unsupported performance metric: {metric}")


def style_figure(figure: go.Figure, *, height: int) -> go.Figure:
    figure.update_layout(
        height=height,
        paper_bgcolor="rgba(255, 255, 255, 0)",
        plot_bgcolor="rgba(255, 255, 255, 0)",
        font={"family": "Inter, SF Pro Display, Segoe UI, sans-serif", "color": INK, "size": 12},
        margin={"l": 24, "r": 24, "t": 44, "b": 20},
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "xanchor": "right",
            "x": 1,
            "font": {"color": MUTED},
        },
        hoverlabel={
            "bgcolor": "white",
            "bordercolor": "#D8DEE8",
            "font": {
                "color": "#17243A",
                "size": 12,
                "family": "Inter, SF Pro Display, Segoe UI, sans-serif",
            },
        },
        bargap=0.42,
    )
    figure.update_xaxes(
        showgrid=False,
        zerolinecolor=GRID,
        tickfont={"color": MUTED},
        title_font={"color": MUTED},
    )
    figure.update_yaxes(
        showgrid=True,
        gridcolor=GRID,
        zerolinecolor=GRID,
        tickfont={"color": MUTED},
        title_font={"color": MUTED},
    )
    return figure


def build_performance_figure(
    periods: pd.DataFrame,
    selected_on_time_pct: pd.Series,
) -> go.Figure:
    panels = [
        ("delivered_orders", "Delivered orders", ",.0f"),
        ("aov", "Average order value (₹)", ",.2f"),
        ("contribution_margin_per_order", "Contribution margin / order (₹)", ",.2f"),
        ("on_time_pct", "On-time delivery · selected periods (%)", ".2f"),
    ]
    figure = make_subplots(
        rows=2,
        cols=2,
        subplot_titles=[title for _, title, _ in panels],
        vertical_spacing=0.2,
        horizontal_spacing=0.12,
    )
    for panel_index, (metric, _, value_format) in enumerate(panels):
        row, col = divmod(panel_index, 2)
        chart_periods = (
            selected_on_time_pct.items()
            if metric == "on_time_pct"
            else ((period, periods.loc[period, metric]) for period in ("Day", "Night"))
        )
        for period, raw_value in chart_periods:
            if pd.isna(raw_value):
                continue
            value = float(raw_value)
            if metric == "contribution_margin_per_order":
                color = GREEN if period == "Day" else RED
            else:
                color = PERIOD_COLORS[period]
            figure.add_trace(
                go.Bar(
                    name=period,
                    x=[period],
                    y=[value],
                    marker_color=color,
                    text=[format_metric_value(metric, value)],
                    textposition="outside",
                    cliponaxis=False,
                    hovertemplate=f"{period}<br>%{{y:{value_format}}}<extra></extra>",
                    showlegend=False,
                ),
                row=row + 1,
                col=col + 1,
            )
    figure.update_layout(barmode="group", showlegend=False)
    figure.update_annotations(font={"color": INK, "size": 13})
    figure.update_xaxes(showgrid=False)
    figure.update_yaxes(rangemode="tozero", row=1, col=1)
    figure.update_yaxes(rangemode="tozero", row=1, col=2)
    figure.update_yaxes(zeroline=True, zerolinecolor="#718198", row=2, col=1)
    if not selected_on_time_pct.empty:
        figure.update_yaxes(range=[0, 100], row=2, col=2)
    if not any(trace.y for trace in figure.data):
        figure.add_annotation(
            text="No delivered orders match the selected filters.",
            x=0.5,
            y=0.5,
            xref="paper",
            yref="paper",
            showarrow=False,
            font={"color": MUTED},
        )
    return style_figure(figure, height=500)


def build_city_figure(city_profitability: pd.DataFrame) -> go.Figure:
    colors = {
        "Hyderabad": RED,
        "Gurugram": ORANGE,
        "Mumbai": "#BE7782",
        "Bengaluru": "#A26370",
    }
    figure = go.Figure()
    for row in city_profitability.itertuples(index=False):
        margin = float(row.contribution_margin_per_order)
        figure.add_trace(
            go.Bar(
                x=[margin],
                y=[row.city],
                orientation="h",
                name=row.city,
                marker_color=colors.get(row.city, RED),
                text=[format_inr(margin)],
                textposition="inside",
                insidetextanchor="middle",
                textfont={"color": "#FFFFFF", "size": 12},
                cliponaxis=False,
                customdata=[[int(row.night_orders), format_inr(margin)]],
                hovertemplate=(
                    "%{y}<br>CM / Night order: %{customdata[1]}"
                    "<br>Delivered Night orders: %{customdata[0]:,}<extra></extra>"
                ),
                showlegend=False,
            )
        )
    figure.add_vline(x=0, line_color="#718198", line_width=1)
    figure.update_layout(
        barmode="overlay",
        xaxis_title="Contribution margin per Night order (₹)",
        bargap=0.34,
        yaxis_title=None,
    )
    figure.update_yaxes(
        categoryorder="array",
        categoryarray=city_profitability["city"].tolist(),
        autorange="reversed",
        showgrid=False,
    )
    if city_profitability.empty:
        figure.add_annotation(
            text="Select Night hours to view city profitability.",
            x=0.5,
            y=0.5,
            xref="paper",
            yref="paper",
            showarrow=False,
            font={"color": MUTED},
        )
    return style_figure(figure, height=340)


def build_refund_figure(refunds: pd.DataFrame) -> go.Figure:
    figure = go.Figure()
    for row in refunds.itertuples(index=False):
        period = str(row.period)
        figure.add_trace(
            go.Bar(
                x=[period],
                y=[float(row.refund_rate_pct)],
                name=period,
                marker_color=RED if period == "Night" else BLUE,
                text=[f"{row.refund_rate_pct:.2f}%"],
                textposition="outside",
                cliponaxis=False,
                customdata=[[float(row.refunded_gmv), float(row.gmv)]],
                hovertemplate=(
                    "%{x}<br>Refunded GMV / GMV: %{y:.2f}%"
                    "<br>Refunded GMV: ₹%{customdata[0]:,.2f}"
                    "<br>Delivered GMV: ₹%{customdata[1]:,.2f}<extra></extra>"
                ),
            )
        )
    figure.update_layout(
        barmode="group",
        showlegend=False,
        xaxis_title=None,
        yaxis_title="Refunded GMV as % of delivered GMV",
    )
    figure.update_yaxes(rangemode="tozero")
    if refunds.empty:
        figure.add_annotation(
            text="No delivered orders match the selected filters.",
            x=0.5,
            y=0.5,
            xref="paper",
            yref="paper",
            showarrow=False,
            font={"color": MUTED},
        )
    return style_figure(figure, height=300)


def build_city_activity_figure(city_activity: pd.DataFrame) -> go.Figure:
    figure = make_subplots(
        rows=1,
        cols=2,
        subplot_titles=("Delivered orders", "GMV (₹)"),
        horizontal_spacing=0.18,
    )
    if not city_activity.empty:
        cities = city_activity["city"].tolist()
        figure.add_trace(
            go.Bar(
                x=city_activity["delivered_orders"],
                y=cities,
                orientation="h",
                name="Delivered orders",
                marker_color=BLUE,
                text=[f"{value:,.0f}" for value in city_activity["delivered_orders"]],
                textposition="outside",
                cliponaxis=False,
                hovertemplate="%{y}<br>Delivered orders: %{x:,.0f}<extra></extra>",
            ),
            row=1,
            col=1,
        )
        figure.add_trace(
            go.Bar(
                x=city_activity["gmv"],
                y=cities,
                orientation="h",
                name="GMV",
                marker_color=TEAL,
                text=[format_inr(float(value)) for value in city_activity["gmv"]],
                textposition="outside",
                cliponaxis=False,
                hovertemplate="%{y}<br>GMV: ₹%{x:,.2f}<extra></extra>",
            ),
            row=1,
            col=2,
        )
        figure.update_yaxes(categoryorder="array", categoryarray=cities, autorange="reversed")
        figure.update_xaxes(rangemode="tozero")
    figure.update_layout(showlegend=False, bargap=0.35)
    figure.update_xaxes(title_text="Orders", row=1, col=1)
    figure.update_xaxes(title_text="GMV (₹)", row=1, col=2)
    if city_activity.empty:
        figure.add_annotation(
            text="No delivered orders match the selected filters.",
            x=0.5,
            y=0.5,
            xref="paper",
            yref="paper",
            showarrow=False,
            font={"color": MUTED},
        )
    return style_figure(figure, height=330)


def build_hourly_figure(hourly: pd.DataFrame) -> go.Figure:
    figure = make_subplots(specs=[[{"secondary_y": True}]])
    if not hourly.empty:
        hour_labels = [f"{int(hour):02d}:00" for hour in hourly["hour"]]
        figure.add_trace(
            go.Bar(
                x=hour_labels,
                y=hourly["delivered_orders"],
                name="Delivered orders",
                marker_color=BLUE,
                hovertemplate="%{x}<br>Delivered orders: %{y:,.0f}<extra></extra>",
            ),
            secondary_y=False,
        )
        figure.add_trace(
            go.Scatter(
                x=hour_labels,
                y=hourly["total_contribution_margin"],
                name="Contribution margin",
                mode="lines+markers",
                line={"color": TEAL, "width": 2},
                marker={"size": 7},
                hovertemplate="Hour %{x}<br>Contribution margin: ₹%{y:,.2f}<extra></extra>",
            ),
            secondary_y=True,
        )
    figure.update_layout(legend={"orientation": "h", "y": 1.12, "x": 0})
    figure.update_xaxes(title_text="Order hour (IST)", showgrid=False)
    figure.update_yaxes(title_text="Delivered orders", rangemode="tozero", secondary_y=False)
    figure.update_yaxes(title_text="Contribution margin (₹)", zeroline=True, secondary_y=True)
    if hourly.empty:
        figure.add_annotation(
            text="No delivered orders match the selected filters.",
            x=0.5,
            y=0.5,
            xref="paper",
            yref="paper",
            showarrow=False,
            font={"color": MUTED},
        )
    return style_figure(figure, height=350)


def build_weekly_figure(weekly: pd.DataFrame) -> go.Figure:
    figure = make_subplots(specs=[[{"secondary_y": True}]])
    if not weekly.empty:
        figure.add_trace(
            go.Scatter(
                x=weekly["reporting_week"],
                y=weekly["delivered_orders"],
                name="Delivered orders",
                mode="lines+markers",
                line={"color": BLUE, "width": 2},
                marker={"size": 7},
                hovertemplate="Week of %{x}<br>Delivered orders: %{y:,.0f}<extra></extra>",
            ),
            secondary_y=False,
        )
        figure.add_trace(
            go.Scatter(
                x=weekly["reporting_week"],
                y=weekly["total_contribution_margin"],
                name="Contribution margin",
                mode="lines+markers",
                line={"color": TEAL, "width": 2},
                marker={"size": 7},
                hovertemplate="Week of %{x}<br>Contribution margin: ₹%{y:,.2f}<extra></extra>",
            ),
            secondary_y=True,
        )
    figure.update_layout(legend={"orientation": "h", "y": 1.12, "x": 0})
    figure.update_xaxes(title_text="Reporting week (Monday start)", showgrid=False)
    figure.update_yaxes(title_text="Delivered orders", rangemode="tozero", secondary_y=False)
    figure.update_yaxes(title_text="Contribution margin (₹)", zeroline=True, secondary_y=True)
    if weekly.empty:
        figure.add_annotation(
            text="No weekly data matches the selected filters.",
            x=0.5,
            y=0.5,
            xref="paper",
            yref="paper",
            showarrow=False,
            font={"color": MUTED},
        )
    return style_figure(figure, height=350)


def build_experiment_figure(
    experiment: pd.DataFrame,
    metric: str,
    selected_groups: list[str] | None = None,
) -> go.Figure:
    labels = [("control", "Control"), ("free_delivery", "Free delivery")]
    if selected_groups is not None:
        labels = [(key, label) for key, label in labels if key in selected_groups]
    labels = [(key, label) for key, label in labels if key in experiment.index]
    values = [float(experiment.loc[key, metric]) for key, _ in labels]
    categories = [label for _, label in labels]

    if metric == "night_orders_per_assigned_user":
        colors = [EXPERIMENT_COLORS[label] for label in categories]
        text = [f"{value:.4f}" for value in values]
        title = "Night orders per assigned user"
        hover = "%{x}<br>%{y:.4f} Night orders / assigned user"
    else:
        group_colors = {"Control": "#C95765", "Free delivery": RED}
        colors = [group_colors[label] for label in categories]
        text = [format_inr(value) for value in values]
        title = "Night contribution margin per assigned user (₹)"
        hover = "%{x}<br>₹%{y:,.2f} per assigned user"

    figure = go.Figure(
        go.Bar(
            x=categories,
            y=values,
            marker_color=colors,
            text=text,
            textposition="outside",
            cliponaxis=False,
            hovertemplate=hover + "<extra></extra>",
        )
    )

    figure.update_layout(
        showlegend=False,
        xaxis_title=None,
        yaxis_title=title,
    )

    if metric == "night_orders_per_assigned_user":
        figure.update_yaxes(rangemode="tozero")
    else:
        figure.add_hline(y=0, line_color="#718198", line_width=1)

    if not labels:
        figure.add_annotation(
            text="Select Night hours and at least one experiment group.",
            x=0.5,
            y=0.5,
            xref="paper",
            yref="paper",
            showarrow=False,
            font={"color": MUTED},
        )
    return style_figure(figure, height=330)


def render_insight_panel(key: str, headline: str, insights: list[str]) -> None:
    with st.container(key=key):
        st.caption("Executive readout")
        st.markdown(f"**{headline}**")
        for insight in insights:
            st.markdown(f"- {insight}")


def render_kpi_card(
    container,
    key: str,
    label: str,
    value: str,
    context: str,
) -> None:
    with container.container(key=key):
        st.metric(label, value)
        st.caption(context)


def render_chart_card(
    heading: str,
    chart: go.Figure,
    *,
    key: str,
    alt: str,
    subtitle: str | None = None,
) -> None:
    with st.container(border=True, key=key):
        st.markdown(f"**{heading}**")
        if subtitle:
            st.caption(subtitle)
        st.plotly_chart(
            chart,
            theme="streamlit",
            width="stretch",
            config={
                "displayModeBar": False,
                "displaylogo": False,
                "responsive": True,
                "scrollZoom": False,
            },
            alt=alt,
            key=f"{key}_plot",
        )


st.set_page_config(
    page_title="Zippto Night Owl | Executive Intelligence",
    page_icon="🌙",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.html("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@500;600;700;800&display=swap');
:root{--ink:#17243a;--muted:#64748b;--line:#e2e8f0;--paper:#f4f6fa;--white:#fff;--navy:#14233b;--blue:#3678d4;--teal:#159b89;--red:#d95d69;}
html,body,[class*="css"]{font-family:'DM Sans',sans-serif;color:var(--ink)}
.stApp,[data-testid="stAppViewContainer"]{background:var(--paper);color:var(--ink)}
[data-testid="stHeader"]{background:rgba(244,246,250,.92)}
.block-container{max-width:1580px;padding:2rem 3rem 4rem}
[data-testid="stSidebar"]{background:#101d31;border-right:0}
[data-testid="stSidebar"] *{color:#e6edf7!important}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p{color:#aab8cc!important}
[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p{color:#c4d0df!important}
[data-testid="stSidebar"] [data-baseweb="tag"]{background:#2c5e9d}
[data-testid="stSidebar"] hr{border-color:#2a3b53}
h1,h2,h3{font-family:'Manrope',sans-serif!important;color:var(--ink)!important;letter-spacing:-.04em!important}
h2{font-size:1.55rem!important;font-weight:800!important;margin:2.3rem 0 .35rem!important}
h3{font-weight:750!important}
p{line-height:1.55}
[data-testid="stCaptionContainer"] p{color:var(--muted)!important}
[data-testid="stMetric"]{padding:0}
[data-testid="stMetricLabel"] p{color:#64748b!important;font-size:.78rem!important;font-weight:700!important;letter-spacing:.035em;text-transform:uppercase}
[data-testid="stMetricValue"]{font-family:'Manrope',sans-serif;color:#17243a!important;font-size:2rem!important;font-weight:800!important;letter-spacing:-.055em}
[data-testid="stPlotlyChart"]{background:transparent}
.st-key-topbar{display:flex;align-items:center;justify-content:space-between;padding:.15rem 0 1.3rem;border-bottom:1px solid var(--line);margin-bottom:1.5rem}
.st-key-hero{background:var(--navy);border-radius:22px;padding:2rem 2.2rem;color:white;position:relative;overflow:hidden;margin-bottom:1.5rem;box-shadow:0 18px 40px rgba(20,35,59,.13)}
.st-key-hero:after{content:'';position:absolute;width:340px;height:340px;border:1px solid rgba(255,255,255,.12);border-radius:50%;right:-80px;top:-190px;box-shadow:0 0 0 35px rgba(255,255,255,.025),0 0 0 75px rgba(255,255,255,.02)}
.st-key-hero h1{color:#fff!important;font-size:2.6rem!important;margin:.2rem 0 .5rem!important}
.st-key-hero p{color:#c6d2e2!important;margin:.2rem 0}
.st-key-hero .eyebrow{font-size:.7rem;letter-spacing:.18em;text-transform:uppercase;font-weight:700;color:#8ebcf4!important}
.st-key-kpi_total_orders,.st-key-kpi_gmv,.st-key-kpi_aov,.st-key-kpi_contribution_order,.st-key-kpi_total_contribution,.st-key-kpi_night_share,.st-key-kpi_night_repeat,.st-key-kpi_on_time,.st-key-experiment_control_rate,.st-key-experiment_treatment_rate,.st-key-experiment_observed_lift{background:#fff;border:1px solid var(--line);border-radius:16px;padding:1.15rem 1.25rem;min-height:132px;box-shadow:0 4px 16px rgba(22,40,67,.035)}
.st-key-kpi_contribution_order{border-top:3px solid var(--teal)}
.st-key-insight_performance,.st-key-insight_city,.st-key-insight_refund,.st-key-insight_experiment{background:#fff;border:1px solid var(--line);border-radius:16px;padding:1.2rem 1.3rem;box-shadow:0 4px 16px rgba(22,40,67,.035)}
.st-key-performance_panel,.st-key-city_panel,.st-key-city_activity_card,.st-key-hourly_panel,.st-key-weekly_panel,.st-key-refund_chart_card,.st-key-experiment_order_rate_card,.st-key-experiment_contribution_card,.st-key-city_table,.st-key-detail_table{background:#fff!important;border:1px solid var(--line)!important;border-radius:17px!important;padding:1rem!important;box-shadow:0 4px 18px rgba(22,40,67,.035)}
.st-key-experiment_takeaway{background:#fff4f3;border:1px solid #f4d3d1;border-left:4px solid var(--red);border-radius:14px;padding:1rem 1.2rem;margin-top:1rem}
.st-key-randomization_note{margin-top:.75rem}
.st-key-recommendation{background:#eaf5f2;border:1px solid #c7e6dc;border-radius:18px;padding:1.5rem 1.7rem}
.st-key-recommendation h3{color:#123e3a!important;font-size:1.35rem!important}
.st-key-recommendation p,.st-key-recommendation li{color:#315b56!important;line-height:1.7}
.st-key-recommendation .recommendation-kicker{color:#13816f!important;font-size:.72rem;font-weight:800;letter-spacing:.15em;text-transform:uppercase}
[data-testid="stAlert"]{border-radius:14px}
div[data-baseweb="select"]>div{background:#fff;border-color:#cbd5e1}
@media(max-width:900px){.block-container{padding:1rem}.st-key-hero{padding:1.4rem}.st-key-hero h1{font-size:2rem!important}[data-testid="stMetricValue"]{font-size:1.5rem!important}}
</style>
""")

orders_source, unit_source, refunds_source, assignments_source, customers_source = (
    load_source_data()
)
require_columns(
    orders_source,
    {"since_launch", "business_date", "city", "hour", "period"},
    "data/processed/delivered_orders.csv",
)
require_columns(
    assignments_source,
    {"experiment_group"},
    "data/raw/experiment_assignment.csv",
)
launch_orders = since_launch(orders_source)
launch_dates = pd.to_datetime(launch_orders["business_date"], errors="coerce")
if launch_dates.isna().any() or launch_dates.empty:
    raise ValueError("Post-launch delivered orders must contain valid business_date values.")
date_min = launch_dates.min().date()
date_max = launch_dates.max().date()
city_options = sorted(launch_orders["city"].dropna().unique().tolist())
hour_options = sorted(launch_orders["hour"].dropna().astype(int).unique().tolist())
experiment_group_labels = {"control": "Control", "free_delivery": "Free delivery"}
group_options = [
    group for group in experiment_group_labels if group in assignments_source["experiment_group"].unique()
]

with st.sidebar:
    st.markdown("""
    <div style='padding:.5rem 0 1.5rem'>
      <div style='font-size:.68rem;letter-spacing:.2em;font-weight:800;color:#83b8f4'>ZIPPTO / INDIA AI OPEN</div>
      <div style='font-family:Manrope;font-size:1.35rem;font-weight:800;margin-top:.35rem'>NIGHT OWL <span style='color:#83b8f4'>↗</span></div>
      <div style='font-size:.78rem;color:#aab8cc'>Executive intelligence</div>
    </div>
    """,unsafe_allow_html=True)
    st.markdown("---")
    st.markdown("**REPORT CONTROLS**")
    selected_cities = st.multiselect(
        "City",
        options=city_options,
        default=city_options,
        key="city_filter",
    )
    selected_periods = st.multiselect(
        "Operating period",
        options=["Day", "Night"],
        default=["Day", "Night"],
        key="period_filter",
    )
    hour_labels = ["All available hours"] + [f"{hour:02d}:00" for hour in hour_options]
    selected_hour_label = st.selectbox(
        "Individual hour (IST)",
        options=hour_labels,
        key="hour_filter",
        help="Choose one hour or keep all hours included in the selected period.",
    )
    selected_hour = (
        None
        if selected_hour_label == "All available hours"
        else int(selected_hour_label[:2])
    )
    selected_date_range = st.date_input(
        "Business date range (IST)",
        value=(date_min, date_max),
        min_value=date_min,
        max_value=date_max,
        format="DD-MM-YYYY",
        key="business_date_filter",
    )
    selected_groups = st.multiselect(
        "Experiment group",
        options=group_options,
        default=group_options,
        format_func=lambda group: experiment_group_labels[group],
        key="experiment_group_filter",
    )
    st.caption(
        "Filters apply to delivered-order KPIs, charts and drill-down. "
        "Experiment outcomes remain Night-specific; assigned-user denominators include zero-order users."
    )
    st.markdown("---")
    st.caption("DATA WINDOW")
    st.markdown(f"**{date_min:%d %b} – {date_max:%d %b %Y}**")
    st.caption("Since launch · delivered orders · IST · INR")

if (
    not isinstance(selected_date_range, (tuple, list))
    or len(selected_date_range) != 2
    or any(boundary is None for boundary in selected_date_range)
):
    st.error("Choose both a start date and an end date to continue.")
    st.stop()
if selected_date_range[0] > selected_date_range[1]:
    st.error("The start date must be on or before the end date.")
    st.stop()
selected_date_range = (selected_date_range[0], selected_date_range[1])

with st.container(key="topbar"):
    left, right = st.columns([3, 1])
    with left:
        st.markdown(
            "<span style='font-size:.76rem;font-weight:800;letter-spacing:.14em;color:#64748b'>"
            "STRATEGY & PERFORMANCE / NIGHT OWL</span>",
            unsafe_allow_html=True,
        )
    with right:
        st.markdown(
            "<div style='text-align:right;font-size:.78rem;color:#64748b'>"
            "INDIA AI OPEN · ROUND 2</div>",
            unsafe_allow_html=True,
        )

with st.container(key="hero"):
    st.markdown("""
    <p class='eyebrow'>Zippto · Late-night delivery intelligence</p>
    <h1>Growth after dark.<br>Profitability in focus.</h1>
    <p style='max-width:720px;font-size:1rem'>Night Owl has generated meaningful demand, but current late-night unit economics remain unprofitable.</p>
    <p style='font-size:.76rem;color:#aabbd0!important;margin-top:1.1rem'>ANALYSIS FROM 28 SEPTEMBER 2026 &nbsp; / &nbsp; POST-LAUNCH &nbsp; / &nbsp; IST</p>
    """,unsafe_allow_html=True)

dashboard = prepare_filtered_dashboard_data(
    orders_source,
    unit_source,
    refunds_source,
    assignments_source,
    customers_source,
    selected_periods,
    selected_cities,
    selected_groups,
    selected_hour,
    selected_date_range,
)
day = dashboard.periods.loc["Day"]
night = dashboard.periods.loc["Night"]
period_scope = " + ".join(selected_periods) if selected_periods else "No periods selected"
scope_description = (
    f"{selected_date_range[0]:%d %b %Y} – {selected_date_range[1]:%d %b %Y}"
    f" · {', '.join(selected_cities) if selected_cities else 'No cities'}"
    f" · {period_scope}"
    f" · {selected_hour_label}"
)

if not selected_periods:
    st.info("Select Day, Night, or both operating periods to populate the dashboard.")
if not selected_cities:
    st.info("Select at least one city to populate the dashboard.")
if selected_hour is not None:
    hour_periods = set(
        launch_orders.loc[launch_orders["hour"].eq(selected_hour), "period"]
    )
    if not hour_periods.intersection(selected_periods):
        st.warning(
            f"{selected_hour_label} is outside the selected operating period. "
            "Choose a compatible period or hour."
        )
if not selected_groups:
    st.info("Select at least one experiment group to populate the dashboard.")

st.markdown(
    "<div style='font-size:.72rem;font-weight:800;letter-spacing:.15em;color:#64748b;"
    "margin:1.6rem 0 .8rem'>01 / EXECUTIVE SNAPSHOT</div>",
    unsafe_allow_html=True,
)
st.caption(f"Filtered scope · {scope_description}")
primary_kpis = st.columns(4, gap="medium")
render_kpi_card(
    primary_kpis[0],
    "kpi_total_orders",
    "Delivered orders",
    f"{len(dashboard.orders):,}",
    "Delivered · post-launch · selected scope",
)
render_kpi_card(
    primary_kpis[1],
    "kpi_gmv",
    "GMV",
    format_optional_inr(dashboard.gmv),
    "Sum of delivered-order GMV",
)
render_kpi_card(
    primary_kpis[2],
    "kpi_aov",
    "Average order value",
    format_optional_inr(dashboard.aov),
    "Delivered GMV ÷ delivered orders",
)
render_kpi_card(
    primary_kpis[3],
    "kpi_contribution_order",
    "Contribution / order",
    format_optional_inr(
        dashboard.contribution_margin_per_order,
        show_positive_sign=True,
    ),
    "Existing order-level unit-economics model",
)

secondary_kpis = st.columns(4, gap="medium")
render_kpi_card(
    secondary_kpis[0],
    "kpi_total_contribution",
    "Contribution margin",
    format_optional_inr(dashboard.contribution_margin, show_positive_sign=True),
    "Sum of existing order-level contribution",
)
render_kpi_card(
    secondary_kpis[1],
    "kpi_night_share",
    "Night order share",
    format_optional_pct(dashboard.night_order_share),
    "Night orders ÷ selected delivered orders",
)
render_kpi_card(
    secondary_kpis[2],
    "kpi_night_repeat",
    "Night repeat rate",
    format_optional_pct(dashboard.night_repeat_rate),
    "Customers with 2+ Night orders ÷ those with 1+",
)
render_kpi_card(
    secondary_kpis[3],
    "kpi_on_time",
    "On-time delivery",
    format_optional_pct(dashboard.on_time_pct),
    "Delivered within promised minutes",
)

st.markdown(
    "<div style='font-size:.72rem;font-weight:800;letter-spacing:.15em;color:#64748b;"
    "margin:2.2rem 0 .8rem'>02 / OPERATING PERFORMANCE</div>",
    unsafe_allow_html=True,
)
st.subheader("Service quality is strong. Basket economics need work.")
performance_columns = st.columns([1.8, 1], gap="large")
with performance_columns[0]:
    render_chart_card(
        "Day vs Night · Operating scorecard",
        build_performance_figure(
            dashboard.periods,
            dashboard.periods["on_time_pct"].dropna(),
        ),
        key="performance_panel",
        subtitle=f"Volume, average basket, contribution and on-time delivery · {scope_description}.",
        alt="Filtered Day and Night operating comparison for orders, AOV, contribution margin per order, and on-time delivery.",
    )
with performance_columns[1]:
    if pd.notna(day["aov"]) and pd.notna(night["aov"]):
        render_insight_panel(
            "insight_performance",
            "Night service is reliable; basket economics lag",
            [
                f"Night on-time delivery reached **{float(night['on_time_pct']):.2f}%**, "
                f"{float(night['on_time_pct'] - day['on_time_pct']):.2f} percentage points above Day.",
                f"Night AOV is **{format_inr(float(night['aov']))}**, "
                f"{format_inr(float(day['aov'] - night['aov']))} below Day.",
                f"Night contribution is **{format_inr(float(night['contribution_margin_per_order']))} per order**, "
                f"versus {format_inr(float(day['contribution_margin_per_order']), show_positive_sign=True)} in Day.",
            ],
        )
    else:
        st.info("Select both periods and a date range with data to compare Day and Night.")

st.markdown(
    "<div style='font-size:.72rem;font-weight:800;letter-spacing:.15em;color:#64748b;"
    "margin:2.2rem 0 .8rem'>03 / CITY ECONOMICS</div>",
    unsafe_allow_html=True,
)
st.subheader("Night profitability varies by city")
city_columns = st.columns([1.8, 1], gap="large")
with city_columns[0]:
    render_chart_card(
        "Night contribution margin by city",
        build_city_figure(dashboard.city_profitability),
        key="city_panel",
        subtitle="Ranked weakest to strongest · negative values indicate loss per delivered Night order.",
        alt="Night contribution margin per order by city in the filtered scope.",
    )
with city_columns[1]:
    if dashboard.city_profitability.empty:
        st.info("Include Night in the selected period and choose a scope with Night orders.")
    else:
        weakest_cities = dashboard.city_profitability.head(2)
        render_insight_panel(
            "insight_city",
            "Weakest Night cities in this scope",
            [
                f"**{row.city}** · {format_inr(float(row.contribution_margin_per_order))} per Night order"
                for row in weakest_cities.itertuples(index=False)
            ],
        )

city_detail_columns = st.columns([1.2, 1], gap="large")
with city_detail_columns[0]:
    render_chart_card(
        "Delivered orders and GMV by city",
        build_city_activity_figure(dashboard.city_activity),
        key="city_activity_card",
        subtitle="City comparison uses the selected period, date, hour and experiment-group filters.",
        alt="Delivered order count and GMV by city for the selected dashboard scope.",
    )
with city_detail_columns[1]:
    with st.container(border=True, key="city_table"):
        st.markdown("**City unit-economics detail · selected scope**")
        if dashboard.city_activity.empty:
            st.info("No city-level results match the selected filters.")
        else:
            city_table = dashboard.city_activity.rename(
                columns={
                    "city": "City",
                    "delivered_orders": "Delivered orders",
                    "gmv": "GMV (₹)",
                    "total_contribution_margin": "Contribution margin (₹)",
                    "contribution_margin_per_order": "Contribution / order (₹)",
                }
            )
            st.dataframe(
                city_table,
                width="stretch",
                hide_index=True,
                column_config={
                    "GMV (₹)": st.column_config.NumberColumn(format="₹ %.2f"),
                    "Contribution margin (₹)": st.column_config.NumberColumn(format="₹ %.2f"),
                    "Contribution / order (₹)": st.column_config.NumberColumn(format="₹ %.2f"),
                },
                alt="City-level delivered orders, GMV, contribution margin, and contribution per order.",
            )

st.markdown(
    "<div style='font-size:.72rem;font-weight:800;letter-spacing:.15em;color:#64748b;"
    "margin:2.2rem 0 .8rem'>04 / HOURLY OPERATIONS</div>",
    unsafe_allow_html=True,
)
st.subheader("Order volume and contribution by hour")
hourly_columns = st.columns([1.8, 1], gap="large")
with hourly_columns[0]:
    render_chart_card(
        "Delivered orders and contribution margin by hour",
        build_hourly_figure(dashboard.hourly),
        key="hourly_panel",
        subtitle="Hourly order counts and existing order-level contribution, using IST order hour.",
        alt="Delivered orders and total contribution margin by hour in the selected scope.",
    )
with hourly_columns[1]:
    if dashboard.hourly.empty:
        st.info("No hourly results match the selected filters.")
    else:
        busiest = dashboard.hourly.loc[dashboard.hourly["delivered_orders"].idxmax()]
        weakest_hour = dashboard.hourly.loc[
            dashboard.hourly["total_contribution_margin"].idxmin()
        ]
        render_insight_panel(
            "insight_hourly",
            "Hourly operating readout",
            [
                f"Highest selected order volume: **{int(busiest['hour']):02d}:00 IST** "
                f"({int(busiest['delivered_orders']):,} orders).",
                f"Lowest total contribution in the selected hours: "
                f"**{int(weakest_hour['hour']):02d}:00 IST** "
                f"({format_inr(float(weakest_hour['total_contribution_margin']))}).",
            ],
        )

st.markdown(
    "<div style='font-size:.72rem;font-weight:800;letter-spacing:.15em;color:#64748b;"
    "margin:2.2rem 0 .8rem'>05 / WEEKLY PERFORMANCE</div>",
    unsafe_allow_html=True,
)
st.subheader("Track delivered demand and contribution over reporting weeks")
render_chart_card(
    "Weekly delivered orders and contribution margin",
    build_weekly_figure(dashboard.weekly),
    key="weekly_panel",
    subtitle="Reporting weeks start Monday; the date range and all other filters apply.",
    alt="Weekly delivered order counts and total contribution margin for the selected scope.",
)

st.markdown(
    "<div style='font-size:.72rem;font-weight:800;letter-spacing:.15em;color:#64748b;"
    "margin:2.2rem 0 .8rem'>06 / CUSTOMER EXPERIENCE</div>",
    unsafe_allow_html=True,
)
st.subheader("Refund exposure by operating period")
refund_columns = st.columns([1.8, 1], gap="large")
with refund_columns[0]:
    render_chart_card(
        "Refunded GMV as a share of delivered GMV",
        build_refund_figure(dashboard.refunds),
        key="refund_chart_card",
        subtitle="Refund transactions linked to their delivered parent orders.",
        alt="Day and Night refund rates as refunded GMV divided by delivered GMV in the selected scope.",
    )
with refund_columns[1]:
    refund_rates = (
        dashboard.refunds.set_index("period")["refund_rate_pct"]
        if not dashboard.refunds.empty
        else pd.Series(dtype=float)
    )
    day_refund_rate = refund_rates.get("Day")
    night_refund_rate = refund_rates.get("Night")
    refund_insights = []
    if day_refund_rate is not None:
        refund_insights.append(f"Day refund rate · **{float(day_refund_rate):.2f}%**")
    if night_refund_rate is not None:
        refund_insights.append(f"Night refund rate · **{float(night_refund_rate):.2f}%**")
    if day_refund_rate is not None and night_refund_rate is not None:
        refund_insights.append(
            f"Night is **{float(night_refund_rate - day_refund_rate):.2f} percentage points** above Day."
        )
    if refund_insights:
        render_insight_panel(
            "insight_refund",
            "Filtered refund exposure",
            refund_insights,
        )
    else:
        st.info("No refund-rate results match the selected filters.")

st.markdown(
    "<div style='font-size:.72rem;font-weight:800;letter-spacing:.15em;color:#64748b;"
    "margin:2.2rem 0 .8rem'>07 / EXPERIMENT READOUT</div>",
    unsafe_allow_html=True,
)
st.subheader("More Night orders did not translate into better contribution economics")
st.caption(
    "Orders and contribution use the existing Night unit-economics rows. "
    "The denominator remains every assigned user in the selected city/group cohort, including users with zero orders."
)
experiment = dashboard.experiment
has_both_groups = {"control", "free_delivery"}.issubset(experiment.index)
observed_lift = None
contribution_difference = None
if has_both_groups:
    control = experiment.loc["control"]
    free_delivery = experiment.loc["free_delivery"]
    if float(control["night_orders_per_assigned_user"]) != 0:
        observed_lift = (
            float(free_delivery["night_orders_per_assigned_user"])
            / float(control["night_orders_per_assigned_user"])
            - 1
        ) * 100
    contribution_difference = float(
        free_delivery["contribution_margin_per_assigned_user"]
        - control["contribution_margin_per_assigned_user"]
    )

if experiment.empty:
    st.info(
        "Experiment outcomes are Night-specific. Include Night, select a compatible Night hour, "
        "and choose at least one city and experiment group."
    )
else:
    visible_experiment_groups = [
        group for group in ["control", "free_delivery"] if group in experiment.index
    ]
    experiment_kpi_columns = st.columns(
        len(visible_experiment_groups) + int(has_both_groups),
        gap="medium",
    )
    for column_index, group in enumerate(visible_experiment_groups):
        label = experiment_group_labels[group]
        row = experiment.loc[group]
        render_kpi_card(
            experiment_kpi_columns[column_index],
            f"experiment_{group}_rate",
            f"{label} · Night orders / assigned user",
            f"{float(row['night_orders_per_assigned_user']):.4f}",
            f"{int(row['assigned_users']):,} assigned users",
        )
    if has_both_groups:
        render_kpi_card(
            experiment_kpi_columns[len(visible_experiment_groups)],
            "experiment_observed_lift",
            "Observed order-frequency lift",
            "—" if observed_lift is None else f"{observed_lift:+.2f}%",
            "Observed group difference · not a causal estimate",
        )
    experiment_chart_columns = st.columns(2, gap="large")
    with experiment_chart_columns[0]:
        render_chart_card(
            "Night order frequency by assigned group",
            build_experiment_figure(
                experiment,
                "night_orders_per_assigned_user",
                selected_groups,
            ),
            key="experiment_order_rate_card",
            subtitle="Night orders ÷ all assigned users in the selected cohort.",
            alt="Night orders per assigned user by selected experiment group.",
        )
    with experiment_chart_columns[1]:
        render_chart_card(
            "Night contribution per assigned user",
            build_experiment_figure(
                experiment,
                "contribution_margin_per_assigned_user",
                selected_groups,
            ),
            key="experiment_contribution_card",
            subtitle="Uses existing allocated contribution, including shared Night store-cost allocation; this is not an incremental-cost estimate.",
            alt="Existing allocated Night contribution margin per assigned user by selected experiment group.",
        )
    if has_both_groups and contribution_difference is not None:
        with st.container(key="experiment_takeaway"):
            st.markdown(
                f"**Commercial takeaway:** more Night orders did not translate into better "
                f"contribution economics. Free delivery vs Control differs by "
                f"**{format_inr(contribution_difference)} per assigned user** in the existing "
                "allocated contribution measure."
            )
    elif not has_both_groups:
        st.info("Select both Control and Free delivery to compare group lift and contribution differences.")
with st.container(key="randomization_note"):
    st.warning(
        "The README does not document the randomization mechanism. Treat group differences as observed, "
        "not as validated causal effects.",
        title="Methodological limitation",
    )

st.markdown(
    "<div style='font-size:.72rem;font-weight:800;letter-spacing:.15em;color:#64748b;"
    "margin:2.2rem 0 .8rem'>08 / FILTERED ORDER DRILL-DOWN</div>",
    unsafe_allow_html=True,
)
st.subheader("Inspect the orders behind this view")
with st.container(border=True, key="detail_table"):
    st.caption(
        f"Filtered delivered orders · {scope_description}. "
        "The table shows up to 5,000 recent rows; download includes every matching row."
    )
    detail = dashboard.orders.merge(
        dashboard.unit_economics[["order_id", "contribution_margin"]],
        on="order_id",
        how="left",
        validate="one_to_one",
    )
    customer_group = assignments_source.set_index("customer_id")["experiment_group"]
    detail["experiment_group"] = detail["customer_id"].map(customer_group)
    detail["business_date"] = pd.to_datetime(detail["business_date"]).dt.date
    detail = detail[
        [
            "order_id",
            "business_date",
            "city",
            "period",
            "hour",
            "experiment_group",
            "gmv",
            "discount",
            "delivery_fee",
            "contribution_margin",
            "promised_minutes",
            "delivered_minutes",
        ]
    ].rename(
        columns={
            "order_id": "Order ID",
            "business_date": "Business date",
            "city": "City",
            "period": "Period",
            "hour": "Hour (IST)",
            "experiment_group": "Experiment group",
            "gmv": "GMV (₹)",
            "discount": "Discount (₹)",
            "delivery_fee": "Delivery fee (₹)",
            "contribution_margin": "Contribution margin (₹)",
            "promised_minutes": "Promised (min)",
            "delivered_minutes": "Delivered (min)",
        }
    ).sort_values(["Business date", "Order ID"], ascending=[False, False])
    if detail.empty:
        st.info("No order rows match the selected filters.")
    else:
        st.dataframe(
            detail.head(5000),
            width="stretch",
            hide_index=True,
            column_config={
                "GMV (₹)": st.column_config.NumberColumn(format="₹ %.2f"),
                "Discount (₹)": st.column_config.NumberColumn(format="₹ %.2f"),
                "Delivery fee (₹)": st.column_config.NumberColumn(format="₹ %.2f"),
                "Contribution margin (₹)": st.column_config.NumberColumn(format="₹ %.2f"),
            },
            alt="Filtered delivered-order detail with experiment group and existing contribution margin.",
        )
        st.download_button(
            "Download all filtered order rows",
            data=lambda: detail.to_csv(index=False).encode("utf-8"),
            file_name="zippto_filtered_delivered_orders.csv",
            mime="text/csv",
            key="download_filtered_orders",
        )

st.markdown(
    "<div style='font-size:.72rem;font-weight:800;letter-spacing:.15em;color:#64748b;"
    "margin:2.2rem 0 .8rem'>09 / MANAGEMENT DECISION</div>",
    unsafe_allow_html=True,
)
st.subheader("Protect the opportunity. Fix the economics before expanding.")
with st.container(key="recommendation"):
    st.markdown("""
    <p class='recommendation-kicker'>Recommended decision · Continue selectively</p>
    <h3>Do not scale blanket free delivery yet.</h3>
    <ul>
      <li><b>Improve basket economics:</b> test minimum basket thresholds and targeted incentives rather than universal fee waivers.</li>
      <li><b>Fix city-level losses:</b> investigate Hyderabad and Gurugram before expanding coverage.</li>
      <li><b>Protect service quality:</b> preserve the strong on-time performance while reducing Night refund exposure.</li>
      <li><b>Run a stronger follow-up test:</b> document random assignment and evaluate contribution per assigned user as the primary outcome.</li>
    </ul>
    <p><b>Unit-economics guardrail:</b> separate fixed store-night allocation from avoidable marginal costs when assessing expansion decisions.</p>
    """,unsafe_allow_html=True)

st.markdown(
    "<div style='border-top:1px solid #dbe2eb;margin-top:2rem;padding-top:1rem;"
    "color:#64748b;font-size:.72rem'>ZIPPTO NIGHT OWL · EXECUTIVE INTELLIGENCE "
    "&nbsp; / &nbsp; SOURCE: VERIFIED PROCESSED DATASETS &nbsp; / &nbsp; CURRENCY: INR</div>",
    unsafe_allow_html=True,
)
