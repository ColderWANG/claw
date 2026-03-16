# 🚀 小七内容工厂 - 5 分钟快速启动

**最后更新**: 2026-03-16  
**适用**: 鹏哥首次使用

---

## ⚡ 5 分钟配置流程

### 第 1 分钟：修改 Cron 配置脚本

打开文件：
```bash
open /Users/whope/.openclaw/workspace/skills/xhs-scraper/scripts/setup_cron.sh
```

修改以下变量：
```bash
# 鹏哥的小红书账号链接（用于每日复盘）
MY_ACCOUNT_URL="https://www.xiaohongshu.com/user/profile/你的 ID"

# 类目关键词（用于爆款监控，逗号分隔）
KEYWORDS="枕头，颈椎，护颈，黑豆，养发"  # 改成你的类目
```

保存关闭。

---

### 第 2 分钟：运行配置脚本

```bash
cd /Users/whope/.openclaw/workspace/skills/xhs-scraper/scripts
chmod +x setup_cron.sh
./setup_cron.sh
```

按提示确认配置 → 完成！

---

### 第 3 分钟：验证 Cron 任务

```bash
crontab -l
```

应该看到：
```
# 每日复盘 - 每天 23:30 执行
30 23 * * * cd /Users/whope/.openclaw/workspace/skills/xhs-scraper && ...

# 爆款监控 - 每天早上 9:00 执行
0 9 * * * cd /Users/whope/.openclaw/workspace/skills/xhs-scraper && ...
```

---

### 第 4 分钟：创建飞书模板

打开飞书多维表格：
https://vcnda9rt7nj9.feishu.cn/base/SaFFbdMBZaEZoBsZriIc9GLvnUf?table=tblZ3tKWebv84T3q

创建以下表格（如还没有）：
- **竞品分析表**
- **每日复盘表**
- **选题规划表**

---

### 第 5 分钟：测试手动抓取

在群里发消息给小七：
```
@小七 抓取这个博主，10 篇，点赞>100
https://www.xiaohongshu.com/user/profile/XXXXX
```

小七会自动执行并同步到飞书！

---

## 📋 配置完成后会发生什么

### 每天早上 9:00
```
🔔 飞书群收到消息：
📊 爆款监控报告 - 2026-03-17

【昨日爆款 TOP10】
1. 《标题》 - 点赞 5000+
2. 《标题》 - 点赞 3000+
...

【选题建议】
S 级：001、002、003（建议优先写）
```

### 每天晚上 23:30
```
🔔 飞书群收到消息：
📊 每日复盘报告 - 2026-03-17

【数据对比】
昨日笔记：3 篇 | 总点赞：1200 | 环比 +15%

【爆款 TOP3】
1. 《标题》 - 点赞 800
...

【明日重点】
🎯 14:00 发布新笔记（测试午休流量）
```

---

## 🆘 常见问题

### Q1: Cron 任务没执行？
```bash
# 检查 Cron 服务
sudo systemctl status cron  # Linux
sudo crontab -l  # macOS

# 查看日志
tail -f /Users/whope/.openclaw/workspace/skills/xhs-scraper/logs/daily_review.log
```

### Q2: 飞书没收到通知？
- 检查 `.env` 文件中的 `FEISHU_APP_ID` 和 `FEISHU_APP_SECRET`
- 检查 `NOTIFY_CHAT_ID` 是否正确

### Q3: 抓取失败？
- 检查 Chrome 登录态：`chrome-profile/` 文件夹
- 重新扫码登录：运行一次手动抓取

---

## 📞 指令速查

| 指令 | 说明 | 示例 |
|------|------|------|
| `/采集` | 抓取笔记 | `@小七 抓取 https://xxx,https://yyy` |
| `/竞品分析` | 竞品报告 | `@小七 分析这个竞品 https://xxx` |
| 自动任务 | 无需指令 | 每天 9:00/23:30 自动推送 |

---

## 🎯 下一步优化

配置完成后，可以考虑：
1. **违禁词扫描** - 发布前自动检查
2. **自动撰写笔记** - 基于选题生成文案
3. **聚光平台抓取** - 获取官方数据
4. **封面视觉分析** - 5 维封面拆解

---

**核心原则**:
> 先跑起来，再优化。
> 工具的上限，取决于使用者的逻辑底座。

✨ 鹏哥，配置完成告诉小七，小七帮你验证！👽
