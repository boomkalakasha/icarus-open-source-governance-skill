# Privacy and provenance

Public safety starts with an inventory, not a deletion spree. List source repository/commit, author, rights holder, customer or internal relationship, intended public use, and evidence for every code module, document, template, image, font, generated artifact, and dependency.

Scan the current tree, reachable history, author/committer names and emails, commit messages, branches/tags in scope, generated packages, image metadata, and release assets independently. A current-tree deletion cannot erase an already exposed secret; rotate/revoke a real secret through its owner before deciding how to handle history.

Treat unresolved company ownership, copied text, customer material, personal data, internal hosts, private package registries, or unlicensed images as `BLOCKED`. Do not turn a scanner exclusion into an approval. This is an engineering checklist, not legal advice; use an authorized legal/privacy decision-maker for rights questions.

企业材料通用化须同时核对[企业法律风险](enterprise-legal-risk.md)及[最终强安全阶段](final-public-safety.md)。来源台账与原项许可应保持私有；报告只引用获授权的脱敏索引。既有扫描器存在编码/超限与非文本覆盖限制，不能把它的 PASS 当作未扫描范围安全。最终检查逐项记录未扫描对象并要求对应复核，任何超限或已命中风险阻断公开。

通用方法提炼、既有所有者复用和原仓更名核验见[方法抽取参考](reusable-method-extraction.md)。该参考不替代企业来源审查、最终签名门禁或实际公开授权。
