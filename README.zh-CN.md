# Fixmark

**Every fix leaves a mark. 每次修复，留下一条可复用的检查规则。**

从已确认的修复中提炼规则，检索同类遗漏，并给出可核对的源码证据。

[English](README.md) · [完整案例与实测](examples/README.md) · [参与贡献](CONTRIBUTING.md)

一次修复通常只改一个位置。Fixmark 把这次修复留下的经验保存为 JSON 规则，再用它检查同仓的相似代码：查 helper 定义、追踪退出路径，输出 `violation`、`safe` 或 `unknown`，附 Git blob、行号、逐字引文和补证过程。规则和报告都可以单独审阅、版本管理和复用。

例如，reader 的修复增加了 `finally: lease_release(item)`；另一个 writer 虽然已有 `finally`，却在进入它之前提前返回。Fixmark 可以读取 `can_use()`，指出这个分支的释放遗漏。[公开案例](examples/README.md)也保留了对跨函数生命周期的错误判断；引文准确不等于推理正确。

初版为实验性 Python CLI。需要 Python 3.11+、Git 和兼容 Chat Completions 的模型端点，运行时没有第三方依赖。扫描固定 Git 提交，不执行或修改目标源码。

## 无需 API key 试用

```bash
git clone https://github.com/KevinAndrewDong/fixmark.git
cd fixmark
python3 -m fixmark demo --out-dir /tmp/fixmark-demo --prepare-only
```

生成原创合成 Git 仓库和 `fixture.json`，不调用模型。每次使用新目录或空目录，已有内容会保留。Git 需支持 `git --no-lazy-fetch --version`。

## 安装与运行

```bash
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/fixmark --help
```

在环境中配置，或复制 [.env.example](.env.example) 到私有文件，通过 `--env-file /path/to/models.env` 读取：

```bash
export MODEL_BASE_URL=https://api.openai.com/v1
export MODEL_NAME=your-model
export MODEL_API_KEY=your-key
.venv/bin/fixmark demo --out-dir /tmp/fixmark-live
```

源码片段和修复 diff 会发送到配置的模型服务。本地端点可使用空 key。env 文件只按键值解析，不执行 shell 展开。变量别名和上限见 [configuration.md](docs/configuration.md)。

在自行选定的仓库中使用：

```bash
fixmark learn --repo /path/to/repo --commit FIX_SHA --out /tmp/rule.json
fixmark scan --repo /path/to/repo --rule /tmp/rule.json --ref HEAD --out /tmp/report.json
```

未激活虚拟环境时使用 `.venv/bin/fixmark`。`learn` 接收单父修复提交的说明、diff，以及提交 ID、父提交 ID 和 diff 摘要；diff 上限 64 KiB，不加入待查目标源码或标签。`scan` 接收提炼后的规则和目标源码，不把原补丁再次放进判断提示。规则是可审阅、可保存复用的文件。

## 读取报告

`results` 保存逐例判断；`evidence` 包含源码引文和 Git blob；`trace` 记录补证动作；`coverage` 列出候选总数、已检查数及跳过原因；`metrics` 记录实际调用次数、整次扫描耗时和服务返回的 token 用量。未返回的用量为 `null`。每例的 `review_status` 区分完成判断、无效判断、源码不可读和轮数耗尽；主动返回且通过校验的 `unknown` 可以完成，未给出最终判断不能算完成。

| 退出码 | 含义 |
| --- | --- |
| 0 | 枚举候选扫描完整，无 violation 或 unknown |
| 1 | 至少一个 violation；仍需查看覆盖和 unknown |
| 2 | 配置、输入、API 或文件错误 |
| 3 | 没有 violation，但有 unknown、零候选或覆盖不完整 |

发现违规返回 **1** 是正常结果。`safe` 只适用于当前规则和候选，不能证明整个仓库安全。

## 如何评估自动提炼

[开发比较集](examples/README.md)固定 12 个原创候选、同一源码提交、模型、补证工具和每例六轮上限，对比直接提供修复与提供一次 seed-only 提炼规则。预期标签和可执行验证器在模型能读取的 Git 仓库之外。公开实际报告、提示、响应与分歧。

这是一组作者自行编写的小型开发案例，只比较已给候选时的判断。它不是独立测试集，不能证明发现能力、泛化或提炼优于直接读补丁。结论以公开结果为准。

## 当前边界

- 候选由字面锚点检索，可能漏掉别名、封装和其他实现；没有全程序分析。
- 引文校验只确认已读取内容和固定源码一致，不能证明语义推理正确；缺失上下文或证据不通过时返回 `unknown`。
- 默认 20 个候选、每例六轮是调用上限，不是耗时承诺。大小、编码及数量上限可能留下未覆盖部分。
- 不执行目标仓库的 hook、外部 diff/textconv，不使用替换对象或隐式下载缺失对象，不跟随符号链接和子模块。Git 读取及 HTTP 消息都有大小限制。

## 开发

```bash
python3 -m unittest discover -s tests -v
python3 -m examples.lease_lifecycle --out-dir /tmp/fixmark-cases --prepare-only
```

测试使用真实临时 Git 仓库和本地 HTTP 服务，无需模型 key。[发布验证](docs/release-verification.md)分别记录工程验证和模型判断。欢迎提供可复现的反例。[MIT](LICENSE)。
