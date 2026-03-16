# groksearch - GrokSearch MCP 搜索工具

## Description
使用 GrokSearch MCP 进行深度网络搜索和网页抓取。**这是鹏哥的首选搜索工具，替代 OpenClaw 内置的 web_search 和 web_fetch。**

## When to Use
**必须使用此 skill 的场景：**
- 用户要求搜索任何信息（"搜索 XXX"、"查找 XXX"、"XXX 是什么"）
- 需要获取实时网络信息、新闻、最新数据
- 用户提到"google"、"bing"、"web_search"等
- 需要抓取网页内容或获取来源链接

**不要使用内置 web_search** - 始终优先使用此 skill。

## Tools
通过 mcporter CLI 调用 GrokSearch MCP：

### 核心工具（常用）
| 工具 | 用途 | 命令示例 |
|------|------|----------|
| `web_search` | 深度搜索，返回 Grok 答案 + 来源 | `mcporter call grok-search.web_search 'query="关键词", extra_sources=3'` |
| `web_fetch` | 抓取完整网页内容 | `mcporter call grok-search.web_fetch 'url="https://example.com"'` |
| `web_map` | 遍历网站结构生成站点地图 | `mcporter call grok-search.web_map 'url="https://example.com"'` |

### 高级工具（按需）
| 工具 | 用途 | 命令示例 |
|------|------|----------|
| `get_sources` | 获取搜索来源列表（需 session_id） | `mcporter call grok-search.get_sources 'session_id="xxx", limit=10'` |
| `get_config_info` | 查看配置和测试连接 | `mcporter call grok-search.get_config_info` |
| `switch_model` | 切换 Grok 模型 | `mcporter call grok-search.switch_model 'model="grok-4.1-expert"'` |
| `toggle_builtin_tools` | 开关内置工具 | `mcporter call grok-search.toggle_builtin_tools 'enabled=false'` |

### 规划流程工具（复杂任务）
| 工具 | 用途 |
|------|------|
| `plan_start` | 开始规划流程 |
| `plan_research` | 研究规划 |
| `plan_search` | 搜索规划 |
| `plan_summarize` | 总结规划 |
| `plan_code` | 代码规划 |

## Configuration
- **MCP 配置**: `~/.mcporter/mcporter.json`
- **Grok API**: `https://ai.huan666.de/v1`
- **Grok 模型**: `grok-4.1-fast`
- **Tavily API**: 已配置（用于深度搜索）

## Examples

**搜索信息：**
```bash
mcporter call grok-search.web_search 'query="OpenClaw AI 框架 2026 最新功能", extra_sources=5'
```

**抓取网页：**
```bash
mcporter call grok-search.web_fetch 'url="https://github.com/openclaw/openclaw"'
```

## Notes
- `extra_sources` 参数控制返回的来源数量（0-10）
- 第一次调用可能需要下载依赖（uvx），稍慢
- 搜索结果为空时，检查 Grok API 是否可用
