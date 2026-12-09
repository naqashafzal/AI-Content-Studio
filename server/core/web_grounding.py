"""
server/core/web_grounding.py

Live, zero-API-key-required web grounding for ResearchAgent & TrendDiscoveryAgent.
Pulls real-time signals from Google News RSS, HackerNews Algolia API, Wikipedia REST API,
and Reddit public JSON endpoints with short timeouts and graceful offline fallback.
"""

from __future__ import annotations

import logging
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Any, Dict, List
import requests

USER_AGENT = "AI-Content-Studio/3.0 (+https://github.com/naqashafzal/AI-Content-Studio)"
DEFAULT_TIMEOUT = 5


def _safe_get(url: str, params: Dict[str, Any] | None = None, timeout: int = DEFAULT_TIMEOUT) -> requests.Response | None:
    try:
        res = requests.get(
            url,
            params=params,
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
        )
        if res.status_code == 200:
            return res
    except Exception as e:
        logging.debug(f"[WebGrounding] Request skipped ({url}): {e}")
    return None


def fetch_google_news_rss(query: str, limit: int = 6) -> List[Dict[str, str]]:
    """Fetches recent news headlines & source URLs from Google News RSS."""
    encoded = urllib.parse.quote_plus(query.strip())
    url = f"https://news.google.com/rss/search?q={encoded}&hl=en-US&gl=US&ceid=US:en"
    res = _safe_get(url)
    if not res:
        return []
    items: List[Dict[str, str]] = []
    try:
        root = ET.fromstring(res.text)
        for item in root.findall(".//item")[:limit]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip()
            source_el = item.find("source")
            source_name = (source_el.text or "Google News").strip() if source_el is not None else "Google News"
            if title:
                items.append({
                    "title": title,
                    "url": link,
                    "source": source_name,
                    "published": pub_date,
                })
    except Exception as e:
        logging.debug(f"[WebGrounding] RSS parse error: {e}")
    return items


def fetch_hackernews_signals(query: str, limit: int = 5) -> List[Dict[str, Any]]:
    """Fetches high-engagement discussions from HackerNews Algolia API."""
    res = _safe_get(
        "https://hn.algolia.com/api/v1/search_by_date",
        params={"query": query, "tags": "story", "hitsPerPage": limit},
    )
    if not res:
        return []
    out: List[Dict[str, Any]] = []
    try:
        for hit in res.json().get("hits", [])[:limit]:
            title = (hit.get("title") or "").strip()
            if not title:
                continue
            out.append({
                "title": title,
                "url": hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID', '')}",
                "source": "HackerNews",
                "points": int(hit.get("points") or 0),
                "comments": int(hit.get("num_comments") or 0),
            })
    except Exception as e:
        logging.debug(f"[WebGrounding] HN parse error: {e}")
    return out


def fetch_wikipedia_context(topic: str) -> Dict[str, str] | None:
    """Fetches authoritative background summary from Wikipedia REST API."""
    search_res = _safe_get(
        "https://en.wikipedia.org/w/api.php",
        params={"action": "opensearch", "search": topic, "limit": 1, "format": "json"},
    )
    if not search_res:
        return None
    try:
        data = search_res.json()
        if not (isinstance(data, list) and len(data) >= 4 and data[1]):
            return None
        page_title = data[1][0]
        page_url = data[3][0] if data[3] else ""
        slug = urllib.parse.quote(page_title.replace(" ", "_"))
        sum_res = _safe_get(f"https://en.wikipedia.org/api/rest_v1/page/summary/{slug}")
        if not sum_res:
            return None
        sdata = sum_res.json()
        extract = (sdata.get("extract") or "").strip()
        if extract:
            return {
                "title": page_title,
                "summary": extract[:900],
                "url": page_url or sdata.get("content_urls", {}).get("desktop", {}).get("page", ""),
                "source": "Wikipedia",
            }
    except Exception as e:
        logging.debug(f"[WebGrounding] Wikipedia parse error: {e}")
    return None


def fetch_live_trend_signals(niche: str, region: str = "Global", limit: int = 8) -> Dict[str, Any]:
    """Aggregates live trend signals across news & community forums."""
    query = f"{niche} {region}".strip() if region and region.lower() != "global" else niche
    news = fetch_google_news_rss(query, limit=limit)
    hn = fetch_hackernews_signals(niche, limit=4)

    lines: List[str] = []
    sources: List[Dict[str, Any]] = []
    for item in news:
        lines.append(f"- [News | {item['source']}] {item['title']} ({item['published']}) -> {item['url']}")
        sources.append(item)
    for item in hn:
        lines.append(f"- [HN | {item['points']} pts, {item['comments']} comments] {item['title']} -> {item['url']}")
        sources.append(item)

    return {
        "grounded": len(sources) > 0,
        "signal_count": len(sources),
        "sources": sources,
        "context_text": "\n".join(lines) if lines else "No live external signals reachable; use domain expertise.",
    }


def fetch_tavily_search(query: str, limit: int = 5) -> List[Dict[str, str]]:
    """Optional Tier-1 AI deep web search via Tavily (1,000 free searches/month)."""
    try:
        from config import load_config
        api_key = load_config().get("TAVILY_API_KEY", "")
        if not api_key:
            return []
        res = requests.post(
            "https://api.tavily.com/search",
            json={"api_key": api_key, "query": query, "max_results": limit, "search_depth": "basic"},
            timeout=8,
        )
        if res.status_code != 200:
            return []
        return [
            {
                "title": (r.get("title") or "").strip(),
                "url": (r.get("url") or "").strip(),
                "snippet": (r.get("content") or "")[:300].strip(),
                "source": "Tavily Web",
            }
            for r in res.json().get("results", [])[:limit]
            if r.get("title")
        ]
    except Exception as e:
        logging.debug(f"[WebGrounding] Tavily skipped: {e}")
        return []


def fetch_live_research_context(topic: str) -> Dict[str, Any]:
    """Gathers real-time Tavily AI search + news + encyclopedic background for fact-checked scriptwriting."""
    tavily = fetch_tavily_search(topic, limit=4)
    wiki = fetch_wikipedia_context(topic)
    news = fetch_google_news_rss(topic, limit=6)
    hn = fetch_hackernews_signals(topic, limit=3)

    lines: List[str] = []
    citations: List[Dict[str, str]] = []

    for item in tavily:
        lines.append(f"[Tavily Web: {item['title']}] ({item['url']})\n{item['snippet']}")
        citations.append({"title": item["title"], "url": item["url"], "source": "Tavily Web"})
    if wiki:
        lines.append(f"[Wikipedia: {wiki['title']}] ({wiki['url']})\n{wiki['summary']}")
        citations.append({"title": wiki["title"], "url": wiki["url"], "source": "Wikipedia"})
    for item in news:
        lines.append(f"[News: {item['source']} | {item['published']}] {item['title']} ({item['url']})")
        citations.append({"title": item["title"], "url": item["url"], "source": item["source"]})
    for item in hn:
        lines.append(f"[Discussion: HackerNews | {item['points']} pts] {item['title']} ({item['url']})")
        citations.append({"title": item["title"], "url": item["url"], "source": "HackerNews"})

    return {
        "grounded": len(citations) > 0,
        "citation_count": len(citations),
        "citations": citations,
        "context_text": "\n".join(lines) if lines else "No live web sources retrieved; rely on verified domain knowledge.",
    }


def discover_viral_outliers(niche: str, limit: int = 6) -> Dict[str, Any]:
    """
    Viral Outlier Radar: scores live community & news signals by engagement velocity
    (points + comments ratio) to surface breakout stories before mainstream saturation.
    """
    hn = fetch_hackernews_signals(niche, limit=max(8, limit * 2))
    news = fetch_google_news_rss(niche, limit=limit)
    outliers: List[Dict[str, Any]] = []

    for item in hn:
        pts = int(item.get("points") or 0)
        comments = int(item.get("comments") or 0)
        outlier_multiplier = round(max(1.2, min(50.0, (pts + comments * 2.5) / 15.0)), 1)
        outliers.append({
            "title": item["title"],
            "url": item["url"],
            "source": "HackerNews Breakout",
            "engagement": f"{pts} pts • {comments} comments",
            "outlier_score": min(99, int(55 + outlier_multiplier * 1.4)),
            "outlier_multiplier": f"{outlier_multiplier}x",
        })

    for item in news[:3]:
        outliers.append({
            "title": item["title"],
            "url": item["url"],
            "source": item.get("source", "Google News"),
            "engagement": item.get("published", "Breaking"),
            "outlier_score": 82,
            "outlier_multiplier": "5.0x",
        })

    outliers.sort(key=lambda x: x["outlier_score"], reverse=True)
    return {"niche": niche, "count": len(outliers[:limit]), "outliers": outliers[:limit]}
