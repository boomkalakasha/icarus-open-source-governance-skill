---
name: icarus-open-source-governance
description: Use when a repository may be sanitized, open-sourced, branded, licensed, published, or prepared for GitHub community and release governance. Route clearly private/internal delivery work away from this Skill.
---

# Icarus 开源治理

把拟公开项目整理成可审查的候选。本技能提供工程治理、风险与证据核验；法律判断和公开授权由具权限的人员负责。

中文任务的标题、结论、步骤和状态使用中文；保留许可证、命令、路径、协议与机读字段原名。

## 1. 企业来源与公开前强安全阶段

涉及企业/客户来源、在职或离职期间代码、委托/合作开发、未知来源，或能扫描、远程执行、访问凭据/数据、绕过权限的双重用途能力时，先读[企业抽取与法律风险](references/enterprise-legal-risk.md)。改名、通用化、脱敏、重写、自己写过、添加 MIT/免责均不是公开权利证明；思想与具体表达分别核对，重写也不能消除原有保密义务。

- 来源与授权未清楚前，只在已授权私有环境分析、设计、测试候选；不得先把原项目上传外部 AI、公共仓库、公开 PR/Issue、Pages、日志或制品，再补法务。授权允许的私有工具可按原范围使用。
- **第一次公开、每次新增公开内容，以及公开范围/用途改变之前**，执行[最终强安全门禁](references/final-public-safety.md)。包括公开仓库创建、第一次 push、公开 PR、tag、Release、镜像/包/文档上传；公开 PR 的草稿仍属于公开内容。私有草稿 Release 也不能绕过对外上传授权。
- 企业来源要求权利/授权、法律与安全三个独立角色确认；任何未知、缺凭证、未检查范围或 P0/P1 未闭环均阻断公开。最终阶段补充早期授权审查，不能把所有保护延迟到发布末尾。
- 通用最终门禁不自动接管企业权限。受信密钥、审批渠道、组织授权与发布入口由项目所有者维护，操作者/Agent 不得自行建立“审批人”来放行。机器核验凭证完整性不等于法律免责。
- 为高风险企业抽取使用 `scripts/final_public_gate.py` 验证冻结导出目录、逐对象内容审查、私有凭证、可信 Gitleaks 与三方签名。文本也要人工审查商业秘密、客户上下文及组织身份；正则未命中不代表安全。缺工具、缺审查、摘要变化、未扫描或严重发现均保持阻断。
- 当前 CLI 仅支持无 Git 历史的导出目录；涉及历史/远端/LFS/镜像等，按参考补充原项证据。首次公开必须在私有环境完成检查，不能等公共 CI 暴露后再审查。技能不能自动控制所有发布通道。

## 2. 触发与边界

适用于拟公开的 GitHub 抽取、来源与隐私核查、开源文档、可选品牌、发布与社区文件。纯内部交付、Jenkins、客户分支与私有发布继续遵循原项目规则。

变更前记录事实、推断、未验证项、当前分支与未提交文件、完整拟公开范围以及已授权动作。创建仓库、推送、标签、发布、设置或个人资料变更，须有对应授权。

## 3. 基础流程

1. **确认来源与范围**：核对拟公开意图和权属、保密、第三方材料；未知项阻断公开，私有分析可按原授权继续。
2. **配置治理**：从 `.icarus-open-source.example.yml` 开始；品牌默认关闭，按项目需要选择，不强加个人归属。
3. **本地诊断**：用 `python scripts/validate.py` 检查本技能契约；用 `python scripts/audit_target.py --root <仓库> --policy .icarus-open-source.yml --history` 审查目标。当前树、历史、元数据、生成物、包分别举证；诊断排除目录必须列明，读取失败、二进制/编码与超限列清单并保持阻断。
4. **按产品首页和使用手册维护公开文档**：涉及用户文档时，编辑前读取[产品 README 规范、示例入口与验收](references/documentation-and-localization.md)，核对项目样板及所有者的系列标准。已有可公开访问的示例网页，优先链接原页面。每次提交检查实际差异影响的章节；发版前按最终候选实测快速体验、安装与产物，并核对版本、链接、升级和声明。用 `ponytail` 缩小修改范围，用 `humanizer-zh` 精简中文，保留读者完成任务所需的信息。在既有任务记录保留首次上手的实际结果与缺口；无文档影响时不改，已公开项目也按此维护。
5. **评测与固定来源打包**：在实际 Git 根目录运行 `python scripts/run_evals.py`。普通打包仅导出已跟踪的工作树预览；正式包用 `pwsh -NoProfile -File scripts/package.ps1 -Release`，要求干净固定提交并逐成员匹配 Git blob。忽略文件与未跟踪内容不进入包；安装目录不能冒充 Git 来源。预览不具备发布资格。
6. **最终强安全复核后再公开** — 按上述阶段核对权利、保密、许可、数据、跨境、双重用途、完整公开范围与独立审批，再核对当前动作授权。使用 reviewed PR、不可变 SemVer、CI/CodeQL 和独立发布核验；本地 PASS 不代表合法公开或生产部署。`audit_target.py` 的 PASS 仅为其诊断范围通过。

本技能自己的 Release 使用 `scripts/check_public_upload.py`：核对签名、完整审查、清单、源提交、两种档案成员和实际上传资产。发布工作流在取得上传令牌前检查，并在上传步骤中重查；受保护环境、信任根、审批人身份与令牌权限仍须仓库所有者独立配置。缺少这些配置时默认阻断。

## 4. 必要交付

交付简短证据台账：范围、配置、当前树/历史/包的结果、P0/P1、未扫描项清单、每项原证据链接或索引、本地与远端状态、恢复办法及下一动作。未解决的法律或权属保持阻断。明确区分契约回归、合成签名测试、真实工具执行、真实组织审批和公开发布。

## 5. 按需参考

- [Public-readiness workflow](references/public-readiness.md)
- [Privacy and provenance](references/privacy-and-provenance.md)
- [公开产品 README、双语模板与验收](references/documentation-and-localization.md)
- [发布文档同步与版本校验](references/release-documentation-sync.md)
- [Optional branding](references/branding.md)
- [Licensing boundaries](references/licensing.md)
- [GitHub delivery](references/github-delivery.md)
- [Evidence gates](references/evidence-gates.md)
- [企业抽取与法律风险](references/enterprise-legal-risk.md)
- [最终强安全门禁](references/final-public-safety.md)

- [通用方法提炼与原仓演进](references/reusable-method-extraction.md)：抽取方法或更名时读取；来源、授权和最终门禁仍按现有加强规则执行。
