"""OpenAI-compatible streaming client for the Modal llama-server endpoint."""
import os
import time
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from dotenv import load_dotenv
from openai import APIConnectionError, APIStatusError, APITimeoutError, AuthenticationError, OpenAI


class ChatbotError(RuntimeError):
    """A safe, user-facing message without credentials or raw response bodies."""


class ModalLLMClient:
    def __init__(self, timeout: float = 180.0, max_retries: int = 1, retry_unavailable: bool = True) -> None:
        load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
        self.base_url = os.getenv("MODAL_API_URL", "").strip().rstrip("/")
        api_key = os.getenv("CHATBOT_API_KEY", "").strip()
        self.model_name = os.getenv("MODEL_NAME", "gemma-4-31b-crack").strip()
        if not self.base_url or not api_key:
            raise ValueError("Thiếu MODAL_API_URL hoặc CHATBOT_API_KEY trong .env. Kiểm tra .env.example.")
        parsed = urlsplit(self.base_url)
        if parsed.scheme != "https" or not parsed.netloc or not parsed.path.endswith("/v1"):
            raise ValueError("MODAL_API_URL phải là URL HTTPS kết thúc bằng /v1.")
        self.health_url = self.base_url[:-3] + "/health"
        self.retry_unavailable = retry_unavailable
        self.client = OpenAI(base_url=self.base_url, api_key=api_key, timeout=timeout, max_retries=max_retries)

    def check_server_health(self, timeout: float = 150.0) -> tuple[bool, str]:
        deadline = time.monotonic() + timeout
        try:
            with httpx.Client() as client:
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        return False, "Hết thời gian chờ GPU sẵn sàng. Hãy thử lại sau."
                    response = client.get(self.health_url, timeout=remaining)
                    if response.status_code == 200:
                        return True, "GPU trên Modal đã sẵn sàng (200 OK)."
                    if response.status_code == 404:
                        return False, "Endpoint Modal không tồn tại hoặc app đã bị dừng (404). Cần deploy lại modal_infra/serve_llm.py; nút này chỉ đánh thức deployment đang hoạt động."
                    if response.status_code != 503:
                        return False, f"Kiểm tra GPU thất bại (HTTP {response.status_code})."
                    time.sleep(min(2.0, max(0.0, deadline-time.monotonic())))
        except httpx.TimeoutException:
            return False, "Hết thời gian chờ đánh thức GPU. Hãy thử lại sau."
        except httpx.RequestError:
            return False, "Không kết nối được tới Modal. Kiểm tra mạng và URL trong .env."

    def stream_chat_completion(
        self, messages: list[dict[str, str]], temperature: float = 0.7,
        top_p: float = 0.95, repeat_penalty: float = 1.2, max_tokens: int = 2048,
    ) -> Iterator[str]:
        try:
            request = dict(
                model=self.model_name, messages=messages, temperature=temperature,
                top_p=top_p, max_tokens=max_tokens, stream=True,
                extra_body={"repeat_penalty": repeat_penalty,
                            "chat_template_kwargs": {"enable_thinking": False}},
            )
            try:
                response = self.client.chat.completions.create(**request)
            except APIStatusError as exc:
                if exc.status_code != 503 or not self.retry_unavailable:
                    raise
                ready, message = self.check_server_health()
                if not ready:
                    raise ChatbotError(message) from None
                # No stream has started, so one replay cannot duplicate visible text.
                response = self.client.chat.completions.create(**request)
            with response as stream:
                for chunk in stream:
                    if chunk.choices and chunk.choices[0].delta.content:
                        yield chunk.choices[0].delta.content
        except AuthenticationError:
            raise ChatbotError("API key không hợp lệ (401). Kiểm tra .env và Modal Secret.") from None
        except APITimeoutError:
            raise ChatbotError("Quá thời gian chờ GPU. Hãy thử lại sau vài giây.") from None
        except APIConnectionError:
            raise ChatbotError("Không kết nối được tới Modal. Kiểm tra mạng và URL.") from None
        except APIStatusError as exc:
            if exc.status_code == 400:
                message = "Request không hợp lệ hoặc hội thoại vượt context 8192 token. Hãy xóa lịch sử hoặc giảm Max Output Tokens."
            elif exc.status_code == 404:
                message = "Endpoint Modal không tồn tại hoặc app đã bị dừng (404). Cần deploy lại modal_infra/serve_llm.py và kiểm tra URL trong .env."
            elif exc.status_code == 503:
                message = "GPU đang khởi động hoặc tạm thời chưa sẵn sàng. Hãy thử lại sau."
            else:
                message = f"Modal trả về lỗi HTTP {exc.status_code}. Kiểm tra log server."
            raise ChatbotError(message) from None

    # Compatibility with the CHATBOT_PLAN.md example names.
    check_health = check_server_health
    stream_chat = stream_chat_completion


