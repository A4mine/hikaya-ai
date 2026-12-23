#!/bin/bash
# Starts the API (port 8000, internal) and the interface (port 7860, public on Hugging Face)
uvicorn api.main:app --host 0.0.0.0 --port 8000 &
streamlit run ui/app.py --server.port 7860 --server.address 0.0.0.0 --server.headless true
