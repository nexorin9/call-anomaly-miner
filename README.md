# 叫号异常模式挖掘工具

## 项目说明

从HIS叫号日志中挖掘可疑行为模式，帮助护士长和门诊办公室快速发现叫号系统中的异常情况。

## 核心功能

- 读取HIS导出的叫号日志CSV
- 构建患者/医生叫号序列
- 用PrefixSpan算法挖掘频繁叫号模式
- 基于低频模式检测异常行为
- 输出CLI可打印清单和HTML可视化报告

## 使用方法

```bash
python -m src.main --input data/call_log.csv --output report.html
```

## 项目结构

```
call-anomaly-miner/
├── data/          # 样例数据
├── templates/     # HTML报告模板
├── src/           # 源代码
└── README.md
```

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |