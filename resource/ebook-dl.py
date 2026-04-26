#!/usr/bin/env python3
"""
ebook-dl — 电子书下载与格式转换 CLI 工具

用法:
    ebook-dl -h                       # 查看所有命令
    ebook-dl search <书名>             # 搜索书籍（支持翻页、选择下载）
    ebook-dl download <书名> [-f epub] # 下载书籍
    ebook-dl download -n <序号> [-f epub]  # 从上次搜索结果中按序号下载
    ebook-dl convert <文件> -f epub    # 格式转换
    ebook-dl list                      # 列出已下载书籍
    ebook-dl info <书名>               # 查看书籍信息
"""

import argparse
import os
import re
import subprocess
import sys
import textwrap
from pathlib import Path
from urllib.parse import quote

import cloudscraper
from bs4 import BeautifulSoup

# ── 配置 ──
HOME = Path.home()
DOWNLOAD_DIR = HOME / "Downloads"
SUPPORTED_FORMATS = {"epub", "mobi", "azw3", "pdf", "txt", "docx", "fb2", "htmlz"}
CONVERT_INPUT = {"azw", "azw3", "azw4", "cbz", "cbr", "cb7", "chm", "djvu", "docx",
                 "epub", "fb2", "fbz", "html", "htmlz", "lit", "lrf", "mobi", "odt",
                 "pdf", "prc", "pdb", "pml", "rb", "rtf", "snb", "tcr", "txt", "txtz"}
CONVERT_OUTPUT = {"azw3", "epub", "docx", "fb2", "htmlz", "lit", "lrf", "mobi",
                  "odb", "pdf", "pdb", "pml", "rb", "rtf", "snb", "tcr", "txt", "txtz"}
PAGE_SIZE = 8

# 缓存上一次搜索结果，供 download -n 使用
_last_results: list[dict] = []


def _scraper():
    return cloudscraper.create_scraper(
        browser={"browser": "chrome", "platform": "darwin", "mobile": False},
    )


def _sanitize(name: str) -> str:
    name = name.strip().replace(" ", "_")
    return re.sub(r'[\\/:*?"<>|]', "_", name)


def _fpath(book: str, fmt: str) -> Path:
    return DOWNLOAD_DIR / f"{_sanitize(book)}.{fmt.lower()}"


def _fsize(b: int) -> str:
    if b < 1024:
        return f"{b} B"
    if b < 1024 * 1024:
        return f"{b / 1024:.1f} KB"
    return f"{b / 1024 / 1024:.1f} MB"


def _has_calibre() -> bool:
    try:
        r = subprocess.run(["ebook-convert", "--version"], capture_output=True, timeout=10)
        return r.returncode == 0
    except Exception:
        return False


def convert_file(src: Path, target_fmt: str) -> Path | None:
    out = src.with_suffix(f".{target_fmt}")
    if out.exists():
        print(f"  \u2713 目标已存在: {out.name}")
        return out
    if not _has_calibre():
        print("  \u2717 需要 Calibre: brew install calibre")
        return None
    print(f"  \u21BB 转换 {src.name} \u2192 {target_fmt.upper()} ...")
    try:
        r = subprocess.run(["ebook-convert", str(src), str(out)],
                           capture_output=True, text=True, timeout=300)
        if r.returncode == 0 and out.exists():
            print(f"  \u2713 {out.name} ({_fsize(out.stat().st_size)})")
            return out
        print(f"  \u2717 转换失败: {r.stderr[:200]}")
        return None
    except subprocess.TimeoutExpired:
        print("  \u2717 超时")
        return None
    except Exception as e:
        print(f"  \u2717 出错: {e}")
        return None


def dl_file(url: str, dest: Path, label: str = "") -> bool:
    s = _scraper()
    try:
        resp = s.get(url, timeout=120, stream=True)
        if resp.status_code != 200:
            print(f"  \u2717 HTTP {resp.status_code}")
            return False
        total = int(resp.headers.get("Content-Length", 0))
        down = 0
        with open(dest, "wb") as f:
            for chunk in resp.iter_content(8192):
                if chunk:
                    f.write(chunk)
                    down += len(chunk)
                    if total and label:
                        pct = int(down / total * 100)
                        bar = "\u2588" * (pct // 5) + "\u2591" * (20 - pct // 5)
                        print(f"\r  {label} [{bar}] {pct}%", end="", flush=True)
        if label:
            print()
        return dest.exists() and dest.stat().st_size > 0
    except Exception as e:
        print(f"  \u2717 下载失败: {e}")
        return False


def _print_page(items: list, page: int, total_pages: int):
    start = page * PAGE_SIZE
    end = min(start + PAGE_SIZE, len(items))
    page_items = items[start:end]

    print(f"\n  {'='*65}")
    print(f"  搜索结果  (第 {page+1}/{total_pages} 页, 共 {len(items)} 条)")
    print(f"  {'='*65}")
    for i, item in enumerate(page_items, start + 1):
        title = item.get("title", "?")
        author = item.get("author", "") or ""
        source = item.get("source", "")
        fmts = ", ".join(str(f) for f in (item.get("formats") or []))
        year = item.get("year", "")
        size = item.get("size", "")
        info_parts = [f"  [{i}] {title}"]
        if author:
            info_parts.append(f"      作者: {author}")
        side = " | ".join(filter(None, [f"来源: {source}", f"格式: {fmts}", year, size]))
        if side:
            info_parts.append(f"      {side}")
        print("\n".join(info_parts))
        print()

    print(f"  操作提示: 输入 n 下一页 | p 上一页 | <序号> 下载该书 | q 退出")
    print(f"  {'='*65}")


# ── Downloaders ──

class WxDownloader:
    """wxbooks.com 下载器"""

    BASE = "https://www.wxbooks.com"

    def search(self, keyword: str) -> list[dict]:
        s = _scraper()
        try:
            resp = s.get(f"{self.BASE}/search/?q={quote(keyword)}", timeout=20)
            resp.encoding = "utf-8"
        except Exception as e:
            print(f"  [wxbooks] 搜索失败: {e}")
            return []

        nav_words = {"search", "accounts", "static", "login", "signup",
                     "donate", "category", "nav", "help", "ebooks",
                     "sitemap", "about", "contact", "faq", "cart", "wishlist"}

        seen = set()
        results = []
        soup = BeautifulSoup(resp.text, "html.parser")
        for a in soup.select("a[href]"):
            href = a.get("href", "")
            title = a.get_text(strip=True)
            if not title or len(title) < 2:
                continue
            path = href.rstrip("/").split("/")
            slug = path[-1] if path else ""
            if not slug or slug in nav_words:
                continue
            if not re.search(r"\d+", slug):
                continue
            if slug in seen:
                continue
            seen.add(slug)
            results.append({
                "title": title,
                "slug": slug,
                "url": href if href.startswith("http") else f"{self.BASE}{href}",
                "source": "wxbooks.com",
                "formats": ["epub", "mobi", "azw3", "pdf"],
                "author": "",
                "year": "",
                "size": "",
            })
            if len(results) >= 30:
                break

        # 尝试为每个结果补充详情
        return results

    def enrich(self, item: dict) -> dict:
        """从详情页补充作者、年份等信息"""
        s = _scraper()
        try:
            resp = s.get(item["url"], timeout=15)
            resp.encoding = "utf-8"
            soup = BeautifulSoup(resp.text, "html.parser")

            # 作者
            for sel in ["a[href*='author']", ".author", "[class*='author']",
                        "small", ".text-muted"]:
                el = soup.select_one(sel)
                if el:
                    txt = el.get_text(strip=True)
                    if txt and len(txt) < 40:
                        item["author"] = txt
                        break

            # 年份
            for sel in ["[class*='year']", "[class*='date']", "[class*='pub']",
                        "time", ".text-sm"]:
                el = soup.select_one(sel)
                if el:
                    txt = el.get_text(strip=True)
                    m = re.search(r"(19|20)\d{2}", txt)
                    if m:
                        item["year"] = m.group(0)
                        break

            # 大小 – 从下载 API 获取
            csrf_m = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', resp.text)
            if csrf_m:
                csrf = csrf_m.group(1)
                r = s.post(f"{self.BASE}/download/{item['slug']}/",
                           headers={"Content-Type": "application/json",
                                    "X-CSRFToken": csrf, "Referer": item["url"]},
                           json={}, timeout=10)
                data = r.json()
                files = data.get("download_options", {}).get("local_files", [])
                for f in files:
                    sz = f.get("size", "")
                    if sz:
                        item["size"] = sz
                        break
        except Exception:
            pass
        return item

    def download(self, slug: str, target: str = "epub") -> Path | None:
        s = _scraper()
        url = f"{self.BASE}/{slug}/"
        try:
            resp = s.get(url, timeout=20)
            resp.encoding = "utf-8"
        except Exception as e:
            print(f"  [wxbooks] 请求失败: {e}")
            return None

        h1 = BeautifulSoup(resp.text, "html.parser").select_one("h1")
        title = h1.get_text(strip=True) if h1 else slug

        m = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', resp.text)
        if not m:
            print("  [wxbooks] 无 CSRF token")
            return None
        csrf = m.group(1)

        try:
            r = s.post(f"{self.BASE}/download/{slug}/",
                       headers={"Content-Type": "application/json",
                                "X-CSRFToken": csrf, "Referer": url},
                       json={}, timeout=15)
            data = r.json()
        except Exception as e:
            print(f"  [wxbooks] 下载请求失败: {e}")
            return None

        files = data.get("download_options", {}).get("local_files", [])
        if not files:
            ext = data.get("download_options", {}).get("external_links", [])
            if ext:
                for e in ext:
                    print(f"  [wxbooks] 网盘: {e['url']}")
                    if e.get("extraction_code"):
                        print(f"           提取码: {e['extraction_code']}")
            print("  [wxbooks] 无可直链文件")
            return None

        picked = next((f for f in files if f["format"].lower() == target), files[0])
        fmt = picked["format"].lower()
        tmp = _fpath(title, fmt)
        print(f"  [wxbooks] 下载 {fmt.upper()} ...")
        if not dl_file(picked["download_url"], tmp, f"  {fmt.upper()}"):
            return None
        print(f"  \u2713 {tmp.name} ({_fsize(tmp.stat().st_size)})")

        if fmt != target and target in CONVERT_OUTPUT:
            result = convert_file(tmp, target)
            if result and result != tmp:
                try:
                    tmp.unlink()
                except OSError:
                    pass
            return result or tmp
        return tmp


class AfairdDownloader:
    """afaird.cn:18083 (Calibre-Web)"""

    BASE = "https://www.afaird.cn:18083"

    def search(self, keyword: str) -> list[dict]:
        s = _scraper()
        try:
            resp = s.get(f"{self.BASE}/search?q={quote(keyword)}", timeout=20)
            resp.encoding = "utf-8"
        except Exception as e:
            print(f"  [afaird] 搜索失败: {e}")
            return []
        results = []
        for a in BeautifulSoup(resp.text, "html.parser").select("a[href*='/book/']"):
            href = a.get("href", "")
            m = re.search(r"/book/(\d+)", href)
            if not m:
                continue
            title = a.get_text(strip=True) or a.get("title", "")
            if title:
                results.append({
                    "title": title, "id": m.group(1),
                    "url": f"{self.BASE}/book/{m.group(1)}",
                    "source": "afaird.cn", "formats": ["epub"],
                    "author": "", "year": "", "size": "",
                })
        return results

    def download(self, book_id: str, target: str = "epub") -> Path | None:
        s = _scraper()
        try:
            resp = s.get(f"{self.BASE}/book/{book_id}", timeout=20)
        except Exception as e:
            print(f"  [afaird] 无法访问: {e}")
            return None
        resp.encoding = "utf-8"
        h1 = BeautifulSoup(resp.text, "html.parser").select_one("h1")
        title = h1.get_text(strip=True) if h1 else f"book_{book_id}"
        m = re.search(r'href="(/download/\d+/epub/\d+\.epub)"', resp.text)
        if not m:
            print("  [afaird] 无下载链接")
            return None
        tmp = _fpath(title, "epub")
        print(f"  [afaird] 下载 EPUB ...")
        if not dl_file(f"{self.BASE}{m.group(1)}", tmp, "  EPUB"):
            return None
        print(f"  \u2713 {tmp.name} ({_fsize(tmp.stat().st_size)})")
        if target != "epub" and target in CONVERT_OUTPUT:
            result = convert_file(tmp, target)
            if result and result != tmp:
                try:
                    tmp.unlink()
                except OSError:
                    pass
            return result or tmp
        return tmp


DOWNLOADERS: list = [WxDownloader(), AfairdDownloader()]


# ── 命令 ──

def cmd_search(args):
    global _last_results
    kw = args.keyword
    print(f"\n  \U0001f50d 搜索「{kw}」...\n")

    all_r: list[dict] = []
    for d in DOWNLOADERS:
        try:
            all_r.extend(d.search(kw))
        except Exception:
            pass
    seen = set()
    uniq = []
    for r in all_r:
        t = r["title"]
        if t not in seen:
            seen.add(t)
            # 补充详情（只补前 PAGE_SIZE 个，避免太慢）
            if len(uniq) < PAGE_SIZE * 2:
                try:
                    if hasattr(d, "enrich") and r.get("slug"):
                        d.enrich(r)  # type: ignore
                except Exception:
                    pass
            uniq.append(r)

    if not uniq:
        print("  \U0001f615 未找到相关书籍")
        return

    _last_results = uniq
    total_pages = (len(uniq) + PAGE_SIZE - 1) // PAGE_SIZE
    page = 0

    while page < total_pages:
        _print_page(uniq, page, total_pages)
        try:
            cmd = input("  >>> ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if cmd == "q":
            break
        elif cmd == "n":
            if page + 1 < total_pages:
                page += 1
            else:
                print("  已经是最后一页了")
        elif cmd == "p":
            if page > 0:
                page -= 1
            else:
                print("  已经是第一页了")
        elif cmd.isdigit():
            idx = int(cmd) - 1
            if 0 <= idx < len(uniq):
                item = uniq[idx]
                fmt = args.format or "epub"
                _do_download_item(item, fmt)
            else:
                print(f"  序号无效 (1-{len(uniq)})")
        else:
            print("  请输入 n/p/<序号>/q")


def _do_download_item(item: dict, target: str):
    global _last_results
    print(f"\n  \U0001f4e5 下载「{item['title']}」({target.upper()}) ...")
    path = None
    for d in DOWNLOADERS:
        name = type(d).__name__.replace("Downloader", "")
        if "slug" in item and isinstance(d, WxDownloader):
            path = d.download(item["slug"], target)
        elif "id" in item and isinstance(d, AfairdDownloader):
            path = d.download(item["id"], target)
        if path and path.exists():
            break
    if path and path.exists():
        print(f"\n  \u2705 完成: {path.name} ({_fsize(path.stat().st_size)})")
    else:
        print(f"\n  \u274c 下载失败")
        # 不清空缓存，可重试


def cmd_download(args):
    global _last_results
    target = (args.format or "epub").lower().strip(".")
    if target not in SUPPORTED_FORMATS:
        print(f"  \u2717 不支持的格式: {target}")
        return

    # 如果指定了 -n 序号，从缓存取
    if args.number is not None:
        if not _last_results:
            print("  \u2717 没有缓存的搜索结果，请先执行 search")
            return
        idx = args.number - 1
        if idx < 0 or idx >= len(_last_results):
            print(f"  \u2717 序号无效 (1-{len(_last_results)})")
            return
        _do_download_item(_last_results[idx], target)
        return

    kw = args.keyword
    if not kw:
        print("  \u2717 请指定书名或使用 -n <序号> 从搜索结果下载")
        return

    print(f"\n  \U0001f4e5 搜索并下载「{kw}」({target.upper()})...\n")
    path = None
    for d in DOWNLOADERS:
        name = type(d).__name__.replace("Downloader", "")
        print(f"  \u2500\u2500 来源: {name} \u2500\u2500")
        try:
            results = d.search(kw)
            if not results:
                print(f"  [{name}] 未找到")
                continue
            best = results[0]
            print(f"  [{name}] 最佳: {best['title']}")
            if "slug" in best:
                path = d.download(best["slug"], target)
            elif "id" in best:
                path = d.download(best["id"], target)
            if path and path.exists():
                break
        except Exception as e:
            print(f"  [{name}] 出错: {e}")
    if path and path.exists():
        print(f"\n  \u2705 完成: {path.name} ({_fsize(path.stat().st_size)})")
    else:
        print(f"\n  \u274c 未能下载「{kw}」")


def cmd_convert(args):
    src = Path(args.file)
    if not src.exists():
        print(f"  \u2717 文件不存在: {src}")
        return
    target = (args.to or "epub").lower().strip(".")
    if target not in CONVERT_OUTPUT:
        print(f"  \u2717 不支持输出格式: {target}")
        return
    ext = src.suffix.lower().lstrip(".")
    if ext not in CONVERT_INPUT:
        print(f"  \u2717 不支持输入格式: {ext}")
        return
    if ext == target:
        print(f"  \u2713 已是 {target.upper()} 格式")
        return
    convert_file(src, target)


def cmd_list(args):
    files = sorted(
        f for f in DOWNLOAD_DIR.iterdir()
        if f.suffix.lower().lstrip(".") in SUPPORTED_FORMATS and f.is_file()
    )
    if not files:
        print(f"  {DOWNLOAD_DIR}/ 中没有电子书")
        return
    print(f"\n  \U0001f4da {DOWNLOAD_DIR}/ 中的电子书 ({len(files)} 个)\n")
    print(f"  {'文件名':<45} {'大小':<10} {'格式':<8}")
    print(f"  {'-'*45} {'-'*10} {'-'*8}")
    for f in files:
        print(f"  {f.name:<45} {_fsize(f.stat().st_size):<10} {f.suffix.upper().lstrip('.'):<8}")


def cmd_info(args):
    q = args.keyword
    matched = [f for f in DOWNLOAD_DIR.iterdir()
               if (q in f.stem or q == f.name) and f.is_file()]
    if not matched:
        print(f"  \u2717 未找到: {q}")
        return
    for fp in matched:
        print(f"\n  \U0001f4c4 {fp.name}")
        print(f"     大小: {_fsize(fp.stat().st_size)}")
        print(f"     格式: {fp.suffix.upper().lstrip('.')}")
        if _has_calibre():
            try:
                r = subprocess.run(["ebook-meta", str(fp)],
                                   capture_output=True, text=True, timeout=15)
                if r.stdout:
                    for line in r.stdout.strip().split("\n"):
                        print(f"     {line.strip()}")
            except Exception:
                pass


def cmd_help(args):
    """打印完整帮助"""
    print(textwrap.dedent("""\
    \033[1mebook-dl \u2014 电子书下载与格式转换工具\033[0m

    \033[1m用法:\033[0m
      ebook-dl -h                       查看此帮助
      ebook-dl search <关键词>           搜索书籍（交互式翻页+选择下载）
      ebook-dl download <书名> [-f 格式] 搜索并下载
      ebook-dl download -n <序号> [-f 格式]  从上次搜索结果中按序号下载
      ebook-dl convert <文件> -f 格式    格式转换（需 Calibre）
      ebook-dl list                      列出已下载的电子书
      ebook-dl info <书名>               查看电子书元数据

    \033[1m常用示例:\033[0m
      ebook-dl search 马兆远             搜索后交互选择
      ebook-dl download 马兆远 -f epub   直接下载 EPUB
      ebook-dl download -n 1             下载搜索结果第1条
      ebook-dl convert 书的.azw3 -f epub 转换格式
      ebook-dl list                      查看 ~/Downloads 中的电子书

    \033[1m支持的格式:\033[0m epub, mobi, azw3, pdf, txt, docx, fb2 等

    \033[1m依赖:\033[0m
      Python 3 + cloudscraper + beautifulsoup4
      Calibre (可选) \u2014 brew install --cask calibre

    \033[1m下载目录:\033[0m ~/Downloads/
    """))


# ═══════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="ebook-dl \u2014 电子书下载与格式转换工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        add_help=False,
    )
    sp = parser.add_subparsers(dest="command")

    p = sp.add_parser("search", help="搜索电子书（交互式翻页+选择下载）")
    p.add_argument("keyword")
    p.add_argument("-f", "--format", default="epub", help=argparse.SUPPRESS)

    p = sp.add_parser("download", help="下载电子书（搜索\u2192下载\u2192自动转换）")
    p.add_argument("keyword", nargs="?", default="", help="书名或作者")
    p.add_argument("-f", "--format", default="epub", help="目标格式，默认 epub")
    p.add_argument("-n", "--number", type=int, default=None,
                   help="从上次搜索结果中按序号下载")

    p = sp.add_parser("convert", help="转换电子书格式（需 Calibre）")
    p.add_argument("file")
    p.add_argument("-f", "--to", default="epub", help="目标格式，默认 epub")

    sp.add_parser("list", help="列出 ~/Downloads 中的电子书")

    p = sp.add_parser("info", help="查看电子书元数据")
    p.add_argument("keyword")

    args, rest = parser.parse_known_args()

    # -h / --help
    if args.command is None or "-h" in sys.argv or "--help" in sys.argv:
        if args.command is None or args.command in ("-h", "--help"):
            cmd_help(args)
            return

    {"search": cmd_search, "download": cmd_download,
     "convert": cmd_convert, "list": cmd_list,
     "info": cmd_info}[args.command](args)


if __name__ == "__main__":
    main()
