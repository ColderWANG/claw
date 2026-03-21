---
name: xhs-scraper
description: "小红书笔记数据抓取工作流。支持关键词/博主笔记/单篇笔记链接抓取（含 xhslink.com 短链接自动解析），自动同步飞书多维表格。可通过飞书、WebChat、CLI 或 Cron 触发。"
---

# ⚠️ 重要提醒

> [!CAUTION]
> **Agent 在 Step 1 和 Step 2 执行期间禁止向用户发送任何自然语言消息！**
> 你的消息有延迟，而脚本会实时通知用户进度。如果你也发消息，用户会收到**重复且滞后**的提醒，体验极差。
>
> ❌ 错误行为（禁止）：
> - "我现在开始执行抓取脚本…"
> - "抓取完成，接下来进行飞书同步…"
> - "同步中，请稍候…"
>
> ✅ 正确行为：**静默执行 Step 1 → 静默执行 Step 2 → 仅在 Step 3 发送最终总结**

**禁止使用 spawn/后台子代理执行此技能！** 必须由 agent 直接执行命令。

**流程规范**：三个 Step：1(抓取) -> 2(飞书同步) -> 3(通知用户)，**必须全部依次执行**。Step 1 执行完毕后**立即**执行 Step 2，Step 2 完毕后**立即**执行 Step 3。**绝对禁止只执行 Step 1 就结束！**

---

# 小红书抓取工作流

## 概述

本 skill 的数据抓取引擎 `data_scraper.py` 已高度自动化。它内置了：
- **三种模式**：`profile`（博主主页）、`keyword`（关键词搜索）、`note`（单篇笔记直抓）。
- **短链解析**：自动识别并解析 `xhslink.com` 短链接为实际小红书 URL（用户从 App 分享的口令链接）。
- **目标队列**：支持接收逗号分隔的多个输入 URL / 关键词。
- **运行控制**：单次抓取最大 200 条、最大目标队列长度 10 个、任务间与笔记间增加拟人化随机停顿、连续 5 次失败熔断保护。
- **自动通知**：自动检测登录态并将二维码、成功/失败进度、运行总结通过 `notify.py` 直接发送给用户。
- **跨次去重**：自动排除历史上已经抓取过的笔记（标题一致）。

### 模式识别指南（Agent 必读）

| 用户输入特征 | 识别为 | 使用参数 |
|---|---|---|
| `xhslink.com` 短链接 | **note 模式** | `--mode note --note-url "<URL>"` |
| `xiaohongshu.com/explore/<id>` 或 `/discovery/item/<id>` | **note 模式** | `--mode note --note-url "<URL>"` |
| `xiaohongshu.com/user/profile/<id>` | **profile 模式** | `--mode profile --profile-url "<URL>"` |
| 中文关键词（如"养生茶""护肤品"） | **keyword 模式** | `--mode keyword --keyword "<词>"` |
| 用户分享口令文本（含短链接+描述文字） | **note 模式** | 从口令中提取 URL |

## 配置

执行前 Agent 必须获取以下配置项，按优先级读取：

1. **优先**：从 openclaw 飞书插件配置中读取 `FEISHU_APP_ID` 和 `FEISHU_APP_SECRET`
2. **兜底**：从 skill 根目录的 `.env` 文件读取

| 配置项 | 说明 | 传入方式 |
|--------|------|----------|
| `PYTHON_PATH` | Python 解释器绝对路径 | 直接用于调用脚本 |
| `FEISHU_APP_ID` | 飞书应用 ID | `--feishu-app-id` |
| `FEISHU_APP_SECRET` | 飞书应用密钥 | `--feishu-app-secret` |
| `XHS_BITABLE_URL` | 飞书多维表格 URL | Step 2 中用于获取 app_token/table_id |

> 如果 `.env` 不存在或缺少配置项，Agent 应引导用户输入并写入 `.env`。

### 获取飞书通知 ID（关键！）

必须告诉底层脚本，各种验证码和完成提醒应该发给谁。
Agent 从用户消息的 inbound context JSON 中提取 `chat_id` 和 `chat_type`：
- `chat_type == "group"` → `--notify-receive-id=chat_id`，`--notify-id-type=chat_id`
- `chat_type == "direct"` → `--notify-receive-id=sender_id`，`--notify-id-type=open_id`

> ⚠️ **注意**：上下文中的 `chat_id` 可能带有 `chat:` 前缀（如 `chat:oc_xxx`），传入脚本时**必须去掉 `chat:` 前缀**，只保留 `oc_` 开头的纯 ID。否则飞书 API 会报 `invalid receive_id` 错误。

## 工作流步骤（🚨 三大步骤必须全部依次执行！）

> [!IMPORTANT]
> **必须无条件完整执行以下全部 3 个 Step！**
> Step 1 获取到数据后，**必须**接着执行 Step 2（同步数据到飞书），并在同步完成后**必须**执行 Step 3（发送最终结果与链接给用户）。

### Step 1: 执行抓取

> **重要**：Agent 执行命令后，**不要去读任何日志**，也不用循环执行。等待命令执行完毕后，**立即进入 Step 2**。

#### profile 模式
```bash
$PYTHON_PATH scripts/data_scraper.py \
  --mode profile \
  --profile-url "url1, url2, url3" \
  --note-count [用户给的数量, 即每个主页抓取的笔记数, 不超过200] \
  --browser-mode chrome \
  --chrome-user-data-dir skills/xhs-scraper/chrome-profile/ \
  --notify-receive-id "<目标的chat_id或open_id>" \
  --notify-id-type "<目标的id类型>" \
  --feishu-app-id "$FEISHU_APP_ID" \
  --feishu-app-secret "$FEISHU_APP_SECRET"
```

> ⚠️ **`--note-count` 是每个目标的抓取数量，不是总数！** 用户说"抓4条"且有3个主页，则每个主页抓4条，总共产出 4×3=12 条。直接传用户给的数字即可。

#### keyword 模式
```bash
$PYTHON_PATH scripts/data_scraper.py \
  --mode keyword \
  --keyword "关键词1, 关键词2" \
  --note-count [用户给的数量, 即每个关键词抓取的笔记数, 不超过200] \
  --browser-mode chrome \
  --chrome-user-data-dir skills/xhs-scraper/chrome-profile/ \
  --notify-receive-id "<目标的chat_id或open_id>" \
  --notify-id-type "<目标的id类型>" \
  --feishu-app-id "$FEISHU_APP_ID" \
  --feishu-app-secret "$FEISHU_APP_SECRET"
```

#### note 模式
```bash
$PYTHON_PATH scripts/data_scraper.py \
  --mode note \
  --note-url "http://xhslink.com/o/xxx, https://www.xiaohongshu.com/explore/yyy" \
  --browser-mode chrome \
  --chrome-user-data-dir skills/xhs-scraper/chrome-profile/ \
  --notify-receive-id "<目标的chat_id或open_id>" \
  --notify-id-type "<目标的id类型>" \
  --feishu-app-id "$FEISHU_APP_ID" \
  --feishu-app-secret "$FEISHU_APP_SECRET"
```

> note 模式**不需要 `--note-count` 参数**。

### Step 2: 飞书同步（循环同步所有 CSV）

抓取输出 JSON 中的 `table_file_paths` 是 CSV 路径列表。**必须全部同步**。同步完成后**立即进入 Step 3**。

```bash
feishu_bitable_get_meta(url=XHS_BITABLE_URL)  # 获得 app_token, table_id

# 对每个 CSV 依次执行：
$PYTHON_PATH scripts/feishu_bitable.py sync \
  "<CSV路径>" "<app_token>" "<table_id>" --batch-size 10 \
  --notify-receive-id "<目标的chat_id或open_id>" --notify-id-type "<id类型>" \
  --csv-index 1 --csv-total 3 \
  --feishu-app-id "$FEISHU_APP_ID" \
  --feishu-app-secret "$FEISHU_APP_SECRET"
```

### Step 3: 回复用户（Agent 发送最终总结）

```
📊 小红书抓取任务全部完成

总目标数：{total_targets}
成功：{success_count} | 失败：{fail_count}
扫描笔记：{total_scanned} 条 | 点击笔记：{total_clicked} 条
命中笔记：{total_collected} 条 | 去重笔记：{total_dedup} 条
飞书同步：已同步 {csv_count} 个文件

📎 查看表格：{XHS_BITABLE_URL}
```

> **字段来源**：Step 1 脚本输出 JSON 的 `scrape.after_login_result` 中包含 `total_targets`, `success_count`, `fail_count`, `total_scanned`, `total_clicked`, `total_collected`, `total_dedup`, `table_file_paths` 等字段。

## 排障与结构
- 临时文件 / 历史文件 / CSV 在 `scripts/tmp/`。
- 登录态在 `chrome-profile/`。
