"""Bound public request size and authentication traffic before expensive operations."""
from collections import OrderedDict, deque
import time
from threading import Lock

from fastapi import HTTPException
from starlette.responses import JSONResponse

AUTH_PATHS={"/auth/register","/auth/login","/auth/demo-login","/auth/admin/login","/auth/activate","/auth/reset/request","/auth/reset/confirm"}


class RequestLimits:
    def __init__(self,app,auth_per_minute=30,total_auth_per_minute=120):
        self.app=app
        self.auth_per_minute=auth_per_minute
        self.total_auth_per_minute=total_auth_per_minute
        self.per_client=OrderedDict()
        self.total=deque()
        self.lock=Lock()

    @staticmethod
    def _expire(times,now):
        while times and times[0]<=now-60:
            times.popleft()

    def _allow(self,client):
        now=time.monotonic()
        with self.lock:
            self._expire(self.total,now)
            if len(self.total)>=self.total_auth_per_minute:
                return False
            times=self.per_client.setdefault(client,deque())
            self._expire(times,now)
            self.per_client.move_to_end(client)
            if len(times)>=self.auth_per_minute:
                return False
            if len(self.per_client)>2048:
                self.per_client.popitem(last=False)
            self.total.append(now)
            times.append(now)
            return True

    async def __call__(self,scope,receive,send):
        if scope["type"]!="http":
            return await self.app(scope,receive,send)
        path=scope.get("path","")
        method=scope["method"]
        if method=="POST" and path in AUTH_PATHS and not self._allow((scope.get("client") or ("unknown",))[0]):
            return await JSONResponse({"detail":{"code":"authentication_rate_limited"}},429,headers={"Retry-After":"60"})(scope,receive,send)
        # Reports may contain three 10 MiB files. Limit unauthenticated JSON much more tightly.
        limit=16*1024 if path in AUTH_PATHS or path in ("/classroom/generate", "/classroom/speech", "/lab/generate") or "/reverse-classroom" in path else 34*1024**2
        if path.endswith("/chunks"):
            limit=8*1024**2
        if path=="/line/webhook":
            limit=1024**2
        lengths=[v for k,v in scope["headers"] if k==b"content-length"]
        try:
            if lengths and (len(lengths)!=1 or not 0<=int(lengths[0])<=limit):
                raise ValueError
        except ValueError:
            return await JSONResponse({"detail":{"code":"request_too_large"}},413)(scope,receive,send)
        received=0
        async def bounded_receive():
            nonlocal received
            message=await receive()
            if message["type"]=="http.request":
                received+=len(message.get("body",b""))
                if received>limit:
                    raise HTTPException(413,{"code":"request_too_large"})
            return message
        await self.app(scope,bounded_receive,send)
