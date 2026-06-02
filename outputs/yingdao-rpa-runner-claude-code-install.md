# Yingdao RPA Runner Skill 安装与测试说明

## 交付目录

Skill 文件夹在：

```text
C:\Users\admin\Documents\Codex\2026-05-30\https-www-yingdao-com-yddoc-rpa\outputs\yingdao-rpa-runner
```

把整个 `yingdao-rpa-runner` 文件夹复制到 Claude Code 可识别的 skills 目录中。

项目级安装路径是当前项目下的 `.claude\skills`，例如你在 `E:\cladueProject\test` 启动 Claude Code，则应放到：

```text
E:\cladueProject\test\.claude\skills\yingdao-rpa-runner
```

不是：

```text
E:\cladueProject\test\skills\yingdao-rpa-runner
```

若你的 Claude Code 使用默认用户级目录，也可以放到类似：

```text
C:\Users\<你的用户名>\.claude\skills\yingdao-rpa-runner
```

如果你的 Claude Code 配置了其他 skills 目录，以 Claude Code 当前配置为准。

复制完成后，重新启动 Claude Code。若 `.claude\skills` 是本次新建的目录，Claude Code 通常需要重启后才会发现新的 skill。

## 环境变量

在运行 Claude Code 的同一个终端会话里设置影刀 OpenAPI 密钥：

```cmd
set YINGDAO_ACCESS_KEY_ID=你的accessKeyId
set YINGDAO_ACCESS_KEY_SECRET=你的accessKeySecret
```

如果是影刀专有云，再设置：

```cmd
set YINGDAO_BASE_URL=你的专有云API地址
```

公有云不需要设置 `YINGDAO_BASE_URL`，默认是：

```text
https://api.yingdao.com
```

不要把密钥发给 Claude/Codex 聊天窗口。只在本机终端设置环境变量。

## CLI 快速验收

进入 skill 目录。项目级安装时示例：

```cmd
cd /d E:\cladueProject\test\.claude\skills\yingdao-rpa-runner
```

验证鉴权：

```cmd
python scripts\yingdao_runner.py token
```

查询应用：

```cmd
python scripts\yingdao_runner.py list-apps
python scripts\yingdao_runner.py search-apps --keyword 测试
```

查询机器人并自动选择空闲机器人：

```cmd
python scripts\yingdao_runner.py list-robots
python scripts\yingdao_runner.py pick-robot
```

启动应用：

```cmd
python scripts\yingdao_runner.py run-app --app-uuid <app_uuid> --auto-pick-robot
```

观察运行结果：

```cmd
python scripts\yingdao_runner.py watch-job --job-uuid <job_uuid> --poll-interval 10 --timeout 600
```

查看日志：

```cmd
python scripts\yingdao_runner.py logs --job-uuid <job_uuid>
```

## 推荐 Claude Code 测试提示词

安装后，可以在 Claude Code 里这样测试：

```text
使用 yingdao-rpa-runner skill，帮我查询影刀应用列表。
```

```text
使用 yingdao-rpa-runner skill，帮我查找名称包含“测试”的影刀应用。
```

```text
使用 yingdao-rpa-runner skill，帮我列出当前影刀机器人，并选择一个空闲机器人。
```

```text
使用 yingdao-rpa-runner skill，帮我执行影刀应用 <应用名或app_uuid>，自动选择空闲机器人，启动后返回 job_uuid。
```

```text
使用 yingdao-rpa-runner skill，帮我观察 job_uuid 为 <job_uuid> 的影刀运行结果，完成后告诉我成功还是失败。
```

## 推荐飞书/OpenClaw 调用流程

不要让用户手动输入 CLI。飞书/OpenClaw 应按下面的后台流程调用：

1. 用户说“帮我执行某应用”。
2. 系统用 `search-apps` 根据应用名查 `app_uuid`。
3. 系统用 `pick-robot` 或 `run-app --auto-pick-robot` 选择空闲机器人。
4. 系统用 `run-app` 启动应用，拿到 `job_uuid`。
5. 系统立即回复用户“已启动”。
6. 后台保存 `job_uuid`、应用名、用户、会话 ID、启动时间。
7. 后台周期性调用 `inspect-job` 或 `watch-job`。
8. 完成后主动通知用户。
9. 失败时调用 `logs` 获取日志；如果日志不可用，就使用 `inspect-job` 返回的 `remark`。

## 已验证能力

- `list-apps` / `search-apps`: 查询企业应用。
- `list-robots`: 查询机器人账号和状态。
- `pick-robot`: 自动选择 `idle` 空闲机器人。
- `run-app`: 启动影刀应用并返回 `job_uuid`。
- `inspect-job`: 查询单次运行状态。
- `watch-job`: 观察已有运行直到完成/失败/取消/超时。
- `logs`: 查询运行日志。
