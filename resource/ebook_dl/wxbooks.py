"""
wxbooks.com 下载器模块。

URL 结构:
  - 搜索:   https://www.wxbooks.com/search/?q={query}
  - 详情页: https://www.wxbooks.com/{slug}/    (slug 如 兰小欢-置身事内-中国政府与经济发展-3375)
  - 下载:   POST https://www.wxbooks.com/download/{slug}/

网站使用 Cloudflare 防护，需用 cloudscraper 访问。
"""

import re
import sys
import time
from urllib.parse import urljoin

import cloudscraper
from bs4 import BeautifulSoup

from .common import DownloadResult, RESOURCE_DIR, sanitize_filename

BASE_URL = "https://www.wxbooks.com"
SEARCH_URL = f"{BASE_URL}/search/"
DOWNLOAD_API = f"{BASE_URL}/download/{{slug}}"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Referer": BASE_URL,
}


def _get_slug_from_url(url: str) -> str | None:
    """从 wxbooks.com 的 URL 中提取 slug。

    支持的 URL 格式:
      - https://www.wxbooks.com/{slug}/
      - https://www.wxbooks.com/{slug}
      - /{slug}/

    Returns:
        slug 字符串，或 None（无法提取时）。
    """
    # 匹配最后一个路径段（可能带有 -ID 后缀）
    m = re.search(r"/([^/]+?)/?(?:\?|$)", url)
    if m:
        return m.group(1)
    return None


def _scrape_detail_page(scraper: cloudscraper.CloudScraper,
                        url: str) -> dict:
    """抓取详情页，提取 CSRF token、可用格式等。

    Returns:
        dict 含 csrf_token, authenticated, slug, formats 等。
    """
    resp = scraper.get(url, headers=HEADERS, timeout=30)
    resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "lxml")

    # CSRF token
    csrf_token = ""
    el = soup.select_one('input[name="csrfmiddlewaretoken"]')
    if el:
        csrf_token = el.get("value", "")

    # 认证状态
    authenticated = False
    el = soup.select_one("[data-user-authenticated]")
    if el:
        authenticated = el.get("data-user-authenticated", "").lower() == "true"

    # slug（从页面中的 data 属性或 URL 推断）
    slug_el = soup.select_one("[data-book-slug]")
    slug = slug_el.get("data-book-slug") if slug_el else _get_slug_from_url(url)

    return {
        "csrf_token": csrf_token,
        "authenticated": authenticated,
        "slug": slug or "",
    }


def _get_download_options(scraper: cloudscraper.CloudScraper,
                          slug: str, csrf_token: str) -> dict:
    """调用下载 API 获取可用文件列表。

    Returns:
        包含 local_files 和 external_links 的 dict。
    """
    dl_url = DOWNLOAD_API.format(slug=slug)
    cookies = {c.name: c.value for c in scraper.cookies}

    headers = {
        **HEADERS,
        "X-CSRFToken": csrf_token,
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "Accept": "application/json, text/javascript, */*; q=0.01",
    }

    data = {}
    if csrf_token:
        data["csrfmiddlewaretoken"] = csrf_token

    resp = scraper.post(dl_url, data=data, headers=headers,
                        cookies=cookies, timeout=30)
    return resp.json()


def search(query: str) -> list[dict]:
    """搜索 wxbooks.com。

    Args:
        query: 搜索关键词。

    Returns:
        搜索结果列表：title, author, url, slug, formats。
    """
    scraper = cloudscraper.create_scraper()

    try:
        resp = scraper.get(SEARCH_URL, params={"q": query},
                           headers=HEADERS, timeout=30)
        resp.raise_for_status()
    except Exception as e:
        raise RuntimeError(f"wxbooks 搜索请求失败: {e}")

    soup = BeautifulSoup(resp.text, "lxml")
    results = []
    seen = set()

    # wxbooks 搜索结果中的书名在 <h3><a href="/{slug}/"> 中
    for h3 in soup.find_all("h3"):
        a_tag = h3.find("a", href=True)
        if not a_tag:
            continue

        href = a_tag["href"].strip()
        # 跳过非书籍链接（如 /search/?author=...）
        if not href.startswith("/") or "?" in href:
            continue
        # wxbooks 书籍 URL 格式: /{author}-{title}-{id}/
        # 通常以数字 ID 结尾
        if not re.search(r"-\d+/?$", href):
            continue

        slug = href.strip("/")
        if slug in seen:
            continue
        seen.add(slug)

        title = a_tag.get_text(strip=True)
        if not title:
            continue

        # 提取作者：通常在 h3 的兄弟元素或父容器中
        author = "未知作者"
        # 检查 h3 的父级容器中的作者链接 /search/?author=...
        parent = h3.parent
        if parent:
            author_link = parent.select_one(
                'a[href*="/search/?author="]'
            )
            if author_link:
                author = author_link.get_text(strip=True)
            else:
                # 尝试找 small/span 中的作者名
                for sel in [".author", ".text-muted", "small", ".text-sm"]:
                    el = parent.select_one(sel)
                    if el and el != h3 and not el.find("a"):
                        txt = el.get_text(strip=True)
                        if txt and len(txt) < 30 and "|" not in txt:
                            author = txt
                            break

        full_url = urljoin(BASE_URL, href)

        results.append({
            "title": title,
            "author": author,
            "url": full_url,
            "slug": slug,
            "formats": ["epub", "mobi", "azw3", "pdf"],  # wxbooks 通常提供这几种
        })

    return results


def download(url: str, title: str,
             target_format: str | None = None,
             **kwargs) -> DownloadResult | None:
    """从 wxbooks.com 下载书籍。

    Args:
        url: 详情页 URL（如 https://www.wxbooks.com/兰小欢-置身事内-中国政府与经济发展-3375/）。
        title: 清理后的书名。
        target_format: 目标格式（如 'epub'）。如果该格式不可用，下载最佳格式。
        **kwargs: 额外参数。

    Returns:
        DownloadResult 或 None。
    """
    slug = _get_slug_from_url(url)
    if not slug:
        raise ValueError(f"无法从 URL 提取 slug: {url}")

    scraper = cloudscraper.create_scraper()

    # 1. 获取详情页
    print("  📄 获取详情页...")
    try:
        page_info = _scrape_detail_page(scraper, url)
    except Exception as e:
        raise RuntimeError(f"获取详情页失败: {e}")

    slug = page_info["slug"] or slug
    csrf_token = page_info["csrf_token"]

    # 2. 请求下载 API
    print("  🔄 请求下载链接...")
    try:
        dl_data = _get_download_options(scraper, slug, csrf_token)
    except Exception as e:
        raise RuntimeError(f"获取下载链接失败: {e}")

    # 3. 解析下载选项
    download_options = dl_data.get("download_options", {})
    local_files = download_options.get("local_files", [])

    if not local_files:
        # 尝试从外部链接下载
        external_links = download_options.get("external_links", [])
        if external_links:
            print("  ℹ 无本地文件，找到外部链接（可能需手动处理）")
            for link in external_links:
                print(f"     {link.get('url', '')}")
        raise RuntimeError("没有可用的下载文件")

    # 格式优先级
    fmt_priority = {"epub": 0, "azw3": 1, "mobi": 2, "pdf": 3, "txt": 4}

    def _sort_key(f):
        return fmt_priority.get(f.get("format", "").lower(), 99)

    local_files.sort(key=_sort_key)

    # 选择文件
    selected = None
    if target_format:
        tgt = target_format.lower()
        selected = next((f for f in local_files
                         if f.get("format", "").lower() == tgt), None)
    if not selected:
        selected = local_files[0]

    file_format = selected.get("format", "epub").lower()
    file_url = selected.get("download_url", "")

    if not file_url:
        raise RuntimeError("选中的文件没有下载 URL")

    # 补全 URL
    if file_url.startswith("/"):
        file_url = urljoin(BASE_URL, file_url)

    # 4. 下载文件
    print(f"  ⬇ 下载 {file_format.upper()} 格式...")
    cookies = {c.name: c.value for c in scraper.cookies}

    try:
        resp = scraper.get(file_url, headers=HEADERS, cookies=cookies,
                           stream=True, timeout=(10, 120))
        resp.raise_for_status()
    except Exception as e:
        raise RuntimeError(f"文件下载失败: {e}")

    safe_title = sanitize_filename(title)
    output_path = RESOURCE_DIR / f"{safe_title}.{file_format}"
    total = int(resp.headers.get("content-length", 0))
    downloaded = 0

    with open(output_path, "wb") as f:
        for chunk in resp.iter_content(chunk_size=8192):
            if chunk:
                f.write(chunk)
                downloaded += len(chunk)
                if total > 0:
                    pct = downloaded * 100 // total
                    sys.stdout.write(
                        f"\r    ⏳ {pct}% ({downloaded // 1024} KB"
                        f" / {total // 1024} KB)"
                    )
                    sys.stdout.flush()

    print(f"\n    ✅ 已保存: {output_path.name}")

    return DownloadResult(
        path=output_path,
        source="wxbooks.com",
        original_format=file_format,
    )
