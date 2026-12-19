/**
 * Safe recursive-descent math AST compiler & evaluator.
 * ZERO eval(), ZERO new Function(), ZERO arbitrary JavaScript execution.
 */

type ASTNode =
  | { type: "num"; value: number }
  | { type: "var"; name: string }
  | { type: "unary"; op: "+" | "-"; arg: ASTNode }
  | { type: "bin"; op: "+" | "-" | "*" | "/" | "^" | "<" | ">" | "<=" | ">=" | "=="; left: ASTNode; right: ASTNode }
  | { type: "cond"; test: ASTNode; consequent: ASTNode; alternate: ASTNode }
  | { type: "call"; fn: string; args: ASTNode[] };

const CONSTANTS: Record<string, number> = {
  pi: Math.PI,
  e: Math.E,
};

const FUNCTIONS: Record<string, (...args: number[]) => number> = {
  sin: Math.sin,
  cos: Math.cos,
  tan: Math.tan,
  asin: Math.asin,
  acos: Math.acos,
  atan: Math.atan,
  atan2: Math.atan2,
  deg: (r) => (r * 180) / Math.PI,
  rad: (d) => (d * Math.PI) / 180,
  sinh: Math.sinh,
  cosh: Math.cosh,
  tanh: Math.tanh,
  sqrt: (x) => (x < 0 ? Number.NaN : Math.sqrt(x)),
  abs: Math.abs,
  log: (x) => (x <= 0 ? Number.NaN : Math.log10(x)),
  ln: (x) => (x <= 0 ? Number.NaN : Math.log(x)),
  exp: Math.exp,
  pow: Math.pow,
  min: Math.min,
  max: Math.max,
  floor: Math.floor,
  ceil: Math.ceil,
  round: Math.round,
};

type Token =
  | { kind: "num"; value: number }
  | { kind: "id"; value: string }
  | { kind: "op"; value: string }
  | { kind: "qmark" }
  | { kind: "colon" }
  | { kind: "lparen" }
  | { kind: "rparen" }
  | { kind: "comma" };

function tokenize(expr: string): Token[] {
  const tokens: Token[] = [];
  let i = 0;
  const s = expr.trim();
  while (i < s.length) {
    const ch = s[i];
    if (/\s/.test(ch)) {
      i += 1;
      continue;
    }
    if (/[0-9.]/.test(ch)) {
      let numStr = "";
      while (i < s.length && /[0-9.]/.test(s[i])) {
        numStr += s[i++];
      }
      const value = Number(numStr);
      if (!Number.isFinite(value)) throw new Error(`Invalid number: ${numStr}`);
      tokens.push({ kind: "num", value });
      continue;
    }
    if (/[a-zA-Z_]/.test(ch)) {
      let id = "";
      while (i < s.length && /[a-zA-Z0-9_]/.test(s[i])) {
        id += s[i++];
      }
      tokens.push({ kind: "id", value: id });
      continue;
    }
    if ((ch === "<" || ch === ">" || ch === "=") && s[i + 1] === "=") {
      tokens.push({ kind: "op", value: ch + "=" });
      i += 2;
      continue;
    }
    if (ch === "<" || ch === ">") {
      tokens.push({ kind: "op", value: ch });
      i += 1;
      continue;
    }
    if (ch === "?") {
      tokens.push({ kind: "qmark" });
      i += 1;
      continue;
    }
    if (ch === ":") {
      tokens.push({ kind: "colon" });
      i += 1;
      continue;
    }
    if ("+-*/^".includes(ch)) {
      tokens.push({ kind: "op", value: ch });
      i += 1;
      continue;
    }
    if (ch === "(") {
      tokens.push({ kind: "lparen" });
      i += 1;
      continue;
    }
    if (ch === ")") {
      tokens.push({ kind: "rparen" });
      i += 1;
      continue;
    }
    if (ch === ",") {
      tokens.push({ kind: "comma" });
      i += 1;
      continue;
    }
    throw new Error(`Unsupported character '${ch}' in math expression.`);
  }
  return tokens;
}

function parse(tokens: Token[]): ASTNode {
  let pos = 0;
  const peek = () => tokens[pos];
  const consume = () => tokens[pos++];

  function parseTernary(): ASTNode {
    const test = parseCompare();
    if (peek()?.kind === "qmark") {
      consume();
      const consequent = parseTernary();
      if (peek()?.kind !== "colon") throw new Error("Expected ':' in conditional expression.");
      consume();
      const alternate = parseTernary();
      return { type: "cond", test, consequent, alternate };
    }
    return test;
  }

  function parseCompare(): ASTNode {
    let left = parseAddSub();
    const CMP_OPS = new Set(["<", ">", "<=", ">=", "=="]);
    while (peek()?.kind === "op" && CMP_OPS.has((peek() as { value: string }).value)) {
      const op = (consume() as { value: "<" | ">" | "<=" | ">=" | "==" }).value;
      left = { type: "bin", op, left, right: parseAddSub() };
    }
    return left;
  }

  function parseAddSub(): ASTNode {
    let left = parseMulDiv();
    while (peek()?.kind === "op" && ((peek() as { value: string }).value === "+" || (peek() as { value: string }).value === "-")) {
      const op = (consume() as { value: "+" | "-" }).value;
      left = { type: "bin", op, left, right: parseMulDiv() };
    }
    return left;
  }

  function parseMulDiv(): ASTNode {
    let left = parsePow();
    while (peek()?.kind === "op" && ((peek() as { value: string }).value === "*" || (peek() as { value: string }).value === "/")) {
      const op = (consume() as { value: "*" | "/" }).value;
      left = { type: "bin", op, left, right: parsePow() };
    }
    return left;
  }

  function parsePow(): ASTNode {
    const left = parseUnary();
    if (peek()?.kind === "op" && (peek() as { value: string }).value === "^") {
      consume();
      return { type: "bin", op: "^", left, right: parsePow() };
    }
    return left;
  }

  function parseUnary(): ASTNode {
    if (peek()?.kind === "op" && ((peek() as { value: string }).value === "+" || (peek() as { value: string }).value === "-")) {
      const op = (consume() as { value: "+" | "-" }).value;
      return { type: "unary", op, arg: parseUnary() };
    }
    return parsePrimary();
  }

  function parsePrimary(): ASTNode {
    const tok = peek();
    if (!tok) throw new Error("Unexpected end of math expression.");
    if (tok.kind === "num") {
      consume();
      return { type: "num", value: tok.value };
    }
    if (tok.kind === "lparen") {
      consume();
      const node = parseTernary();
      if (peek()?.kind !== "rparen") throw new Error("Unclosed parenthesis in math expression.");
      consume();
      return node;
    }
    if (tok.kind === "id") {
      consume();
      if (peek()?.kind === "lparen") {
        const fn = tok.value.toLowerCase();
        if (!(fn in FUNCTIONS)) throw new Error(`Unsupported math function '${tok.value}'.`);
        consume();
        const args: ASTNode[] = [];
        if (peek()?.kind !== "rparen") {
          args.push(parseTernary());
          while (peek()?.kind === "comma") {
            consume();
            args.push(parseTernary());
          }
        }
        if (peek()?.kind !== "rparen") throw new Error(`Missing ')' after '${tok.value}'.`);
        consume();
        return { type: "call", fn, args };
      }
      return { type: "var", name: tok.value };
    }
    throw new Error("Unexpected token in math expression.");
  }

  const ast = parseTernary();
  if (pos < tokens.length) throw new Error("Unexpected trailing tokens in math expression.");
  return ast;
}

function evalNode(node: ASTNode, vars: Record<string, number>): number {
  switch (node.type) {
    case "num":
      return node.value;
    case "var": {
      if (node.name in vars) return vars[node.name];
      const lower = node.name.toLowerCase();
      if (lower in CONSTANTS) return CONSTANTS[lower];
      if (lower in vars) return vars[lower];
      return 0;
    }
    case "unary": {
      const v = evalNode(node.arg, vars);
      return node.op === "-" ? -v : v;
    }
    case "bin": {
      const l = evalNode(node.left, vars);
      const r = evalNode(node.right, vars);
      switch (node.op) {
        case "+":
          return l + r;
        case "-":
          return l - r;
        case "*":
          return l * r;
        case "/":
          return r === 0 ? Number.NaN : l / r;
        case "^":
          return Math.pow(l, r);
        case "<":
          return l < r ? 1 : 0;
        case ">":
          return l > r ? 1 : 0;
        case "<=":
          return l <= r ? 1 : 0;
        case ">=":
          return l >= r ? 1 : 0;
        case "==":
          return l === r ? 1 : 0;
      }
    }
    case "cond":
      return evalNode(node.test, vars) !== 0
        ? evalNode(node.consequent, vars)
        : evalNode(node.alternate, vars);
    case "call": {
      const fn = FUNCTIONS[node.fn];
      const vals = node.args.map((a) => evalNode(a, vars));
      return fn(...vals);
    }
  }
}

export type CompiledMathFn = (vars: Record<string, number>) => number;

export function compileMathExpression(expr: string): CompiledMathFn | null {
  if (!expr || typeof expr !== "string" || expr.length > 256) return null;
  try {
    const normalized = expr.replace(/²/g, "^2").replace(/³/g, "^3").replace(/×/g, "*").replace(/÷/g, "/");
    const ast = parse(tokenize(normalized));
    return (vars) => {
      const res = evalNode(ast, vars);
      return Number.isFinite(res) ? res : Number.NaN;
    };
  } catch {
    return null;
  }
}

export function extractNumericStateVars(runtimeState: Record<string, unknown>): Record<string, number> {
  const vars: Record<string, number> = {};
  for (const [k, v] of Object.entries(runtimeState)) {
    if (typeof v === "number" && Number.isFinite(v)) {
      vars[k] = v;
      vars[k.toLowerCase()] = v;
    }
  }
  return vars;
}
