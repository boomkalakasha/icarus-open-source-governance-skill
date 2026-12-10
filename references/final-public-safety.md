# 最终强安全阶段：凭证、候选与公开动作绑定

## 1. 何时必须阻断

早期来源核验与最终阶段配合：企业/客户来源、未知来源或高风险双重用途不得等到最后才检查授权。未解决的权属、保密、第三方许可、数据、跨境、滥用或安全 P0/P1 均阻断**相关公开动作**；私有分析、合成测试与合法授权范围内的候选准备可继续。没有证据不是“无风险”，超时也不是同意。

公开行为包括仓库名称/描述、第一次 push、公开草稿 PR/Issue/讨论、tag、源码包、Release、Pages、截图、日志、镜像、模型和数据。稿件标为草稿不意味着私有。草稿 Release 的可见性与对外上传授权另核对，不能用来暂存未授权材料。

## 2. 最终验收项

1. **权利与授权**：按文件/组件清单核对来源、权利人、发表/分发/改作/转授权、合同与 NDA。企业授权明确范围、候选、许可证、主体、渠道及有权限的代表；负责人、作者与权利人不是天然同一人。
2. **全部公开范围**：目录与包所有成员；拟推送分支/tag/可达历史；提交作者/消息；LFS、子模块；Release、CI日志、Issue/PR、Pages；镜像层、模型/数据、图片元数据、源映射等。逐项“已审查”或“本次不公开＋理由＋依据”，不能仅给合计绿灯。
3. **法律与滥用**：企业保密、许可义务、数据/跨境、必要出口分类、法域、实际危险功能、默认限制与响应。法律结论由具权限人员记录，签名或 scanner 都不能代替实质判断。
4. **技术与负向证据**：项目适用的成熟扫描/许可证工具与实际失败场景。工具缺失、无法解析、遗漏对象或超限显示清单并阻断/逐项专业复核；严重发现不能靠签字豁免。现有诊断扫描的 PASS 不等于此阶段通过。
5. **冻结和独立审查**：冻结源码与全部待上传产物，保留 SHA-256 和逐文件清单。企业/高风险场景权利、法律、安全各由独立审查人完成；发起人不能自批。确认审批人组织权限、原项内容和有效期，不让 Agent 自行设置受信者、代签或追认。
6. **紧邻动作复核**：就在已授权的公开动作前复核；更改文件、产物、凭证、目的地、许可证、审批策略/签名或用途则旧批准失效，重新审查。复用无关候选的 PASS、只看成功退出码、直接绕过脚本都不允许。

## 3. 可运行的严格凭证校验

`scripts/final_public_gate.py` 是独立的最终检查器，诊断脚本仍可轻量使用。依赖公开库 `cryptography` 做 Ed25519 验签；不自造密码学、不执行凭证中的命令，也不读取私钥。依赖缺失、输入错误、签名不可信均返回非零。

```text
python -m pip install -r <技能目录>/scripts/requirements-final-gate.txt
python <技能目录>/scripts/final_public_gate.py --root <冻结公开导出目录> --inventory
python <技能目录>/scripts/final_public_gate.py --root <冻结公开导出目录> --packet <私有审批目录>/packet.json --trust <受保护策略目录>/trust.json --action public-push --destination https://github.com/owner/repository
```

第一条清单命令的 `INVENTORY_ONLY` 仅建立身份，不批准公开。检查成功为 `EVIDENCE_GATE_PASS`，只证明可信钥匙确认的凭证、候选与检查一致；实际动作仍须用户/组织授权，也不证明已发布或法律安全。结果是私有过程记录，禁止自动上传审批原件、公钥身份映射或组织信息。

### 3.1 输入契约

私有 `packet.json` 包含 `payload` 和 `approvals`。不在公开导出目录放审批材料。

使用[默认阻断的审批模板](../templates/final-public-approval.example.json)和[空受信策略模板](../templates/final-trust.example.json)准备私有输入。模板不能直接通过；不要填造授权、改变信任根或使用测试密钥让它变绿。

| 字段 | 内容 |
| --- | --- |
| `payload.format` | `icarus-final-public-gate-v2`；v1 凭证必须重新审查与签名 |
| `candidate` | 清单命令的整个 candidate：format、files（path、sha256、bytes）、sha256 |
| `trustSha256` | 对受信策略按下述规范 JSON 序列化后的 SHA-256 |
| `operation` | action 与 destination，必须与当前 CLI 动作及目的地完全一致 |
| `origin` / `jurisdictions` / `initiator` | enterprise/personal/mixed；相关法域非空列表；发起人ID |
| `issuedAt` / `expiresAt` | 带时区的 ISO 时间，最长48小时；组织可缩短 |
| `evidence` | 私有原件列表，每项 id、path（相对 packet 目录）、sha256；不得越出私有目录 |
| `enterpriseAuthorization` | 企业/混合来源的授权凭证ID列表，必须非空 |
| `provenance` | 每项 paths（覆盖所有导出文件）、source、owner、evidence（ID列表） |
| `decisions` | 七项：ownership、confidentiality、third-party-license、privacy-data、cross-border-export、dual-use-abuse、security-response；每项 status（cleared/not-applicable）、rationale、evidence。企业 ownership 不能不适用 |
| `coverage` | 六项：git-history、host-metadata、lfs-submodules、containers-models-data、build-ci-logs、release-assets；status（reviewed/not-exposed）、rationale、evidence |
| `nonTextReviews` | 无法自动识别内容逐项 location、sha256、rationale、evidence；没有则空列表 |
| `contentReviews` | 所有对象的逐项内容审查，含顶层文件、档案本体与每个成员；location、sha256、rationale、evidence。原项须说明保密、客户背景、标识与嵌入信息的实质审查 |
| `releaseMetadata` | 本技能 Release 的 tag、title 与冻结 notes（path、sha256、bytes），与实际调用完全一致 |
| `uploadAssets` | 本技能 Release 所有实际上传资产的 path、sha256、bytes，必须与固定导出中的完整上传集合相等；通用动作另核对其实际公开载体 |
| `approvals` | 每项 reviewer、role（rights/legal/security）、signature（Base64）；三个人、三个不同受信公钥，不能是 initiator |

私有受信 `trust.json` 包含 `format`、`reviewers`（ID→`roles` 列表、`publicKey` Base64 32字节Ed25519公钥）、`forbiddenPatterns`（组织自有敏感模式）以及 `tools.gitleaks`（实际可执行文件的 `sha256` 与 `version`）。它由有权限的独立管理者通过受保护渠道配置，不允许操作者或候选代码提供/替换信任根。密钥背后的组织身份和授权需事先核验，密码学无法证明任意签名者有代表企业的权限。

签名消息是 `{format, reviewer, role, payload}` 的 UTF-8 JSON：键排序、`ensure_ascii=False`、无空白分隔 `(',', ':')`、拒绝 NaN。策略摘要用相同规范。审查人通过各自受保护的签名工具签署全部 payload；Agent 不获取真实私钥、不代签。合成单元测试的密钥和“授权”只用于反例，不能迁移到真实项目。

### 3.2 当前自动覆盖与诚实限制

- 清单不按 Git ignore 跳过文件；无法遍历/读取即失败；检测链接/特殊文件；文本覆盖 UTF-8、带BOM UTF-16、JSON转义与重复键；ZIP/skill/JAR/WAR在内存逐成员检查，不解包/运行内容。路径归一后重复、目录项携带数据、加密、链接、超限/深嵌套均阻断，并检查成员名称的敏感模式。
- ZIP 自动覆盖严格限定连续、无注释/额外字段的 ZIP32（stored/deflate，UTF-8或标准文件名）。前缀、尾部、评论、额外区域、压缩流剩余字节、数据描述符与 ZIP64 等未支持形式均阻断；TAR/GZIP/RAR/7z 等其他压缩格式也阻断，不能以“二进制已复核”豁免。需要时改用完整支持该格式的独立工具并重新准备可复核候选。受信公钥按真实32字节去重并要求规范 Base64，同一公钥的编码别名不能充当多个审查人。
- 单文件8MB、总扫描64MB、5000项、最多3层压缩；超限必须换能完整处理的工具或缩小并重新审查候选，不能静默 PASS。其他二进制/编码逐项凭证复核并由三方签名确认，机器没有理解其内容。
- **此CLI只支持无 `.git` 的冻结公开导出目录**，不读取历史/远端平台，不自动验证法律结论、SBOM、许可证兼容、专利、威胁模型或所有秘密。用新导出目录不自动证明旧历史已经安全或企业授权已取得。
- 待公开的新历史、已有公共历史、远端内容、LFS/子模块、外部镜像/数据/日志需别的适用工具和人工完成，原项结果与范围录入 `coverage` 并被同一审批签名覆盖。本次未公开可以记录 not-exposed，但不能把需要公开的范围谎报为不公开。
- 必须用当前冻结目录与所有拟上传产物共同建清单。通用 `final_public_gate.py` 不证明成员来自 Git；本技能 Release 另用 `check_public_upload.py` 逐成员校对固定提交、清单、档案与上传集。预览包、源提交变化、额外或缺失资产均阻断。
- Gitleaks 对实际导出运行，要求组织受保护策略中的二进制摘要与版本；工具不存在、不支持参数、非零、超时、版本/二进制变化均阻断。适配器强制默认规则与空忽略表、忽略内嵌放行注释、清除 GITLEAKS_* 环境影响；开启解码与压缩包扫描。不能用“有签名的 PASS 描述”替代实际执行。正则与成熟工具仍可能漏检语义秘密，逐对象人工内容审查始终必须。
- 诊断扫描器的排除目录与未扫描清单见输出。普通 CI 的 `ci_diagnostic.py` 只检查诊断软件的回归表现；二进制等缺口仍显示 HOLD，不升级为公开许可。正式入口独立关闭这些缺口。未知压缩格式、严重发现与扫描资源超限不能靠内容审查豁免。
- 运行在隔离、可信主机并冻结写入；开始/结束同时复核候选、审批包、受信策略与原件的摘要及路径，复核检查结束时有效期；上传器还绑定两次检查之间的控制材料，验证真实 Git 根与非空完整来源集合。这些措施可发现一般并发改动，不能抵抗控制主机的攻击者。发布入口应由组织保护，执行过程中不得写候选。本地安装不会修改 GitHub 设置，源码中的工作流变更也不等于远端保护已经启用。

### 3.3 本技能 Release 的上传前入口

1. 从干净的实际 Git 根目录用 `scripts/package.ps1 -Release` 构建，只包含白名单内的提交 blob。归档固定时间戳；同一构建环境测试可重复，跨平台或运行时字节不承诺相同，须在与 Runner 一致的获批私有环境预构建。清单记录逐成员字节与 Git blob。普通打包是预览，未跟踪新文件须先经过审核提交才能进入正式包。
2. 在私有环境预构建并审查与 CI 相同的准确字节；冻结目录仅放 `.skill`、版本 ZIP、`SHA256SUMS.txt` 、`manifest.json` 与经审查的 `release-notes.md`。审批 `candidate`、逐对象清单和 `uploadAssets`；任何构建差异都应重新审批，禁止为消除差异篡改摘要。
3. 由所有者独立配置 `public-release` 受保护环境、独立审批人、工作流/分支保护和发布身份。环境秘密为 `ICARUS_FINAL_TRUST_JSON`、`ICARUS_PRIVATE_APPROVAL_BUNDLE`（packet 加相对路径→Base64 evidenceFiles）及限定仓库的 `ICARUS_RELEASE_TOKEN`。仅在组织允许该私有审批材料存入此平台时使用；敏感合同/客户原文继续留在获批的私有系统，不得为运行工作流而外传。大证据包使用获批私有审查端，不硬塞平台秘密。
4. 工作流默认只读，固定官方 Gitleaks 下载版本与发行档案校验和；受信策略再校验该 Runner 平台的实际二进制摘要。Linux 与 Windows 二进制摘要不同，应分别由所有者核准；不能由工作流自动写信任策略。测试验证版本为 8.30.1，版本升级须重审。
5. 在取得发布令牌前调用下列命令；同一上传步骤再次检查后，仅把这三项上传给 `gh`。任一步缺失/失败即不上传。新建 Release 的标题、标签与说明逐项绑定 `releaseMetadata`（tag、title、notes 的 path/sha256/bytes），并纳入 `host-metadata` 审查。工作流使用冻结说明文件，禁止在公开动作中自动生成未审查说明。

```text
python scripts/check_public_upload.py --root <冻结上传目录> --source-root <固定提交仓库> --packet <私有目录>/packet.json --trust <独立受保护目录>/trust.json --destination https://github.com/owner/repository/releases/tag/v1.2.0 --asset icarus-open-source-governance-1.2.0.zip --asset icarus-open-source-governance.skill --asset SHA256SUMS.txt
```

`UPLOAD_GATE_PASS` 是本入口的字节与凭证核验结果。它不执行上传、不建立组织审批、不保证零泄漏；真实发布依赖保护配置与人员实质审查。初次企业项目公开须在私有系统检查**拟推送历史与元数据、所有输出通道及实际载体**，公开 GitHub 上的 release 工作流只能保护之后的资产入口，不能收回第一次 push 已暴露的材料。直接 Git/API/网站上传等旁路由组织权限阻断，技能指令不能技术强制接管这些通道。

## 4. 失败与事件处置

返回非零即停止相关公开动作。逐项列发现、未扫描项、缺权利人、缺原件、下一步和责任；保持私有，不输出秘密值。真实秘密先联系具权限持有人撤销/轮换；保留证据后由所有者决定移除历史/资产及通知范围。删除仓库、闭源或改免责不会自动收回既有副本，也不自动解决已经发生的泄漏/许可/责任。未经授权不重写历史、不删远端、不公开指控或发通知。
