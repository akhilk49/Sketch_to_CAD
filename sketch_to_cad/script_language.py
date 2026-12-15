"""Small interpreted CadQuery language. Never compile/exec/eval model Python.

AST checks are a language boundary, not a sandbox for arbitrary Python. Only
explicit constructors and type-specific modelling methods are dispatched.
"""
import ast
from functools import lru_cache
import inspect
import math
import operator

CONSTRUCTORS = {
    "cq.Workplane", "cq.Vector", "cq.Sketch", "cq.Edge.makeLine",
    "cq.Edge.makeSpline", "cq.Edge.makeThreePointArc", "cq.Edge.makeCircle",
    "cq.Edge.makeEllipse", "cq.Wire.assembleEdges", "cq.Wire.makePolygon",
    "cq.Face.makeFromWires", "cq.Solid.makeLoft", "cq.Solid.makeBox",
    "cq.Solid.makeCylinder", "cq.Solid.makeCone", "cq.Solid.makeSphere",
}
WORKPLANE_METHODS = set("box sphere cylinder cone rect circle ellipse polygon polyline spline lineTo moveTo move line hLine vLine threePointArc radiusArc tangentArcPoint close wire toPending add newObject extrude loft revolve sweep cut union intersect hole cboreHole cskHole cutBlind cutThruAll faces edges vertices fillet chamfer shell workplane transformed translate rotate mirror center pushPoints sketch val".split())
SKETCH_METHODS = set("rect circle ellipse polygon segment arc spline close assemble vertices edges fillet chamfer finalize".split())
SHAPE_METHODS = set("cut fuse intersect translate rotate mirror fillet chamfer".split())
METHODS = WORKPLANE_METHODS | SKETCH_METHODS | SHAPE_METHODS | {"append"}
MATH_CALLS = {"sin", "cos", "tan", "sqrt", "radians", "degrees", "atan2"}
BINOPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
          ast.Div: operator.truediv}
RESERVED = {"cq", "math", "range", "abs", "min", "max"}


def signature_reference():
    """Exact CadQuery parameter names for every allowed call, for the model prompt."""
    import cadquery as cq
    lines = []
    for path in sorted(CONSTRUCTORS):
        names = keyword_names(path=path)
        if path == "cq.Vector":
            lines.append("cq.Vector(x, y, z)")
            continue
        lines.append(f"{path}({', '.join(names)})" if names is not None else f"{path}(several call forms)")
    for title, cls, methods in (("Workplane", cq.Workplane, WORKPLANE_METHODS), ("Sketch", cq.Sketch, SKETCH_METHODS),
                                ("Solid/Shape", cq.Solid, SHAPE_METHODS)):
        parts = []
        for method in sorted(methods):
            if not hasattr(cls, method):
                continue
            names = _parameters(getattr(cls, method))
            parts.append(f".{method}({', '.join(names)})" if names is not None else f".{method}(several call forms)")
        lines.append(title + " methods: " + " ".join(parts))
    return "\n".join(lines)


def dotted(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = dotted(node.value)
        return parent + "." + node.attr if parent else ""
    return ""


def _parameters(function):
    """Keyword names a trusted CadQuery callable accepts; None when it cannot be checked
    (several overloaded call forms, **kwargs, or no introspectable signature)."""
    if type(function).__module__.startswith("multimethod"):
        return None
    try:
        signature = inspect.signature(function)
    except (TypeError, ValueError):
        return None
    if any(p.kind is p.VAR_KEYWORD for p in signature.parameters.values()):
        return None
    return tuple(p.name for p in signature.parameters.values()
                 if p.name not in {"self", "cls"} and p.kind in (p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY))


@lru_cache(maxsize=None)
def keyword_names(path=None, method=None):
    """Accepted keyword names for an allowed constructor path or method name."""
    import cadquery as cq
    if path is not None:
        target = cq
        for part in path.split(".")[1:]:
            target = getattr(target, part)
        if path in {"cq.Workplane", "cq.Sketch"}:
            target = target.__init__
        return _parameters(target)
    names = set()
    for cls, methods in ((cq.Workplane, WORKPLANE_METHODS), (cq.Sketch, SKETCH_METHODS), (cq.Solid, SHAPE_METHODS),
                         (cq.Shape, SHAPE_METHODS)):
        if method in methods and hasattr(cls, method):
            accepted = _parameters(getattr(cls, method))
            if accepted is None:
                return None
            names.update(accepted)
    return tuple(sorted(names))


def _check_keywords(node):
    if not node.keywords or not isinstance(node.func, ast.Attribute):
        return
    path = dotted(node.func)
    if path in CONSTRUCTORS:
        label, accepted = path, keyword_names(path=path)
    elif node.func.attr in METHODS - {"append"} and not path.startswith("math."):
        label, accepted = "." + node.func.attr, keyword_names(method=node.func.attr)
    else:
        return
    if accepted is None:
        return
    unknown = [k.arg for k in node.keywords if k.arg not in accepted]
    if unknown:
        raise ValueError(f"{label}() has no keyword argument {unknown[0]!r}. "
                         f"Valid keywords: {', '.join(accepted) or 'none'}.")


def variable(name):
    if name.startswith("_") or not name.isidentifier() or name in RESERVED:
        raise ValueError("Script variable name is reserved or private.")


def validate_script(source: str) -> ast.Module:
    if not isinstance(source, str) or not 1 <= len(source.encode("utf-8")) <= 32_000:
        raise ValueError("CAD script must be nonempty and at most 32 KB.")
    try:
        tree = ast.parse(source)
    except (SyntaxError, RecursionError):
        raise ValueError("CAD script has invalid or excessively nested syntax.") from None
    nodes = list(ast.walk(tree))
    if len(nodes) > 4096:
        raise ValueError("CAD script exceeds the AST size limit.")
    allowed = (ast.Module, ast.Import, ast.alias, ast.Assign, ast.Expr, ast.For,
               ast.Name, ast.Load, ast.Store, ast.Constant, ast.List, ast.Tuple,
               ast.Call, ast.keyword, ast.Attribute, ast.BinOp, ast.UnaryOp,
               ast.USub, ast.UAdd, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Subscript)
    for node in nodes:
        if not isinstance(node, allowed):
            raise ValueError(f"CAD script syntax is not allowed: {type(node).__name__}.")
        if isinstance(node, ast.Import):
            if len(node.names) != 1 or (node.names[0].name, node.names[0].asname) not in {("cadquery", "cq"), ("math", None)}:
                raise ValueError("Only import cadquery as cq and import math are accepted.")
        if isinstance(node, ast.Assign):
            if len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name):
                raise ValueError("Only assignment to a single variable is allowed.")
            variable(node.targets[0].id)
        if isinstance(node, ast.For):
            if not isinstance(node.target, ast.Name) or node.orelse:
                raise ValueError("Only bounded simple for loops are allowed.")
            variable(node.target.id)
        if isinstance(node, ast.Name) and node.id.startswith("_"):
            raise ValueError("Private names are forbidden.")
        if isinstance(node, ast.Attribute):
            if node.attr.startswith("_"):
                raise ValueError("Private attributes are forbidden.")
            # Attributes are never evaluated as Python attribute access. Calls
            # below resolve exact constructor names or type-specific methods.
            if node.attr not in METHODS | MATH_CALLS | {"pi"} and dotted(node) not in CONSTRUCTORS | {"cq.Edge", "cq.Wire", "cq.Face", "cq.Solid"}:
                raise ValueError(f"CAD attribute is not allowed: {node.attr}.")
        if isinstance(node, ast.Call):
            if any(k.arg is None or k.arg.startswith("_") for k in node.keywords):
                raise ValueError("Expanded/private keyword arguments are forbidden.")
            if isinstance(node.func, ast.Name):
                if node.func.id not in {"range", "abs", "min", "max"}:
                    raise ValueError("Unapproved function call.")
            elif not isinstance(node.func, ast.Attribute):
                raise ValueError("Only named CAD calls are allowed.")
            _check_keywords(node)
    if not any(isinstance(n, ast.Assign) and n.targets[0].id == "result" for n in nodes):
        raise ValueError("CAD script must assign its final model to result.")
    return tree


# Work caps for one script run. Founder raised them on 2 Dec 2026 (from 10000 steps / 256
# calls) after a legitimate table-driven script needed ~10800 steps, then calls to 1024 when
# an exact-arc version of the same part needed ~541 calls; the separate worker's Job Object
# time/memory limits are unchanged and still bound real cost.
MAX_STEPS = 50000
MAX_CALLS = 1024


class Interpreter:
    def __init__(self):
        self.variables = {}
        self.steps = 0
        self.calls = 0

    def checked(self, value):
        if isinstance(value, (int, float)) and (not math.isfinite(value) or abs(value) > 10000):
            raise ValueError(f"Script numeric value {value:g} exceeds finite ±10000 limits (intermediate results count too).")
        if isinstance(value, str) and len(value) > 256:
            raise ValueError("Script string exceeds 256 characters.")
        if isinstance(value, (list, tuple, range)) and len(value) > 256:
            raise ValueError("Script collection exceeds 256 items.")
        return value

    def tick(self):
        self.steps += 1
        if self.steps > MAX_STEPS:
            raise ValueError("Script instruction budget exceeded.")

    def expression(self, node):
        self.tick()
        if isinstance(node, ast.Constant):
            if type(node.value) not in {int, float, str, bool, type(None)}:
                raise ValueError("Unsupported literal.")
            value = node.value
        elif isinstance(node, ast.Name):
            if node.id not in self.variables:
                raise ValueError(f"Undefined script variable: {node.id}.")
            value = self.variables[node.id]
        elif isinstance(node, (ast.Tuple, ast.List)):
            value = [self.expression(n) for n in node.elts]
            if isinstance(node, ast.Tuple): value = tuple(value)
        elif isinstance(node, ast.Subscript):
            container, index = self.expression(node.value), self.expression(node.slice)
            if type(container) not in {list, tuple} or type(index) is not int:
                raise ValueError("Only integer indexing into lists/tuples is allowed.")
            value = container[index]
        elif isinstance(node, ast.UnaryOp):
            arg = self.expression(node.operand)
            if type(arg) not in {int, float}: raise ValueError("Unary arithmetic requires numbers.")
            value = -arg if isinstance(node.op, ast.USub) else arg
        elif isinstance(node, ast.BinOp):
            a, b = self.expression(node.left), self.expression(node.right)
            if type(a) not in {int, float} or type(b) not in {int, float}:
                raise ValueError("Arithmetic requires numbers (no string/list multiplication).")
            value = BINOPS[type(node.op)](a, b)
        elif isinstance(node, ast.Attribute) and dotted(node) == "math.pi":
            value = math.pi
        elif isinstance(node, ast.Call):
            value = self.call(node)
        else:
            raise ValueError("Unsupported expression; functions and attributes are not values.")
        return self.checked(value)

    def call(self, node):
        import cadquery as cq
        self.calls += 1
        if self.calls > MAX_CALLS:
            raise ValueError("Script CAD/function call budget exceeded.")
        args = [self.expression(n) for n in node.args]
        kwargs = {n.arg: self.expression(n.value) for n in node.keywords}
        path = dotted(node.func)
        if path in CONSTRUCTORS:
            target = cq
            for part in path.split(".")[1:]: target = getattr(target, part)
            return target(*args, **kwargs)
        if path.startswith("math.") and path[5:] in MATH_CALLS:
            if any(type(a) not in {float, int} for a in args) or kwargs:
                raise ValueError("Math calls require numeric positional arguments.")
            return getattr(math, path[5:])(*args)
        if isinstance(node.func, ast.Name):
            if node.func.id == "range":
                if kwargs or any(type(a) is not int for a in args):
                    raise ValueError("range requires integers.")
                return self.checked(range(*args))
            if kwargs or any(type(a) not in {float, int} for a in args):
                raise ValueError("Numeric helpers require numeric positional arguments.")
            return {"abs": abs, "min": min, "max": max}[node.func.id](*args)
        receiver = self.expression(node.func.value)
        method = node.func.attr
        if type(receiver) is list and method == "append":
            if len(receiver) >= 256: raise ValueError("Script list exceeds 256 items.")
            return receiver.append(*args, **kwargs)
        allowed = (WORKPLANE_METHODS if isinstance(receiver, cq.Workplane) else
                   SKETCH_METHODS if isinstance(receiver, cq.Sketch) else
                   SHAPE_METHODS if isinstance(receiver, cq.Shape) else set())
        if method not in allowed:
            raise ValueError("Method is not allowed for this CAD object type.")
        return getattr(receiver, method)(*args, **kwargs)

    def statements(self, nodes):
        for node in nodes:
            try:
                self.statement(node)
            except Exception as error:  # name the script line, so a fix needs no guessing (CAD kernel errors included)
                if str(error).startswith("Line "):
                    raise
                raise ValueError(f"Line {node.lineno}: {error or type(error).__name__}") from None

    def statement(self, node):
            self.tick()
            if isinstance(node, ast.Import): return  # Namespaces are resolved explicitly.
            if isinstance(node, ast.Assign): self.variables[node.targets[0].id] = self.expression(node.value)
            elif isinstance(node, ast.Expr): self.expression(node.value)
            elif isinstance(node, ast.For):
                values = self.expression(node.iter)
                if type(values) not in {list, tuple, range}:
                    raise ValueError("for requires a bounded list, tuple or range.")
                for value in values:
                    self.variables[node.target.id] = value
                    self.statements(node.body)
            else: raise ValueError("Unsupported statement.")

    def run(self, source):
        import cadquery as cq
        self.statements(validate_script(source).body)
        result = self.variables.get("result")
        if isinstance(result, cq.Workplane):
            if len(result.vals()) != 1:
                raise ValueError("result must contain exactly one CAD shape.")
            result = result.val()
        if not isinstance(result, cq.Shape): raise ValueError("result must be a CAD shape.")
        return result
