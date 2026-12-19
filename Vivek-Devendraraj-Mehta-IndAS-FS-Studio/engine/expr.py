"""Safe arithmetic expressions for config-driven ratios (no eval). Supports + - * / ( ), names and SUB(code, 'sub-head')."""
import ast

_OPS = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/"}


def _parse(expr):
    return ast.parse(expr, mode="eval").body


def evaluate(expr, value_of, sub_of, tokens):
    def ev(node):
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            a, b = ev(node.left), ev(node.right)
            if a is None or b is None:
                return None
            op = type(node.op)
            if op is ast.Add:
                return a + b
            if op is ast.Sub:
                return a - b
            if op is ast.Mult:
                return a * b
            return None if b == 0 else a / b
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            v = ev(node.operand)
            return None if v is None else -v
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.Name):
            if node.id in tokens:
                return evaluate(tokens[node.id], value_of, sub_of, tokens)
            return value_of(node.id)
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "SUB":
            return sub_of(node.args[0].id, node.args[1].value)
        raise ValueError(f"Unsupported expression element in: {expr}")
    return ev(_parse(expr))


def to_excel(expr, ref_of, sub_ref_of, tokens):
    def tx(node):
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            return f"({tx(node.left)}{_OPS[type(node.op)]}{tx(node.right)})"
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return f"(-{tx(node.operand)})"
        if isinstance(node, ast.Constant):
            return str(node.value)
        if isinstance(node, ast.Name):
            if node.id in tokens:
                return f"({to_excel(tokens[node.id], ref_of, sub_ref_of, tokens)})"
            return ref_of(node.id)
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "SUB":
            return sub_ref_of(node.args[0].id, node.args[1].value)
        raise ValueError(f"Unsupported expression element in: {expr}")
    return tx(_parse(expr))
