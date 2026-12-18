import streamlit as st
import pandas as pd

st.title("Sales Dashboard")

data = {
    "Month": ["Jan", "Feb", "Mar", "Apr", "May"],
    "Sales": [12000, 15000, 18000, 14000, 22000]
}

df = pd.DataFrame(data)

st.subheader("Sales Dataset")
st.dataframe(df)

st.subheader("Sales Bar Chart")
st.bar_chart(df, x="Month", y="Sales")

st.subheader("Sales Trend")
st.line_chart(df, x="Month", y="Sales")
