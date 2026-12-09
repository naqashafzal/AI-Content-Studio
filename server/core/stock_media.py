"""
server/core/stock_media.py

Unified, modular visual media engine supporting:
1. Pexels API (100% Free Forever — high-bitrate 1080p horizontal & 9:16 vertical stock video)
2. Pixabay API (100% Free Forever — fallback stock video & photography)
3. fal.ai Aggregator (One key -> Flux Schnell/Pro images, Wan 2.2/3.0, Seedance 2.5, Kling 3.0)
"""

from __future__ import annotations

import os
import logging
from typing import Any, Dict, List, Optional
import requests
from config import load_config


class StockMediaEngine:
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or load_config()
        self.pexels_key = self.config.get("PEXELS_API_KEY", "")
        self.pixabay_key = self.config.get("PIXABAY_API_KEY", "")
        self.fal_key = self.config.get("FAL_API_KEY", "")

    def search_pexels_videos(self, query: str, is_vertical: bool = False, per_page: int = 5) -> List[Dict[str, Any]]:
        if not self.pexels_key or not query.strip():
            return []
        try:
            res = requests.get(
                "https://api.pexels.com/videos/search",
                headers={"Authorization": self.pexels_key},
                params={
                    "query": query.strip(),
                    "orientation": "portrait" if is_vertical else "landscape",
                    "per_page": per_page,
                },
                timeout=10,
            )
            if res.status_code != 200:
                return []
            out: List[Dict[str, Any]] = []
            for v in res.json().get("videos", []):
                files = v.get("video_files", [])
                # Prefer crisp HD MP4 (720p-1080p)
                mp4s = [f for f in files if f.get("file_type") == "video/mp4" and f.get("link")]
                mp4s.sort(key=lambda f: abs(int(f.get("width") or 1280) - (1080 if is_vertical else 1280)))
                if mp4s:
                    out.append({
                        "provider": "Pexels",
                        "id": v.get("id"),
                        "duration": v.get("duration", 0),
                        "url": mp4s[0]["link"],
                        "width": mp4s[0].get("width"),
                        "height": mp4s[0].get("height"),
                    })
            return out
        except Exception as e:
            logging.debug(f"[StockMedia] Pexels search skipped: {e}")
            return []

    def search_pixabay_videos(self, query: str, per_page: int = 5) -> List[Dict[str, Any]]:
        if not self.pixabay_key or not query.strip():
            return []
        try:
            res = requests.get(
                "https://pixabay.com/api/videos/",
                params={"key": self.pixabay_key, "q": query.strip(), "video_type": "film", "per_page": per_page},
                timeout=10,
            )
            if res.status_code != 200:
                return []
            out: List[Dict[str, Any]] = []
            for h in res.json().get("hits", []):
                url = h.get("videos", {}).get("medium", {}).get("url") or h.get("videos", {}).get("small", {}).get("url")
                if url:
                    out.append({
                        "provider": "Pixabay",
                        "id": h.get("id"),
                        "duration": h.get("duration", 0),
                        "url": url,
                        "tags": h.get("tags", ""),
                    })
            return out
        except Exception as e:
            logging.debug(f"[StockMedia] Pixabay search skipped: {e}")
            return []

    def download_best_broll(self, query: str, output_path: str, is_vertical: bool = False) -> bool:
        """Tries Pexels first (higher cinema quality), then Pixabay, downloading the best MP4."""
        candidates = self.search_pexels_videos(query, is_vertical=is_vertical, per_page=3)
        if not candidates:
            candidates = self.search_pixabay_videos(query, per_page=3)
        if not candidates:
            return False

        try:
            os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
            vid = requests.get(candidates[0]["url"], timeout=25)
            if vid.status_code == 200 and len(vid.content) > 10_000:
                with open(output_path, "wb") as f:
                    f.write(vid.content)
                logging.info(f"[StockMedia] Downloaded B-roll via {candidates[0]['provider']} for '{query}'")
                return True
        except Exception as e:
            logging.debug(f"[StockMedia] Download failed: {e}")
        return False

    def generate_fal_image(self, prompt: str, output_path: str, aspect_ratio: str = "16:9") -> bool:
        """Generates a crisp cinema keyframe or thumbnail via fal.ai (Flux Schnell / Pro)."""
        if not self.fal_key or not prompt.strip():
            return False
        model = self.config.get("FAL_IMAGE_MODEL", "fal-ai/flux/schnell")
        size_map = {"16:9": "landscape_16_9", "9:16": "portrait_16_9", "1:1": "square_hd"}
        try:
            res = requests.post(
                f"https://fal.run/{model}",
                headers={"Authorization": f"Key {self.fal_key}", "Content-Type": "application/json"},
                json={"prompt": prompt, "image_size": size_map.get(aspect_ratio, "landscape_16_9"), "num_images": 1},
                timeout=45,
            )
            if res.status_code != 200:
                return False
            images = res.json().get("images", [])
            if not images or not images[0].get("url"):
                return False
            img_data = requests.get(images[0]["url"], timeout=20)
            if img_data.status_code == 200 and len(img_data.content) > 2000:
                os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
                with open(output_path, "wb") as f:
                    f.write(img_data.content)
                logging.info(f"[StockMedia] Generated fal.ai keyframe ({model})")
                return True
        except Exception as e:
            logging.debug(f"[StockMedia] fal.ai image skipped: {e}")
        return False
