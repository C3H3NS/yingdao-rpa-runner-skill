# Local Testing

Use PowerShell from the skill directory.

## 1. Set credentials

```powershell
$env:YINGDAO_ACCESS_KEY_ID="your-access-key-id"
$env:YINGDAO_ACCESS_KEY_SECRET="your-access-key-secret"
```

For private-cloud deployments:

```powershell
$env:YINGDAO_BASE_URL="https://your-private-cloud-api-host"
```

## 2. Validate auth

```powershell
python scripts/yingdao_runner.py token
```

Expected result: the command prints success and the token expiry without printing the full token.

## 3. Query applications

```powershell
python scripts/yingdao_runner.py list-apps
python scripts/yingdao_runner.py search-apps --keyword 测试
```

Expected result: rows with app name and `app_uuid`. This `app_uuid` comes from Yingdao's `appId` field and is passed to the start-app API as `robotUuid`. If no apps appear, confirm that the OpenAPI key belongs to the correct Yingdao enterprise and has permission to view the applications.

`list-apps` and `search-apps` query all pages by default. To inspect a single page during troubleshooting:

```powershell
python scripts/yingdao_runner.py list-apps --page-no 1
python scripts/yingdao_runner.py list-apps --page-no 2
```

## 4. Start a low-risk app

Optionally list available robots first:

```powershell
python scripts/yingdao_runner.py list-robots
python scripts/yingdao_runner.py list-robot-groups
python scripts/yingdao_runner.py pick-robot
```

Use an app UUID copied from `list-apps`:

```powershell
python scripts/yingdao_runner.py run-app --app-uuid "<app-uuid>"
```

Or let the CLI pick an idle robot:

```powershell
python scripts/yingdao_runner.py run-app --app-uuid "<app-uuid>" --auto-pick-robot
python scripts/yingdao_runner.py run-app --app-uuid "<app-uuid>" --auto-pick-robot --preferred-robot "robot1@jiniu"
```

If your Yingdao environment requires a specific robot account or group:

```powershell
python scripts/yingdao_runner.py run-app --app-uuid "<app-uuid>" --account-name "<robot-account>"
python scripts/yingdao_runner.py run-app --app-uuid "<app-uuid>" --robot-client-group-uuid "<group-uuid>"
```

Expected result: `Start app OK` and a `job_uuid`. Use a low-risk test app until status polling and logs are implemented.

## 5. Inspect a run

Use the `job_uuid` returned by `run-app`:

```powershell
python scripts/yingdao_runner.py inspect-job --job-uuid "<job-uuid>"
```

Expected result: raw Yingdao status fields plus `normalized_status`.

## 6. Query run logs

Use the `job_uuid` returned by `run-app`:

```powershell
python scripts/yingdao_runner.py logs --job-uuid "<job-uuid>"
python scripts/yingdao_runner.py logs --job-uuid "<job-uuid>" --search-key 异常
```

Expected result: recent log rows. Use `--json` if the plain output does not show message text clearly; then inspect the raw log field names.

## 7. Watch an existing run

Use this for long-running RPA jobs after `run-app` returns a `job_uuid`:

```powershell
python scripts/yingdao_runner.py watch-job --job-uuid "<job-uuid>" --poll-interval 60 --timeout 7200
```

Expected result: one final status summary. On failure, cancellation, or timeout, the CLI tries to fetch recent logs. If Yingdao returns a no-log error such as a run that never entered execution, use the status `remark` as the failure reason.

## 8. Run and wait for short CLI tests

Use a short, low-risk app:

```powershell
python scripts/yingdao_runner.py run-app-and-wait --app-uuid "<app-uuid>" --account-name "<robot-account>" --poll-interval 5 --timeout 300
```

Expected result: one final status summary. This command is convenient for manual tests, but chat integrations should prefer `run-app` plus `watch-job`.
