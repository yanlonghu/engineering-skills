---
name: tokenspeed-memory-saver
description: 开发或评审 TokenSpeed 显存释放、暂停残留归因、原图恢复与多 rank 迁移协议。
---

# TokenSpeed Memory Saver 开发与回归

把一次显存迁移看成两份各自可验证的承诺。设备端要兑现每种资源的释放与恢复策略；控制端要在相应协议规定的参与者完成之后才能对外回复。先核对待测提交、后端、协议版本、参与拓扑与本次修改的资源，再选择相应专项。

| 修改点 | 读哪份专项 | 审查时要回答什么 |
|---|---|---|
| allocator、托管池、图、权重更新或前缀失效 | [显存释放与原图恢复](references/memory-and-graph.md) | 哪些物理页能让出，谁恢复内容，原图与缓存是否还能使用？ |
| 回收率、清缓存、通信缓冲或暂停残留 | [逐卡测量与残留归因](references/residual-memory.md) | 本底怎样扣，实际多释放多少，哪些仍有引用，哪些尚未归属？ |
| release/resume、排空、取消、重试、局部失败或 ACK | [多 rank 控制协议回归](references/rank-transitions.md) | 哪些 rank 参加，哪个时点允许回复，取消或半途失败之后会发生什么？ |
| 资源变更会改变可服务时机，或控制操作会提前暴露资源 | 联合检查设备与控制协议 | 对同一迁移串起设备完成、全域确认、入口回执和首笔恢复后的请求。 |

按职责选择修复位置。独立库负责分配、备份、丢弃和映射；TokenSpeed 负责权重及 KV 的业务有效性、调度和多 rank 提交；传输后端管理其连接与内存注册。先定位哪一层违反了承诺，再决定改哪一层。

提交结果时为每个受影响的场景记下策略、触发操作、逐 rank 证据、入口结果和可否继续服务。历史 v2/v3 与 A2/A3 行为是设计参照，开始新项目或新版本时重新核对协议选择与运行栈。[历史集成 PR](https://github.com/lightseekorg/tokenspeed/pull/3667) · [同时期的使用指南](https://github.com/lightseekorg/tokenspeed/blob/382da44551446d208bd634ab7408ba3bdfb2a044/docs/serving/ascend-memory-saver.md)
