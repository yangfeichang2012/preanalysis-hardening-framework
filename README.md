# preanalysis-hardening-framework (PAHF)

Turn a pre-analysis protocol into a machine-checkable object: one contract file, a
battery of gates that each declare what they do **not** check, and a mutation harness
that validates the gates themselves.

Standard library only. No third-party runtime dependencies. Python three point nine or later.

> 中文说明见本文件下半部分（[跳转](#中文说明)）。

---

## Why this exists

A pre-analysis plan is usually a document. Documents drift: a number in the prose stops
matching the number in the analysis config, a self-check quietly grows into a claim it
never earned, and there is no way to show a reader that the plan predates the result.

PAHF is the domain-independent part of a hardening procedure applied to a real
timestamped protocol package. A trusted timestamp does not by itself establish
formal preregistration. PAHF addresses three failure modes:

| Failure mode | Countermeasure in PAHF |
| --- | --- |
| Prose drift — the text and the machine-readable decision disagree | one contract file is the only source of a pre-specified value; gates recompute the prose restatements |
| Scope inflation — a passing check is read as a stronger claim than it makes | every gate emits a written `does_not_check` string next to its verdict, and an empty or placeholder value is a specification error |
| Unverifiable chronology — no way to show the plan predates the result | the shipped file set is declared once, digested, and the digest manifest is what you time-stamp |

PAHF ships layers one and two (contract, gates) plus the mutation harness. Layers three
and four of the full procedure — an append-only amendment ledger and an RFC 3161
time-stamp over the digest manifest — are procedural: PAHF enforces the append-only
property of a frozen prefix and gives you the manifest to stamp, but it does not talk to
a time-stamp authority for you.

## The six gate families

These six are domain-independent. Everything study-specific lives in your own gate
specification, not in the engine.

| Family | Question it answers | Toy gate that demonstrates it |
| --- | --- | --- |
| `file-manifest completeness` | Is the shipped file set declared exactly once, present, non-empty, with nothing undeclared? | `F1_shipped_file_set_is_declared_once` |
| `digest and checksum agreement` | Do recorded digests still match the bytes, and does the sealed manifest digest match the manifest? | `F2_recorded_digests_agree` |
| `wording banlist` | Are over-claiming phrasings absent from the scanned prose? | `F3_wording_scan` |
| `append-only body enforcement` | Is the frozen prefix of the protocol body unchanged, with later text appended rather than edited? | `F4_protocol_body_is_append_only` |
| `claim-registry closure` | Does every registered claim have a non-empty `does_NOT_support`, and is every supporting artefact present and declared? | `N1_claim_registry_is_closed` |
| `cross-environment comparison against a declared tolerance` | Do recomputations in a second environment agree within a tolerance that was declared in advance? | `N2_cross_interpreter_within_tolerance` |

Verdicts are reported **per category** (`format`, `numeric`) and are never summed across
categories. A `format` gate checks a structural property; a `numeric` gate recomputes a
quantity. Collapsing them into one score hides which kind of assurance you actually have.

A gate you cannot run should be **declared and skipped with a reason**, not deleted. The
toy protocol keeps `N3_cross_operating_system_comparison` in the specification with a
`skip.reason`, because an absent gate is an invisible coverage gap.

## Quick start

From a clean checkout, with nothing installed:

```sh
git clone https://github.com/yangfeichang2012/preanalysis-hardening-framework
cd preanalysis-hardening-framework

# 1. is the toy package internally sealed?
python3 scripts/seal_package.py --package-root examples/toy_protocol --check

# 2. run the gate battery
python3 -m pahf check --package-root examples/toy_protocol

# 3. validate the gates by mutation
python3 -m pahf mutate --package-root examples/toy_protocol

# 4. confirm the committed reports are reproduced byte for byte
sh scripts/reproduce_expected_outputs.sh --check

# 5. run the test suite (unittest; pytest also works if you have it)
python3 -m unittest discover -s tests -t .
```

Expected results on the shipped toy protocol:

```
seal_package: SHA256SUMS.manifest declares 8 path(s) and SEAL.json matches it; 1 append-only pin(s) verified

FORMAT   gates=4  PASS=4  FAIL=0  SKIP=0
NUMERIC  gates=3  PASS=2  FAIL=0  SKIP=1

cases=31  sensitivity=19  specificity=12  as_specified=31  not_as_specified=0  not_applicable=0
source tree unmodified: true
gates covered by at least one case: 6 of 7

a fresh run reproduces all four committed reports byte for byte
```

Exit codes: `0` all gates usable and none failed; `1` at least one gate failed, or at
least one mutation case did not behave as specified; `2` the request was unusable
(missing package, malformed specification).

`gate_report.json` and `mutation_report.json` carry no timestamp, no absolute path and no
platform string, which is what makes them byte-comparable across machines. Interpreter and
platform facts are deliberately quarantined in a separate command:

```sh
python3 -m pahf environment
```

## Mutation validation, in one paragraph

A gate that never fails is indistinguishable from a gate that asserts nothing. `pahf
mutate` copies the package to a temporary directory, injects one defect at a time, and
requires the targeted gate to return `FAIL` (**sensitivity** cases); then it injects
benign changes and requires the gate to return `PASS` (**specificity** cases). It asserts
only on the targeted gate, and it verifies with a tree digest that your source tree was
not modified. If the unmutated baseline already has a failing gate, the run aborts rather
than reporting meaningless cases.

## Adapting it to your own protocol

The minimal path is six steps. Nothing here is specific to any field.

1. **Move every pre-specified decision into one contract file.** Prose may explain a
   value; it may not be the source of it.
2. **Declare the shipped file set once and pin its digests.** One manifest, one checksum
   list, no second source of truth.
3. **Adopt the six domain-independent gate families**, and add study-specific gates in the
   same declarative form.
4. **Run the battery.** Every gate returns a verdict and a written statement of what it
   does not check.
5. **Validate the battery by mutation.** Inject defects and require `FAIL`; inject benign
   changes and require `PASS`.
6. **Freeze, time-stamp the manifest, deposit.** An RFC 3161 token over the digest
   manifest, archived with a persistent identifier.

Concretely, copy `examples/toy_protocol/` and edit `gates/gate_spec.json`. The
specification is JSON, not YAML, on purpose: a hand-edited gate specification is a file
you must be able to parse with the standard library on a machine you do not control, and
YAML's surface area makes that a gamble. `schema/gate_spec.schema.json` documents the
format for editors and CI; the engine does not read it, and
`tests/test_schema_agrees_with_validator.py` is what keeps the two from drifting apart.

After you edit anything inside a package, re-seal it and refresh its expected outputs:

```sh
python3 scripts/seal_package.py --package-root <your_package> --write
sh scripts/reproduce_expected_outputs.sh --write   # then commit the four reports
```

## Repository layout

```
pahf/                     the engine: spec loader, runner, report writers, mutation harness
  gates/                  one module per gate family
scripts/
  seal_package.py         recompute the manifest, the manifest digest and the frozen-prefix pin
  reproduce_expected_outputs.sh   regenerate or byte-compare the four committed reports
schema/gate_spec.schema.json      JSON Schema 2020-12 description of a gate specification
examples/toy_protocol/    a self-contained package that exercises all six families
  expected_outputs/       four committed reports, reproduced byte for byte by a fresh run
tests/                    unittest suite, standard library only
```

## What this framework does not do

Stated in the same spirit the gates are: naming the boundary is part of the tool.

- It checks a **protocol**, not a study. No gate here constrains the analysis you
  eventually run, beyond making departures from the contract visible.
- It does not obtain or verify a time-stamp token. It gives you a digest manifest that is
  worth stamping.
- Freedom from third-party dependencies applies to this engine only. It says nothing about
  the scientific stack that produced your numbers — in our own use, that stack is exactly
  where cross-environment drift appeared.
- Mutation validation shows a gate is sensitive to the defects you thought of. Coverage is
  a floor, not a proof.
- The toy protocol demonstrates that the machinery runs on an unrelated package. It is not
  evidence that the machinery has been useful to anyone else yet.

## Availability of supporting source code and requirements

- **Project name:** preanalysis-hardening-framework (PAHF)
- **Project home page:** https://github.com/yangfeichang2012/preanalysis-hardening-framework
- **Operating system(s):** Locally tested on Windows 11 and WSL Linux on the same physical machine. The public [GitHub Actions run 36159287581](https://github.com/yangfeichang2012/preanalysis-hardening-framework/actions/runs/36159287581) passed the remote Linux/Windows/macOS × Python 3.9/3.12/3.13 matrix and the cross-cell comparison, with nine evidence artifacts. This is remote software testing, not independent scientific adoption.
- **Programming language:** Python 3.9 or later; local tests covered CPython 3.12.10 on Windows and 3.10.12 on WSL Linux.
- **Other requirements:** None. Standard library only; the gate engine's third-party dependency count is `none`
- **License:** MIT
- **RRID:** Not registered.
- **bio.tools ID:** Not registered.

## Licence

MIT. See `LICENSE`.

This repository states one unambiguous licence on purpose. The archived pre-analysis
package that motivated PAHF predates a top-level licence file, and describes its
licensing in three separate places. That package is frozen and time-stamped, so it was
not amended; the licence question is settled here instead. No file in the archived
package was modified in the course of building this repository.

## Citation

See `CITATION.cff`. A Zenodo DOI will be added here only after an archived
GitHub release is publicly visible and its metadata has been verified.

---

<a name=“中文说明”></a>

# 中文说明

## 这是什么

把预分析协议从“文档”变成“可机器核验的对象”：一个契约文件、一套每道都必须写明**未核验范围**的门，以及一套用突变测试验证门本身的工具。

仅使用标准库，无第三方运行时依赖，要求 Python 三点九及以上。

## 为什么需要它

预分析计划通常是一份文档，而文档会漂移：正文里的数字与分析配置里的数字逐渐不一致；一处自检被读成它从未支撑的结论；也没有任何方式向读者证明计划早于结果。

PAHF 是一套真实、带时间戳的预分析协议硬化流程中与领域无关的部分；时间戳本身不证明正式预注册。它针对三类失效模式：

| 失效模式 | PAHF 的对策 |
| --- | --- |
| 散文漂移——正文与机器可读的决定不一致 | 预先设定的值只有契约文件一个来源；门负责重算正文里的复述 |
| 范围膨胀——通过的检查被读成更强的主张 | 每道门在给出裁决的同时输出书面的 `does_not_check`；该字段为空或写占位词即视为规格错误 |
| 时序不可核验——无法证明计划早于结果 | 交付文件集只声明一次、逐件取摘要，被时间戳覆盖的正是这份摘要清单 |

PAHF 提供第一、二层（契约、门）与突变测试工具。完整流程的第三、四层——仅追加的修正台账与对摘要清单的 RFC 3161 时间戳——属于流程约定：PAHF 会强制冻结前缀的仅追加性质、并产出可供取戳的清单，但不代你与时间戳机构交互。

## 六族与领域无关的门

| 门族 | 回答的问题 | 玩具协议中的示例门 |
| --- | --- | --- |
| `file-manifest completeness` | 交付文件集是否只声明一次、齐备、非空、无未声明文件？ | `F1_shipped_file_set_is_declared_once` |
| `digest and checksum agreement` | 登记的摘要是否仍与字节一致、封装的清单摘要是否与清单一致？ | `F2_recorded_digests_agree` |
| `wording banlist` | 被扫描的正文中是否不含越界措辞？ | `F3_wording_scan` |
| `append-only body enforcement` | 协议正文的冻结前缀是否未被改动、后续内容是追加而非编辑？ | `F4_protocol_body_is_append_only` |
| `claim-registry closure` | 每条声称是否都有非空的 `does_NOT_support`、每份支撑制品是否存在且已声明？ | `N1_claim_registry_is_closed` |
| `cross-environment comparison against a declared tolerance` | 在第二套环境中重算的结果，是否落在事先声明的容差之内？ | `N2_cross_interpreter_within_tolerance` |

裁决**按类别**（`format`、`numeric`）分别汇报，**永不跨类别相加**。`format` 门检查结构性质，`numeric` 门重算数量；把两者合成一个分数会掩盖你实际得到的是哪一种保证。

跑不了的门应当**保留在规格里并写明 skip 理由**，而不是删掉。玩具协议中 `N3_cross_operating_system_comparison` 就是这样处理的——缺失的门是一个看不见的覆盖缺口。

## 快速开始

从干净检出开始，无需安装任何东西：

```sh
git clone https://github.com/yangfeichang2012/preanalysis-hardening-framework
cd preanalysis-hardening-framework

# 1. 玩具包是否内部自洽封装
python3 scripts/seal_package.py --package-root examples/toy_protocol --check

# 2. 跑门体系
python3 -m pahf check --package-root examples/toy_protocol

# 3. 用突变测试验证门本身
python3 -m pahf mutate --package-root examples/toy_protocol

# 4. 确认随包报告可被逐字节复现
sh scripts/reproduce_expected_outputs.sh --check

# 5. 跑测试套件（unittest；装了 pytest 也可用）
python3 -m unittest discover -s tests -t .
```

预期结果与上文英文小节所列一致：`FORMAT gates=4 PASS=4 FAIL=0 SKIP=0`、`NUMERIC gates=3 PASS=2 FAIL=0 SKIP=1`、突变 `cases=31 sensitivity=19 specificity=12 as_specified=31`、覆盖 7 道门中的 6 道、四份报告全部逐字节相同。

退出码：`0` 全部门可用且无失败；`1` 至少一道门失败，或至少一个突变用例未按规格表现；`2` 请求不可用（缺包、规格损坏）。

`gate_report.json` 与 `mutation_report.json` 不含时间戳、绝对路径与平台串，因此可跨机器逐字节比对；解释器与平台事实被单独隔离在 `python3 -m pahf environment`。

## 突变验证的要点

一道永不失败的门，与一道什么都不断言的门无法区分。`pahf mutate` 把包复制到临时目录，每次注入一个缺陷，要求被针对的门返回 `FAIL`（**灵敏度**用例）；再注入无害改动，要求该门返回 `PASS`（**特异性**用例）。它只对被针对的那道门断言，并用树摘要核实你的源目录未被改动。若未突变的基线本身就有门失败，则直接中止，而不是汇报一堆无意义的用例。

## 迁移到你自己的协议

最小路径六步，与领域无关：

1. **把每一个预先设定的决定移入同一个契约文件。** 散文可以解释某个值，但不得成为它的来源。
2. **交付文件集只声明一次，并钉住其摘要。** 一份清单、一份校验和列表，不设第二真相源。
3. **采用六族与领域无关的门**，并以同样的声明式写法追加研究特定的门。
4. **跑门体系。** 每道门在给出裁决的同时，书面说明它未核验什么。
5. **用突变验证门体系。** 注入缺陷须 `FAIL`，注入无害改动须 `PASS`。
6. **冻结、对清单取时间戳、存档。** 用 RFC 3161 令牌覆盖摘要清单，并以持久标识符归档。

具体做法：复制 `examples/toy_protocol/`，改 `gates/gate_spec.json`。规格刻意采用 JSON 而非 YAML——手工编辑的门规格必须能在你无法控制的机器上、仅用标准库解析，YAML 的表面积让这件事变成赌博。`schema/gate_spec.schema.json` 供编辑器与 CI 使用，引擎并不读取它；`tests/test_schema_agrees_with_validator.py` 负责防止两者漂移。

改动包内任何文件之后，须重新封装并刷新随包报告：

```sh
python3 scripts/seal_package.py --package-root <你的包> --write
sh scripts/reproduce_expected_outputs.sh --write   # 然后提交那四份报告
```

## 本框架不做什么

按门的同一套精神写明边界：

- 它核验的是**协议**，不是研究。这里没有任何一道门约束你最终要跑的分析，只是让偏离契约的地方变得可见。
- 它不获取也不验证时间戳令牌，只给出值得取戳的摘要清单。
- 无第三方依赖只针对本引擎，不延伸到产生你数字的科学计算栈——在我们自己的使用中，跨环境漂移恰恰出现在那一层。
- 突变验证只能说明门对你想到的那些缺陷是灵敏的。覆盖是下界，不是证明。
- 玩具协议证明这套机制能跑在一个不相关的包上，不能证明它已对别人有用。

## 支撑源码与运行需求的可获取性

- **项目名称（Project name）：**preanalysis-hardening-framework（PAHF）
- **项目主页（Project home page）：**https://github.com/yangfeichang2012/preanalysis-hardening-framework
- **操作系统（Operating system(s)）：**已在同一物理机器的 Windows 11 和 WSL Linux 本地测试。[GitHub Actions 运行 36159287581](https://github.com/yangfeichang2012/preanalysis-hardening-framework/actions/runs/36159287581) 的 Linux/Windows/macOS × Python 3.9/3.12/3.13 九格及跨格核对均已通过，并有九份证据 artifact。这是远程软件测试，不是独立科研采用。
- **编程语言（Programming language）：**Python 3.9 及以上；本地测试使用 Windows CPython 3.12.10 和 WSL Linux CPython 3.10.12。
- **其他依赖（Other requirements）：**无。仅使用标准库；门引擎的第三方依赖数为 `none`
- **许可（License）：**MIT
- **RRID：**尚未注册。
- **bio.tools ID：**尚未注册。

## 许可

MIT，见 `LICENSE`。

本仓库刻意只声明一个明确的许可。促成 PAHF 的那份已存档预分析包早于顶层许可文件，且在三处分别描述许可。该包已冻结并取戳，因此未作任何修改；许可问题在这里一次性解决。构建本仓库的过程中，未改动已存档包内的任何文件。

## 引用

见 `CITATION.cff`。仅在 GitHub release 已被 Zenodo 公开归档、且元数据核对通过后，才在此填写软件 DOI。
