# 工程开发 Skills

按问题选方法。通用方法处理代码、性能和协作，专项覆盖推理、昇腾算子、训推一致性和 TokenSpeed。每个目录可独立使用，原有名称和路径保持不变。

**推荐用法**　高频方法独立安装，低频方法共用一个索引。只想查一次时，直接打开下表对应的文件。仓库本身可以放在技能发现目录之外。

## 怎么选

| 遇到的问题 | 先看这里 | 预期结果 |
|---|---|---|
| 优化前，值得投入多少时间？ | [优化收益预估](general/optimization-opportunity-analysis/SKILL.md) | 端到端上限、盈亏平衡点和最有价值的补测 |
| 有了结果，为什么局部更快、整批更慢？ | [性能回退归因](general/performance-regression-attribution/SKILL.md) | 配对差值、首次分化、反例和未排除的原因 |
| 这层保护能删吗？ | [精简防御性代码](general/minimal-defensive-programming/SKILL.md) | 上游保证、必要边界和正反用例 |
| 仓库很大，哪个实现实际生效？ | [大仓库定向检索](general/large-codebase-navigation/SKILL.md) | 从入口到实现的最短调用链与测试位置 |
| 多个任务抢同一批机器，断连后谁能接手？ | [多 Agent 资源调度](general/agent-resource-orchestration/SKILL.md) | 资源归属、接手条件和归还证据 |
| 多个窗口怎么分工和汇报？ | [多 Agent 精简协作](general/agent-coordination/SKILL.md) | 上下文隔离、输出范围和交接摘要 |
| 怎么向 committer 群介绍一组 PR、回复评审？ | [PR 简报与评审回复](general/resolve-pr-review/SKILL.md) | 按功能分组，每个 PR 一两句，逐条回复附修复和验证依据 |
| 多层都报错，最先哪里出问题？ | [隔离运行时故障](general/isolate-runtime-failure/SKILL.md) | 首错、最小复现与因果对照 |
| 实机到底跑了哪个版本？ | [核验实机运行记录](general/verify-hardware-run/SKILL.md) | 实际加载、执行路径、结果与退出状态 |
| 如何把开发记录、源码、Wiki 和实测整理成技术汇报？ | [从开发上下文制作技术汇报 PPT v1.1](general/tech-context-to-ppt/SKILL.md) | 分层架构、控制时序、策略与可复算的收益归因 |
| 如何把架构、公式和性能对照做成技术汇报？ | [红白学术风 PPT 制作](general/academic-gyq-ppt/SKILL.md) | 可编辑的红白学术风演示文稿、可追溯的实验对照和局部修订检查 |

## 特定应用场景

按当前改动选择专项。昇腾算子与通信调优依赖设备上的实际执行路径，TokenSpeed 专项还依赖相应的组件与业务语义。

| 场景 | Skill | 最重要的判断 |
|---|---|---|
| 周会汇报 | [团队周报与图文汇报 v4.4](scenarios/reporting/upload-weekly-report/SKILL.md) | 按优化项说明原理和实测差异，并单独校验或提交本人周报 |
| 推理性能 | [推理服务性能 A/B](scenarios/inference/benchmark-inference-ab/SKILL.md) | 配对流式请求，复算 TTFT、TPOT 和整批吞吐，列出失败与缺测 |
| 推测解码 | [KDA 跨界性能诊断与优化](scenarios/inference/optimize-kda-boundaries/SKILL.md) | 验证窗口跨界后，实际接收了几行？耗时落在验证、状态提交还是下一步读出？ |
| 跨工程训推一致性 | [用户指定工程的训推数值对照](scenarios/inference/train-inference-parity/SKILL.md) | 两端在同一输入和初态上，哪个算子、状态或目标 token 首次超差？ |
| 全词表逐位验收 | [LongCat 3B 训推一致性](scenarios/inference/longcat-3b-fused-alignment/SKILL.md) | 冷 Prefill 与训练前向、真实提交行与冷回放的 BF16 位是否一致，实际批次覆盖是否完整？ |
| 异构计算 | [移植加速器功能](scenarios/accelerators/port-accelerator-feature/SKILL.md) | 目标平台是否兑现原功能的资源所有权、生命周期和完成条件？ |
| 昇腾算子开发 | [推理算子与跨卡通信优化](scenarios/accelerators/ascend-npu-operator-optimization/SKILL.md) | 哪段算子或通信推迟了下一步？改动能否保持状态正确，并降低真实请求的时延？ |
| 昇腾算子仿真 | [NPU 指令流水采集与复核](scenarios/accelerators/ascend-npu-pipeline-capture/SKILL.md) | 同一 Block 的 Cube 和两路 AIV 怎样交叠搬运与计算？等待卡在哪个旗标或屏障？ |
| 原生包交付 | [抽取独立原生库](scenarios/native-packaging/extract-native-backend/SKILL.md) | 从实际分发包安装后，独立调用、框架集成和错误传播是否成立？ |
| TokenSpeed Memory Saver 开发 | [显存与多 rank 迁移](scenarios/tokenspeed/tokenspeed-memory-saver/SKILL.md) | [暂停残留如何归因](scenarios/tokenspeed/tokenspeed-memory-saver/references/residual-memory.md)，资源如何恢复，哪些参与者完成后才能对外回执？ |
| TS Plugin NPU 算子 | [TokenSpeed 插件训推一致性](scenarios/tokenspeed/ts-plugin-npu-train-inference-parity/SKILL.md) | TS 实际加载、命中了哪个 NPU 算子？训练端参考与该路径的输出和状态是否对齐？ |
| TokenSpeed PD 与 RL | [端到端 rollout 验收](scenarios/tokenspeed/tokenspeed-pd-rollout/SKILL.md) | 同一请求从 Prefill、KV 传输到 Decode、产物和评分走到了哪一层？ |

- Memory Saver 修改涉及设备端时读[显存释放与原图恢复](scenarios/tokenspeed/tokenspeed-memory-saver/references/memory-and-graph.md)，涉及控制端时读[多 rank 控制协议回归](scenarios/tokenspeed/tokenspeed-memory-saver/references/rank-transitions.md)。影响恢复可用时机的修改需要串起两端回执。历史出处见[集成评审](https://github.com/lightseekorg/tokenspeed/pull/3667)和[独立库](https://github.com/yanlonghu/torch_npu_memory_saver)。
- 跨工程训推对照可填写[工程链接与目录配置](scenarios/inference/train-inference-parity/assets/run-config.yaml)。机器、模型、软件版本、协议和基线按当前任务填写。

## 安装与调用

在仓库根目录执行。两种方式可以混用，避免重复安装同一方法。新会话中检查可用的名称。

### 高频使用，按名字直接调用

复制完整目录，保留脚本和参考文件。目标已存在时先比较本地修改。

```sh
skill_dir="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$skill_dir"
if [ ! -e "$skill_dir/agent-coordination" ]; then
  cp -R general/agent-coordination "$skill_dir/"
fi
```

例如“用 `$agent-coordination` 给现有两个窗口划分职责，按里程碑汇报。”

### 核对本地独立安装

在目标版本的干净检出目录运行以下命令。它逐文件比对当前目录与本机安装，列出遗漏、多余和内容不同的文件。全部匹配时返回 0，有差异或无法读取时返回 1。不拉取远端，不覆盖本地文件。

```sh
python3 tools/skills.py verify --installed "${CODEX_HOME:-$HOME/.codex}/skills" \
  upload-weekly-report tech-context-to-ppt
```

忽略 Python 字节码缓存、`.DS_Store` 和周报根目录的本机配置 `team-repository.txt`、`members.json`。不跟随技能目录内的符号链接。组合索引请按下文重新生成后比较。

### 偶尔使用，共用一个入口

用 Python 3.9+ 从目录名生成 `engineering-skills/`，打包只用标准库。下面选取五项通用方法，也可把名称列表换成 `all`。只在需要这个组合时执行。

```sh
skill_dir="${CODEX_HOME:-$HOME/.codex}/skills"
python3 tools/skills.py bundle --into "$skill_dir" \
  performance-regression-attribution minimal-defensive-programming \
  optimization-opportunity-analysis large-codebase-navigation \
  agent-resource-orchestration
```

例如“用 `$engineering-skills` 里的性能回退归因分析已有日志，不重跑。”索引只登记一个名字。子项以普通 Markdown 保存，仍能使用相对路径的脚本和参考资料。要直接用 `$performance-regression-attribution`，请独立安装该项。

打包结果是快照。更新时在新的临时目录生成，比较差异后再替换旧目录，工具拒绝覆盖已有安装。若只想预览，把 `--into` 指向临时目录。发布或复制前核对所选目录中的脚本和附件。

## Token 成本

任务可能用到三层内容，分别是可发现的名称与描述、命中的入口、进一步读取的资料和工具输出。安装数量主要影响第一层。按任务选择最小集合，正文只读相关方法，日志就地汇总。

| 组合 | 目录条目数 | 仅名称和路径 | 含描述的目录 | 被选中后读取 |
|---|---:|---:|---:|---|
| 上述五项独立安装 | 5 | 111 | 240 | 命中的入口约 265–349 |
| 上述五项共用入口 | 1 | 19 | 59 | 索引约 193，再读一篇约 229–311 |

两列目录估算任选其一，不能相加。示例按 `o200k_base` 估算文本，实际客户端的目录格式、缓存和加载策略会变化。若每次都用同一篇，直接调用往往更省。详见[测量口径和维护方法](docs/maintenance.md)。

```sh
uv run --with tiktoken --with pyyaml python tools/skills.py budget all
```
