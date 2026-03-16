# 用户偏好

## 搜索优先级

- 回答问题时优先使用 qmd 进行本地搜索
- 使用 `qmd search` (BM25) 或 `qmd vsearch` (向量语义搜索)
- 索引位置: `~/.cache/qmd/index.sqlite`
- 索引集合: workspace (workspace 目录下的 md 文件)

## 使用场景

- 搜索笔记、文档、配置
- 查找之前记录的内容
- 语义搜索理解上下文
