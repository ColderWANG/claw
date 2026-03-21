# 冒烟测试用例：E2E 全链路验证

## 用例信息
- **用例名称**: profile 模式三步全链路冒烟
- **最后执行**: 2026-03-21 16:06
- **结果**: ✅ PASS

## 前置条件
- `.env` 中 `PYTHON_PATH`、`FEISHU_APP_ID`、`FEISHU_APP_SECRET`、`XHS_BITABLE_URL` 已配置
- 飞书用户 `open_id` 已知（可从 `~/.openclaw/logs/commands.log` 中获取）

## 测试步骤

### Step 1: 抓取
```bash
$PYTHON_PATH scripts/data_scraper.py \
  --mode profile \
  --profile-url "https://www.xiaohongshu.com/user/profile/6917117200000000370071ba, https://www.xiaohongshu.com/user/profile/64916f19000000001f007373, https://www.xiaohongshu.com/user/profile/61a98a480000000010009df1" \
  --note-count 4 \
  --min-likes 100 \
  --browser-mode chrome \
  --chrome-user-data-dir chrome-profile/ \
  --notify-receive-id "$OPEN_ID" --notify-id-type "open_id" \
  --feishu-app-id "$FEISHU_APP_ID" --feishu-app-secret "$FEISHU_APP_SECRET"
```

**验证点**:
- [ ] 输出 JSON 包含 `table_file_paths` (3 个 CSV)
- [ ] `total_collected` = 12 (每个主页 4 条)
- [ ] `success_count` = 3, `fail_count` = 0
- [ ] 飞书收到 "🚀 开始抓取任务" 通知（在登录检测之前）

### Step 2: 飞书同步（逐个 CSV）
```bash
# 对 table_file_paths 中每个 CSV 执行：
$PYTHON_PATH scripts/feishu_bitable.py sync \
  "<CSV路径>" "<app_token>" "<table_id>" --batch-size 10 \
  --notify-receive-id "$OPEN_ID" --notify-id-type "open_id" \
  --csv-index N --csv-total 3 \
  --feishu-app-id "$FEISHU_APP_ID" --feishu-app-secret "$FEISHU_APP_SECRET"
```

**验证点**:
- [ ] 每个 CSV 返回 `"success": true`
- [ ] `synced_count` 等于 CSV 中的行数
- [ ] 图片附件已上传并清理 (`清理附件图片: N 个`)
- [ ] 飞书收到 `📋 [N/3] CSV 同步完成` 通知

### Step 3: 最终总结
Agent 发送汇总消息（含统计数据和表格链接）。

## 执行记录 (2026-03-21)

| 指标 | 结果 |
|------|------|
| 目标数 | 3 个主页 |
| 总笔记数 | 12 条 (4×3) |
| CSV 文件数 | 3 |
| 同步记录 | 12/12 ✅ |
| 图片上传+清理 | 32+40+40 = 112 张 ✅ |
| 飞书通知 | 全部送达 ✅ |
| 耗时 | 约 7 分钟 |
