#!/bin/bash
# Run Streamlit UI from project root
cd "$(dirname "$0")/.."
streamlit run app.py --server.port 8501
