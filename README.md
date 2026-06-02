# Yingdao RPA Runner Skill

This repository contains a Codex/Claude-style skill for operating Yingdao RPA through Yingdao OpenAPI.

## Contents

- `outputs/yingdao-rpa-runner/`: the skill folder.
- `outputs/yingdao-rpa-runner-claude-code-install.md`: Claude Code installation and testing guide.

## Core CLI

Run commands from the skill directory:

```cmd
python scripts\yingdao_runner.py token
python scripts\yingdao_runner.py list-apps
python scripts\yingdao_runner.py search-apps --keyword 测试
python scripts\yingdao_runner.py list-robots
python scripts\yingdao_runner.py pick-robot
python scripts\yingdao_runner.py run-app --app-uuid <app_uuid> --auto-pick-robot
python scripts\yingdao_runner.py watch-job --job-uuid <job_uuid>
python scripts\yingdao_runner.py logs --job-uuid <job_uuid>
```

## Credentials

Set credentials in the terminal that runs the CLI or Claude Code:

```cmd
set YINGDAO_ACCESS_KEY_ID=your-access-key-id
set YINGDAO_ACCESS_KEY_SECRET=your-access-key-secret
```

For private-cloud deployments:

```cmd
set YINGDAO_BASE_URL=https://your-private-api-host
```

Do not commit credentials.
