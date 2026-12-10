![BOOMKALAKASHA 水印](assets/brand/boomkalakasha/watermark-auto.svg)

# Icarus 开源治理

[English](README.md) · [技能说明](SKILL.md) · [配置示例](.icarus-open-source.example.yml) · [审计 Action](actions/audit-target/README.md) · [证据门禁](references/evidence-gates.md)

企业/客户来源、未知来源或高风险双重用途，先核对[法律风险与来源授权](references/enterprise-legal-risk.md)，在任何相关公开动作前执行[最终强安全阶段](references/final-public-safety.md)。普通扫描 PASS、MIT 与免责不是公开许可。签名检查器另需 `scripts/requirements-final-gate.txt` 中的依赖；既有核心诊断仍使用标准库。

> **先把风险说清楚，再把项目公开。**
>
> **Make the risks visible before making the project public.**

在把内部原型公开之前，使用这套 Skill 扫描可达历史、显式记录隐私与来源风险、对齐中英双语文档，并整理供人工审查的发布证据。

把隐私、来源、文档、许可证和发布证据串成一条可执行、可复核的路径，让内部仓库能够审慎走向开源，而不夸大已经验证的事实。

<!-- icarus-release-fact: dynamic -->
公开物料与状态请查看
[最新 GitHub Release](https://github.com/boomkalakasha/icarus-open-source-governance-skill/releases/latest)
和[完整发布记录](https://github.com/boomkalakasha/icarus-open-source-governance-skill/releases)。
未打标签的源码仍是候选；只有复核、标签、CI、资产与 Release 证据完整后，
才能作为公开版本。

核心审计只使用 Python 标准库和 PowerShell；第一次做契约与历史审查时，不需要安装项目专属依赖。成熟工具检查单独配置：本项目不会下载 Gitleaks 或 REUSE，也不接受策略文件提供的命令，并会如实报告它们是否缺失。

## 一眼看懂：它能帮你做什么

| 你的目标 | 这套 Skill 会帮你做什么 | 它支持的判断 |
| --- | --- | --- |
| 判断仓库能否安全公开 | 校验项目契约、隐私、许可证、品牌和发布输入 | 把可审查候选与不应贸然公开的“已就绪”说法分开 |
| 看清历史会暴露什么 | 扫描可达提交、元数据、生成物和打包内容 | 把来源或隐私的隐患变成可调查的问题清单 |
| 安全复用成熟安全与许可证检查 | 目标策略要求时调用固定的 Gitleaks 与 REUSE 适配器 | 得到脱敏的 `PASS` / `HOLD` / `HUMAN_REVIEW` 证据行，而不是自造扫描器的承诺 |
| 让公开文档更有分寸 | 保持中英导航对齐，品牌保持可选 | 文档易读，同时不把个人默认信息伪装成项目必选项 |
| 组装别人能复核的发布物 | 生成制品、manifest、校验和，并串起 CI/安全门禁 | 给人工审核者具体证据，而不只是一个绿色命令 |

常见场景包括：把内部原型整理成 GitHub 项目、交给客户或社区前检查仓库，
或帮助团队理解为什么源码、历史、元数据和发布物必须分开审查。这套 Skill
负责组织证据，不替你做法律、归属或生产决策。

## 60 秒路径

第一次审查按这个顺序走：

1. 复制配置示例，只替换能够举证的事实。
2. 运行目标仓库审计，同时校验契约并扫描当前文件和可达历史。
3. 逐条阅读发现，明确处理隐私、许可证、双语文档和品牌事项；不要把扫描通过
   当成自动批准。
4. 运行评测并打包候选，检查 `dist/manifest.json` 和 `SHA256SUMS.txt` 后，
   再申请 PR、tag 或 GitHub Release。

```powershell
Copy-Item .icarus-open-source.example.yml .icarus-open-source.yml
python scripts/audit_target.py --root . --policy .icarus-open-source.yml --history
python scripts/run_evals.py
pwsh -NoProfile -File scripts/package.ps1
```

这些命令只验证本地候选，不会创建仓库、推送分支、发布标签、修改 GitHub 设置，也不证明生产就绪。

示例策略把 Gitleaks 和 REUSE 设为 `required`。在执行可进入发布审查的审计前，需由本机或 CI Runner 先提供这两个工具；审计本身不会安装它们。必需工具缺失为 `HOLD`，可选工具缺失为 `HUMAN_REVIEW`；旧策略没有 `integrations` 段仍可兼容，并会显示 `NOT_CONFIGURED`，不能据此说外部工具已经执行。

扫描发现问题后先分类再改：当前树发现通常需要修改源码；可达历史发现可能需要删除内容、
评估历史重写，或记录明确例外；元数据发现需要复核 author/committer。处理决定后重新运行
相关扫描，并把人工复核记录和候选版本放在一起。

## 你会得到什么

**示意证据摘要——以下为已脱敏样例，不是本仓库的实际扫描结果：**

| 证据流 | 示例发现 | 门禁 |
| --- | --- | --- |
| 当前树 | 未发现配置中的私有主机模式 | `PASS` |
| 可达历史 | 发现一个疑似令牌值：`[REDACTED_SECRET]` | `P1 HOLD`，等待来源复核 |
| 双语文档 | 导航与动态发布事实标记一致 | `PASS` |
| 打包 | 由同一暂存树生成 manifest 与 SHA-256 | `LOCAL_PASS` |
| 公开宿主 | 标签、CI、资产与仓库设置 | `NOT_OBSERVED` |

示例结论：在历史发现被处理，或由有权限的复核人明确接受之前，
**暂停公开发布**。本地扫描全绿也不会自动升级公开宿主证据。

## 覆盖范围

- 为项目、许可证决策、隐私、品牌、Git、发布、证据门禁和可选成熟工具集成提供小型 `.icarus-open-source.yml` 契约。
- 把当前树、可达历史、提交元数据、包和生成物风险检查分为独立证据流。
- 提供中英双语公共文档与社区模板，并明确支持、安全和发布边界。
- 品牌是可选的：附带的 BOOMKALAKASHA 套件仅为示例配置，不是项目默认项，也不代表项目归属。
- 覆盖 GitHub Flow、Conventional Commits、不可变 SemVer、校验和、CI、CodeQL 和发布工作流；发布仍需审核与独立授权。
- 提供可复用的发布文档门禁，在打包前校验 tag/源码版本一致，并让 README 的发布事实保持动态。

## 配套项目

- [AI-first Vibe Coding Skill](https://github.com/boomkalakasha/ai-first-vibe-coding-skill)：适合 Agent 实现、独立复核完成后，把项目送入开源发布门禁。
- [Icarus AI Spring Scaffold](https://github.com/boomkalakasha/icarus-ai-spring-scaffold)：适合需要安全、可审查 Java 17 服务起点的新项目。

## 明确不承诺的内容

- 本 Skill 不是法律意见，不能判断版权、商标、雇佣成果、隐私或第三方许可证权利。
- 本地文件不能证明远端 GitHub 设置、CI 结果、发布资产或生产/切流状态。
- 它不授权破坏性历史改写、公开发布或任何个人 GitHub 资料修改。

## 配置项目

复制示例到候选仓库，只替换能够举证的事实。从 Governance 工具检出目录
执行时，用 `--root` 指向候选仓库；policy 路径必须位于目标仓库内：

```powershell
Copy-Item .icarus-open-source.example.yml .icarus-open-source.yml
python scripts/audit_target.py --root . --policy .icarus-open-source.yml --history
```

`python scripts/validate.py` 的职责不同：它只自检 Governance 工具包本身，
不会把任意目标仓库误当成 Governance 源码包。

可选的 `target` 段用于自定义必备文件和中英文 README 路径。1.0.x 已有策略
不增加该段也继续有效，并采用 `.icarus-open-source.example.yml` 所示的默认值。

`integrations` 只接受 `gitleaks` 和 `reuse`，每项取值为 `disabled`、`optional` 或 `required`。策略文件不能提供可执行路径、shell 片段或任意参数。`required` 遇到工具缺失、超时或非零退出时失败关闭；`optional` 保留同样的证据，但把决定交给 `HUMAN_REVIEW`。许可证配置只是维护者输入，不是法律批准；因此 `review-required` 也会产生 `HUMAN_REVIEW`。

`brand.mode` 默认是 `none`。只有项目所有者明确选择可替换的品牌配置时，才使用 `subtle` 或 `full`；详见[品牌说明](references/branding.md)。

## 本地证据与打包

`scripts/audit_target.py --root <仓库> --policy .icarus-open-source.yml --history`
是面向用户的目标审计入口：它检查目标文档，并复用风险扫描器检查当前树、可达提交
和 author/committer 元数据。输出只包含位置和规则，不回显匹配到的凭据值。
`scan_public_risks.py` 仍可用于更聚焦的底层扫描。
每个工具行会保留 `NOT_CONFIGURED`、`PASS`、`HOLD` 或 `HUMAN_REVIEW`，不会回显工具原始输出、匹配到的秘密或临时报告路径。

`scripts/package.ps1` 只暂存一次源树，再在 `dist/` 生成 `.skill`、`.zip`、`manifest.json` 和 `SHA256SUMS.txt`。manifest 会标明源树为 `clean` 或 `dirty`；只有干净的确切标签包才能进入发布审查。公开前仍须基于确切已审核标签重新核验发布资产。

Release workflow 会拒绝复用同 tag 的既有 Release 或草稿，只创建一个新草稿并核验
完整预期资产集合。是否公开该草稿仍由维护者另行决定。

`VERSION` 声明本地包版本；该版本是否已经公开发布仍以 GitHub Release 为准，未打 tag 的候选不等于公开发布。

## 参考与支持

- [公开就绪流程](references/public-readiness.md)
- [隐私与来源](references/privacy-and-provenance.md)
- [文档与本地化](references/documentation-and-localization.md)
- [GitHub 交付](references/github-delivery.md)
- [发布文档同步](references/release-documentation-sync.md)
- [贡献](CONTRIBUTING.md) · [安全](SECURITY.md) · [支持](SUPPORT.md) · [变更记录](CHANGELOG.md) · [许可证](LICENSE)

GitHub 行为以官方 [社区健康文件](https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/creating-a-default-community-health-file)、[Release](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases) 和 [CodeQL](https://docs.github.com/en/code-security/code-scanning/automatically-scanning-your-code-for-vulnerabilities-and-errors/about-code-scanning-with-codeql) 文档为准。

## 最终门禁与本地候选 1.2.0

最终强安全阶段要求全对象内容审查、三方独立审批和摘要固定的真实 Gitleaks，普通 CI 与诊断 PASS 不批准公开。读取、编码、大小与二进制缺口逐项显示 HOLD。正式包仅导出干净固定提交，上传前校验全部档案成员与实际资产；预览包不具备发布资格。

发布工作流在受保护环境中安装固定版本扫描器；本地诊断不会安装工具。组织信任根、环境审批、令牌及首次公开前的私有审查仍需所有者配置，当前候选没有操作远端。详见[最终强安全阶段](references/final-public-safety.md)。

通用方法提炼、既有所有者复用和原仓更名核验见[方法抽取参考](references/reusable-method-extraction.md)。该参考不替代企业来源审查、最终签名门禁或实际公开授权。
