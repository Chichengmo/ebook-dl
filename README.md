# ebook-dl

电子书下载与格式转换 CLI 工具。多源搜索、交互式翻页选择、自动格式转换。

## 安装

### Homebrew

```bash
brew tap Chichengmo/ebook-dl https://github.com/Chichengmo/homebrew-ebook-dl
brew install ebook-dl
```

### 直接运行

```bash
git clone https://github.com/Chichengmo/ebook-dl.git
cd ebook-dl/resource
./ebook-dl -h
```

## 快速上手

```bash
# 交互式搜索
ebook-dl search 马兆远

# 输入 n/p 翻页，输入数字下载，输入 q 退出

# 一步下载
ebook-dl download 马兆远 -f epub

# 从搜索结果按序号下载
ebook-dl download -n 3

# 查看所有命令
ebook-dl -h
```

## 命令一览

| 命令 | 功能 |
|------|------|
| `ebook-dl -h` | 查看所有命令帮助 |
| `ebook-dl search <关键词>` | 交互式搜索（翻页 + 选择下载） |
| `ebook-dl download <书名> [-f 格式]` | 搜索并下载 |
| `ebook-dl download -n <序号> [-f 格式]` | 从上次搜索结果按序号下载 |
| `ebook-dl convert <文件> -f 格式` | 格式转换（需 Calibre） |
| `ebook-dl list` | 列出已下载的电子书 |
| `ebook-dl info <书名>` | 查看电子书元数据 |

## 目录结构

```
ebook-dl/
├── README.md
└── resource/
    ├── ebook-dl          ← CLI 入口脚本
    ├── ebook-dl.py       ← 主程序
    ├── ebook_dl/         ← 模块化下载器
    ├── skills/           ← Agent 技能
    ├── USAGE.md          ← 完整教程
    └── *.epub / *.mobi   ← 已下载的电子书
```

## 依赖

- Python 3
- Calibre（可选）：`brew install --cask calibre`

## 下载目录

- **Homebrew 安装版**：`~/Downloads/`
- **项目内直接运行**：`resource/`

## License

MIT
