# OptionZK: 隐私保护的期权定价验证系统

OptionZK 是一个结合了蒙特卡洛期权定价模型与零知识证明（Zero-Knowledge Proofs）技术的 SDK。它允许用户在不泄露底层敏感参数（如波动率、资产价格等）的情况下，向第三方证明其期权定价计算的准确性与合规性。

## 📂 项目结构说明

根据项目目录，各文件夹职责定义如下：

* **`Compiler_Core/`**: 系统核心翻译层。
    * `translator.py`: 逻辑转译器，负责将金融模型逻辑转换为 R1CS 约束，并处理数值量化与精度对齐。
    * `r1cs_gen.py`: 后端引擎，管理变量索引分配与约束矩阵存储。
* **`Frontend/`**: 用户交互与流程控制层。
    * `app.py`: 一键式工作流入口，集成编译、Witness 生成、证明生成与验证功能。
* **`Adapter/`**: 适配层。
    * `adaptor.py`: 将编译器生成的中间表示（IR）转换为 Snarkjs 可识别的 Circom 电路代码。
* **`Security/`**: 零知识证明安全套件。
    * `setup_zkp.sh`: 自动化可信设置脚本，处理 PTAU 下载、ZKey 生成及验证密钥导出。
    * `parameters/`: 存储安全参数文件（.ptau, .zkey, .vkey）。
* **`Build/`**: 编译产物目录，存放生成的 `.circom` 电路文件及 `snarkjs_ready.json` 中间表示。
* **`Output/`**: 最终生成的证明结果，包含 `proof.json` 和 `public.json`。



## 🛠 环境要求

运行本项目需要以下环境支持：

1.  **Python 3.8+**: 用于运行编译器核心与前端逻辑。
2.  **Node.js**: 运行 Snarkjs 的基础环境。
3.  **Circom**: 用于电路编译。
4.  **Snarkjs**: 
    ```bash
    npm install -g snarkjs
    ```

## 🚀 快速开始指南

### 1. 初始化安全参数 (Trusted Setup)
在使用系统生成证明前，必须先生成一套安全参数。请进入 `Security` 目录并运行初始化脚本：
```bash
cd Security
bash setup_zkp.sh