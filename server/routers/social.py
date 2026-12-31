from server.core.security import DATA_DIR
TOKEN_PATH = str(DATA_DIR / "token.json")
import os
import json
import logging
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from datetime import datetime
from typing import Optional, Dict, Any

from server.core.database import get_db, OAuthToken
from server.routers.publish import validate_media_path
from config import load_config

router = APIRouter()

@router.get("/status")
def get_social_status(db: Session = Depends(get_db)):
    """Returns the genuine connection and health status of all supported social platforms."""
    tokens = db.query(OAuthToken).all()
    status_map = {}
    for t in tokens:
        has_token = bool(t.access_token or t.refresh_token)
        # A saved refresh token renews the 1-hour access token automatically.
        is_expired = bool(t.expires_at and t.expires_at < datetime.utcnow()) and not t.refresh_token
        status_map[t.platform] = {
            "connected": has_token and not is_expired,
            "expired": is_expired,
            "updated_at": t.updated_at.isoformat() if t.updated_at else None
        }

    if "youtube" not in status_map and os.path.exists(TOKEN_PATH):
        status_map["youtube"] = {
            "connected": True,
            "expired": False,
            "updated_at": datetime.utcfromtimestamp(os.path.getmtime(TOKEN_PATH)).isoformat()
        }
    
    return {
        "youtube": status_map.get("youtube", {"connected": False, "expired": False}),
        "tiktok": status_map.get("tiktok", {"connected": False, "expired": False}),
        "instagram": status_map.get("instagram", {"connected": False, "expired": False}),
        "facebook": status_map.get("facebook", {"connected": False, "expired": False})
    }

def youtube_redirect_uri(config=None):
    config = config or load_config()
    return config.get("YOUTUBE_REDIRECT_URI") or os.getenv("YOUTUBE_REDIRECT_URI", "http://localhost:8008/api/social/youtube/callback")


def youtube_flow():
    from google_auth_oauthlib.flow import Flow
    # Google may hand back the scopes in another order or with extras; that is not an error.
    os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")
    config = load_config()
    redirect_uri = youtube_redirect_uri(config)
    scopes = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly"]
    if os.path.exists("client_secrets.json"):
        return Flow.from_client_secrets_file("client_secrets.json", scopes=scopes, redirect_uri=redirect_uri)
    if not config.get("YOUTUBE_CLIENT_ID") or not config.get("YOUTUBE_CLIENT_SECRET"):
        raise HTTPException(400, "Add your Google YouTube Client ID and Client Secret first (YouTube Autopilot page, 'YouTube upload' box).")
    return Flow.from_client_config({"web": {
        "client_id": config["YOUTUBE_CLIENT_ID"].strip(), "client_secret": config["YOUTUBE_CLIENT_SECRET"].strip(),
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token"}}, scopes=scopes, redirect_uri=redirect_uri)


_OAUTH_COOKIES = ("studio_oauth_state", "studio_oauth_target", "studio_oauth_verifier", "studio_oauth_back")


def _oauth_done(path: str, result: str, reason: str = ""):
    """Send the browser back to the page it started from with a short result flag."""
    from urllib.parse import urlencode
    from fastapi.responses import RedirectResponse
    query = {"youtube": result}
    if reason:
        query["reason"] = reason[:200]
    response = RedirectResponse(f"{path}?{urlencode(query)}", status_code=303)
    for name in _OAUTH_COOKIES:
        response.delete_cookie(name)
    return response


@router.get("/youtube/auth")
def youtube_auth_url(target: str = "", back: str = "", db: Session = Depends(get_db)):
    import hashlib
    import secrets
    from datetime import timedelta
    from fastapi.responses import JSONResponse
    from server.core.database import OAuthState
    state = secrets.token_urlsafe(32)
    flow = youtube_flow()
    auth_url, _ = flow.authorization_url(state=state, prompt="consent", access_type="offline")
    db.query(OAuthState).filter(OAuthState.expires_at < datetime.utcnow()).delete()
    db.add(OAuthState(state_hash=hashlib.sha256(state.encode()).hexdigest(),
                      expires_at=datetime.utcnow() + timedelta(minutes=10)))
    db.commit()
    secure = os.getenv("STUDIO_SECURE_COOKIES", "true").lower() == "true"
    response = JSONResponse({"auth_url": auth_url, "configured": True})

    def remember(name, value):
        if value:
            response.set_cookie(name, value, httponly=True, samesite="lax", max_age=600, secure=secure)
        else:
            response.delete_cookie(name)

    remember("studio_oauth_state", state)
    # Google's sign-in is started with a one-time proof key; the callback must send the same one back.
    remember("studio_oauth_verifier", getattr(flow, "code_verifier", "") or "")
    # Autopilot: connect a YouTube account for one autopilot channel instead of the main account.
    from server.core.autopilot import get_channel
    remember("studio_oauth_target", target if target and get_channel(target) else "")
    remember("studio_oauth_back", "autopilot" if back == "autopilot" else "")
    return response


@router.get("/youtube/callback")
def youtube_callback(request: Request, code: str = "", state: str = "", error: str = "", db: Session = Depends(get_db)):
    import hashlib
    import hmac
    from server.core.database import OAuthState
    from server.core.autopilot import get_channel, update_channel
    target = request.cookies.get("studio_oauth_target", "")
    target = target if target and get_channel(target) else ""
    back = "/autopilot" if target or request.cookies.get("studio_oauth_back") == "autopilot" else "/publish"
    if error:
        # The person pressed Cancel on Google's screen, or Google refused the app.
        return _oauth_done(back, "cancelled", error)
    cookie = request.cookies.get("studio_oauth_state", "")
    if not code or not state or not cookie or not hmac.compare_digest(cookie, state):
        return _oauth_done(back, "error", "The sign-in link expired. Please press Connect YouTube again.")
    # Atomic single-use consumption rejects replay and expired authorization attempts.
    consumed = db.query(OAuthState).filter(
        OAuthState.state_hash == hashlib.sha256(state.encode()).hexdigest(),
        OAuthState.expires_at > datetime.utcnow()).delete()
    db.commit()
    if consumed != 1:
        return _oauth_done(back, "error", "The sign-in link expired. Please press Connect YouTube again.")
    try:
        flow = youtube_flow()
        flow.code_verifier = request.cookies.get("studio_oauth_verifier") or None
        flow.fetch_token(code=code)
        credentials = flow.credentials
        platform = f"youtube:{target}" if target else "youtube"
        token_entry = db.query(OAuthToken).filter(OAuthToken.platform == platform).first()
        if not token_entry:
            token_entry = OAuthToken(platform=platform)
            db.add(token_entry)
        token_entry.access_token = credentials.token
        token_entry.refresh_token = credentials.refresh_token or token_entry.refresh_token
        token_entry.expires_at = credentials.expiry
        token_entry.updated_at = datetime.utcnow()
        db.commit()
        try:  # videos that waited for this sign-in are uploaded now
            from server.core.autopilot import youtube_reconnected
            youtube_reconnected(platform)
        except Exception:
            logging.exception("Could not restart the waiting uploads")
        channel_info = None
        try:
            from googleapiclient.discovery import build
            info = build("youtube", "v3", credentials=credentials, cache_discovery=False).channels().list(
                part="snippet", mine=True).execute().get("items", [])
            if info:
                channel_info = {"id": info[0]["id"], "title": info[0]["snippet"]["title"]}
        except Exception as e:
            logging.warning(f"Could not read the YouTube channel name: {e}")
        if target:
            if channel_info:
                update_channel(target, youtube=channel_info)
            return _oauth_done(back, "connected")
        from server.core.security import DATA_DIR
        token_path = DATA_DIR / "token.json"
        fd = os.open(token_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(credentials.to_json())
        with open(DATA_DIR / "youtube_main_account.json", "w", encoding="utf-8") as stream:
            json.dump(channel_info or {}, stream)
        return _oauth_done(back, "connected")
    except Exception as e:
        db.rollback()
        logging.exception("YouTube OAuth exchange failed")
        reason = "Google did not accept the Client ID / Client Secret. Check both in the YouTube upload box." \
            if "invalid_client" in str(e) else "Google sign-in could not be finished. Please try again."
        return _oauth_done(back, "error", reason)


@router.post("/youtube/disconnect")
def youtube_disconnect(target: str = "", db: Session = Depends(get_db)):
    """Forget the saved YouTube sign-in (main account, or one autopilot channel's own account)."""
    from server.core.autopilot import get_channel, update_channel
    from server.core.security import DATA_DIR
    if target and not get_channel(target):
        raise HTTPException(404, "Channel not found")
    db.query(OAuthToken).filter(OAuthToken.platform == (f"youtube:{target}" if target else "youtube")).delete()
    db.commit()
    if target:
        update_channel(target, youtube=None)
    else:
        for name in ("token.json", "youtube_main_account.json"):
            try:
                os.remove(DATA_DIR / name)
            except FileNotFoundError:
                pass
    return {"message": "Disconnected"}


@router.post("/publish/youtube")
def publish_to_youtube(video_data: dict, db: Session = Depends(get_db)):
    """Performs verified YouTube video upload using real credentials."""
    raw_video_path = video_data.get("video_path", "")
    safe_video_path = validate_media_path(raw_video_path)

    token = db.query(OAuthToken).filter(OAuthToken.platform == "youtube").first()
    if not token or not token.access_token:
        if os.path.exists(TOKEN_PATH):
            from google.oauth2.credentials import Credentials
            credentials = Credentials.from_authorized_user_file(TOKEN_PATH)
        else:
            raise HTTPException(status_code=401, detail="YouTube account is not connected. Please connect via settings or auth.")
    else:
        from google.oauth2.credentials import Credentials
        config = load_config()
        credentials = Credentials(
            token=token.access_token,
            refresh_token=token.refresh_token,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=config.get("YOUTUBE_CLIENT_ID"),
            client_secret=config.get("YOUTUBE_CLIENT_SECRET"),
            expiry=token.expires_at
        )

    try:
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
        
        youtube = build("youtube", "v3", credentials=credentials)
        body = {
            "snippet": {
                "title": video_data.get("title", "AI Studio Video"),
                "description": video_data.get("description", ""),
                "tags": [t.strip() for t in video_data.get("tags", "").split(",") if t.strip()],
                "categoryId": "22"
            },
            "status": {
                "privacyStatus": video_data.get("privacy_status", "private")
            }
        }
        
        media = MediaFileUpload(safe_video_path, chunksize=-1, resumable=True)
        request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
        
        response = None
        while response is None:
            status, response = request.next_chunk()
            
        video_id = response.get("id")
        if not video_id:
            raise Exception("YouTube API did not return a valid video ID.")
            
        return {
            "message": "Video successfully uploaded to YouTube!",
            "video_id": video_id,
            "url": f"https://www.youtube.com/watch?v={video_id}"
        }
    except Exception as e:
        logging.error(f"YouTube publishing error: {e}")
        raise HTTPException(status_code=500, detail=f"Publishing failed: {str(e)}")

@router.post("/export-bundle")
def export_manual_bundle(bundle_request: dict):
    """
    Creates an export bundle with optimized video, thumbnail, and metadata
    for manual publishing to platforms without direct API permissions.
    """
    raw_video_path = bundle_request.get("video_path", "")
    safe_video_path = validate_media_path(raw_video_path)
        
    project_dir = os.path.dirname(safe_video_path)
    metadata_path = os.path.join(project_dir, "publish_metadata.txt")
    
    with open(metadata_path, "w", encoding="utf-8") as f:
        f.write(f"TITLE: {bundle_request.get('title', '')}\n\n")
        f.write(f"DESCRIPTION:\n{bundle_request.get('description', '')}\n\n")
        f.write(f"TAGS: {bundle_request.get('tags', '')}\n\n")
        f.write(f"PLATFORM: {bundle_request.get('platform', 'all')}\n")
        
    return {
        "message": "Manual publishing bundle created.",
        "video_path": safe_video_path.replace("\\", "/"),
        "metadata_path": metadata_path.replace("\\", "/")
    }
