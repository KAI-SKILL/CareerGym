# 上传GitHub与如实用于简历 / GitHub portfolio

先完成delivery清单和export。以下在**导出的**`github_projects/shift-allocation-pg`执行，避免把整个CareerGym、其他练习或运行身份上传。首次使用GitHub CLI需自己安装并登录；`gh auth status`只有账户状态，没有授权时完成GitHub自己的登录流程，不把令牌发到聊天或命令历史。

PowerShell从练习目录：`Set-Location ..\..\github_projects\shift-allocation-pg`；Bash：`cd ../../github_projects/shift-allocation-pg`。检查文件后：

```text
git init
git branch -M main
git status --short
git add .
git diff --cached --stat
git diff --cached --check
git diff --cached
```

逐项检查暂存内容：应该有SQL、代码、文档、CI和个人贡献；不应有runtime、evidence、.venv、token、真实口令。`.github/workflows/ci.yml`中的`local_ephemeral_ci_only`是该临时CI service公开可知的教学口令，只在该job容器使用，绝不能复用到本机或其他服务。生产秘密不能照这个方式写。

确认具体暂存内容后：

```text
git commit -m "Add attributed PostgreSQL allocation portfolio baseline"
gh auth status
gh api user --jq .login
gh repo create shift-allocation-pg --public --source . --remote origin --push
```

此命令会创建**公开**仓库。若已有同名仓库，先核对归属与URL，不覆盖、不force push；使用你选择的新仓库名，或明确绑定自己的既有远端后普通push。暂不想公开则把`--public`改`--private`，简历演示时再决定可见性。此文档不是上传成功凭证。

```text
git remote -v
git rev-parse HEAD
gh run list --limit 5
```

打开实际仓库和Actions运行，检查job是否真的执行并通过。CI是Ubuntu+PostgreSQL17 service，不是Windows service matrix。失败时看具体步骤并修复；不要增加continue-on-error、跳过PG或改成SQLite使徽章变绿。把实际URL/commit/CI结果填入MY_CONTRIBUTIONS.md。源代码有改动时需重新本机验证并提交。

## 简历表述按证据选择

只完成复现时：

> Reproduced and evaluated an AI-assisted PostgreSQL/FastAPI allocation service, verifying atomic event receipts, object-level authorization, persistent HTTP behavior and concurrent capacity constraints with synthetic data.

完成自己的独立调岗后，替换括号为实际内容：

> Extended an attributed FastAPI/PostgreSQL baseline with [my implemented atomic transfer feature]; designed [actual migration and version contract] and verified [actual race/rollback scenarios] through real HTTP and SQL tests.

面试演示顺序：业务合同 → 一次失败例子 → 修复的事务/锁 → 真实证据 → 你自己的diff → 尚未解决的限制。不可声称生产用户数、企业实习/任职、吞吐量提升百分比、上线稳定性、自己从零独立写完整基线，除非另有真实可核查依据。
