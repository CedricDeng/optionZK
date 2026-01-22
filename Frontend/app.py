import sys
import os
import json
import subprocess

# --- 1. 路径初始化 ---
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(current_dir)

core_path = os.path.join(project_root, "Compiler_Core")
if core_path not in sys.path:
    sys.path.append(core_path)

try:
    from r1cs_gen import R1CSGenerator
    from translator import ZKTranslator
except ImportError as e:
    print(f"❌ 导入核心模块失败: {e}")
    sys.exit(1)

# --- 2. ZK 工作流封装 ---
class ZKWorkflow:
    def __init__(self):
        self.build_dir = os.path.join(project_root, "Build")
        self.security_dir = os.path.join(project_root, "Security")
        self.output_dir = os.path.join(project_root, "Output") # 对应目录树中的 Output 或 06_Output
        self.params_dir = os.path.join(self.security_dir, "parameters")
        self.ir_path = os.path.join(self.build_dir, "snarkjs_ready.json")
        
        # 确保目录存在
        os.makedirs(self.output_dir, exist_ok=True)

    def run_cmd(self, cmd, desc):
        print(f"⏳ 正在执行: {desc}...")
        # shell=True 允许直接运行 node 和 snarkjs
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        if result.returncode != 0:
            print(f"❌ {desc}失败!")
            print(f"💡 错误细节:\n{result.stderr}")
            return False
        return True

    def convert_to_circom(self):
        output_circom = os.path.join(self.build_dir, "circuit.circom")
        with open(self.ir_path, 'r') as f:
            data = json.load(f)
        
        with open(output_circom, 'w') as f:
            f.write("pragma circom 2.0.0;\n\ntemplate OptionZK() {\n")
            f.write(f"    signal input in[{data['nVars']}];\n")
            f.write("    signal output out;\n\n")
            
            for const in data['constraints']:
                # 核心修正：必须乘以 coeff (即我们的 scale)
                def fmt(row): 
                    return " + ".join([f"in[{item[0]}] * {item[1]}" for item in row]) or "0"
                
                f.write(f"    ({fmt(const['A'])}) * ({fmt(const['B'])}) === ({fmt(const['C'])});\n")
            f.write("\n    out <== in[0];\n}\ncomponent main = OptionZK();")

    def generate_proof(self):
        """一键生成 Witness + 生成 Proof"""
        # 1. 准备 input.json
        input_json_path = os.path.join(self.build_dir, "input.json")
        try:
            with open(self.ir_path, 'r') as f:
                ir_data = json.load(f)
            with open(input_json_path, 'w') as f:
                # Circom 期望的输入格式
                json.dump({"in": ir_data["witness"]}, f)
        except FileNotFoundError:
            print(f"❌ 找不到 IR 文件: {self.ir_path}，请先执行编译。")
            return

        # 2. 生成 Witness (.wtns)
        # 注意路径：setup_zkp.sh 会在 Build 下生成 circuit_js 文件夹
        wasm_path = os.path.join(self.build_dir, "circuit_js", "circuit.wasm")
        gen_js = os.path.join(self.build_dir, "circuit_js", "generate_witness.js")
        wtns_path = os.path.join(self.build_dir, "witness.wtns")

        if not os.path.exists(gen_js):
            print("❌ 找不到 Witness 生成脚本，请确认已成功运行 Security/setup_zkp.sh")
            return

        witness_cmd = f"node {gen_js} {wasm_path} {input_json_path} {wtns_path}"
        if not self.run_cmd(witness_cmd, "计算 Witness"): return

        # 3. 生成 Proof
        zkey = os.path.join(self.params_dir, "circuit_final.zkey")
        proof_json = os.path.join(self.output_dir, "proof.json")
        public_json = os.path.join(self.output_dir, "public.json")

        if not os.path.exists(zkey):
            print("❌ 找不到 zkey，请先运行 Security/setup_zkp.sh")
            return

        prove_cmd = f"snarkjs groth16 prove {zkey} {wtns_path} {proof_json} {public_json}"
        if self.run_cmd(prove_cmd, "生成 ZK 证明"):
            print(f"✅ 证明已存至: {proof_json}")

    def verify_proof(self):
        """验证证明"""
        vkey = os.path.join(self.params_dir, "verification_key.json")
        pub = os.path.join(self.output_dir, "public.json")
        proof = os.path.join(self.output_dir, "proof.json")

        if not os.path.exists(vkey):
            print("❌ 找不到验证密钥，请先完成初始化设置。")
            return

        verify_cmd = f"snarkjs groth16 verify {vkey} {pub} {proof}"
        if self.run_cmd(verify_cmd, "验证证明"):
            print("🚀 [ 验证通过 ]：该定价计算结果真实有效。")

# --- 3. 主程序 ---
def main():
    workflow = ZKWorkflow()
    
    # 模拟用户输入
    user_inputs = {
        "S0": 100.0, "K": 100.0, "T": 1.0, 
        "r": 0.05, "sigma": 0.2, "iterations": 10
    }

    print("--- OptionZK 一键式自动化流程 ---")
    
    # 第一阶段：编译
    rg = R1CSGenerator()
    translator = ZKTranslator(rg)
    translator.compile(inputs=user_inputs, output_path=workflow.ir_path)
    workflow.convert_to_circom()

    # 第二阶段：交互
    while True:
        print("\n请选择操作:")
        print("1. 生成 ZK 证明 (Prove)")
        print("2. 验证 ZK 证明 (Verify)")
        print("q. 退出")
        
        choice = input("👉 选择: ").strip().lower()
        if choice == '1':
            workflow.generate_proof()
        elif choice == '2':
            workflow.verify_proof()
        elif choice == 'q':
            break

if __name__ == "__main__":
    main()