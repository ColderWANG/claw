---
name: xhs-scraper
description: 小红书笔记数据抓取工作流。支持关键词/博主笔记抓取，自动同步飞书多维表格。可通过飞书、WebChat、CLI 或 Cron 触发。
---

# ⚠️ 重要提醒

**禁止使用 spawn/后台子代理执行此技能！**

此技能必须由 agent 直接执行 `conda run` 命令，**不得**通过 `spawn` 工具委托给子代理后台运行。

**消息发送规范**：
- 底层脚本会自动发送所有的状态、二维码、成功与失败以及最终总结通知。
- **Agent 本身禁止使用自然语言回复**发送任务状态、进度更新、成功/失败提示。

---

# 小红书抓取工作流

## 概述

本 skill 的数据抓取引擎 `data_scraper.py` 已高度自动化。它内置了：
- **目标队列**：支持接收逗号分隔的多个输入 URL / 关键词。
- **运行控制**：单次抓取最大 200 条、最大目标队列长度 10 个、任务间与笔记间增加拟人化随机停顿、连续 5 次失败熔断保护。
- **自动通知**：自动检测登录态并将二维码、成功/失败进度、运行总结通过 `notify.py` 直接发送给用户。
- **跨次去重**：自动排除历史上已经抓取过的笔记（标题一致）。

## 配置

执行前必须获取必要的变量信息：
- `CONDA_ENV_NAME` — Python conda 环境名
- `FEISHU_APP_ID` / `FEISHU_APP_SECRET` — 飞书应用凭证
- `XHS_BITABLE_URL` — 飞书多维表格 URL（如需同步）

### 获取飞书通知 ID（关键！）

必须告诉底层脚本，各种验证码和完成提醒应该发给谁。
Agent 从用户消息的 inbound context JSON 中提取 `chat_id` 和 `chat_type`：
- `chat_type == "group"` → `--notify-receive-id=chat_id`，`--notify-id-type=chat_id`
- `chat_type == "direct"` → `--notify-receive-id=sender_id`，`--notify-id-type=open_id`

> ⚠️ **注意**：上下文中的 `chat_id` 可能带有 `chat:` 前缀（如 `chat:oc_xxx`），传入脚本时**必须去掉 `chat:` 前缀**，只保留 `oc_` 开头的纯 ID。否则飞书 API 会报 `invalid receive_id` 错误。

## 工作流步骤（默认3个Step都要执行）

### Step 1: 执行抓取（核心调用）

Agent 只需要将所有提取出来的目标（主页链接或关键词）**用逗号连成一个字符串**，然后以普通命令执行脚本。

> 💡 **重要**：Agent 执行命令后，**不要去读任何日志**，也不用循环执行。在进程启动的那一刻，该任务已经交给了脚本。

```bash
# 例子：用户发了 3 个链接
conda run --no-capture-output -n "$CONDA_ENV_NAME" python scripts/data_scraper.py \
  --mode profile \
  --profile-url "url1, url2, url3" \
  --note-count [最小化用户要求, 不超过200] \
  --browser-mode chrome \
  --chrome-user-data-dir skills/xhs-scraper/chrome-profile/ \
  --notify-receive-id "<目标的chat_id或open_id>" \
  --notify-id-type "<目标的id类型>"
```
*（如果用户是关键词模式，就改为 `--mode keyword --keyword "xxx"`）*

**Agent 的工作在这一步进程结束后就已经完成了**。脚本会自动做以下事情：
1. 给用户发“🚀 开始抓取……”
2. 若失效则发“📱 请扫码登录”并等待。
3. 对队列依次抓取，随时播报“✅ [1/3] 完成”或“❌ [2/3] 失败”。
4. 全部结束后播报“📊 任务完成汇总…”。

### Step 2: 飞书同步
抓取脚本执行成功并生成 CSV 后，底层的摘要包含 `table_file_path`。你必须获取飞书中的 `app_token` 和 `table_id`，然后将刚才的 CSV 同步上去。

```bash
feishu_bitable_get_meta(url=XHS_BITABLE_URL)  # 用内置工具获得 app_token, table_id

conda run --no-capture-output -n "$CONDA_ENV_NAME" python scripts/feishu_bitable.py sync \
  "<CSV路径>" "<app_token>" "<table_id>" --batch-size 10
```

### Step 3: 回复用户
当飞书同步完成后，**必须通过 notify_user 或其他适当方式通知用户刚才的任务已经顺利同步到了他们提供的多维表格**，并且在消息中附带表格的 URL 链接（从 `XHS_BITABLE_URL` 中直接提取拼接，或将链接返回给用户方便他们点击）。

## 排障与结构
- 临时文件 / 历史文件 (`scraped_history.jsonl`) / CSV 在 `tmp/`。
- 登录态在 `chrome-profile/`。
