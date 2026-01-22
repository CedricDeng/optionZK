#!/bin/bash

# --- 关键修复：自动定位到脚本所在目录 ---
cd "$(dirname "$0")"

# 配置相对路径
CIRCUIT_PATH="../Build/circuit.circom"
PTAU_PATH="./parameters/pot12_final.ptau"
ZKEY_PATH="./parameters/circuit_final.zkey"
VKEY_PATH="./parameters/verification_key.json"

echo "🛠️  开始 ZK 初始化流程..."

# 1. 确保目录存在（双重保险）
mkdir -p ./parameters

# 2. 下载 Powers of Tau (如果不存在)
if [ ! -f "$PTAU_PATH" ]; then
    echo "📥 下载 Powers of Tau 文件..."
    curl -L https://hermez.s3-eu-west-1.amazonaws.com/powersOfTau28_hez_final_12.ptau -o "$PTAU_PATH"
fi

# 3. 编译电路
if [ -f "$CIRCUIT_PATH" ]; then
    echo "🔨 编译 Circom 电路..."
    circom "$CIRCUIT_PATH" --r1cs --wasm --sym -o ../Build/
else
    echo "❌ 错误: 找不到电路文件 $CIRCUIT_PATH"
    exit 1
fi

# 4. 生成 ZKey (Groth16 Setup)
echo "🔑 生成证明密钥 (ZKey)..."
snarkjs groth16 setup ../Build/circuit.r1cs "$PTAU_PATH" ./parameters/circuit_0000.zkey
echo "test contribution" | snarkjs zkey contribute ./parameters/circuit_0000.zkey "$ZKEY_PATH" --name="First Contribution" -v

# 5. 导出验证密钥 (VKey)
echo "📜 导出验证密钥 (VKey)..."
snarkjs zkey export verificationkey "$ZKEY_PATH" "$VKEY_PATH"

echo "✅ 初始化完成！"