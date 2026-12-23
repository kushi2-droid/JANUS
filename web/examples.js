window.JANUS_EXAMPLES = [
  {
    id: "hello",
    title: "Hello World & Interpolation",
    stdin: "",
    code: `fn main() {
    let name = "JANUS"
    let version = "0.3"
    print("Hello from {name} v{version}!")
    print("Literal braces work too: {{safe}}")
    print("Trigraph-safe output: what??!")
}
`
  },
  {
    id: "expr_eval",
    title: "Expression Evaluator (v0.3 Milestone)",
    stdin: "",
    code: `enum Token {
    Num(f64)
    Plus
    Minus
    Star
    Slash
    LParen
    RParen
    Eof
}

struct Parser {
    tokens: [Token]
    pos: i64
}

impl Parser {
    fn peek(self) -> Token {
        return self.tokens[self.pos]
    }

    fn advance(mut self) -> Token {
        let tok = self.tokens[self.pos]
        self.pos = self.pos + 1
        return tok
    }

    fn parse_expr(mut self) -> Result<f64, String> {
        let mut left = self.parse_term()?
        while true {
            let tok = self.peek()
            let mut is_plus = false
            let mut is_minus = false
            match tok {
                Token.Plus => {
                    is_plus = true
                }
                Token.Minus => {
                    is_minus = true
                }
                _ => {
                    break
                }
            }
            let consumed = self.advance()
            let right = self.parse_term()?
            if is_plus {
                left = left + right
            } else if is_minus {
                left = left - right
            }
        }
        return ok(left)
    }

    fn parse_term(mut self) -> Result<f64, String> {
        let mut left = self.parse_unary()?
        while true {
            let tok = self.peek()
            let mut is_star = false
            let mut is_slash = false
            match tok {
                Token.Star => {
                    is_star = true
                }
                Token.Slash => {
                    is_slash = true
                }
                _ => {
                    break
                }
            }
            let consumed = self.advance()
            let right = self.parse_unary()?
            if is_star {
                left = left * right
            } else if is_slash {
                if right == 0.0 {
                    return err("division by zero")
                }
                left = left / right
            }
        }
        return ok(left)
    }

    fn parse_unary(mut self) -> Result<f64, String> {
        let tok = self.peek()
        match tok {
            Token.Minus => {
                let consumed = self.advance()
                let inner = self.parse_unary()?
                return ok(-inner)
            }
            _ => {
                return self.parse_primary()
            }
        }
        return err("unreachable")
    }

    fn parse_primary(mut self) -> Result<f64, String> {
        let tok = self.peek()
        match tok {
            Token.Num(v) => {
                let consumed = self.advance()
                return ok(v)
            }
            Token.LParen => {
                let open_tok = self.advance()
                let inner = self.parse_expr()?
                match self.peek() {
                    Token.RParen => {
                        let close_tok = self.advance()
                        return ok(inner)
                    }
                    _ => {
                        return err("mismatched parentheses: expected ')'")
                    }
                }
            }
            _ => {
                return err("expected number or '('")
            }
        }
        return err("unreachable")
    }
}

fn tokenize(input: String) -> Result<[Token], String> {
    let mut tokens: [Token] = []
    let mut i = 0
    let n = len(input)
    while i < n {
        let ch = char_at(input, i)
        if ch == ' ' or ch == '\\t' {
            i = i + 1
            continue
        }
        if ch == '+' {
            push(tokens, Token.Plus)
            i = i + 1
        } else if ch == '-' {
            push(tokens, Token.Minus)
            i = i + 1
        } else if ch == '*' {
            push(tokens, Token.Star)
            i = i + 1
        } else if ch == '/' {
            push(tokens, Token.Slash)
            i = i + 1
        } else if ch == '(' {
            push(tokens, Token.LParen)
            i = i + 1
        } else if ch == ')' {
            push(tokens, Token.RParen)
            i = i + 1
        } else if is_digit(ch) or ch == '.' {
            let mut val = 0.0
            let mut seen_dot = false
            let mut frac = 0.1
            while i < n {
                let d = char_at(input, i)
                if is_digit(d) {
                    let digit = to_f64(char_to_i64(d) - char_to_i64('0'))
                    if not seen_dot {
                        val = val * 10.0 + digit
                    } else {
                        val = val + digit * frac
                        frac = frac * 0.1
                    }
                    i = i + 1
                } else if d == '.' {
                    if seen_dot {
                        return err("invalid number: multiple decimal points")
                    }
                    seen_dot = true
                    i = i + 1
                } else {
                    break
                }
            }
            push(tokens, Token.Num(val))
        } else {
            return err("unexpected character '{ch}'")
        }
    }
    push(tokens, Token.Eof)
    return ok(tokens)
}

fn eval_expression(input: String) -> Result<f64, String> {
    let toks = tokenize(input)?
    let mut p = Parser { tokens: toks, pos: 0 }
    let value = p.parse_expr()?
    match p.peek() {
        Token.Eof => {
            return ok(value)
        }
        _ => {
            return err("unexpected trailing token")
        }
    }
    return err("unreachable")
}

fn show(expr: String) {
    match eval_expression(expr) {
        ok(v) => {
            print("{expr} = {v}")
        }
        err(e) => {
            print("{expr} -> error: {e}")
        }
    }
}

fn main() {
    show("2 + 3 * 4")
    show("(2 + 3) * 4")
    show("-1.5 + 4.5 * 2")
    show("10 / (2 + 3)")
    show("10 / 0")
    show("(1 + 2")
    show("1 + $")
}
`
  },
  {
    id: "enum_match",
    title: "Recursive Enum & match",
    stdin: "",
    code: `enum Expr {
    Num(i64)
    Add(Expr, Expr)
    Neg(Expr)
}

fn eval(e: Expr) -> i64 {
    return match e {
        Expr.Num(n) => n
        Expr.Add(a, b) => eval(a) + eval(b)
        Expr.Neg(x) => -eval(x)
    }
}

fn main() {
    let tree = Expr.Add(Expr.Num(50), Expr.Neg(Expr.Num(8)))
    print("Result = {eval(tree)}")
}
`
  },
  {
    id: "interfaces",
    title: "Methods & Dynamic Interfaces",
    stdin: "",
    code: `interface Shape {
    fn area(self) -> f64
}

struct Rect {
    w: f64
    h: f64
}

struct Circle {
    r: f64
}

impl Shape for Rect {
    fn area(self) -> f64 {
        return self.w * self.h
    }
}

impl Shape for Circle {
    fn area(self) -> f64 {
        return 3.14 * self.r * self.r
    }
}

fn main() {
    let shapes: [Shape] = [Rect { w: 3.0, h: 4.0 }, Circle { r: 2.0 }]
    let mut total = 0.0
    for s in shapes {
        let a = s.area()
        print("area = {a}")
        total = total + a
    }
    print("total = {total}")
}
`
  },
  {
    id: "generics_closures",
    title: "Generics & Closures",
    stdin: "",
    code: `fn pick_first<T>(a: T, b: T) -> T {
    return a
}

fn apply_all(xs: [i64], f: fn(i64) -> i64) -> [i64] {
    let mut out: [i64] = []
    for x in xs {
        push(out, f(x))
    }
    return out
}

fn main() {
    print(pick_first<i64>(10, 20))
    print(pick_first<String>("yes", "no"))
    let mult = 3
    let scaled = apply_all([1, 2, 3, 4], |n: i64| n * mult)
    for v in scaled {
        print(v)
    }
}
`
  },
  {
    id: "map_set",
    title: "Map<K, V> & Set<T>",
    stdin: "",
    code: `fn main() {
    let mut scores: Map<String, i64> = map_new()
    map_set(scores, "ada", 95)
    map_set(scores, "linus", 90)
    map_set(scores, "ada", 99)
    print("count = {len(scores)}")
    match map_get(scores, "ada") {
        some(v) => print("ada = {v}")
        none => print("not found")
    }

    let mut seen: Set<String> = set_new()
    set_add(seen, "safe")
    set_add(seen, "fast")
    set_add(seen, "safe")
    print("unique = {len(seen)}")
}
`
  },
  {
    id: "errors",
    title: "Optionals, Result & '?' Propagation",
    stdin: "",
    code: `fn safe_div(a: i64, b: i64) -> Result<i64, String> {
    if b == 0 {
        return err("division by zero")
    }
    return ok(a / b)
}

fn pipeline(a: i64, b: i64) -> Result<i64, String> {
    let first = safe_div(a, b)?
    return safe_div(first, 2)
}

fn main() {
    match pipeline(20, 2) {
        ok(v) => print("ok: {v}")
        err(e) => print("err: {e}")
    }
    match pipeline(20, 0) {
        ok(v) => print("ok: {v}")
        err(e) => print("err: {e}")
    }
    let f = |x: i64?| is_some(x)
    print("f(5) = {f(5)}")
}
`
  },
  {
    id: "stdin_demo",
    title: "Reading Stdin (read_int)",
    stdin: "15\n27\n",
    code: `fn main() {
    let a = read_int()
    let b = read_int()
    print("{a} + {b} = {a + b}")
    print("{a} - {b} = {a - b}")
}
`
  },
  {
    id: "safety_trap",
    title: "Safety Trap Demo (div by zero)",
    stdin: "",
    code: `fn main() {
    let a = 10
    let b = 0
    print(a / b)
}
`
  }
];
