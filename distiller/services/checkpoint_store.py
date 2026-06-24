"""提炼进度断点持久化

每个 project 一份 JSON：<cache_dir>/<project_id>/checkpoint.json
已完成的章节按 index 存储，重启后跳过。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from distiller.models.book import Chapter, Paragraph, SourceLocation
from distiller.models.project import DistillProject
from distiller.utils.logger import get_logger


logger = get_logger("checkpoint_store")


class CheckpointStore:
    """断点存储"""

    def __init__(self, base_dir: str | Path):
        self.base_dir = Path(base_dir)

    def _project_dir(self, project_id: str) -> Path:
        d = self.base_dir / project_id
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _checkpoint_path(self, project_id: str) -> Path:
        return self._project_dir(project_id) / "checkpoint.json"

    async def save_chapter(
        self,
        project_id: str,
        chapter_index: int,
        chapter: Chapter,
        result: dict,
    ) -> None:
        """保存单章提炼结果"""
        path = self._checkpoint_path(project_id)
        data = self._read_json(path)
        data["chapters"][str(chapter_index)] = {
            "title": chapter.title,
            "summary": chapter.summary,
            "original_word_count": chapter.original_word_count,
            "distilled_word_count": chapter.distilled_word_count,
            "input_tokens": result.get("input_tokens", 0),
            "output_tokens": result.get("output_tokens", 0),
            "paragraphs": [
                {
                    "text": p.text,
                    "source": (
                        {
                            "chapter_index": p.source.chapter_index,
                            "chapter_title": p.source.chapter_title,
                            "start_index": p.source.start_index,
                            "end_index": p.source.end_index,
                            "original_text": p.source.original_text,
                        }
                        if p.source
                        else None
                    ),
                }
                for p in chapter.paragraphs
            ],
        }
        self._write_json(path, data)
        logger.info("断点已保存: project=%s chapter=%d", project_id, chapter_index)

    async def load_completed(self, project_id: str) -> dict[int, Chapter]:
        """加载已完成的章节，返回 {index: Chapter}"""
        path = self._checkpoint_path(project_id)
        if not path.exists():
            return {}
        data = self._read_json(path)
        out: dict[int, Chapter] = {}
        for idx_str, ch_data in data.get("chapters", {}).items():
            try:
                idx = int(idx_str)
            except (TypeError, ValueError):
                continue
            out[idx] = self._deserialize_chapter(idx, ch_data)
        return out

    async def clear(self, project_id: str) -> None:
        """清除断点（提炼完成或用户重置时）"""
        path = self._checkpoint_path(project_id)
        if path.exists():
            path.unlink()

    # ——— 内部 ———

    @staticmethod
    def _read_json(path: Path) -> dict:
        if not path.exists():
            return {"chapters": {}}
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, json.JSONDecodeError):
            logger.warning("断点文件损坏，视为空: %s", path)
            return {"chapters": {}}

    @staticmethod
    def _write_json(path: Path, data: dict) -> None:
        tmp = path.with_suffix(".json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        tmp.replace(path)

    @staticmethod
    def _deserialize_chapter(idx: int, data: dict) -> Chapter:
        paragraphs = []
        for p in data.get("paragraphs", []):
            source = None
            if p.get("source"):
                s = p["source"]
                source = SourceLocation(
                    chapter_index=s["chapter_index"],
                    chapter_title=s["chapter_title"],
                    start_index=s["start_index"],
                    end_index=s["end_index"],
                    original_text=s.get("original_text", ""),
                )
            paragraphs.append(Paragraph(text=p["text"], source=source))
        return Chapter(
            index=idx,
            title=data.get("title", ""),
            summary=data.get("summary", ""),
            original_word_count=data.get("original_word_count", 0),
            distilled_word_count=data.get("distilled_word_count", 0),
            paragraphs=paragraphs,
        )
