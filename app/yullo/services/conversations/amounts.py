"""Check monetary calculations within one Aura reply, before showing or storing text."""
import ast
from decimal import Decimal, DecimalException, ROUND_HALF_UP, localcontext
import re
import structlog

from app.orchestra.ai.ui_render.calculations import calculation_result, expression_tree, same_dimension

logger = structlog.get_logger()
_INTENT = re.compile(
    r"\b(calculat\w*|recomput\w*|recalculat\w*|afford\w*|financ\w*|budget|cap|"
    r"balances?|saving[s]?|save|discount\w*|install?ments?|payments?|monthly|deposit|"
    r"surplus|shortfall|principal|remain(?:s|ing)?|total|cost|difference|how much|price both|"
    r"round(?:ed|ing)?|ceilings?|over budget|interest|plus|minus|split)\b|\d\s*%", re.I)
_SCALE = {'': 1, 'k': 1000, 'thousand': 1000, 'lakh': 100000, 'lakhs': 100000,
          'million': 1000000, 'crore': 10000000, 'crores': 10000000, 'billion': 1000000000}
_CURRENCY = r'(?:[₹$£€]|\b(?:INR|USD|EUR|GBP|Rs\.?)\s*)'
_FIGURE = r'(\d[\d,]*(?:\.\d+)?)\s*(thousand|lakhs?|crores?|million|billion|k)?\b'
_MONEY = re.compile(_CURRENCY + r'\s*[−+\-]?\s*' + _FIGURE, re.I)
_SUFFIX = re.compile(r'(?<![\w.,])' + _FIGURE + r'\s*(?:rupees?|dollars?|INR|USD|EUR|GBP)\b', re.I)
_INLINE = re.compile(r'\[\[calc:([^\[\]\n]{1,120})\]\]', re.I)
_UNCHECKED = "I couldn’t verify the calculation against the inputs. Please confirm the quantities, units and rate."


def _amounts(text):
    text = text.replace('*', '')
    for pattern in (_MONEY, _SUFFIX):
        for match in pattern.finditer(text):
            digits, scale = match.groups()
            if len(digits) > 40:
                raise ValueError('Amount too long')
            factor = _SCALE[(scale or '').lower()]
            yield Decimal(digits.replace(',', '')) * factor, Decimal(factor).scaleb(-len(digits.partition('.')[2]))


# Capture denominators only from current authorized evidence, never old replies.
_RATE = re.compile(
    _CURRENCY + r'\s*(\d[\d,]*(?:\.\d+)?)\s*(?:/|per\s+)\s*'
    r'((?:sq(?:uare)?\.?\s*)(?:ft|foot|feet|m|mtr|metres?|meters?)|ft²|m²|kg|g|ml|l|km|m|ft|hour|day)\b',
    re.I)


_QUANTITY = re.compile(
    r'(?<![\w.,])([0-9]{1,12}(?:\.[0-9]{1,10})?)\s*'
    r'(sq(?:uare)?\.?\s*(?:ft|foot|feet|m|mtr|metres?|meters?)|ft²|m²|kg|g|ml|l|km|m|ft|hour|day)\b',
    re.I)


def _rate_unit(raw):
    unit = re.sub(r'[.\s]', '', raw.lower())
    if unit.startswith('sq') or unit.endswith('²'):
        return 'sqft' if unit.endswith(('ft', 'foot', 'feet', 'ft²')) else 'sqm'
    return unit


class AmountCheck:
    def __init__(self, question, history):
        self.inputs = [question] + [entry.message[:500] for entry in history[-48:]
                                    if entry.role == 'user' and isinstance(entry.message, str)]
        self.results = []
        self.rates = {}
        self.quantities = {}
        self.compare_next = bool(re.search(r'\b(?:one|1)\s+(?:rupee\s+|unit\s+)?(?:more|higher|above)\b', question, re.I))

    def observe(self, pack):
        texts = [str(f.get('value', '')) for f in pack.structured_facts]
        texts.extend(p['content'] for p in pack.passages)
        self.inputs.extend(texts)
        for text in texts:
            for digits, unit in _QUANTITY.findall(text):
                self.quantities.setdefault(Decimal(digits), set()).add(_rate_unit(unit))
            for digits, unit in _RATE.findall(text):
                if len(digits) < 32:
                    self.rates.setdefault(Decimal(digits.replace(',', '')), set()).add(_rate_unit(unit))

    def calculate(self, expression):
        result = calculation_result(expression)
        if not (self.rates or self.quantities) or result['value'] is None:
            return result
        # Only inspect the already validated arithmetic tree, with scales normalized.
        tree, text = expression_tree(expression)
        def literal(node):
            if isinstance(node, ast.Constant):
                return Decimal(ast.get_source_segment(text, node))
            return None
        for node in ast.walk(tree):
            if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
                for unit_price, quantity in ((node.left, node.right), (node.right, node.left)):
                    units = self.rates.get(literal(unit_price))
                    if units and not (isinstance(quantity, ast.Call) and quantity.func.id == 'convert'
                                      and quantity.args[-1].id in units):
                        return {'expression': expression, 'value': None,
                                'error': 'Use price with original quantity unit and source rate denominator.'}
            if isinstance(node, ast.Call) and node.func.id in ('convert', 'price'):
                quantity_units = self.quantities.get(literal(node.args[0]), set())
                quantity_units = {u for u in quantity_units if same_dimension(u, node.args[1].id)}
                if len(quantity_units) == 1 and node.args[1].id not in quantity_units:
                    return {'expression': expression, 'value': None,
                            'error': 'Quantity unit conflicts with source. Check the original value and unit.'}
            if isinstance(node, ast.Call) and node.func.id == 'price':
                units = self.rates.get(literal(node.args[2]))
                if units and node.args[-1].id not in units:
                    return {'expression': expression, 'value': None, 'error': 'Rate denominator conflicts with source.'}
        return result

    def check(self, answer):
        # No model call. Expressions are evaluated by the same bounded Decimal parser as the tool.
        try:
            with localcontext() as ctx:
                ctx.prec = 64
                count = 0
                def render(match):
                    nonlocal count
                    count += 1
                    if count > 12:
                        raise ValueError('Too many expressions')
                    result = self.calculate(match[1])
                    if result['value'] is None:
                        raise ValueError('Invalid calculation')
                    self.results.append(result)
                    return result['value']
                answer = _INLINE.sub(render, answer)
                if '[[calc:' in answer.lower():
                    raise ValueError('Incomplete expression')
                amounts = list(_amounts(answer))
                if not amounts:
                    return answer
                supported = {n for text in self.inputs for n, _ in _amounts(text)}
                for result in self.results:
                    if result['value'] is not None:
                        number = Decimal(result['value'])
                        supported.add(abs(number))
                        if self.compare_next and result['expression'].lower().strip().startswith('floor('):
                            supported.add(number + 1)
                        supported.update(abs(Decimal(n)) for n in result.get('intermediate_display_only_2dp', {}).values())
                for amount, step in amounts:
                    if amount not in supported and not any(
                        (n / step).to_integral_value(rounding=ROUND_HALF_UP) * step == amount for n in supported
                    ):
                        raise ValueError('Unsupported amount')
                return answer
        except (ValueError, DecimalException):
            logger.warning('aura.amount_unverified', calculations=len(self.results))
            return _UNCHECKED


def requires_amount_check(question):
    return bool(_INTENT.search(question))
