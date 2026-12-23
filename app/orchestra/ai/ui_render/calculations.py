"""Bounded arithmetic for response tools. Never execute model-provided code."""
import ast
from datetime import date
from decimal import Decimal, DecimalException, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, localcontext
import re


CALCULATION_HELP = (
    "Up to 8 expressions of 120 characters. Use + - * /, parentheses, min, max, abs, floor, ceil, "
    "round(x,places), %, thousand, lakh, million, crore, billion. No grouping commas. "
    "Use price(quantity,quantity_unit,rate,rate_unit) for unit pricing, e.g. price(500,g,12,kg). "
    "Both price and convert(value,from,to) use bare unit names within one group: "
    "mm cm m km inch ft yd mi; sqmm sqcm sqm sqft sqyd sqkm acre ha; mg g kg oz lb; "
    "ml l cuft cbm; sec minute hour day week. Example round(convert(15-12,sqm,sqft)*120,2). "
    "For a maximum whole rate use floor((budget-reserve)/convert(quantity,from,to)) with numeric inputs. "
    "payment(principal,annual_rate,months) e.g. payment(10000,6%,12) for fixed monthly amortization. "
    "days(20240101,20240201) is elapsed calendar days, end exclusive."
)

# Exact factors relative to m, m², kg, litre and second. No arbitrary unit expressions.
_GROUPS = (
    dict(mm=".001", cm=".01", m="1", km="1000", inch=".0254", ft=".3048", yd=".9144", mi="1609.344"),
    dict(sqmm=".000001", sqcm=".0001", sqm="1", sqft=".09290304", sqyd=".83612736",
         sqkm="1000000", acre="4046.8564224", ha="10000"),
    dict(mg=".000001", g=".001", kg="1", oz=".028349523125", lb=".45359237"),
    dict(ml=".001", l="1", cuft="28.316846592", cbm="1000"),
    dict(sec="1", minute="60", hour="3600", day="86400", week="604800"),
)
_UNITS = {name: (group, Decimal(factor)) for group, units in enumerate(_GROUPS)
          for name, factor in units.items()}


def same_dimension(first, second):
    return first in _UNITS and second in _UNITS and _UNITS[first][0] == _UNITS[second][0]


def _unit(node):
    if isinstance(node, ast.Name) and node.id in _UNITS:
        return _UNITS[node.id]
    raise ValueError("Unknown unit")


def _integer(number, low, high):
    if low <= number <= high and number == number.to_integral_value():
        return int(number)
    raise ValueError("Expected a bounded integer")


def _payment(principal, annual_rate, months):
    n = _integer(months, 1, 1200)
    if principal < 0 or not 0 <= annual_rate <= 1:
        raise ValueError("Invalid loan inputs")
    if not annual_rate:
        return principal / n
    monthly = annual_rate / 12
    return principal * monthly / (1 - (1 + monthly) ** -n)


def _date(number):
    digits = str(_integer(number, 10000101, 99991231))
    return date(int(digits[:4]), int(digits[4:6]), int(digits[6:]))


_SCALE = {'': 1, '%': Decimal('.01'), 'thousand': 1000, 'lakh': 100000, 'million': 1000000,
          'crore': 10000000, 'billion': 1000000000}
_LITERAL = re.compile(r'(?<![\w.])(\d+(?:\.\d+)?|\.\d+)(?:\s*(%|(?:thousand|lakh|million|crore|billion)\b))?', re.I)


def expression_tree(expression):
    text = expression.strip().lower().translate(str.maketrans({'×': '*', '÷': '/', '−': '-'}))
    if re.search(r'[^a-z0-9\s.,+*/()%\-]|\*\*|//|\d[eE]|_', text):
        raise ValueError("Invalid expression")

    def literal(match):
        return format(Decimal(match[1]) * _SCALE[match[2] or ''], 'f')

    with localcontext() as ctx:
        ctx.prec = 64
        text = _LITERAL.sub(literal, text)
    return ast.parse(text, mode='eval').body, text


def calculate(expression, *, steps=None):
    """Evaluate bounded decimal arithmetic; allow only fixed operations and unit labels."""
    if not isinstance(expression, str) or not 1 <= len(expression) <= 120:
        return None

    def value(node):
        result = evaluate(node)
        if steps is not None and isinstance(node, (ast.BinOp, ast.Call)) and node is not root:
            # Provide display amounts without rounding inputs to subsequent operations.
            if result.is_finite() and abs(result.adjusted()) < 40 and len(steps) < 8:
                steps[ast.get_source_segment(text, node)] = format(
                    result.quantize(Decimal(".01"), rounding=ROUND_HALF_UP), "f")
        return result

    def evaluate(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return Decimal(ast.get_source_segment(text, node))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            operand = value(node.operand)
            return -operand if isinstance(node.op, ast.USub) else operand
        if isinstance(node, ast.BinOp):
            left, right = value(node.left), value(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                return left / right
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
            name, args = node.func.id, node.args
            if name in ('min', 'max') and 2 <= len(args) <= 8:
                return (min if name == 'min' else max)(value(arg) for arg in args)
            if (name, len(args)) in (('convert', 3), ('price', 4)):
                group, source = _unit(args[1])
                target_group, target = _unit(args[-1])
                if group != target_group:
                    raise ValueError("Incompatible units")
                rate = value(args[2]) if name == 'price' else Decimal(1)
                return value(args[0]) * source * rate / target
            if name == 'payment' and len(args) == 3:
                return _payment(*(value(arg) for arg in args))
            if name == 'days' and len(args) == 2:
                return Decimal((_date(value(args[1])) - _date(value(args[0]))).days)
            if name == 'round' and len(args) in (1, 2):
                places = _integer(value(args[1]), 0, 12) if len(args) == 2 else 0
                return value(args[0]).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
            if name == 'abs' and len(args) == 1:
                return abs(value(args[0]))
            if name in ('floor', 'ceil') and len(args) == 1:
                return value(args[0]).to_integral_value(rounding=ROUND_FLOOR if name == 'floor' else ROUND_CEILING)
        raise ValueError('Unsupported calculation')

    try:
        with localcontext() as ctx:
            ctx.prec = 64
            root, text = expression_tree(expression)
            result = value(root)
            return format(result.normalize(), 'f') if abs(result.adjusted()) <= 200 else None
    except (DecimalException, SyntaxError, ValueError, TypeError):
        return None


def calculation_result(expression):
    steps = {}
    result = calculate(expression, steps=steps)
    response = {"expression": expression, "value": result}
    if result is not None and steps:
        response["intermediate_display_only_2dp"] = steps
    return response
