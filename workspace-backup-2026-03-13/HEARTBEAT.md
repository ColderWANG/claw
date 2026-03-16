# HEARTBEAT.md

# Keep this file empty (or with only comments) to skip heartbeat API calls.

# Add tasks below when you want the agent to check something periodically.

## 记忆维护（每周一次）

读取 `memory/heartbeat-state.json`，检查 `lastMemoryMaintenance` 字段。
如果距今 >= 7 天：
1. 读最近 7 天的 `memory/YYYY-MM-DD.md` 日志
2. 提炼有价值的信息到对应文件（projects.md / lessons.md）
3. 压缩已完成一次性任务的日志为一行结论
4. 删除过期信息
5. 更新 `heartbeat-state.json` 的 `lastMemoryMaintenance` 为今天

## 待办事项每日提醒（每天 09:00）

读取 `memory/heartbeat-state.json`，检查 `lastTodoReminder` 字段。
如果今天尚未提醒（与当前日期不同）：
1. 读取 `memory/todos.md` 查看未完成的工作
2. 如果有未完成的任务，在群里发送提醒消息
3. 更新 `heartbeat-state.json` 的 `lastTodoReminder` 为今天