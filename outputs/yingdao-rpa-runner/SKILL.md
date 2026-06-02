---
name: yingdao-rpa-runner
description: Query, run, monitor, and troubleshoot Yingdao RPA applications through Yingdao OpenAPI. Use when Codex needs to help an RPA developer or operator list published Yingdao apps, search apps by name, start an app/job, inspect job status, or fetch execution logs for Feishu/OpenClaw-style operations.
---

# Yingdao RPA Runner

Use this skill to operate Yingdao RPA applications through Yingdao OpenAPI. Prefer the bundled CLI for deterministic API calls, token handling, paging, and future run/log workflows.

## Quick Start

Set credentials in the shell before calling the CLI:

```powershell
$env:YINGDAO_ACCESS_KEY_ID="your-access-key-id"
$env:YINGDAO_ACCESS_KEY_SECRET="your-access-key-secret"
$env:YINGDAO_BASE_URL="https://api.yingdao.com"
```

Run the first-stage commands:

```powershell
python scripts/yingdao_runner.py token
python scripts/yingdao_runner.py list-apps
python scripts/yingdao_runner.py search-apps --keyword 发票
python scripts/yingdao_runner.py list-robots
python scripts/yingdao_runner.py list-robot-groups
python scripts/yingdao_runner.py pick-robot
python scripts/yingdao_runner.py run-app --app-uuid <app-uuid> --auto-pick-robot
python scripts/yingdao_runner.py watch-job --job-uuid <job-uuid>
python scripts/yingdao_runner.py inspect-job --job-uuid <job-uuid>
python scripts/yingdao_runner.py logs --job-uuid <job-uuid>
```

Use `--json` when the result will be consumed by another program.

## Workflow

1. For “有哪些应用”, “查询应用”, or “找某个应用”, run `list-apps` or `search-apps`.
2. For “有哪些机器人”, “用哪个机器人执行”, or account-name errors, run `list-robots` or `list-robot-groups`.
3. For “执行应用”, use `run-app` and immediately return the `jobUuid`; do not wait synchronously in chat for long RPA runs.
4. Store the `jobUuid` outside the CLI when integrating with Feishu/OpenClaw, then use `watch-job` in a background worker to notify the user after completion.
5. For “刚才跑完了吗” or “查执行结果”, use `inspect-job` for a one-time status check.
6. For “为什么失败” or “查看日志”, use `logs` and summarize the exception rather than dumping raw logs.

## Current CLI Commands

- `token`: Request and validate an access token.
- `list-apps`: Query published apps visible to the current OpenAPI credentials.
- `search-apps --keyword <text>`: Query apps by keyword and print matching candidates.
- `list-robots`: Query robot accounts. Use `account_name` as `run-app --account-name`.
- `list-robot-groups`: Query robot groups. Use `group_uuid` as `run-app --robot-client-group-uuid`.
- `pick-robot`: Pick one `idle` robot account. Use `--preferred-account` to require a specific robot account and verify it is idle.
- `run-app --app-uuid <uuid>`: Start an app and print `jobUuid`. This value comes from the app-list API response field `appId`; the start API calls the same value `robotUuid`.
- `run-app --app <exact name>`: Resolve an exact app name, start it, and print `jobUuid`; fail when the name is ambiguous.
- `watch-job --job-uuid <uuid>`: Poll an existing run until success, failure, cancellation, or timeout; fetch logs on failure, cancellation, or timeout.
- `inspect-job --job-uuid <uuid>`: Query one run and print both Yingdao's raw status and a normalized status.
- `logs --job-uuid <uuid>`: Query run logs. Use `--search-key` to filter logs by keyword and `--json` when raw fields are needed.
- `run-app-and-wait`: Convenience command for CLI testing and short jobs only. Do not use it as the default Feishu chat flow for long-running RPA.

For app execution, prefer `--auto-pick-robot` when the user did not specify a robot. This only selects robots with status `idle`; it does not queue onto `running` or `offline` robots. Pass `--account-name <robot account>` or `--robot-client-group-uuid <group uuid>` when the target environment requires a specific robot. Use `--params params.json` to pass Yingdao parameter JSON.

## Configuration

The CLI reads these environment variables:

- `YINGDAO_ACCESS_KEY_ID`: Required.
- `YINGDAO_ACCESS_KEY_SECRET`: Required.
- `YINGDAO_BASE_URL`: Optional, defaults to `https://api.yingdao.com`. Set this for private-cloud deployments.

Never ask the user to paste secrets into chat. Ask them to set environment variables locally.

## References

- Read `references/api-map.md` for the first-stage endpoint map and request conventions.
- Read `references/testing.md` when guiding a user through local validation.
