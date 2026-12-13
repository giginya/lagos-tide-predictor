from datetime import date, datetime, time, timedelta
from os import environ
from zoneinfo import ZoneInfo

import altair as alt
import streamlit as st

from tide_engine import LagosTideEngine, load_station
from tide_tables import predict_high_low

MAX_DAYS = 366
MAX_POINTS = 20_000
UTC = ZoneInfo("UTC")
WAT = ZoneInfo("Africa/Lagos")
HISTORICAL_START = date(1995, 1, 1)
HISTORICAL_END = date(1996, 1, 1)


@st.cache_resource
def get_engine(station_path):
    return LagosTideEngine(load_station(station_path) if station_path else None)


@st.cache_data(ttl=3600, max_entries=128)
def build_prediction(start_dt, end_dt, interval_minutes, station):
    engine = LagosTideEngine(station)
    df = engine.generate_series(start_dt, end_dt, interval_minutes)
    return df, *predict_high_low(engine, start_dt, end_dt)


def validate_request(start_dt, end_dt, interval_minutes):
    if end_dt <= start_dt:
        return "End date and time must be after the start date and time."
    duration = end_dt - start_dt
    if duration > timedelta(days=MAX_DAYS):
        return f"Prediction range is limited to {MAX_DAYS} days."
    points = duration // timedelta(minutes=interval_minutes) + 1
    if points > MAX_POINTS:
        return f"This request would generate {points:,} rows. The limit is {MAX_POINTS:,}."
    return None


def table_for_display(frame, zone):
    return frame.assign(Time=frame["Time"].dt.tz_convert(zone).map(
        lambda instant: instant.isoformat(timespec="seconds")
    ))


st.title("Lagos Harbour Tide Predictor")
st.caption("Astronomical tide research")
station_path = environ.get("LAGOS_TIDE_STATION")
try:
    station = get_engine(station_path).station
except (OSError, TypeError, ValueError, KeyError) as exc:
    st.error(f"Invalid station configuration. {exc}")
    st.stop()

st.write(f"Station **{station.station_id}** · Height reference **{station.datum}**")
st.caption(station.provenance)
if not station_path:
    st.info("The bundled Lagos-C fit is available for historical reconstruction of the 1995 holdout. "
            "Heights refer to historical tide staff zero. Contemporary chart-datum use requires "
            "a verified station fit and datum connection.")

with st.form("prediction_form"):
    clock_label = st.selectbox("Input and table time zone", ("WAT (UTC+01:00)", "UTC"))
    zone = WAT if clock_label.startswith("WAT") else UTC
    today = datetime.now(zone).date() if station_path else date(1995, 6, 15)
    limits = {} if station_path else {"min_value": HISTORICAL_START, "max_value": HISTORICAL_END}
    col1, col2 = st.columns(2)
    with col1:
        start_day = st.date_input("Start Date", value=today, **limits)
        start_clock = st.time_input("Start Time", value=time(0, 0), step=timedelta(minutes=15))
    with col2:
        end_day = st.date_input("End Date", value=today + timedelta(days=1), **limits)
        end_clock = st.time_input("End Time", value=time(0, 0), step=timedelta(minutes=15))
    interval = st.number_input("Interval Minutes", min_value=1, max_value=1440, value=15, step=1)
    submitted = st.form_submit_button("Generate Prediction")

if submitted:
    start_dt = datetime.combine(start_day, start_clock, tzinfo=zone).astimezone(UTC)
    end_dt = datetime.combine(end_day, end_clock, tzinfo=zone).astimezone(UTC)
    validation_error = validate_request(start_dt, end_dt, interval)
    if not station_path and (
        start_dt < datetime.combine(HISTORICAL_START, time.min, tzinfo=UTC)
        or end_dt >= datetime.combine(HISTORICAL_END, time.min, tzinfo=UTC)
    ):
        validation_error = "Select instants within the 1995 UTC historical holdout."
    if validation_error:
        st.error(validation_error)
        st.stop()

    with st.spinner("Generating tide prediction…"):
        df, highs, lows = build_prediction(start_dt, end_dt, interval, station)

    for title, frame in (("Tide Table", df), ("High Waters", highs), ("Low Waters", lows)):
        st.subheader(title)
        st.dataframe(table_for_display(frame, zone), width="stretch", hide_index=True)

    st.subheader("Tidal Curve")
    chart = alt.Chart(df).mark_line().encode(
        x=alt.X("Time:T", title="Time (UTC)", scale=alt.Scale(type="utc")),
        y=alt.Y("Height_m:Q", title="Height (m)", scale=alt.Scale(zero=False)),
    )
    st.altair_chart(chart, width="stretch")

    exported = table_for_display(df, UTC).rename(columns={"Time": "Time_UTC"}).assign(
        Station=station.station_id, Vertical_Reference=station.datum,
        Phase_Convention=station.phase_convention, Coefficient_Provenance=station.provenance,
    )
    st.download_button("Download CSV (UTC)", exported.to_csv(index=False).encode(),
                       "lagos_tide_table.csv", "text/csv")
