#!/usr/bin/env python3
"""
dushupai.com — 电子书下载源。

提供网盘下载链接（诚通网盘、迅雷网盘等）。
- 详情页: http://www.dushupai.com/book-content-{id}.html
- 下载页: http://www.dushupai.com/download-book-{id}.html

注意：该站提供的是网盘链接，需要用户手动从网盘下载。
"""

import re
import sys

import requests
from bs4 import BeautifulSoup

from .common import RESOURCE_DIR, sanitize_filename

BASE_URL = "http://www.dushupai.com"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}


def _guess_id_from_url(url: str) -> str | None:
    """从 URL 中提取书籍 ID。"""
    m = re.search(r"book-content-(\d+)\.html", url)
    if m:
        return m.group(1)
    m = re.search(r"download-book-(\d+)\.html", url)
    if m:
        return m.group(1)
    return None


def _extract_netdisk_links(download_html: str) -> list[dict]:
    """从下载页 HTML 中提取网盘链接。"""
    soup = BeautifulSoup(download_html, "html.parser")
    links = []

    # 常见的网盘链接模式：直接 <a> 标签或嵌入在文本中
    for a_tag in soup.find_all("a", href=True):
        href = a_tag["href"].strip()
        text = a_tag.get_text(strip=True)

        # 诚通网盘
        if "caiyun" in href or "cloud.189" in href or "ctfile" in href:
            links.append({
                "type": "天翼云盘/诚通网盘",
                "url": href,
                "text": text or "网盘链接",
            })
        # 迅雷网盘
        elif "xunlei" in href or "pan.xunlei" in href:
            links.append({
                "type": "迅雷网盘",
                "url": href,
                "text": text or "网盘链接",
            })
        # 百度网盘
        elif "baidu" in href or "pan.baidu" in href:
            links.append({
                "type": "百度网盘",
                "url": href,
                "text": text or "网盘链接",
            })
        # 其他下载链接
        elif any(ext in href for ext in [".epub", ".mobi", ".azw3", ".pdf", ".zip"]):
            links.append({
                "type": "直链",
                "url": href,
                "text": text or "下载链接",
            })

    return links


def _scrape_detail_page(url: str) -> dict | None:
    """抓取详情页面，提取书名、作者、格式等信息。

    Args:
        url: 详情页 URL（如 http://www.dushupai.com/book-content-{id}.html）

    Returns:
        包含书籍信息的 dict，或 None（失败时）。
    """
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        resp.encoding = "utf-8"
    except requests.RequestException as e:
        print(f"  ⚠ dushupai 详情页请求失败: {e}", file=sys.stderr)
        return None

    soup = BeautifulSoup(resp.text, "html.parser")

    # 提取书名
    title_tag = soup.find("h1") or soup.find("title")
    title = title_tag.get_text(strip=True) if title_tag else "未知"

    # 尝试从 meta 或面包屑中获取更准确的信息
    # 常见的 dushupai 页面结构：面包屑导航中有书名
    breadcrumb = soup.find("div", class_="crumbs") or soup.find(class_="breadcrumb")
    if breadcrumb:
        parts = breadcrumb.find_all("a")
        if len(parts) >= 2:
            # 最后一个 a 标签通常是书名
            last = parts[-1].get_text(strip=True)
            if last:
                title = last

    # 提取作者
    author = "未知作者"
    # 常见的作者信息位置
    author_patterns = [
        soup.find(string=re.compile(r"作者[：:]")),
        soup.find("meta", attrs={"name": "author"}),
        soup.find("span", class_=re.compile(r"author", re.I)),
        soup.find("div", class_=re.compile(r"author", re.I)),
    ]
    for pattern in author_patterns:
        if pattern:
            if hasattr(pattern, "get"):
                content = pattern.get("content", "") or pattern.get_text(strip=True)
            else:
                content = str(pattern)
            # 去掉 "作者：" 前缀
            content = re.sub(r"作者[：:]\s*", "", content).strip()
            if content:
                author = content
                break

    # 提取格式
    formats = []
    for ext in ["EPUB", "MOBI", "AZW3", "PDF", "TXT"]:
        if re.search(rf"{ext}", resp.text, re.I):
            formats.append(ext.lower())

    # 提取书籍 ID
    book_id = _guess_id_from_url(url)
    download_url = None
    if book_id:
        download_url = f"{BASE_URL}/download-book-{book_id}.html"

    return {
        "title": title,
        "author": author,
        "formats": list(set(formats)) or ["未知"],
        "url": url,
        "download_url": download_url,
        "book_id": book_id,
    }


def search(query: str) -> list[dict]:
    """搜索 dushupai.com。

    Args:
        query: 搜索关键词。

    Returns:
        搜索结果列表。
    """
    search_url = f"{BASE_URL}/search.html"
    params = {"keyword": query, "type": "book"}

    try:
        resp = requests.get(search_url, params=params, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        resp.encoding = "utf-8"
    except requests.RequestException as e:
        print(f"  ⚠ dushupai 搜索请求失败: {e}", file=sys.stderr)
        return []

    soup = BeautifulSoup(resp.text, "html.parser")

    results = []
    # 尝试多种选择器来定位搜索结果条目
    items = (
        soup.find_all("div", class_=re.compile(r"book-item|book_info|result-item", re.I))
        or soup.find_all("li", class_=re.compile(r"book", re.I))
        or soup.find_all("div", class_="pic")  # dushupai 常见结构
    )

    if not items:
        # 如果找不到结构化结果，尝试从链接中提取
        for a_tag in soup.find_all("a", href=True):
            href = a_tag["href"]
            if "book-content" in href:
                title = a_tag.get_text(strip=True)
                if title and len(title) > 1:
                    book_id = _guess_id_from_url(href)
                    full_url = href if href.startswith("http") else f"{BASE_URL}{href}"
                    results.append({
                        "title": title,
                        "author": "未知作者",
                        "formats": ["epub", "mobi", "pdf"],  # dushupai 通常提供多种
                        "url": full_url,
                        "download_url": (
                            f"{BASE_URL}/download-book-{book_id}.html"
                            if book_id else None
                        ),
                        "book_id": book_id,
                    })
    else:
        for item in items:
            link = item.find("a", href=True)
            if not link:
                continue
            title = link.get("title") or link.get_text(strip=True)
            href = link["href"]
            full_url = href if href.startswith("http") else f"{BASE_URL}{href}"
            book_id = _guess_id_from_url(full_url)

            # 提取作者
            author_tag = item.find(string=re.compile(r"作者"))
            author = "未知作者"
            if author_tag:
                author_text = str(author_tag).strip()
                author = re.sub(r"作者[：:]\s*", "", author_text)

            results.append({
                "title": title or "未知",
                "author": author,
                "formats": ["epub", "mobi", "pdf"],
                "url": full_url,
                "download_url": (
                    f"{BASE_URL}/download-book-{book_id}.html"
                    if book_id else None
                ),
                "book_id": book_id,
            })

    # 去重
    seen = set()
    unique_results = []
    for r in results:
        key = r["url"]
        if key not in seen:
            seen.add(key)
            unique_results.append(r)

    return unique_results


def download(url: str, title: str, target_format: str | None = None,
             **kwargs) -> None:
    """从 dushupai.com 下载。

    注意：dushupai.com 主要提供网盘链接，无法直接下载。
    此函数会提取网盘链接并告知用户。

    Args:
        url: 详情页 URL。
        title: 书名（用于文件名）。
        target_format: 目标格式（dushupai 不直接提供，仅用于提示）。

    Returns:
        None（始终返回 None，因为无法直接下载）。
    """
    print(f"  ℹ 访问详情页: {url}")

    info = _scrape_detail_page(url)
    if not info:
        print("  ❌ 无法获取书籍信息")
        return None

    book_id = info.get("book_id")
    if not book_id:
        print("  ❌ 无法识别书籍 ID")
        return None

    # 获取下载页
    download_page_url = f"{BASE_URL}/download-book-{book_id}.html"
    print(f"  ℹ 访问下载页: {download_page_url}")

    try:
        resp = requests.get(download_page_url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        resp.encoding = "utf-8"
    except requests.RequestException as e:
        print(f"  ❌ 下载页请求失败: {e}")
        return None

    links = _extract_netdisk_links(resp.text)

    if not links:
        print("  ⚠ 未找到可用的下载链接")
        print("  ℹ 请手动访问下载页获取链接:")
        print(f"     {download_page_url}")
        return None

    print(f"\n  📎 找到 {len(links)} 个网盘下载链接:\n")
    for link in links:
        print(f"     [{link['type']}] {link['text']}")
        print(f"       {link['url']}")
        print()

    print("  ℹ dushupai.com 提供网盘链接，请手动下载。")
    print(f"  ℹ 下载后可使用 'ebook-dl convert <文件> --to <格式>' 转换。")

    return None
