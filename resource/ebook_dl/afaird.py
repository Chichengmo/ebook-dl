"""
afaird.cn:18083 — Calibre-Web 服务器下载器。

特点：
  - 可直接访问，无需登录
  - 首页列出所有书籍：https://www.afaird.cn:18083/
  - 详情页：https://www.afaird.cn:18083/book/{id}
  - EPUB 下载：https://www.afaird.cn:18083/download/{id}/epub/{id}.epub

注意：该实例的搜索功能有 bug（搜索结果页始终为空），
所以搜索逻辑改为抓取首页的书籍列表进行关键词匹配。
"""

import re
import sys
from pathlib import Path

import requests
from bs4 import BeautifulSoup

from .common import DownloadResult, RESOURCE_DIR, sanitize_filename

# ── 配置 ──────────────────────────────────────────────────────────────────

BASE_URL = "https://www.afaird.cn:18083"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

SESSION = requests.Session()
SESSION.headers.update(HEADERS)

# 格式优先级（越靠前越优先）
FORMAT_PRIORITY = ["EPUB", "AZW3", "MOBI", "PDF", "TXT"]


def _scrape_book_list(soup: BeautifulSoup) -> list[dict]:
    """从 BeautifulSoup 对象（首页 HTML）中提取书籍列表。

    Returns:
        书籍信息列表：title, author, url, id, formats。
    """
    results = []
    seen_ids = set()

    # Calibre-Web 首页：<a href="/book/{id}"> 包含书名
    for link in soup.find_all("a", href=True):
        href = link["href"]
        m = re.search(r"^/book/(\d+)$", href)
        if not m:
            continue

        book_id = m.group(1)

        title = link.get_text(strip=True)
        if not title:
            continue

        if book_id in seen_ids:
            continue
        seen_ids.add(book_id)

        # 作者信息在父级 book card 中
        author = "未知作者"
        # 找到包含这本书最外层的 card 容器：div[class*="book"]
        parent_card = link.find_parent("div", class_=lambda c: c and "book" in c)
        if parent_card:
            author_link = parent_card.select_one('a[href*="/author/"]')
            if author_link:
                author = author_link.get_text(strip=True)

        full_url = f"{BASE_URL}/book/{book_id}"
        results.append({
            "title": title,
            "author": author,
            "url": full_url,
            "id": book_id,
            "formats": ["EPUB"],  # Calibre-Web 通常有 EPUB，实际格式通过 HEAD 探测
        })

    return results


def _probe_formats(book_id: str) -> list[str]:
    """通过 HEAD 请求探测可用的下载格式。

    Args:
        book_id: 书籍 ID。

    Returns:
        可用格式列表（按优先级排序）。
    """
    formats = []
    for fmt in FORMAT_PRIORITY:
        fmt_lower = fmt.lower()
        test_url = f"{BASE_URL}/download/{book_id}/{fmt_lower}/{book_id}.{fmt_lower}"
        try:
            resp = SESSION.head(test_url, timeout=10, allow_redirects=True)
            if resp.status_code == 200:
                formats.append(fmt)
        except requests.RequestException:
            continue
    return formats


def search(query: str) -> list[dict]:
    """搜索书籍（通过抓取首页书籍列表进行关键词匹配）。

    Args:
        query: 搜索关键词。

    Returns:
        搜索结果列表。
    """
    try:
        resp = SESSION.get(BASE_URL, timeout=20)
        resp.raise_for_status()
    except requests.RequestException as e:
        print(f"    [afaird] 首页请求失败: {e}")
        return []

    soup = BeautifulSoup(resp.text, "lxml")
    all_books = _scrape_book_list(soup)

    # 关键词匹配
    query_lower = query.lower()
    matched = [b for b in all_books if query_lower in b["title"].lower()]

    # 探测格式
    for book in matched:
        book["formats"] = _probe_formats(book["id"])

    return matched


def download(url: str, title: str,
             target_format: str | None = None,
             **kwargs) -> DownloadResult | None:
    """下载书籍。

    Args:
        url: 详情页 URL（如 https://www.afaird.cn:18083/book/100046）。
        title: 清理后的书名。
        target_format: 目标格式（如 'epub'），如不可用则选最佳格式。

    Returns:
        DownloadResult 或 None。
    """
    m = re.search(r"/book/(\d+)", url)
    if not m:
        print(f"    [afaird] 无法从 URL 解析 book ID: {url}")
        return None
    book_id = m.group(1)

    # 探测格式
    formats = _probe_formats(book_id)
    if not formats:
        # 如果没有探测到，默认尝试 EPUB（Calibre-Web 最常见格式）
        formats = ["EPUB"]

    # 选择格式
    download_format = None
    if target_format:
        tgt = target_format.upper()
        if tgt in formats:
            download_format = tgt
        else:
            # 目标不可用，选优先级最高的
            for f in FORMAT_PRIORITY:
                if f in formats:
                    download_format = f
                    break
            if not download_format:
                download_format = formats[0]
            print(f"    [afaird] 目标格式 {target_format} 不可用，改用 {download_format}")
    else:
        for f in FORMAT_PRIORITY:
            if f in formats:
                download_format = f
                break
        if not download_format:
            download_format = formats[0]

    fmt_lower = download_format.lower()
    download_url = f"{BASE_URL}/download/{book_id}/{fmt_lower}/{book_id}.{fmt_lower}"
    output_path = RESOURCE_DIR / f"{title}.{fmt_lower}"

    try:
        print(f"    [afaird] 下载: {fmt_lower.upper()}")
        resp = SESSION.get(download_url, stream=True, timeout=60)
        resp.raise_for_status()

        total = int(resp.headers.get("content-length", 0))
        downloaded = 0

        with open(output_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)
                    downloaded += len(chunk)
                    if total > 0:
                        pct = downloaded * 100 // total
                        print(f"\r    ⏳ {pct}%", end="", flush=True)

        print("\r    ✅ 下载完成" + " " * 20)
        return DownloadResult(
            path=output_path,
            source="afaird.cn",
            original_format=fmt_lower,
        )

    except requests.RequestException as e:
        if output_path.exists():
            output_path.unlink()
        print(f"    [afaird] 下载失败: {e}")
        return None
