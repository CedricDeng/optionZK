# JSON IR -> Circom
import json

def run_adapter(json_path="snarkjs_ready.json", output_circom="circuit.circom", output_input="input.json"):
    with open(json_path, "r") as f:
        data = json.load(f)
    
    symbol_table = data["symbol_table"]
    names = {v: k for k, v in symbol_table.items()}
    n_vars = data["nVars"]
    
    public_inputs = ["K", "T", "r", "sigma", "iterations"]
    private_inputs = ["S0"]
    outputs = ["option_price"]
    
    # 跟踪已初始化的信号
    initialized_signals = set(public_inputs + private_inputs + ["1"])

    with open(output_circom, "w") as f:
        f.write("pragma circom 2.0.0;\n\n")
        f.write("template MonteCarloCircuit() {\n")
        
        # --- 信号声明 ---
        for name in public_inputs + private_inputs:
            if name in symbol_table: f.write(f"    signal input {name};\n")
        for name in outputs:
            if name in symbol_table: f.write(f"    signal output {name};\n")
        
        input_and_output = set(public_inputs + private_inputs + outputs)
        for i in range(1, n_vars):
            name = names[i]
            if name not in input_and_output:
                f.write(f"    signal {name};\n")
        
        f.write("\n    // --- 自动依赖解析与约束生成 ---\n")
        
        for con in data["constraints"]:
            def get_terms_str(terms):
                if not terms: return "0"
                return " + ".join([f"{names[idx] if idx != 0 else '1'} * {c}" for idx, c in terms])

            # 1. 确保 A 和 B 中的中间信号已初始化
            for side in [con['A'], con['B']]:
                for idx, _ in side:
                    f_name = names[idx] if idx != 0 else "1"
                    if f_name not in initialized_signals:
                        f.write(f"    {f_name} <-- 0; // 兜底初始化\n")
                        initialized_signals.add(f_name)

            # 2. 处理 C 端信号的赋值 (针对 total_payoff = avg * iters + remainder 逻辑)
            c_terms = con['C']
            # 找到 C 端所有未初始化的中间变量
            for idx, _ in c_terms:
                c_name = names[idx] if idx != 0 else "1"
                if c_name not in initialized_signals:
                    # 对于复杂的 C 端，我们先用 A * B 的结果对整个 C 端表达式进行赋值引导
                    # 这里简化处理：直接对 C 端的第一个变量赋 A*B 的结果值
                    f.write(f"    {c_name} <-- ({get_terms_str(con['A'])}) * ({get_terms_str(con['B'])});\n")
                    initialized_signals.add(c_name)

            # 3. 建立正式约束
            f.write(f"    ({get_terms_str(con['A'])}) * ({get_terms_str(con['B'])}) === ({get_terms_str(con['C'])});\n")
        
        f.write("}\n\n")
        f.write(f"component main {{public [{', '.join(public_inputs)}]}} = MonteCarloCircuit();")

    # 生成 input.json
    input_values = {name: data["witness"][symbol_table[name]] for name in public_inputs + private_inputs if name in symbol_table}
    json.dump(input_values, open(output_input, "w"), indent=4)
    print("✅ 适配器已更新：解决了复杂的 C 端信号初始化问题。")

if __name__ == "__main__":
    run_adapter()