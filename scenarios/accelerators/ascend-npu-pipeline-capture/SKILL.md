---
name: ascend-npu-pipeline-capture
description: 采集、解析和绘制昇腾 NPU 算子的 CAModel 仿真指令流水与真机阶段时间线。适用于 msprof op simulator、单 Block 的 Cube/AIV 配对、MTE 与计算重叠、MIX 核间等待、UB 预取覆盖或 MoE 跨卡通信排查。
---

# 昇腾 NPU 算子流水采集

先核对目标 kernel、源码与实际加载的库、SoC/CANN、shape、上下文位置、并行拓扑、Graph 和预热。已有同入口、同配置的导出时先复用。采集前确认可用设备和进程归属。命令中的脚本路径相对本 Skill 目录，原始数据和新输出放在任务目录。

## 按问题选取证据

| 要回答的问题 | 采集或解析入口 |
|---|---|
| 哪条指令在哪个时刻搬运、计算或等待？ | 先看[官方指令仿真](references/capture.md#官方指令仿真)。用目标提交的单算子入口运行 `msprof op simulator`，保留原生 JSON、BIN、日志和实际模拟范围。 |
| 仿真一直没有返回，哪些核仍在推进？ | 用 [inspect_mix_progress.py](scripts/inspect_mix_progress.py) 对同一目录采两次快照。按[停滞排查](references/capture.md#仿真停滞排查)匹配发令与完成，结合缓冲刷盘和核间通知定位。 |
| 哪组最后到达屏障？预取后为什么只有部分 head 出错？ | 有全核 dump 时按[屏障与数据路径](references/capture.md#核对数据路径)核对 PC、代次和时钟。出现位差时按[预取覆盖排查](references/capture.md#排查预取覆盖)检查 UB 地址和库函数临时区。 |
| 真机里哪些阶段重叠，时间怎样导出？ | 先[导出 profiler 数据](references/capture.md#最快路径)，核对流、调用与 HCCL。需要更细的阶段时使用[设备打点](references/capture.md#软件时间戳)和[时间线转换](references/capture.md#快速转成-trace-viewer)。 |
| MoE 在等远端就绪还是在搬数据？ | 用真实参与组和同轮请求，按[单步对照](references/capture.md#moe-单步对照)和[Dispatch 分解](references/capture.md#moe-dispatch-的重叠)核对 SHMEM、HCCL 和前序负载。 |

## 复核和交付

1. **检查完整性。** 确认命中目标调用、设备同步返回、导出非空且覆盖末次写回。有全核 dump 时核对实际发射组的每个子核是否正常结束。超时或缺尾的结果标明部分采集，保留最后 PC 和已覆盖范围。
2. **画同一次调用。** 按本次 MIX launch 验证编号。910C 的 1:2 示例选同一 rank 上的 Cube `b` 和 AIV `2b`、`2b+1`。AIC 展开 Scalar、MTE2、MTE1、Cube/MMAD、Fixpipe，每个 AIV 展开 Vector、MTE2、MTE3。等待贴到对应计算泳道并注明依赖，GM 标地址空间，SHMEM 标实际发起核及通信泳道。区间重叠时按并集统计。
3. **标清时间来源。** 单 Block 仿真窗、真机指令区间、含完成栅栏的诊断窗口和无插桩整算子计时分别标注。发令点只标瞬时事件，PMU 只支持相应累计指标。用本地 GM 模拟 peer 就绪时，结论限于本地交接。实际跨卡等待用真机多 rank 对照。
4. **交付可核验材料。** 返回原始文件和时间线、命令、版本与二进制哈希、时钟换算、选取的 Block 和窗口、与参考输出或状态的差分及尚未验证的范围。把本次记录写入任务报告。需要对照既有问题时查阅 [KDA、DSA、MoE 历史案例](references/verified-cases.md)。
