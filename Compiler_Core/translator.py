import json
import random
import math
import os

class ZKTranslator:
    def __init__(self, r1cs_gen, scale=10**6, table_path='data/tables.json'):
        """
        中端转义器：负责逻辑转写、数值量化及误差对齐
        """
        self.rg = r1cs_gen
        self.scale = scale
        self.witness_values = {}
        
        # 默认公开变量列表
        self.default_public = ["K", "T", "r", "sigma", "iterations", "option_price"]

        # 加载 exp 查找表
        try:
            with open(table_path, 'r') as f:
                data = json.load(f)
                self.exp_table = data.get("exp", {})
        except FileNotFoundError:
            # 自动生成 100 步长的 exp 查找表
            self.exp_table = {str(i): int(math.exp(i / 100) * self.scale) for i in range(-500, 501)}

    # --- 内部逻辑处理 ---

    def _lookup_exp(self, val_name, result_name):
        """查找表模拟：获取量化后的 exp 结果"""
        val_idx = self.rg.get_var(val_name)
        raw_val = self.witness_values[val_idx] / self.scale
        index = str(int(round(raw_val * 100)))
        if index not in self.exp_table:
            keys = [int(k) for k in self.exp_table.keys()]
            index = str(max(min(keys), int(index)))
        lookup_res = self.exp_table[index]
        self.witness_values[self.rg.get_var(result_name)] = lookup_res
        return lookup_res

    def _log_witness(self, name, val, is_quantized=True):
        """记录变量值，使用 round 减少浮点转换初期的微小偏差"""
        idx = self.rg.get_var(name)
        final_val = int(round(val * self.scale)) if is_quantized else int(val)
        self.witness_values[idx] = final_val
        return name

    # --- 核心编译流程 ---

    def translate_monte_carlo(self, inputs):
        """
        [逻辑层] 构建严格对齐的 R1CS 约束并计算整数 Witness
        """
        self.witness_values = {}
        S0, K, T, r, sigma = inputs['S0'], inputs['K'], inputs['T'], inputs['r'], inputs['sigma']
        iters = inputs['iterations']
        
        # 1. 基础量化初始化
        self._log_witness("1", 1.0)
        self._log_witness("S0", S0)
        self._log_witness("K", K)
        self._log_witness("r", r)
        self._log_witness("T", T)
        self._log_witness("sigma", sigma)
        self._log_witness("iterations", iters, is_quantized=False)

        # 2. 计算 sigma^2：约束为 sigma * sigma = sigma_sq * scale
        sigma_q = self.witness_values[self.rg.get_var("sigma")]
        sigma_sq_q = (sigma_q * sigma_q) // self.scale
        self.witness_values[self.rg.get_var("sigma_sq")] = sigma_sq_q
        self.rg.add_constraint([("sigma", 1)], [("sigma", 1)], [("sigma_sq", self.scale)])

        # 3. 预计算项（浮点转量化）
        nudt_val = (r - 0.5 * sigma**2) * T
        self._log_witness("nudt", nudt_val)
        sigdt_val = sigma * math.sqrt(T)
        self._log_witness("sigdt", sigdt_val)

        total_payoff_q = 0
        
        # 4. 蒙特卡洛循环
        for i in range(iters):
            z = random.gauss(0, 1)
            self._log_witness(f"z_{i}", z)
            
            # 严格整数对齐：sigdt * z = sz * scale
            sigdt_q = self.witness_values[self.rg.get_var("sigdt")]
            z_q = self.witness_values[self.rg.get_var(f"z_{i}")]
            sz_q = (sigdt_q * z_q) // self.scale
            self.witness_values[self.rg.get_var(f"sz_{i}")] = sz_q
            self.rg.add_constraint([("sigdt", 1)], [(f"z_{i}", 1)], [(f"sz_{i}", self.scale)])
            
            # exp_arg = nudt + sz (加法不需要对齐 scale)
            nudt_q = self.witness_values[self.rg.get_var("nudt")]
            exp_arg_q = nudt_q + sz_q
            self.witness_values[self.rg.get_var(f"exp_arg_{i}")] = exp_arg_q
            
            # 查表得到 exp 结果
            exp_res_q = self._lookup_exp(f"exp_arg_{i}", f"exp_res_{i}")
            
            # 计算 ST：S0 * exp_res = ST * scale
            S0_q = self.witness_values[self.rg.get_var("S0")]
            st_q = (S0_q * exp_res_q) // self.scale
            self.witness_values[self.rg.get_var(f"ST_{i}")] = st_q
            self.rg.add_constraint([("S0", 1)], [(f"exp_res_{i}", 1)], [(f"ST_{i}", self.scale)])

            # 比较与 Payoff 逻辑
            K_q = self.witness_values[self.rg.get_var("K")]
            b_val = 1 if st_q > K_q else 0
            self._log_witness(f"b_{i}", b_val, is_quantized=False)
            
            payoff_q = (st_q - K_q) if b_val == 1 else 0
            self.witness_values[self.rg.get_var(f"payoff_{i}")] = payoff_q

            # 约束：b*(b-1)=0 确保 b 为布尔值
            self.rg.add_constraint([(f"b_{i}", 1)], [(f"b_{i}", 1), ("1", -1)], [("1", 0)])
            # 约束：b*(ST - K) = payoff
            self.rg.add_constraint([(f"b_{i}", 1)], [(f"ST_{i}", 1), ("K", -1)], [(f"payoff_{i}", 1)])
            
            total_payoff_q += payoff_q

        # 5. 计算均值：avg * iters = total - remainder
        self.witness_values[self.rg.get_var("total_payoff")] = total_payoff_q
        avg_payoff_q = total_payoff_q // iters
        remainder = total_payoff_q % iters
        self.witness_values[self.rg.get_var("avg_payoff")] = avg_payoff_q
        self.witness_values[self.rg.get_var("remainder")] = remainder
        self.rg.add_constraint([("avg_payoff", 1)], [("iterations", 1)], [("total_payoff", 1), ("remainder", -1)])

        # 6. 折现计算
        self._log_witness("neg_rt", -r * T)
        df_q = self._lookup_exp("neg_rt", "discount_factor")
        
        # 约束：df * avg = price * scale
        price_q = (df_q * avg_payoff_q) // self.scale
        self.witness_values[self.rg.get_var("option_price")] = price_q
        self.rg.add_constraint([("discount_factor", 1)], [("avg_payoff", 1)], [("option_price", self.scale)])
        
        return self.witness_values

    def compile(self, inputs, public_names=None, output_path="snarkjs_ready.json"):
        """
        [封装层] 一键完成编译、重排、重映射与导出
        """
        if public_names is None:
            public_names = self.default_public
            
        witness_dict = self.translate_monte_carlo(inputs)
        constraints, symbol_table = self.rg.export()
        
        w_final = []
        new_symbol_table = {}
        
        # 排序：1, Public, Others
        new_symbol_table["1"] = 0
        w_final.append(witness_dict[symbol_table["1"]])
        
        for name in public_names:
            if name in symbol_table:
                new_symbol_table[name] = len(w_final)
                w_final.append(witness_dict[symbol_table[name]])
        
        for name, old_idx in symbol_table.items():
            if name != "1" and name not in public_names:
                new_symbol_table[name] = len(w_final)
                w_final.append(witness_dict[old_idx])

        # 矩阵索引重映射
        final_constraints = []
        old_to_name = {v: k for k, v in symbol_table.items()}
        
        for a_row, b_row, c_row in constraints:
            def remap(row):
                return [[new_symbol_table[old_to_name[old_idx]], coeff] for old_idx, coeff in row]
            final_constraints.append({
                "A": remap(a_row), "B": remap(b_row), "C": remap(c_row)
            })

        final_output_path = os.path.abspath(output_path)
        os.makedirs(os.path.dirname(final_output_path), exist_ok=True)

        snark_data = {
            "protocol": "groth16",
            "curve": "bn128",
            "nPublic": len(public_names),
            "nVars": len(w_final),
            "witness": [str(x) for x in w_final],
            "constraints": final_constraints,
            "symbol_table": new_symbol_table
        }

        with open(final_output_path, "w", encoding="utf-8") as f:
            json.dump(snark_data, f, indent=4)
            f.flush()
            os.fsync(f.fileno())
            
        print(f"✅ 编译成功! 路径: {final_output_path}")
        return final_output_path