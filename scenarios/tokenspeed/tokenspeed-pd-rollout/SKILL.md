---
name: tokenspeed-pd-rollout
description: 验证 TokenSpeed Prefill 与 Decode 分离服务或 RL rollout 的端到端结果，适用于 Mooncake KV 传输、长上下文请求、模型产物及业务评分的链路核对。
---

# 验收 TokenSpeed PD 与 RL rollout

先确认要求到哪一层：P/D 连接、一次真实推理请求，或带评分的 RL 任务。锁定实际 checkpoint、tokenizer、输入、生成参数和停止条件。记录 Prefill 与 Decode 的角色及拓扑。

- 用请求 ID 或 bootstrap room 将客户端请求、P 端构建的 KV 页、传输完成、D 端接收、输出与 HTTP 响应串起来。对长上下文分别记录实际输入和输出 token 数，检查截断与缓存命中。
- 若发生跨暂停的 KV 传输，先保留首笔字节校验。按该版本的传输协议核对在途请求、注销、重新注册和恢复后第二笔不同内容的校验。图池释放、原图重放与多 rank 显存 ACK 属于 Memory Saver 的专项验收。
- 若验收到 RL 评分，将模型可见题面、模型原始输出、实际提交给评分器的产物、评分器版本和正式 reward 对齐。同一份产物可单独重评，定位生成与评分两个阶段的差异。

交付按请求关联的阶段表，写明实际到达的最后阶段、各角色状态和最终结果。单 Decode 生成只能支持本地计算结论。一个真实历史样例中，HTTP 与 KV 均成功，模型提交物通过 5/6 项，按该题的全通过规则 reward 为 0。
