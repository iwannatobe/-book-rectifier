"""LLM API 调用封装（重试 + 长章节切分 + semaphore 并发限流）"""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

from distiller.models.config import AppConfig
from distiller.prompts.distill_prompt import build_chapter_prompt, build_merge_prompt
from distiller.utils.logger import get_logger


logger = get_logger("llm_client")


class LLMClient:
    """LLM API 调用封装

    特性：
    - semaphore 控制并发（与连接池协同）
    - 指数退避重试（429/5xx/网络错误）
    - 长章节按 token 上限自动切分，最后再合并精炼
    """

    # 触发重试的 HTTP 状态码
    RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}

    def __init__(self, config: AppConfig):
        self.config = config
        limits = httpx.Limits(
            max_connections=config.max_concurrent_chapters + 2,
            max_keepalive_connections=config.max_concurrent_chapters,
        )
        self.client = httpx.AsyncClient(timeout=120.0, limits=limits)
        self._semaphore = asyncio.Semaphore(config.max_concurrent_chapters)

    async def close(self) -> None:
        await self.client.aclose()

    # ——— 公开接口 ———

    async def distill_chapter(
        self,
        chapter_title: str,
        chapter_content: str,
        level: str,
        chapter_index: int,
        total_chapters: int,
    ) -> dict[str, Any]:
        """
        提炼单个章节（自动切分 + 重试）。
        Returns: {summary, content, input_tokens, output_tokens}
        """
        chunks = self._split_chunks(chapter_content)
        if len(chunks) == 1:
            return await self._call_with_retry(
                chapter_title, chunks[0], level, chapter_index, total_chapters,
                build_prompt=build_chapter_prompt,
            )

        # 多 chunk：先分段提炼，再合并精炼
        chunk_tasks = [
            self._call_with_retry(
                chapter_title, chunk, level, chapter_index, total_chapters,
                build_prompt=build_chapter_prompt,
            )
            for chunk in chunks
        ]
        chunk_results = await asyncio.gather(*chunk_tasks)
        merged_content = "\n\n".join(r["content"] for r in chunk_results)

        final = await self._call_with_retry(
            chapter_title, merged_content, level, chapter_index, total_chapters,
            build_prompt=build_merge_prompt,
        )
        return final

    # ——— 内部：带重试的调用 ———

    async def _call_with_retry(
        self,
        chapter_title: str,
        content: str,
        level: str,
        idx: int,
        total: int,
        build_prompt,
    ) -> dict[str, Any]:
        async with self._semaphore:
            last_err: Exception | None = None
            for attempt in range(1, self.config.max_retries + 1):
                try:
                    return await self._do_request(
                        chapter_title, content, level, idx, total, build_prompt
                    )
                except httpx.HTTPStatusError as e:
                    last_err = e
                    if e.response.status_code not in self.RETRYABLE_STATUS:
                        raise RuntimeError(
                            f"API错误 {e.response.status_code}: "
                            f"{e.response.text[:200]}"
                        ) from e
                except (httpx.TimeoutException, httpx.NetworkError) as e:
                    last_err = e

                delay = self.config.retry_base_delay * (2 ** (attempt - 1))
                logger.warning(
                    "第%d次重试（%s） 等待%.1fs",
                    attempt, type(last_err).__name__, delay,
                )
                await asyncio.sleep(delay)

            raise RuntimeError(
                f"重试{self.config.max_retries}次仍失败: {last_err}"
            )

    async def _do_request(
        self,
        chapter_title: str,
        content: str,
        level: str,
        idx: int,
        total: int,
        build_prompt,
    ) -> dict[str, Any]:
        messages = build_prompt(chapter_title, content, level, idx, total)
        response = await self.client.post(
            f"{self.config.api_base_url}/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {self.config.api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.config.model,
                "messages": messages,
                "temperature": self.config.temperature,
                "max_tokens": self.config.max_tokens,
            },
        )
        response.raise_for_status()
        data = response.json()

        text = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})

        summary, body = self._parse_output(text)
        return {
            "summary": summary,
            "content": body,
            "input_tokens": usage.get("prompt_tokens", 0),
            "output_tokens": usage.get("completion_tokens", 0),
        }

    # ——— 切分 + 解析 ———

    def _split_chunks(self, content: str) -> list[str]:
        """按段落切分长章节，控制单次输入不超过 token 上限"""
        max_chars = int(self.config.max_input_tokens_per_request / 1.5)
        paragraphs = [p for p in content.split("\n\n") if p.strip()]
        chunks: list[str] = []
        current: list[str] = []
        current_len = 0
        for p in paragraphs:
            p_len = len(p)
            if current and current_len + p_len > max_chars:
                chunks.append("\n\n".join(current))
                current, current_len = [p], p_len
            else:
                current.append(p)
                current_len += p_len
        if current:
            chunks.append("\n\n".join(current))
        return chunks or [content]

    @staticmethod
    def _parse_output(text: str) -> tuple[str, str]:
        """解析提炼输出，分离总结和正文"""
        lines = text.strip().split("\n")
        summary = ""
        content_start = 0
        for i, line in enumerate(lines):
            if line.strip().startswith("【总结】"):
                summary = line.strip().replace("【总结】", "").strip()
                content_start = i + 1
                break
        while content_start < len(lines) and not lines[content_start].strip():
            content_start += 1
        content = "\n".join(lines[content_start:]).strip()
        return summary, content
