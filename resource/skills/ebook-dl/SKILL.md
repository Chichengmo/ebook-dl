---
name: ebook-dl
description: Tool for searching, downloading, and converting ebooks. Use when users need to find/download ebooks by name/author, convert between ebook formats (epub/mobi/azw3/pdf), list downloaded files, or view ebook metadata. Triggers on commands like "search", "download", "convert", "list", "info" related to ebooks/books. The tool is at resource/ebook-dl.py and supports interactive search with pagination, download by index number, and automatic format conversion via Calibre.
---

# ebook-dl — 电子书下载与格式转换工具

## 快速定位

工具位置：`resource/ebook-dl`（入口 shell 脚本）和 `resource/ebook-dl.py`（主程序）

## 命令一览

| 命令 | 功能 |
|------|------|
| `ebook-dl search <关键词>` | 交互式搜索，支持翻页(n/p)和按序号下载 |
| `ebook-dl download <书名> [-f 格式]` | 直接搜索下载 |
| `ebook-dl download -n <序号> [-f 格式]` | 从上次搜索结果按序号下载 |
| `ebook-dl convert <文件> -f 格式` | 格式转换（需 Calibre） |
| `ebook-dl list` | 列出已下载的电子书 |
| `ebook-dl info <关键词>` | 查看电子书元数据 |
| `ebook-dl -h` | 查看所有命令帮助 |

## 使用流程

### 1. 搜索书籍（推荐）

```bash
cd resource/
./ebook-dl search 马兆远
```

进入交互模式：
- 输入 `n` / `p` 翻页
- 输入数字序号（如 `5`）下载该书
- 输入 `q` 退出

### 2. 直接下载

```bash
# 下载 EPUB（默认）
./ebook-dl download 马兆远

# 指定格式
./ebook-dl download 马兆远 -f mobi

# 从上次搜索结果按序号下载
./ebook-dl download -n 3
```

### 3. 格式转换

```bash
./ebook-dl convert 文件.azw3 -f epub
```

需要安装 Calibre：`brew install --cask calibre`

### 4. 其他

```bash
./ebook-dl list              # 查看已下载
./ebook-dl info 马兆远       # 查看元数据
```

## 下载目录

- 项目内运行：`resource/` 目录
- Homebrew 安装版：`~/Downloads/`

## 依赖

- Python 3 + `cloudscraper` + `beautifulsoup4`（自动在虚拟环境中安装）
- Calibre（可选，用于格式转换）：`brew install --cask calibre`

## 源站

| 源站 | 说明 |
|------|------|
| wxbooks.com | 主源，需 CloudScraper 绕过防护 |
| afaird.cn:18083 | Calibre-Web 服务器 |
