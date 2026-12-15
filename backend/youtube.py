"""Minimal OAuth YouTube client; an ambiguous upload is never automatically retried."""
import re
from urllib.parse import urlsplit

import httpx

from backend.ai import ProviderError
from backend.config import external_env


class YouTube:
    def __init__(self, client_id="", client_secret="", refresh_token="", transport=None):
        self._credentials = (client_id, client_secret, refresh_token)
        self.client = httpx.Client(timeout=httpx.Timeout(120,connect=10),transport=transport,follow_redirects=False)

    @classmethod
    def from_env(cls):
        env = external_env()
        return cls(*(env.get(name) or "" for name in ("YOUTUBE_CLIENT_ID","YOUTUBE_CLIENT_SECRET","YOUTUBE_REFRESH_TOKEN")))

    @property
    def configured(self):
        return all(self._credentials)

    def close(self):
        self.client.close()

    def _headers(self):
        if not self.configured:
            raise ProviderError("youtube_not_configured")
        client_id,secret,refresh=self._credentials
        try:
            response=self.client.post("https://oauth2.googleapis.com/token",data={
                "client_id":client_id,"client_secret":secret,"refresh_token":refresh,"grant_type":"refresh_token"})
            response.raise_for_status()
            return {"Authorization":"Bearer "+response.json()["access_token"]}
        except (httpx.HTTPError,ValueError,KeyError,TypeError):
            raise ProviderError("youtube_auth_failed") from None

    def upload(self,path,title,description,disclosed=True):
        headers=self._headers()
        size=path.stat().st_size
        try:
            init=self.client.post("https://www.googleapis.com/upload/youtube/v3/videos",
                params={"uploadType":"resumable","part":"snippet,status"},
                headers={**headers,"X-Upload-Content-Length":str(size),"X-Upload-Content-Type":"video/mp4"},
                json={"snippet":{"title":title,"description":description,"categoryId":"27"},
                      "status":{"privacyStatus":"unlisted","embeddable":True,"selfDeclaredMadeForKids":False,
                                "containsSyntheticMedia":disclosed}})
            init.raise_for_status()
            location=init.headers["location"]
            url=urlsplit(location)
            if url.scheme!="https" or url.hostname not in {"www.googleapis.com","youtube.googleapis.com","upload.youtube.com"} or url.username or url.password or url.port not in (None,443):
                raise ValueError("unexpected upload URL")
        except (httpx.HTTPError,ValueError,KeyError):
            raise ProviderError("youtube_upload_failed") from None
        try:
            with path.open("rb") as stream:
                response=self.client.put(location,headers={**headers,"Content-Type":"video/mp4","Content-Length":str(size)},
                    content=iter(lambda:stream.read(1024*1024),b""))
                response.raise_for_status()
                identifier=response.json()["id"]
                if not re.fullmatch(r"[A-Za-z0-9_-]{11}",identifier):
                    raise ValueError
                return identifier
        except (httpx.HTTPError,ValueError,KeyError,TypeError,OSError):
            raise ProviderError("youtube_upload_unknown") from None

    def _get_video(self,identifier):
        try:
            response=self.client.get("https://www.googleapis.com/youtube/v3/videos",
                headers=self._headers(),params={"part":"status,snippet","id":identifier})
            response.raise_for_status()
            return next((item for item in response.json()["items"] if item["id"]==identifier),None)
        except (httpx.HTTPError,ValueError,KeyError,TypeError):
            raise ProviderError("youtube_status_failed") from None

    def playable(self,identifier):
        video=self._get_video(identifier)
        if not video:
            return False
        status=video.get("status",{})
        return status.get("uploadStatus")=="processed" and status.get("privacyStatus") in ("unlisted","public") and status.get("embeddable") is True

    def private(self,identifier):
        return self.set_privacy(identifier,"private")

    def unlisted(self,identifier):
        return self.set_privacy(identifier,"unlisted")

    def set_privacy(self,identifier,privacy):
        if privacy not in ("private","unlisted"):
            raise ValueError("Invalid privacy status")
        headers=self._headers()
        try:
            response=self.client.put("https://www.googleapis.com/youtube/v3/videos",headers=headers,
                params={"part":"status"},json={"id":identifier,"status":{"privacyStatus":privacy}})
            response.raise_for_status()
            if response.json()["status"]["privacyStatus"]!=privacy:
                raise ValueError
        except (httpx.HTTPError,ValueError,KeyError,TypeError):
            raise ProviderError("youtube_privacy_failed") from None
