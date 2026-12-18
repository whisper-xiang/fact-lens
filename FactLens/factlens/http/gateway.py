"""FastAPI entry. Routes stay in app.perform so the old handler and this server match."""
import asyncio
from fastapi import FastAPI, Request
from fastapi.responses import Response
import factlens.http.app as app

api = FastAPI(title='FactLens')

async def dispatch(request: Request):
    raw = await request.body()
    path = request.scope.get('path') or '/'
    if request.url.query:
        path += '?' + request.url.query
    server = request.scope.get('server') or ('127.0.0.1', 80)
    status, ctype, data, extra = await asyncio.to_thread(
        app.perform, request.method, path, request.headers, raw, server[1])
    headers = dict(extra)
    if ctype:
        headers['content-type'] = ctype
    return Response(content=data, status_code=status, headers=headers)

api.add_api_route('/', dispatch, methods=['GET', 'POST'])
api.add_api_route('/{full_path:path}', dispatch, methods=['GET', 'POST'])
