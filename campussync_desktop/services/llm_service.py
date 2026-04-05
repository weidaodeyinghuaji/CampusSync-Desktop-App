from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from campussync_desktop.models import Settings


class LLMService:
    PROVIDER_MODEL_MAP = {
        "openai": "gpt-4o-mini",
        "tongyi": "qwen-max",
        "zhipu": "glm-4-plus",
    }

    def __init__(
        self,
        settings: Settings | None = None,
        cloud_api_url: str = "",
        cloud_api_key: str = "",
        cloud_provider: str = "openai",
        cloud_model: str = "",
    ) -> None:
        self.settings = settings
        self.cloud_api_url = cloud_api_url
        self.cloud_api_key = cloud_api_key
        self.cloud_provider = cloud_provider
        self.cloud_model = cloud_model

    def complete(self, messages: list[dict[str, Any]], temperature: float = 0) -> str:
        endpoint = self._resolve_endpoint()
        api_key = self._resolve_api_key()
        model = self._resolve_model()
        if not endpoint:
            raise RuntimeError("未配置云端 AI 地址，请先在设置页完成配置。")
        if not api_key:
            raise RuntimeError("未配置云端 AI 密钥，请先在设置页完成配置。")
        if not model:
            raise RuntimeError("未配置云端 AI 模型，请先在设置页完成配置。")
        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
        }
        request = urllib.request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                raw = response.read().decode("utf-8")
        except (urllib.error.URLError, TimeoutError) as error:
            raise RuntimeError("云端 AI 请求失败，请检查网络或模型配置。") from error
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            parsed = {}
        text = self._extract_text(parsed, raw)
        if not text:
            raise RuntimeError("云端 AI 未返回有效内容。")
        return text

    def _resolve_endpoint(self) -> str:
        if self.cloud_api_url.strip():
            return self.cloud_api_url.strip()
        if self.settings:
            return self.settings.cloud_api_url.strip()
        return ""

    def _resolve_api_key(self) -> str:
        if self.cloud_api_key.strip():
            return self.cloud_api_key.strip()
        if self.settings:
            return self.settings.cloud_api_key.strip()
        return ""

    def _resolve_model(self) -> str:
        if self.cloud_model.strip():
            return self.cloud_model.strip()
        if self.settings and self.settings.cloud_model.strip():
            return self.settings.cloud_model.strip()
        provider = self.cloud_provider
        if self.settings and self.settings.cloud_provider:
            provider = self.settings.cloud_provider
        return self.PROVIDER_MODEL_MAP.get(provider, "")

    def _extract_text(self, parsed: dict[str, Any], raw: str) -> str:
        text = ""
        if parsed.get("choices"):
            message = parsed["choices"][0].get("message", {})
            text = self._flatten_content(message.get("content", ""))
        if not text and isinstance(parsed.get("output"), dict):
            text = self._flatten_content(parsed["output"].get("text", ""))
        if not text:
            text = str(parsed.get("text", "")).strip() or raw.strip()
        return text.strip()

    def _flatten_content(self, content: Any) -> str:
        if isinstance(content, str):
            return content.strip()
        if not isinstance(content, list):
            return ""
        chunks: list[str] = []
        for item in content:
            if isinstance(item, dict):
                text = str(item.get("text") or item.get("content") or "").strip()
                if text:
                    chunks.append(text)
            elif isinstance(item, str):
                stripped = item.strip()
                if stripped:
                    chunks.append(stripped)
        return "\n".join(chunks).strip()
