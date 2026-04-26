"""
ebook-dl 通用模块：包含各下载器共享的数据结构、常量和工具函数。

此模块供 ebook-dl.d/ 目录下的各下载器模块导入使用。
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Optional

# ── 项目路径 ──────────────────────────────────────────────────────────────

# ebook_dl/common.py 所在目录: resource/ebook_dl/
# 对应的 resource/ 目录: resource/
RESOURCE_DIR = Path(__file__).resolve().parent.parent
# 确保 resource/ 目录存在
RESOURCE_DIR.mkdir(parents=True, exist_ok=True)


# ── 数据结构 ──────────────────────────────────────────────────────────────


class DownloadResult:
    """统一的下载结果，供各下载器返回。"""

    __slots__ = ("path", "source", "original_format")

    def __init__(self, path: Path, source: str, original_format: str) -> None:
        self.path: Path = path
        self.source: str = source
        self.original_format: str = original_format

    def __repr__(self) -> str:
        return (
            f"DownloadResult(path={self.path.name}, "
            f"source={self.source}, format={self.original_format})"
        )


# ── 工具函数 ──────────────────────────────────────────────────────────────


def sanitize_filename(name: str, max_length: int = 200) -> str:
    """清理文件名，移除文件系统不允许的字符。

    Args:
        name: 原始文件名。
        max_length: 最大长度限制。

    Returns:
        清理后的安全文件名。
    """
    # 替换 Windows / macOS / Linux 中不允许的字符
    name = re.sub(r'[<>:"/\\|?*]', " ", name)
    # 将多个空白字符合并为一个
    name = re.sub(r"\s+", " ", name).strip()
    # 去掉首尾的 . 和空白
    name = name.strip(". ")
    if len(name) > max_length:
        name = name[:max_length].rstrip()
    if not name:
        name = "untitled"
    return name
