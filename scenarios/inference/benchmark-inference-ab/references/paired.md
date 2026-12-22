# 对照同一轮流式请求

适用条件是固定输入、确定性生成和同一种客户端时钟。每轮、每个负载档分别运行。先从压测清单核对两边实际发出的请求，防止同一条在两侧都漏记。核实请求内容、并发、到达间隔、预热与停止条件。随机生成、跨客户端时钟未对齐、只记录服务端开销时另选口径。

在技能目录运行 `python3 scripts/paired.py base.json candidate.json`。每个文件是一个非空 JSON 数组，可乱序。下面是合成数据，第一段为基线，第二段为候选。

```json
[
  {"id":"a","status":"ok","input_tokens":64,"output_tokens":5,"output_id":"seq1","first_tokens":2,"send_ms":0,"first_ms":10,"last_ms":40,"done_ms":50},
  {"id":"b","status":"ok","input_tokens":32,"output_tokens":1,"output_id":"seq2","first_tokens":1,"send_ms":5,"first_ms":25,"last_ms":25,"done_ms":30}
]
```

```json
[
  {"id":"b","status":"ok","input_tokens":32,"output_tokens":1,"output_id":"seq2","first_tokens":1,"send_ms":5,"first_ms":27,"last_ms":27,"done_ms":30},
  {"id":"a","status":"ok","input_tokens":64,"output_tokens":5,"output_id":"seq1","first_tokens":1,"send_ms":0,"first_ms":12,"last_ms":36,"done_ms":40}
]
```

- `id` 对应输入样本及重复序号。`output_id` 由实际输出 token 序列生成，例如对相同编码的 ID 数组计算摘要。不要用请求 ID、成功标志或期望答案代替。脚本只判断已提供的标识是否相同。
- 计时单位为毫秒。依次记录发出、收到首个含 token 的块、收到最后一个含 token 的块和请求完成。忽略空块和纯元数据块。`first_tokens` 是首块中的实际 token 数。
- 失败、取消、截短的记录仍需保留 `id` 和 `status`，分别用 `failed`、`cancelled`、`truncated`。退出码 1 表示配对不完整，列出异常 ID，仅展示可配对的时延，不报整批吞吐。退出码 2 表示输入无效。退出码 0 只确认给定的记录配对完整。

## 怎么读结果

表中的变化统一用候选减基线。时延按请求取平均。每项同时报告参与计算的配对数。任一侧首块含全部输出时，这一对不计 TPOT。没有配对观测时只返回 `n=0`。

| 指标 | 基线 | 候选 | 解读 |
|---|---:|---:|---|
| 平均 TTFT | 15 ms | 17 ms | 两对请求的首块都晚了 2 ms |
| 平均 TPOT | 10 ms | 6 ms | 只有 a 可比较，分别为 30 / 3 和 24 / 4 |
| 输出吞吐 | 120 token/s | 150 token/s | 6 个输出 token，首个发出到最后完成从 50 ms 缩短到 40 ms |

这个例子里吞吐增加 25%，首块却变慢。汇报时把两项并列。若用户关心尾延迟，保留逐请求分布并单独核对样本规模，不能用这里的均值替代。
