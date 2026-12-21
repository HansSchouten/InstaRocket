"""Seek into local video files without copying entire productions into Streamlit memory."""

import asyncio
import secrets
import socket
import threading
import weakref
from functools import lru_cache

import uvicorn
from starlette.concurrency import run_in_threadpool
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route, Router

from .detection import detect


@lru_cache(maxsize=512)
def _shots(entry, start, end):
    # File versions survive a change of playlist tokens when reopening a project.
    return detect(entry[0], start, end)


class Playlist:
    """Owned by one open editor. Only the files on its current timeline are addressable."""

    def __init__(self):
        self.files = {}

    def update(self, paths):
        previous = {entry: token for token, entry in self.files.items()}
        current, tokens = {}, {}
        for path in set(paths):
            try:
                info = path.stat()
                key = (path, info.st_mtime_ns, info.st_size)
            except OSError:
                continue
            token = previous.get(key) or secrets.token_urlsafe(24)
            current[token] = key
            tokens[path] = token
        self.files = current
        return tokens


class PreviewServer:
    def __init__(self):
        self.sessions = weakref.WeakValueDictionary()
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        self.url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        self.detection_lock = asyncio.Lock()
        router = Router([
            Route("/{session}/{token}", self.read),
            Route("/{session}/{token}/shots", self.shots),
        ])
        config = uvicorn.Config(router, log_config=None, access_log=False, lifespan="off", ws="none")
        server = uvicorn.Server(config)
        threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True,
                         name="instarocket-preview").start()

    def attach(self, playlist):
        session = secrets.token_urlsafe(20)
        self.sessions[session] = playlist
        return f"{self.url}/{session}/"

    def _file(self, request):
        playlist = self.sessions.get(request.path_params["session"])
        entry = playlist and playlist.files.get(request.path_params["token"])
        if entry:
            path, modified, size = entry
            try:
                info = path.stat()
                if path.resolve() == path and (modified, size) == (info.st_mtime_ns, info.st_size):
                    return entry, info
            except OSError:
                pass
        return None, None

    async def read(self, request):
        entry, info = self._file(request)
        if not entry:
            return Response(status_code=404)
        return FileResponse(entry[0], stat_result=info, headers={
            "Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff",
        })

    async def shots(self, request):
        headers = {"Access-Control-Allow-Origin": "*"}
        try:
            start, end = (int(request.query_params[k]) for k in ("start", "end"))
        except (KeyError, ValueError):
            return Response(status_code=400, headers=headers)
        if not 0 <= start < end:
            return Response(status_code=400, headers=headers)
        async with self.detection_lock:
            entry, _ = self._file(request)
            if not entry or await request.is_disconnected():
                return Response(status_code=404, headers=headers)
            result = await run_in_threadpool(_shots, entry, start, end)
        return JSONResponse(result, headers=headers)
