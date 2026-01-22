# 矩阵生成器

class R1CSGenerator:
    """
    后端：管理变量索引分配和 R1CS 矩阵存储
    """
    def __init__(self):
        # 索引 0 必须预留给常数 1
        self.symbol_table = {"1": 0} 
        self.next_idx = 1
        self.constraints = [] # 存储为 (A_row, B_row, C_row)

    def get_var(self, name):
        """分配或获取变量的全局索引"""
        if name not in self.symbol_table:
            self.symbol_table[name] = self.next_idx
            self.next_idx += 1
        return self.symbol_table[name]

    def add_constraint(self, A_terms, B_terms, C_terms):
        """
        添加一行 R1CS 约束: (Σ a_i * w_i) * (Σ b_i * w_i) = (Σ c_i * w_i)
        terms 格式: [(变量名, 系数), ...]
        """
        a_row = [(self.get_var(name), coeff) for name, coeff in A_terms]
        b_row = [(self.get_var(name), coeff) for name, coeff in B_terms]
        c_row = [(self.get_var(name), coeff) for name, coeff in C_terms]
        self.constraints.append((a_row, b_row, c_row))

    def export(self):
        return self.constraints, self.symbol_table