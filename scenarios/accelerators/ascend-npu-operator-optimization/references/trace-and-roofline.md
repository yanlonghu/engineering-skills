# 采集与理论耗时

## 导出和拆分

- 使用环境支持的 Torch-NPU profiler 或 msprof。用真实执行器 forward 或 token step 划窗，记录实际 input lengths、rank、Graph replay。先用短请求冒烟。分窗口保存各 rank 的原始数据与脚本。按工具版本、采集级别和通信选项检查可用导出，例如 `trace_view.json`、`kernel_details.csv`、`op_statistic.csv`、`communication.json` 和可用的 `communication_matrix.json`。
- MoE 的空闲 DP rank 也可能执行 idle forward 参与 EP 通信。若空闲与活跃 forward 是不同入口，两处都加采样，使用同一个触发标记。每个 rank 记录自己的活动行、采样起止和 replay 数；关联通信时再取共同窗口。
- 设备任务按算子名、核型、输入 shape 和 dtype 分桶；若同名是多次阶段发射，用 stream、关联 ID 和先后顺序恢复。保留跨 rank 共用的一组 collective 序号。128K 场景检查 profiler 开始前 KV 的确已累积到目标上下文，避免把某个 8K Prefill chunk 当完整 128K。实际全局活跃行与空 rank 也要记录。
- 对 MoE，把 router/本地布局、交换前到达、集体通信、专家计算、回收和 combine 分开。匹配 HCCL group、轮次、参与 rank，再看 payload、Wait/Transit/Idle。AICPU 调度跨度和 HCCL 通信跨度可以重叠，不做两次累计。字段为零而链路有流量时将其标为证据不足。
- 对 DSA，先拆投影与页写入、Indexer/TopK、重排或页物化、Sparse Attention、输出/LSE，再用单独 Graph 对核名有歧义的阶段补证。小核隔离可能减少 L2 竞争和依赖，隔离中位数不相加推算真实 forward。
- `Duration(us)` 和 `aicore_time(us)` / `aiv_time(us)` 只比较同一批有效样本。核内理想时间假定所有 block 可同时开始且执行时间相等。MIX 有两侧时可用较大值作核内量级，只有一侧时明确标注。PMU 不代表整机理论峰值。若同一组存在理想值高于任务时间，保留原记录并检查口径。 [CANN 8.5 核任务字段](https://www.hiascend.com/doc_center/source/en/CANNCommunityEdition/850/devaids/profiling/atlasprofiling_16_0067.html) [华为 HCCL 导出字段](https://www.hiascend.com/doc_center/source/en/mindstudio/830/TITools/Profiling/atlasprofiling_16_0027.html)

## 计算与解释

- 算术和访存资源可重叠时，用 `T_floor = max(F / P_peak, B / BW_peak)`。按真实 BF16/FP16/FP32/HF32 或其他精度和物理/逻辑卡口径，区分 AIC、AIV 和存储层。用实际发生的 GM/HBM 字节评估 Roofline，避免把逻辑 tensor 容量或整机规格直接代入子设备。矩阵乘 `F = 2MNK`，专家 GEMM 用有效行对各专家求和；按实际执行维度列出 padding 开销。 [CANN 8.5 Roofline 方法](https://www.hiascend.com/doc_center/source/en/CANNCommunityEdition/850/opdevg/Ascendcopdevg/atlas_ascendc_10_00059.html)
- 单做复制可用同卡、同执行模式的 NPU event 测读写带宽。读和写都计入字节，注明规模和连续性。`逻辑字节数 / 实测拷贝带宽` 给出量级。离散页、小 tensor、缓存重用和重复 GM 读会改变结果。工作量、峰值和采样来源都要能复现。
- 优先级以临界路径上的累计可省时间为准。若同一核已接近匹配的参照，往往要减少工作量、核启动、数据移动或同步次数。若相差很大，按计算/访存等待、核占用、布局、并行度和负载分布拆因。没有全量临界路径时，把结论作为待验证的风险排序。

## 用时间窗选择融合边界

- 根据依赖图画出 Cube、Vector、DMA、通信和完成信号的泳道。对同一资源取真实数据指令的区间并集，将窗口拆成参考吞吐耗时、数据指令执行期差额、数据指令未覆盖时间。再把未覆盖时间分配给搬运、等待和控制，相交区间只分配一次。每轮先取参与 rank 的最大耗时，再对多轮取中位和尾部。
- 对比分离与融合的完整输入到输出窗口，并核对外部数据流。量清能删掉哪段中间张量的 HBM 写和读、每个 peer 还需传多少、是否额外常驻权重。布局预排和权重预加载分别记录启动成本和稳态收益。计算单元执行期吞吐高但窗口覆盖低时，先找供数、跨核 flag 或完成握手。
- 将仿真指令泳道、实卡 PMU 首发与无 profiler 的稳态 Event 分开。仿真若预设 peer ready 或通信结果，只用于解释片上流水。要估实网收益，补同轮真机的通信时间和后继算子起点。
- 融合时核对生产者与消费者的依赖。能提前发布状态 ready 时，让后续计算与不相关的 norm 或写回重叠。重排通信与 GEMM、消掉 BF16 临时张量前，核对所有舍入点、累加顺序和对外可见状态的原始字节。迁移 TP8 Prefill 的融合方案至 W1 Decode 时，按 W1 真机 shape 重新采集输入就绪、数据搬运和消费完成的区间。

## 跨卡落后与 profiler 范围

同名 HCCL 操作可能同时出现在 EP 全组和多个子组。使用通信组、层内槽位与校正后的 Graph replay 作为配对键。先确认各 rank 的时间戳可对齐并记录校时依据，再计算一轮内最早与最晚到达之差、最慢 rank 时长和结束时间差。若结束接近而开始分散，往前检查最晚 rank 的算子和请求状态位置。靠近 CP 边界的活跃 rank 用量明显偏高时，分段采样并标注阶段，完整无 profiler 的 TPOT 单独报告。

A/B 的活跃请求可能落到不同 rank。用每个 rank 的采集回执确认活跃行数、上下文位置和 replay 窗口，再比较相同负载角色。如果某类任务重叠，记录各自的区间并集和整个 step 的时间，另用依赖关系判断可省的时间。

同一轮的 HCCL replay 序号在不同 rank 可能有固定偏移。以通信组和层内槽位为键，在多个候选偏移中比较结束时间的接近程度。记录最佳和次佳偏移的差异、配对数及参与 rank，用完整配对统计到达差。要定位 Graph 之外的空档，将主机阶段标记、设备任务的 stream 和 Graph model ID 放到同一时轴。分别量 Graph 前、Graph 内和结束后的时间。

评估小载荷 AllGather 的 AIV 路径时，可先在单个专用通信域用 `pg_options` 对照默认实现。用相同输入验证逐字节一致，取该通信组全部参与 rank 每轮的最大值并报告 P50/P95。结合 trace 的执行任务确认是否切换，多通信域的配置和适用范围按 CANN 文档核对。 [CANN 8.5 通信展开配置](https://www.hiascend.com/document/detail/en/canncommercial/850/maintenref/envvar/envref_07_0096.html) [CANN 8.5 PyTorch 通信域配置示例](https://www.hiascend.com/doc_center/source/en/canncommercial/850/commlib/hcclug/hcclug_000112.html)

调度阶段开销偏高时，在活跃 rank 上分别量成功提交前的页表打包、设备表填充与 slot 地址计算。父阶段已包含的子阶段可用独占耗时分析。同一接口微测同时记录主机提交与设备 Event。合并 ragged 页表时，按对齐的扁平输出 tile 分配写入可避免相邻行跨程序分享写入边界。验证非对齐输入、空 span、长前缀、异步 H2D 和不同输入的 Graph 回放。服务级收益以关闭采集的独立 A/B 为准。

CANN 导出的 Triton、AscendC 与通信子任务可能用哨兵 Model ID，即使它们来自 Graph。先用已标识的设备任务确定 replay 的起止，再按相同 Step 的时间戳归入窗口。随后按类别取交叠和独占时间。若只保留有 Graph ID 的行，容易把真实算子错当成设备空档。

空闲 rank 的 `communication.json` 可能只覆盖少数层。补查原始 `kernel_details.csv`，保留空白 Step ID 的设备任务。按同一通信域的模型、流和核名提取调度记录。若一次 collective 拆成多个连续子任务，先量调用内与相邻调用间的时间差，验证归并后每个完整 replay 的调用数与层内槽位一致，再对齐所有参与卡。只统计各卡共同可见的整轮。无法用实际设备执行与结束时间交叉确认的 AICPU 辅助任务，单独记录其调度耗时。

若 Graph 回放每步存在同步 D2H，先查捕获时登记的 host update 消费者及其输入。只在运行时能确认消费者为空的分支跳过 D2H。存在消费者或无法读到捕获记录时走原更新流程。记录真实 replay 的命中次数，并对照长请求逐步全词表和同配置 TPOT。

W1 只有少量页表且展开后的字节数有上限时，可在刚分配的 pinned host 缓冲直接补齐值，复用一次异步 H2D 并保持各组共享设备存储。检查空洞、释放窗口、右侧 padding、非连续窗口和组序。分别量主机提交、设备耗时和端到端 TPOT，在实际请求上确认新分支命中。比较 CPU staging 的开销和增加的 H2D 量。

NPU 命中逐组 Torch 回退时，检查同一规则的 Triton 入口能否在目标 Ascend 编译。固定 B1/W1 复用已有内核可以减少多次提交。差分覆盖溢出、空页、长长度与未写入的缓冲区，再给真实服务加阶段采样和命中标记。权重预排需查询设备实际格式，并分别验证目标 provider 是否接受该格式、累加结果是否逐位一致。

## 设备占用时的编译验证

Ascend Triton 可在 CANN 主机显式指定设备 target，把实际 `@triton.jit` 函数通过 `ASTSource` 编译为 NPU 二进制。目标型号取同机已有正常内核的编译记录。用源文件里的相同定义、参数签名和 constexpr，避开运行时导入中的设备探测，保留编译日志。编译通过后仍需在空闲卡上按真实 dtype、布局及 Graph 回放逐位对照，再做同机计时。

## 服务精度复核

服务的生成文本、返回的 logprob 和完整词表 logits 是不同的核验范围。改动影响递归状态时，取同一条真实长请求记录每步绝对位置、token ID 和原始 logits dtype，将能覆盖状态边界的两份 logits 按位置比较原始字节。大张量可逐行或分块校验，记录 shape、范围和 SHA256，并校验落盘原始数据。压测前关闭采集，沿用同一数据和服务配置。
