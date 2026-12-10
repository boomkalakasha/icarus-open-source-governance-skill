# Evidence gates

| Gate | Required evidence | Status when unavailable |
| --- | --- | --- |
| Local | validator, scanner, project build/tests, docs, package, checksums | `NOT_RUN` or `FAIL` |
| Package | staged manifest, archive contents, checksum verification, generated risk scan | `NOT_RUN` or `FAIL` |
| Public host | PR, CI/CodeQL, settings, exact tag, release assets, public download | `DOCUMENTED_ONLY` until inspected |
| Production | deployment, configuration, data, operational and cutover acceptance | separate from OSS release |

`LOCAL_CANDIDATE_PASS` means only the declared local gates passed. `PUBLIC_RELEASE_PASS` needs observed remote evidence. `PRODUCTION_READY` cannot be inferred from either. Any unresolved P0/P1 privacy, ownership, security, or package finding keeps public release `BLOCKED`.

企业/客户来源、未知来源或高风险双重用途还须在第一次及每次新增公开前执行[最终强安全阶段](final-public-safety.md)。普通审计 PASS、配置里的 approved 与本表技术检查不构成法律/公开授权。强阶段结果必须绑定实际候选、私有原项、独立审查和当前公开动作；未解决项阻断公开，允许继续获授权的私有准备。

通用方法提炼、既有所有者复用和原仓更名核验见[方法抽取参考](reusable-method-extraction.md)。该参考不替代企业来源审查、最终签名门禁或实际公开授权。
