"""
kb199.com 下载器（备选源）。

⚠ 需要登录 + 积分，不太方便。这里实现基本的搜索占位，实际下载可能需要
更复杂的会话管理。
"""

import re
from typing import Any
from urllib.parse import urljoin

import cloudscraper
from bs4 import BeautifulSoup

from .common import sanitize_filename

BASE_URL = "https://www.kb199.com"

# 缓存 scraper 实例（复用 Cookie / TLS 指纹）
_scraper: cloudscraper.CloudScraper | None = None


def _get_scraper() -> cloudscraper.CloudScraper:
    global _scraper
    if _scraper is None:
        _scraper = cloudscraper.create_scraper(
            interpreter="nodejs",
            delay=5,
        )
        _scraper.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/125.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        })
    return _scraper


def search(query: str) -> list[dict[str, Any]]:
    """在 kb199.com 上搜索书籍。

    Args:
        query: 搜索关键词。

    Returns:
        搜索结果列表。
    """
    scraper = _get_scraper()
    results: list[dict[str, Any]] = []

    try:
        search_url = f"{BASE_URL}/search/{query}/"
        resp = scraper.get(search_url, timeout=30)

        if resp.status_code != 200:
            return results

        soup = BeautifulSoup(resp.text, "lxml")

        # kb199 的搜索结果通常在带有 class="result-item" 或类似的元素中
        # 这里使用较通用的选择器
        items = soup.select(".result-item, .book-item, .search-item, li.media, .book-info")

        if not items:
            # 尝试从页面提取所有可能的书籍链接
            for link in soup.select('a[href*="/book/"], a[href*="/ebook/"]'):
                href = link.get("href", "")
                title = link.get("title") or link.get_text(strip=True)
                if title and href:
                    results.append({
                        "title": title.strip(),
                        "author": "未知（需登录查看）",
                        "url": href if href.startswith("http") else f"{BASE_URL}{href}",
                        "formats": [],
                        "_requires_login": True,
                    })

        for item in items:
            title_el = item.select_one("h3 a, h2 a, .title a, a.title")
            author_el = item.select_one(".author, .writer")
            link_el = item.select_one("a[href]")

            title = ""
            url = ""
            if title_el:
                title = title_el.get_text(strip=True)
                url = title_el.get("href", "")
            elif link_el:
                title = link_el.get("title") or link_el.get_text(strip=True)
                url = link_el.get("href", "")

            if not title:
                continue

            author = author_el.get_text(strip=True) if author_el else "未知"

            if url and not url.startswith("http"):
                url = f"{BASE_URL}{url}"

            results.append({
                "title": title,
                "author": author,
                "url": url,
                "formats": [],
                "_requires_login": True,
            })

    except Exception as e:
        print(f"  [kb199] 搜索出错: {e}")

    return results


def download(url: str, title: str, target_format: str | None = None,
             **kwargs) -> None:
    """从 kb199.com 下载书籍。

    ⚠ 需要登录和积分，当前未实现完整下载流程。

    Args:
        url: 书籍详情页 URL。
        title: 清理后的书名。
        target_format: 目标格式。
        **kwargs: 额外参数。

    Returns:
        始终返回 None（未实现）。
    """
    print("  ⚠ kb199.com 需要登录 + 积分，暂不支持自动下载")
    return None
