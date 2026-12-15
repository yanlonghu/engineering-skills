# flash-npu-kernel 三包构建、测试与交付

这些默认值来自 TS 项目的构建流程。按本次指定的 ref 和机器确认型号、依赖与目录，保留实际生效值。在指定提交的 README、native packaging 文档和测试说明中确定命令。

| 项目 | 默认位置或约定 |
|---|---|
| 算子工程 | `ssh://git@git.sankuai.com/mptech-llmp/flash-npu-kernel.git` |
| 工作目录 | 在 `/workdir` 下新建独立任务目录，使用 `artifacts/`、`logs/`、`reports/` 和 `ACTIONS.md` |
| 上传入口 | `http://ml.ftp.sankuai.com:8420/upload/`，HTTP multipart |
| 下载根目录 | `http://ml.ftp.sankuai.com:8420/upload/public/tokenspeed/910c_cann85/` |
| 交付子目录 | `verYYYYMMDD`，使用本次上传的 Asia/Shanghai 日期。其他型号、CANN 版本或用户指定目录按本次交付核实。 |

## 固定构建与测试范围

1. 接受 branch 或 commit，两者同给时验证提交可由该分支到达。记录请求 ref、完整 commit、工作区状态和提交时间；有本地改动则保留 patch 和 SHA256。确认可用 NPU，长任务记录服务器、tmux 会话、各阶段命令、带时区的起止时间、退出码和日志。
2. 完整构建指定源码声明的算子。按实物交付 `CANN-flash-ops-linux.aarch64.run`、`flash_npu_kernel-<版本>-<Python ABI>-linux_aarch64.whl` 和 `flash_ops-<版本>-<Python ABI>-linux_aarch64.whl`。保留构建所得文件名，核对架构、ABI 与算子覆盖。在任务目录隔离安装并记录实际加载路径，保持既有服务环境可用。
3. 从当前提交提取 case 定义、family、mode、rank 拓扑及 Host 契约。按声明清单运行全量 UT，按需用独立进程隔离故障；继续可独立执行的用例。仅验证部分 shape 或拓扑时，写清覆盖子集。源码 UT 私有构建和三包安装后测试分别计数。
4. 在 `artifacts/README.md` 和 `SHA256SUMS` 记录三包大小、SHA256、安装顺序、精确命令、SoC、驱动、CANN、Python、Torch/torch-npu、编译器及使用到的依赖。附 case 清单摘要及哈希，分别列出 family × mode × topology 的计划、通过、失败、错误、跳过与未执行数。分布式 case 合并全 rank 结果计一次，保存重试前的失败、复现命令和原始报告。跳过、隔离未执行与未知数量单列，覆盖完整且必要契约全部通过才报告全量 UT PASS。训推数值结论在差分报告中另列。

## 交付到项目产物服务

需要上传时，先展示本次三包和 README 的实际路径、大小和哈希、目标目录、四个下载 URL 以及本轮构建、包测试、UT 和差分的实际状态。按本次指定文件和目的地取得上传授权，检查同名冲突，涉及覆盖或目标变化时再核对。范围仅含三包及交付 README，张量样本及运行日志留在任务目录。

向表中的上传入口提交 multipart 表单。默认 `dir=tokenspeed/910c_cann85/verYYYYMMDD`（不含下载路径中的 `public/`），`file` 为当前文件。记录逐文件响应，再按下载 URL 回读四个文件并与本地 SHA256 逐一比对。部分成功时列出已校验文件及失败项。完成后交付可核验的下载链接、按实际安装顺序编写的命令和报告路径。
