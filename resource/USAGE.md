# ebook-dl 使用教程

电子书下载与格式转换 CLI 工具。支持多源搜索、交互式翻页、自动格式转换。

---

## 安装

```bash
# Homebrew 安装
brew tap Chichengmo/ebook-dl https://github.com/Chichengmo/homebrew-ebook-dl
brew install ebook-dl

# 或项目内直接运行
git clone https://github.com/Chichengmo/ebook-dl.git
cd ebook-dl/resource
./ebook-dl -h
```

依赖：`brew install --cask calibre`（可选，用于格式转换）

---

## 快速上手

```bash
# 交互式搜索（推荐）
./ebook-dl search 马兆远
# 输入 n/p 翻页，输入数字下载，输入 q 退出

# 一步到位
./ebook-dl download 马兆远 -f epub

# 从上次搜索结果中按序号下载
./ebook-dl download -n 3

# 查看所有命令
./ebook-dl -h
```

---

## 命令详解

### `search <关键词>` — 交互搜索

进入交互模式后：
- `n` — 下一页
- `p` — 上一页
- `<数字>` — 下载该序号的书（自动格式转换）
- `q` — 退出

每页显示 8 条结果，含书名、作者、来源、格式信息。

### `download` — 下载

| 用法 | 说明 |
|------|------|
| `download 马兆远` | 搜索并下载第一个结果（EPUB） |
| `download 马兆远 -f mobi` | 指定 MOBI 格式 |
| `download -n 3` | 下载上次搜索结果第三条 |
| `download -n 3 -f pdf` | 下载第三条并转 PDF |

### `convert <文件> -f <格式>` — 格式转换

```bash
ebook-dl convert 书的.azw3 -f epub
ebook-dl convert 书的.mobi -f pdf
```

### `list` — 列出已下载

显示 `~/Downloads/` 目录中的所有电子书。

### `info <关键词>` — 查看元数据

显示书名、作者、出版社、ISBN、出版年份等（需 Calibre）。

---

## 工作目录

- **Homebrew 版**: `~/Downloads/`
- **项目内运行**: `resource/`

---

## 已下载文件

| 文件 | 大小 | 说明 |
|------|------|------|
| `马兆远-世界的逻辑.epub` | 8.2 MB | 马兆远著，2025年 |
| `大卫哈维-世界的逻辑.mobi` | 4.9 MB | [美] 大卫·哈维，2017年 |
