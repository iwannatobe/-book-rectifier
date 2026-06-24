"""章节提炼 prompt 构造器"""

from distiller.prompts.system_prompt import SYSTEM_PROMPT, LEVEL_INSTRUCTIONS


def build_chapter_prompt(
    chapter_title: str,
    chapter_content: str,
    level: str,
    chapter_index: int,
    total_chapters: int,
) -> list[dict]:
    """构建单章节提炼的完整 prompt（OpenAI Chat 格式）"""
    if level not in LEVEL_INSTRUCTIONS:
        level = "standard"
    return [
        {
            "role": "system",
            "content": SYSTEM_PROMPT + "\n" + LEVEL_INSTRUCTIONS[level],
        },
        {
            "role": "user",
            "content": f"""请精简以下章节内容。

== 书籍信息 ==
章节：第{chapter_index + 1}章 / 共{total_chapters}章 —— {chapter_title}
压缩档位：{level}

== 原文内容 ==
{chapter_content}

== 要求 ==
1. 先输出一句话总结本章核心内容（用 【总结】 开头，单独一行）
2. 空一行后输出精简后的正文
3. 精简后的篇幅应控制在原文的相应压缩比范围内
4. 保持叙述连贯，不要用要点列表""",
        },
    ]


def build_merge_prompt(
    chapter_title: str,
    merged_content: str,
    level: str,
    chapter_index: int,
    total_chapters: int,
) -> list[dict]:
    """对多 chunk 合并后的结果做整体精炼（长章节专用）"""
    if level not in LEVEL_INSTRUCTIONS:
        level = "standard"
    return [
        {
            "role": "system",
            "content": (
                "你是书籍编辑。下面是同一章节分段提炼后的初稿，"
                "请合并去重、连贯成完整章节，输出最终精简版。\n\n"
                + SYSTEM_PROMPT
                + "\n"
                + LEVEL_INSTRUCTIONS[level]
            ),
        },
        {
            "role": "user",
            "content": f"""章节：第{chapter_index + 1}章 / 共{total_chapters}章 —— {chapter_title}
压缩档位：{level}

== 分段初稿 ==
{merged_content}

== 要求 ==
1. 先输出【总结】（一句话）
2. 空一行后输出最终精简正文
3. 删除重复和衔接痕迹，保持叙述连贯""",
        },
    ]
