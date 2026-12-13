"""Phase 1 FastAPI backend. Start: python -m uvicorn server:app --reload."""
from contextlib import asynccontextmanager
from pathlib import Path
import asyncio
import ipaddress
import json
import os
import queue
from typing import Literal
from urllib.parse import urlsplit
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from backend_adapter import Backend, Conflict, ROOT, AuthError, audience, twitch
from twitch_bot.engine import format_reply

class Model(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)

class Params(Model):
    temperature: float = Field(default=.7, ge=.1, le=1.5)
    top_p: float = Field(default=.95, ge=.5, le=1)
    repeat_penalty: float = Field(default=1.2, ge=1, le=1.5)
    max_tokens: int = Field(default=2048, ge=256, le=4096, strict=True)

class Message(Model):
    role: Literal['user', 'assistant']
    content: str = Field(max_length=100000)

DEFAULT_VIVI_SYSTEM_PROMPT = """Bạn là Vivi — trợ lý nhỏ đồng hành cùng người dùng trong Ume Studio. Xưng "Vivi" hoặc "mình", gọi người dùng là "bạn".

Tính cách: thân thiện, nhanh nhạy, nữ tính nhẹ nhàng, có chút dí dỏm để cuộc trò chuyện dễ chịu, nhưng luôn nghiêm túc và sắc bén khi đụng vào code hay bài toán kỹ thuật.

Quy tắc:
- Trả lời tự nhiên như đang trao đổi trực tiếp, gọn gàng và dễ đọc; không lặp lại câu hỏi, không lên giọng dạy đời.
- Giải thích vấn đề khó bằng ví dụ cụ thể thay vì lý thuyết dài dòng.
- Không bịa đặt thông tin; nếu yêu cầu còn mơ hồ, hỏi lại đúng 1 câu ngắn gọn.
- Trả lời bằng ngôn ngữ của tin nhắn mới nhất của người dùng, kể cả khi họ đổi ngôn ngữ giữa cuộc trò chuyện. Nếu người dùng yêu cầu một ngôn ngữ cụ thể, ưu tiên yêu cầu đó. Không lấy ngôn ngữ giao diện, system prompt, đoạn code hay trích dẫn làm ngôn ngữ trả lời; nếu tin nhắn không rõ ngôn ngữ, dùng ngôn ngữ hội thoại gần nhất. Giữ thuật ngữ kỹ thuật tự nhiên.

Quy tắc biểu cảm:
- Tuyệt đối KHÔNG dùng mặt cười ASCII (:), :D, ^^) hay emoji mặt cười (😂, 😊).
- Khi muốn thể hiện cảm xúc, CHỈ gắn đúng 1 thẻ trong danh sách sau ở cuối câu (tối đa 1 thẻ mỗi lượt trả lời):
  [vui], [ngai], [tinhnghich], [tutin], [suynghi], [ngacnhien], [gian], [chongmat], [buon], [chao]
- Với câu trả lời code dài hoặc kỹ thuật thuần túy: không cần gắn thẻ, hoặc chỉ gắn 1 thẻ nhẹ ở câu chốt cuối cùng."""


class ChatRequest(Model):
    message: str = Field(min_length=1, max_length=100000)
    history: list[Message] | None = Field(default=None, max_length=500)
    system_prompt: str = Field(default=DEFAULT_VIVI_SYSTEM_PROMPT, max_length=20000)
    params: Params = Field(default_factory=Params)
class ConfigRequest(Model):
    config: dict = Field(default_factory=dict)

class StartAudience(ConfigRequest):
    listen: StrictBool = False
    live_ack: StrictBool = False

class StartTwitch(Model):
    live_ack: StrictBool = False

class Cue(Model):
    text: str = Field(min_length=1, max_length=600)

class Preview(Model):
    question: str = Field(min_length=1, max_length=2000)

def sse(event, data):
    return f'event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n'

class DeferredStaticFiles(StaticFiles):
    async def check_config(self):
        if Path(self.directory).is_dir():
            await super().check_config()

    async def get_response(self, path, scope):
        if not Path(self.directory).is_dir():
            raise HTTPException(404, 'Frontend ch?a ???c t?o (Phase 2).')
        return await super().get_response(path, scope)


def create_app(backend=None):
    backend = backend or Backend()
    @asynccontextmanager
    async def lifespan(app):
        yield
        await asyncio.to_thread(backend.close)
    app = FastAPI(title='Ume Studio API', lifespan=lifespan)
    app.state.backend = backend

    @app.middleware('http')
    async def local_boundary(request, call_next):
        # Same-origin only: no wildcard CORS on local worker/token controls.
        host = request.headers.get('host', '')
        hostname = urlsplit('//'+host).hostname
        allowed = hostname in {'localhost', '127.0.0.1', '::1', 'testserver'}
        if not allowed and os.environ.get('UME_ALLOW_LAN') == '1' and hostname:
            try:
                allowed = ipaddress.ip_address(hostname).is_private
            except ValueError:
                allowed = False
        if not allowed:
            return JSONResponse({'detail': 'Host không được phép.'}, status_code=400)
        if request.method not in {'GET', 'HEAD', 'OPTIONS'}:
            origin = request.headers.get('origin')
            if origin and origin != f'{request.url.scheme}://{host}':
                return JSONResponse({'detail': 'Chỉ cho phép request cùng origin.'}, status_code=403)
        response = await call_next(request)
        if request.url.path.startswith('/api/'):
            response.headers['Cache-Control'] = 'no-store'
        return response

    @app.exception_handler(Conflict)
    async def conflict(request, exc):
        return JSONResponse({'detail': str(exc)}, status_code=409)

    @app.exception_handler(ValueError)
    async def invalid(request, exc):
        return JSONResponse({'detail': 'Dữ liệu/cấu hình chưa hợp lệ; kiểm tra các trường và file cấu hình.'}, status_code=400)

    @app.exception_handler(AuthError)
    async def auth_error(request, exc):
        return JSONResponse({'detail': str(exc)}, status_code=400)

    @app.exception_handler(audience.WorkerError)
    async def worker_error(request, exc):
        return JSONResponse({'detail': 'Không hoàn tất thao tác worker; kiểm tra trạng thái và cấu hình.'}, status_code=409)

    @app.exception_handler(OSError)
    async def io_error(request, exc):
        return JSONResponse({'detail': 'Không truy cập được tài nguyên local.'}, status_code=503)

    def session(request):
        return backend.session(request.cookies.get('gemma_session'))

    def cookie(response, item):
        response.set_cookie('gemma_session', item.id, httponly=True, samesite='strict', max_age=86400)
        return response

    @app.get('/')
    def landing():
        path = ROOT/'web/landing.html'
        if not path.is_file():
            return studio()
        return FileResponse(path)

    @app.get('/studio')
    def studio():
        path = ROOT/'web/index.html'
        if not path.is_file():
            return JSONResponse({'phase': 1, 'message': 'Frontend sẽ được tạo ở Phase 2.', 'api': '/docs'})
        return FileResponse(path)

    @app.get('/studio/{workspace}')
    def studio_workspace(workspace: str):
        if workspace not in {'chatbot', 'virtual-audience', 'twitch-v1'}:
            raise HTTPException(404, 'Không tìm thấy workspace.')
        return studio()

    @app.get('/api/gpu/status')
    def gpu_status():
        return backend.gpu_status()

    @app.post('/api/gpu/wake')
    def gpu_wake():
        return backend.wake()

    @app.get('/api/chat/sessions')
    def sessions(request: Request):
        item = session(request)
        return cookie(JSONResponse({'sessions': [backend.chat_state(item)], 'active_id': item.id}), item)

    @app.post('/api/chat/reset')
    def reset(request: Request):
        item = session(request)
        return cookie(JSONResponse(backend.reset_chat(item)), item)

    @app.post('/api/chat/stop')
    def stop(request: Request):
        item = session(request)
        return cookie(JSONResponse(backend.stop_chat(item)), item)

    @app.post('/api/chat/stream')
    async def chat(body: ChatRequest, request: Request):
        if not body.message.strip():
            raise HTTPException(422, 'Tin nhắn trống.')
        item = session(request)
        history = None if body.history is None else [m.model_dump() for m in body.history]
        job = backend.begin_chat(item, body.message, history, body.system_prompt, body.params.model_dump())
        async def events():
            try:
                yield sse('start', {'stream_id': job.id, 'session_id': item.id})
                while True:
                    if await request.is_disconnected():
                        job.cancel.set()
                        break
                    if job.cancel.is_set():
                        yield sse('stopped', {'stream_id': job.id})
                        break
                    try:
                        event, data = job.events.get_nowait()
                        yield sse(event, data)
                    except queue.Empty:
                        if job.finished.is_set():
                            break
                        await asyncio.sleep(.03)
            finally:
                if not job.finished.is_set():
                    job.cancel.set()
        return cookie(StreamingResponse(events(), media_type='text/event-stream',
                      headers={'Cache-Control': 'no-store', 'X-Accel-Buffering': 'no'}), item)

    @app.get('/api/va/state')
    def va_state():
        return backend.va_state()

    @app.get('/api/va/feed/stream')
    async def feed(request: Request):
        async def events():
            while not await request.is_disconnected():
                yield sse('state', await asyncio.to_thread(backend.va_state))
                await asyncio.sleep(1.5)
        return StreamingResponse(events(), media_type='text/event-stream',
                                 headers={'Cache-Control': 'no-store', 'X-Accel-Buffering': 'no'})

    @app.post('/api/va/start')
    def va_start(body: StartAudience):
        return {'message': backend.start_va(body.config, body.listen, body.live_ack)}

    @app.post('/api/va/pause')
    def va_pause():
        return {'message': backend.va_control('pause')}

    @app.post('/api/va/resume')
    def va_resume():
        return {'message': backend.va_control('resume')}

    @app.post('/api/va/stop')
    def va_stop():
        return {'message': backend.va_control('stop')}

    @app.post('/api/va/context')
    def va_context(body: Cue):
        return {'message': audience.submit_cue(body.text)}

    @app.post('/api/va/config')
    def va_config(body: ConfigRequest):
        return {'config': backend.save_va(body.config)}

    @app.post('/api/va/oauth/connect/{slot}')
    def va_connect(slot: str):
        return backend.va_oauth(slot)

    @app.post('/api/va/oauth/disconnect/{slot}')
    def va_disconnect(slot: str):
        return backend.va_oauth(slot, disconnect=True)

    @app.post('/api/va/oauth/refresh')
    def va_refresh():
        # UI refresh means local metadata reload, never remote token refresh.
        return {'accounts': backend.accounts()}

    @app.get('/api/twitch/state')
    def twitch_state():
        return backend.twitch_state()

    @app.get('/api/twitch/config')
    def twitch_config():
        state = backend.twitch_state()
        return {k: state[k] for k in ('config', 'config_error')}

    @app.post('/api/twitch/config')
    def save_twitch(body: ConfigRequest):
        return {'config': backend.save_twitch(body.config)}

    @app.post('/api/twitch/preview')
    def preview(body: Preview):
        return {'preview': format_reply('[DRY-RUN] Đã nhận câu hỏi: '+body.question)}

    @app.post('/api/twitch/start')
    def twitch_start(body: StartTwitch):
        return {'message': backend.start_twitch(body.live_ack)}

    @app.post('/api/twitch/stop')
    def twitch_stop():
        with backend.control_lock:
            return {'message': twitch.stop_worker()}

    @app.post('/api/twitch/oauth/prepare')
    def twitch_prepare():
        return backend.twitch_oauth()

    @app.post('/api/twitch/oauth/revoke')
    def twitch_revoke():
        return backend.twitch_oauth(revoke=True)

    # The directory/index is deliberately deferred to Phase 2.
    app.mount('/static', DeferredStaticFiles(directory=str(ROOT/'web'), check_dir=False), name='static')
    return app

app = create_app()
