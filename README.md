# 工程开发 Skills

这组 skill 来自 TokenSpeed、Ascend Memory Saver、昇腾推理算子和推理服务的开发记录。按要解决的问题分成通用工程方法和特定应用场景。**显存释放与原图恢复**、**多 rank 控制协议回归**共同归在 **TokenSpeed Memory Saver 开发**之下。

## 通用工程方法

| Skill | 什么时候用 | 要拿到的结果 |
|---|---|---|
| [多 Agent 精简协作](general/agent-coordination/SKILL.md) | 多个 Agent 跨窗口分工、并行验证或交接共享资源 | 明确任务归属，按需传递上下文和工具结果，保留关键证据与待决事项 |
| [逐条处理 PR 评审](general/resolve-pr-review/SKILL.md) | 拿到一组 review comments，需要决定修改或解释现有设计 | 原评语、当前代码、处理决定及对应回归 |
| [用对照实验定位运行时故障](general/isolate-runtime-failure/SKILL.md) | 多层都在报错，几个可能原因尚未区分 | 首错、最小复现、正反对照及因果结论 |
| [核验实机运行记录](general/verify-hardware-run/SKILL.md) | 需要判定远端 worker 实际运行了哪个构建、验证到哪一层 | 加载来源、运行入口、输出与退出结果 |

## 特定应用场景

按当前改动选择专项。昇腾算子与通信调优依赖设备上的实际执行路径，TokenSpeed 专项还依赖相应的组件与业务语义。

| 场景 | Skill | 最重要的判断 |
|---|---|---|
| 推理性能 | [推理服务性能 A/B](scenarios/inference/benchmark-inference-ab/SKILL.md) | 开关是否生效，在相同负载下正确性、TTFT、TPOT 和吞吐如何变化？ |
| 推测解码 | [KDA 跨界性能诊断与优化](scenarios/inference/optimize-kda-boundaries/SKILL.md) | 验证窗口跨界后，实际接收了几行？耗时落在验证、状态提交还是下一步读出？ |
| 跨工程训推一致性 | [用户指定工程的训推数值对照](scenarios/inference/train-inference-parity/SKILL.md) | 两端在同一输入和初态上，哪个算子、状态或目标 token 首次超差？ |
| 异构计算 | [移植加速器功能](scenarios/accelerators/port-accelerator-feature/SKILL.md) | 目标平台是否兑现原功能的资源所有权、生命周期和完成条件？ |
| 昇腾算子开发 | [推理算子与跨卡通信优化](scenarios/accelerators/ascend-npu-operator-optimization/SKILL.md) | 哪段算子或通信推迟了下一步？改动能否保持状态正确，并降低真实请求的时延？ |
| 昇腾算子仿真 | [NPU 指令流水采集与复核](scenarios/accelerators/ascend-npu-pipeline-capture/SKILL.md) | 同一 Block 的 Cube 和两路 AIV 怎样交叠搬运与计算？等待卡在哪个旗标或屏障？ |
| 原生包交付 | [抽取独立原生库](scenarios/native-packaging/extract-native-backend/SKILL.md) | 从实际分发包安装后，独立调用、框架集成和错误传播是否成立？ |
| TokenSpeed Memory Saver 开发 | [显存与多 rank 迁移](scenarios/tokenspeed/tokenspeed-memory-saver/SKILL.md) | 每类显存如何恢复，哪些参与者完成后才能对外回执？ |
| TS Plugin NPU 算子 | [TokenSpeed 插件训推一致性](scenarios/tokenspeed/ts-plugin-npu-train-inference-parity/SKILL.md) | TS 实际加载、命中了哪个 NPU 算子？训练端参考与该路径的输出和状态是否对齐？ |
| TokenSpeed PD 与 RL | [端到端 rollout 验收](scenarios/tokenspeed/tokenspeed-pd-rollout/SKILL.md) | 同一请求从 Prefill、KV 传输到 Decode、产物和评分走到了哪一层？ |

## Memory Saver 的两个专项

- [显存释放与原图恢复](scenarios/tokenspeed/tokenspeed-memory-saver/references/memory-and-graph.md)处理设备资源。观察 HBM、虚拟地址、图身份、实际 replay、权重及 KV 内容和缓存命中。
- [多 rank 控制协议回归](scenarios/tokenspeed/tokenspeed-memory-saver/references/rank-transitions.md)处理迁移时序。观察 drain、取消、局部失败、全员完成确认以及入口 ACK。

一次变更可能同时影响两项。例如单 rank 已完成 remap 时，另一个 rank 仍在恢复，设备与控制两层的证据合在一起才能判断何时可以恢复服务。只改本地 allocator 的独立用例，可以单独使用第一项。

## 使用

每个含 `SKILL.md` 的目录都是一个独立的 skill，目录中的相对链接可以随目录一起复制。使用有权限的账号克隆本仓库，在 Codex 个人技能目录中放入所需 skill 的完整目录。例如在仓库根目录安装 Memory Saver skill，可运行以下命令。目标目录已存在时，先检查已有版本。

```sh
skill_dir="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$skill_dir"
if [ ! -e "$skill_dir/tokenspeed-memory-saver" ]; then
  cp -R scenarios/tokenspeed/tokenspeed-memory-saver "$skill_dir/"
fi
```

安装后可在新对话中直接调用，例如“用 `$tokenspeed-memory-saver` 审查这次取消逻辑。延迟非入口 rank，检查旧请求是否还会触碰设备，以及入口何时回复。”

验证训推一致性时，跨工程任务可用 `$train-inference-parity` 并填写[工程链接与目录配置](scenarios/inference/train-inference-parity/assets/run-config.yaml)。要验证 TS Plugin 实际加载的昇腾算子，可用 `$ts-plugin-npu-train-inference-parity` 并指定训练参考入口、插件入口和算子 ref。

机器、模型、软件版本、协议和基线提交按每次任务填写。历史设计出处见 [TokenSpeed Memory Saver 集成评审](https://github.com/lightseekorg/tokenspeed/pull/3667)和[独立库](https://github.com/yanlonghu/torch_npu_memory_saver)。
