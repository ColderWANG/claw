#!/bin/bash
# 小七内容工厂 - Cron 任务配置脚本
# 用途：一键配置每日复盘和爆款监控定时任务
# 最后更新：2026-03-16

set -e

# ============ 配置区（请修改以下变量）============

# 鹏哥的小红书账号链接（用于每日复盘）
MY_ACCOUNT_URL="请替换为你的账号链接"

# 类目关键词（用于爆款监控，逗号分隔）
KEYWORDS="枕头，颈椎，护颈，黑豆，养发"

# 飞书群 ID（通知接收者）
NOTIFY_CHAT_ID="oc_d9147df77c7be71bad9040475b026d18"

# Conda 环境名
CONDA_ENV="claw"

# 脚本目录
SCRIPT_DIR="/Users/whope/.openclaw/workspace/skills/xhs-scraper"

# ============ 以下代码无需修改 ============

echo "👽 小七内容工厂 - Cron 配置向导"
echo "================================"
echo ""

# 检查配置
if [[ "$MY_ACCOUNT_URL" == "请替换为你的账号链接" ]]; then
    echo "❌ 错误：请先修改脚本中的 MY_ACCOUNT_URL 变量"
    exit 1
fi

# 确认配置
echo "📋 当前配置："
echo "   账号链接：$MY_ACCOUNT_URL"
echo "   关键词：$KEYWORDS"
echo "   通知群：$NOTIFY_CHAT_ID"
echo "   Conda 环境：$CONDA_ENV"
echo "   脚本目录：$SCRIPT_DIR"
echo ""
read -p "确认配置无误？(y/n) " -n 1 -r
echo ""
if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    echo "❌ 已取消"
    exit 1
fi

# 备份现有 crontab
echo "📦 备份现有 crontab..."
crontab -l > "$HOME/crontab_backup_$(date +%Y%m%d_%H%M%S).txt" 2>/dev/null || true

# 创建临时文件
TEMP_CRON=$(mktemp)

# 读取现有 crontab
crontab -l > "$TEMP_CRON" 2>/dev/null || true

# 移除旧的七小 Cron 任务（如果存在）
grep -v "xhs-scraper.*data_scraper.py" "$TEMP_CRON" > "${TEMP_CRON}.clean" 2>/dev/null || true
mv "${TEMP_CRON}.clean" "$TEMP_CRON"

# 添加新任务
cat >> "$TEMP_CRON" << EOF

# ============ 小七内容工厂定时任务 ============

# 每日复盘 - 每天 23:30 执行
30 23 * * * cd $SCRIPT_DIR && conda run -n $CONDA_ENV python scripts/data_scraper.py --mode profile --profile-url "$MY_ACCOUNT_URL" --note-count 20 --notify-receive-id $NOTIFY_CHAT_ID --notify-id-type chat_id >> logs/daily_review.log 2>&1

# 爆款监控 - 每天早上 9:00 执行
0 9 * * * cd $SCRIPT_DIR && conda run -n $CONDA_ENV python scripts/data_scraper.py --mode keyword --keyword "$KEYWORDS" --note-count 50 --min-likes 1000 --notify-receive-id $NOTIFY_CHAT_ID --notify-id-type chat_id >> logs/bestseller_monitor.log 2>&1

EOF

# 安装新 crontab
echo "📅 安装 Cron 任务..."
crontab "$TEMP_CRON"

# 清理临时文件
rm -f "$TEMP_CRON"

# 验证
echo ""
echo "✅ Cron 任务配置完成！"
echo ""
echo "📋 已配置任务："
echo "   1. 每日复盘 - 每天 23:30"
echo "   2. 爆款监控 - 每天 9:00"
echo ""
echo "📝 查看已配置任务：crontab -l"
echo "📝 查看日志：tail -f $SCRIPT_DIR/logs/daily_review.log"
echo ""
echo "✨ 鹏哥，小七会准时推送报告到飞书群！"
