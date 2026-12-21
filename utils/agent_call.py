import os
import json
from dotenv import load_dotenv
from google.genai import types 
from google import genai
from tavily import TavilyClient
from urllib.parse import urlparse
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache, partial
import streamlit as st

import logging
from jsonschema import validate
from utils.retry import retry_api

load_dotenv()


@lru_cache(maxsize=1)
def get_gemini_client():
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("Gemini is not configured")
    return genai.Client(api_key=key, http_options=types.HttpOptions(
        timeout=45000, retry_options=types.HttpRetryOptions(attempts=1)
    ))


@lru_cache(maxsize=1)
def get_tavily_client():
    key = os.getenv("TAVILY_API_KEY")
    if not key:
        raise RuntimeError("Tavily is not configured")
    return TavilyClient(api_key=key)


TEMPERATURES = {
    "parser": 0.1,
    "analysis": 0.2,
    "skills": 0.35,
    "ats": 0.15,
    "planning": 0.6,
    "selection": 0.25,
    "rewrite":0.35
}

# ---- Call Gemini api ----
def call_gemini(context, PROMPT, RESPONSE_SCHEMA, temp=0.3, *, retries=2):
    client = get_gemini_client()
    primary = os.getenv("GEMINI_MODEL") or "gemini-3.1-flash-lite"
    alternate = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-3.5-flash-lite")
    config = types.GenerateContentConfig(
        system_instruction=PROMPT,
        response_mime_type="application/json",
        response_json_schema=RESPONSE_SCHEMA,
        temperature=temp,
    )

    def generate(model):
        response = client.models.generate_content(
            model=model, contents=json.dumps(context), config=config
        )
        result = json.loads(response.text or "")
        validate(result, RESPONSE_SCHEMA)
        if not result or ("rewritten_resume" in result and not result["rewritten_resume"]):
            raise ValueError("Empty agent response")
        return result

    fallback = partial(generate, alternate) if alternate and alternate != primary else None
    return retry_api(partial(generate, primary), retries=retries, fallback=fallback)


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_search_results(query, n_results=5):
    client = get_tavily_client()

    def search():
        local_results = []
        response = client.search(
                timeout=15,
                query=query,
                max_results=n_results,  
                topic="general",
                include_domains=[
                    "github.com", "kaggle.com", "huggingface.co", "learn.microsoft.com",
                    "developer.mozilla.org", "cloud.google.com", "aws.amazon.com",
                    "docs.docker.com", "fastapi.tiangolo.com", "docs.python.org",
                    "streamlit.io", "pytorch.org", "tensorflow.org", "scikit-learn.org",
                    "langchain.com", "roadmap.sh", "opencv.org", "react.dev"
                ]
            )
    
        for result in response["results"]: 
            local_results.append({  "query": query,
                                    "title": result["title"],
                                    "content": result["content"][:500],
                                    "url": result["url"],
                                    "domain": urlparse(result["url"]).netloc }
                                )
        return local_results

    return retry_api(search, retries=2)


def search_web(queries, n_results=5):
    def search_one(query):
        try:
            return fetch_search_results(query, n_results=n_results)
        except Exception as exc:
            logging.warning("Project search failed (%s)", type(exc).__name__)
            return []

    if not queries:
        raise ValueError("No project queries")
    with ThreadPoolExecutor(max_workers=min(5, len(queries))) as executor:
        return [item for results in executor.map(search_one, queries) for item in results]
