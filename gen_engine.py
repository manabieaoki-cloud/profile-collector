# -*- coding: utf-8 -*-
"""
MANABIE 問題量産エンジン (gen_engine.py)
=========================================
学年/科目/単元/問数/乱数シードを受け取り、固定CSV列で問題を量産する
パラメトリック生成エンジン。数値・語句・係数を機械的に差し替えて類題を作る。

CSV列（厳守）:
  grade,subject,unit,level,q,choice1,choice2,choice3,choice4,answer,explanation
- 全フィールドはダブルクオート、UTF-8 BOM 付き。
- answer は必ず choice1..4 のいずれかに一致する（記述式を除く。記述式は choices 空欄）。

使い方:
  単一生成 : python gen_engine.py --grade 中1 --subject 数学 --unit 正負の数 --count 1500 --seed 1
  一括生成 : python gen_engine.py --all
出力先: ./bank_out/  (ファイル名: <grade>_<subject>_<unit>.csv, 禁止文字/空白は "_" へ)
"""

import argparse
import csv
import io
import os
import random
import re
from fractions import Fraction

COLUMNS = ["grade", "subject", "unit", "level", "q",
           "choice1", "choice2", "choice3", "choice4",
           "answer", "explanation"]

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bank_out")
BANNED = '/\\:*?"<>| '


# --------------------------------------------------------------------------
# 共通ユーティリティ
# --------------------------------------------------------------------------
def safe_name(s):
    for ch in BANNED:
        s = s.replace(ch, "_")
    return s


def filename(grade, subject, unit):
    return f"{safe_name(grade)}_{safe_name(subject)}_{safe_name(unit)}.csv"


def make_row(grade, subject, unit, q, choices, answer, explanation, level="標準"):
    """choices は最大4要素。記述式は choices=[] とする。answer は choices に含めること。"""
    c = list(choices) + ["", "", "", ""]
    c = c[:4]
    return [grade, subject, unit, level, q, c[0], c[1], c[2], c[3], answer, explanation]


def shuffled_choices(rng, answer, distractors, n=4):
    """answer + distractors から重複を除き n 個に整える。answer を必ず含む。"""
    pool = []
    seen = set()
    for x in [answer] + list(distractors):
        sx = str(x)
        if sx not in seen and sx != "":
            seen.add(sx)
            pool.append(sx)
    # 不足分を簡易ダミーで埋める（数値系では呼び出し側が十分な distractor を渡す前提）
    i = 1
    while len(pool) < n:
        cand = f"{answer}_{i}"
        if cand not in seen:
            seen.add(cand)
            pool.append(cand)
        i += 1
    pool = pool[:n]
    if str(answer) not in pool:
        pool[rng.randrange(n)] = str(answer)
    rng.shuffle(pool)
    return pool


def near_int_distractors(rng, ans, spread=8, n=3):
    """整数 ans の近傍からダミーを作る。"""
    out = set()
    tries = 0
    while len(out) < n and tries < 60:
        tries += 1
        d = ans + rng.randint(-spread, spread)
        if d != ans:
            out.add(d)
    # 念のため
    k = 1
    while len(out) < n:
        if ans + k != ans:
            out.add(ans + k)
        k += 1
    return list(out)


def dedupe_rows(rows):
    seen = set()
    out = []
    for r in rows:
        key = (r[4], r[9])  # 問題文 + 解答 で一意化
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out


def write_csv(grade, subject, unit, rows):
    os.makedirs(OUT_DIR, exist_ok=True)
    base = filename(grade, subject, unit)
    path = os.path.join(OUT_DIR, base)
    # 既存があれば _v2, _v3 ...（上書き禁止）
    if os.path.exists(path):
        stem, ext = os.path.splitext(base)
        v = 2
        while os.path.exists(os.path.join(OUT_DIR, f"{stem}_v{v}{ext}")):
            v += 1
        path = os.path.join(OUT_DIR, f"{stem}_v{v}{ext}")
    buf = io.StringIO()
    w = csv.writer(buf, quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    w.writerow(COLUMNS)
    for r in rows:
        w.writerow([("" if x is None else str(x)) for x in r])
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        f.write(buf.getvalue())
    return os.path.basename(path), len(rows)


# --------------------------------------------------------------------------
# 数学（パラメトリック・真に大量生成可能）
# --------------------------------------------------------------------------
def fmt_frac(fr):
    fr = Fraction(fr).limit_denominator(10**6)
    if fr.denominator == 1:
        return str(fr.numerator)
    return f"{fr.numerator}/{fr.denominator}"


def gen_math_seisuu(rng, grade, subject, unit, count):
    """正負の数：四則・累乗・四則混合"""
    rows = []
    ops = ["＋", "−", "×", "÷"]
    while len(rows) < count:
        kind = rng.randint(0, 4)
        if kind == 0:  # 加減
            a = rng.randint(-20, 20)
            b = rng.randint(-20, 20)
            op = rng.choice(["＋", "−"])
            ans = a + b if op == "＋" else a - b
            q = f"次を計算しなさい。 ({a}) {op} ({b})"
            exp = f"符号に注意して計算すると {ans}。"
        elif kind == 1:  # 乗除
            a = rng.randint(-12, 12)
            b = rng.choice([x for x in range(-12, 13) if x != 0])
            op = rng.choice(["×", "÷"])
            if op == "×":
                ans = a * b
            else:
                a = a * b  # 割り切れるように
                ans = a // b
            q = f"次を計算しなさい。 ({a}) {op} ({b})"
            exp = f"同符号は＋、異符号は−。答えは {ans}。"
        elif kind == 2:  # 累乗
            base = rng.randint(-6, 6)
            e = rng.randint(2, 3)
            ans = base ** e
            q = f"次を計算しなさい。 ({base})^{e}"
            exp = f"({base})を{e}回かけて {ans}。"
        elif kind == 3:  # 四則混合
            a = rng.randint(-10, 10)
            b = rng.randint(-9, 9)
            c = rng.choice([x for x in range(-9, 10) if x != 0])
            ans = a + b * c
            q = f"次を計算しなさい。 {a} ＋ ({b}) × ({c})"
            exp = f"乗法を先に計算して {a}+({b*c})={ans}。"
        else:  # 絶対値
            a = rng.randint(-30, 30)
            ans = abs(a)
            q = f"絶対値を求めなさい。 |{a}|"
            exp = f"原点からの距離だから {ans}。"
        choices = shuffled_choices(rng, ans, near_int_distractors(rng, ans, 6))
        rows.append(make_row(grade, subject, unit, q, choices, str(ans), exp))
    return rows


def gen_math_moji(rng, grade, subject, unit, count):
    """文字と式：式の値・同類項整理"""
    rows = []
    while len(rows) < count:
        kind = rng.randint(0, 2)
        if kind == 0:  # 式の値
            a = rng.randint(2, 9)
            b = rng.randint(-9, 9)
            x = rng.randint(-6, 6)
            ans = a * x + b
            q = f"x={x} のとき、{a}x{'+' if b>=0 else ''}{b} の値を求めなさい。"
            exp = f"代入して {a}×({x}){'+' if b>=0 else ''}{b}={ans}。"
            choices = shuffled_choices(rng, ans, near_int_distractors(rng, ans, 7))
            rows.append(make_row(grade, subject, unit, q, choices, str(ans), exp))
        elif kind == 1:  # 同類項
            a = rng.randint(1, 9)
            b = rng.randint(1, 9)
            c = rng.randint(1, 9)
            d = rng.randint(1, 9)
            xc = a + c
            cc = b + d
            ans = f"{xc}x+{cc}"
            q = f"同類項をまとめなさい。 {a}x+{b}+{c}x+{d}"
            exp = f"xの項 {a}+{c}={xc}、定数 {b}+{d}={cc}。"
            dist = [f"{xc}x+{cc+1}", f"{xc+1}x+{cc}", f"{a*c}x+{b*d}"]
            choices = shuffled_choices(rng, ans, dist)
            rows.append(make_row(grade, subject, unit, q, choices, ans, exp))
        else:  # 文字式の表現
            a = rng.randint(2, 9)
            q = f"1本a円の鉛筆を{a}本買ったときの代金を式で表しなさい。"
            ans = f"{a}a円"
            exp = f"単価×本数 = a×{a} = {a}a（円）。"
            dist = [f"a+{a}円", f"{a}/a円", f"a^{a}円"]
            choices = shuffled_choices(rng, ans, dist)
            rows.append(make_row(grade, subject, unit, q, choices, ans, exp))
    return rows


def gen_math_ichiji_eq(rng, grade, subject, unit, count):
    """一次方程式：ax+b=c / ax+b=cx+d"""
    rows = []
    while len(rows) < count:
        if rng.random() < 0.5:
            a = rng.choice([2, 3, 4, 5, 6, 7])
            x = rng.randint(-8, 8)
            b = rng.randint(-9, 9)
            c = a * x + b
            q = f"方程式を解きなさい。 {a}x{'+' if b>=0 else ''}{b} = {c}"
            exp = f"{a}x={c}-({b})={a*x} より x={x}。"
            ans = x
        else:
            a = rng.choice([3, 4, 5, 6, 7, 8])
            cc = rng.choice([1, 2, 3])
            x = rng.randint(-7, 7)
            b = rng.randint(-9, 9)
            # a x + b = cc x + d  -> (a-cc)x = d - b
            d = (a - cc) * x + b
            q = f"方程式を解きなさい。 {a}x{'+' if b>=0 else ''}{b} = {cc}x{'+' if d>=0 else ''}{d}"
            exp = f"移項して ({a}-{cc})x={d}-({b}) より x={x}。"
            ans = x
        choices = shuffled_choices(rng, ans, near_int_distractors(rng, ans, 6))
        rows.append(make_row(grade, subject, unit, q, choices, str(ans), exp))
    return rows


def gen_math_hirei(rng, grade, subject, unit, count):
    """比例・反比例：y を求める"""
    rows = []
    while len(rows) < count:
        if rng.random() < 0.5:
            a = rng.choice([2, 3, 4, 5, -2, -3])
            x = rng.randint(-6, 6)
            ans = a * x
            q = f"y={a}x について、x={x} のときの y を求めなさい。"
            exp = f"y={a}×({x})={ans}。"
        else:
            a = rng.choice([12, 24, 36, 48, 60])
            x = rng.choice([d for d in [1, 2, 3, 4, 6, 12] if a % d == 0])
            ans = a // x
            q = f"y={a}/x（反比例）について、x={x} のときの y を求めなさい。"
            exp = f"y={a}÷{x}={ans}。"
        choices = shuffled_choices(rng, ans, near_int_distractors(rng, ans, 6))
        rows.append(make_row(grade, subject, unit, q, choices, str(ans), exp))
    return rows


def gen_math_geometry(rng, grade, subject, unit, count):
    """平面図形・空間図形：面積・体積・角度（π は文字のまま）"""
    rows = []
    while len(rows) < count:
        kind = rng.randint(0, 4)
        if kind == 0:  # 長方形面積
            a = rng.randint(3, 20); b = rng.randint(3, 20)
            ans = a * b
            q = f"たて{a}cm、よこ{b}cmの長方形の面積を求めなさい。(cm^2)"
            exp = f"面積=たて×よこ={a}×{b}={ans}。"
        elif kind == 1:  # 三角形面積
            base = rng.randint(2, 20) * 2; h = rng.randint(3, 18)
            ans = base * h // 2
            q = f"底辺{base}cm、高さ{h}cmの三角形の面積を求めなさい。(cm^2)"
            exp = f"面積=底辺×高さ÷2={base}×{h}÷2={ans}。"
        elif kind == 2:  # 直方体体積
            a = rng.randint(2, 12); b = rng.randint(2, 12); c = rng.randint(2, 12)
            ans = a * b * c
            q = f"たて{a}cm、よこ{b}cm、高さ{c}cmの直方体の体積を求めなさい。(cm^3)"
            exp = f"体積={a}×{b}×{c}={ans}。"
        elif kind == 3:  # 円の面積（πを残す）
            r = rng.randint(2, 12)
            ans = f"{r*r}π"
            q = f"半径{r}cmの円の面積を求めなさい。（円周率はπ, cm^2）"
            exp = f"面積=π×r^2=π×{r}^2={r*r}π。"
            dist = [f"{2*r}π", f"{r}π", f"{r*r*r}π"]
            choices = shuffled_choices(rng, ans, dist)
            rows.append(make_row(grade, subject, unit, q, choices, ans, exp))
            continue
        else:  # 三角形の内角
            a = rng.randint(30, 80); b = rng.randint(30, 80)
            ans = 180 - a - b
            q = f"三角形の2つの内角が{a}°と{b}°のとき、残りの角を求めなさい。"
            exp = f"内角の和は180°だから 180-{a}-{b}={ans}°。"
            ans = f"{ans}°"
            base = 180 - a - b
            dist = [f"{base+10}°", f"{base-10}°", f"{base+20}°"]
            choices = shuffled_choices(rng, ans, dist)
            rows.append(make_row(grade, subject, unit, q, choices, ans, exp))
            continue
        choices = shuffled_choices(rng, ans, near_int_distractors(rng, ans, max(4, ans // 5)))
        rows.append(make_row(grade, subject, unit, q, choices, str(ans), exp))
    return rows


def gen_math_data(rng, grade, subject, unit, count):
    """データの活用：平均・中央値・範囲・最頻値"""
    rows = []
    while len(rows) < count:
        n = rng.choice([5, 5, 7])
        data = [rng.randint(1, 20) for _ in range(n)]
        kind = rng.randint(0, 3)
        s = sorted(data)
        if kind == 0:
            # 平均が割り切れるよう調整
            total = sum(data)
            data[-1] += (n - total % n) % n
            total = sum(data)
            ans = total // n
            q = f"次のデータの平均値を求めなさい。 {', '.join(map(str,data))}"
            exp = f"合計{total}÷個数{n}={ans}。"
        elif kind == 1:
            ans = sorted(data)[n // 2]
            q = f"次のデータの中央値を求めなさい。 {', '.join(map(str,data))}"
            exp = f"小さい順に並べた中央の値は {ans}。"
        elif kind == 2:
            ans = max(data) - min(data)
            q = f"次のデータの範囲（最大-最小）を求めなさい。 {', '.join(map(str,data))}"
            exp = f"最大{max(data)}-最小{min(data)}={ans}。"
        else:
            # 最頻値（重複を仕込む）
            v = rng.choice(data)
            data.append(v); data.append(v)
            from collections import Counter
            ans = Counter(data).most_common(1)[0][0]
            q = f"次のデータの最頻値を求めなさい。 {', '.join(map(str,data))}"
            exp = f"最も多く現れる値は {ans}。"
        choices = shuffled_choices(rng, ans, near_int_distractors(rng, ans, 5))
        rows.append(make_row(grade, subject, unit, q, choices, str(ans), exp))
    return rows


def gen_math_chu2(rng, grade, subject, unit, count):
    """中2：式の計算・連立方程式・一次関数・確率・角度"""
    rows = []
    while len(rows) < count:
        kind = rng.randint(0, 4)
        if kind == 0:  # 単項式の乗除
            a = rng.randint(2, 6); b = rng.randint(2, 6)
            ans = f"{a*b}ab"
            q = f"次を計算しなさい。 {a}a × {b}b"
            exp = f"係数 {a}×{b}={a*b}、文字 a×b=ab。"
            dist = [f"{a+b}ab", f"{a*b}a", f"{a*b}b"]
            choices = shuffled_choices(rng, ans, dist)
            rows.append(make_row(grade, subject, unit, q, choices, ans, exp)); continue
        elif kind == 1:  # 連立方程式（解 x を問う）
            x = rng.randint(-5, 5); y = rng.randint(-5, 5)
            a1, b1 = rng.randint(1, 4), rng.randint(1, 4)
            a2, b2 = rng.randint(1, 4), rng.randint(1, 4)
            if a1 * b2 - a2 * b1 == 0:
                continue
            c1 = a1 * x + b1 * y; c2 = a2 * x + b2 * y
            q = (f"連立方程式の解 x を求めなさい。 "
                 f"{a1}x+{b1}y={c1}, {a2}x+{b2}y={c2}")
            exp = f"加減法/代入法で解くと x={x}, y={y}。"
            ans = x
        elif kind == 2:  # 一次関数 y
            a = rng.choice([2, 3, -2, -3, 1]); b = rng.randint(-5, 5)
            xx = rng.randint(-5, 5)
            ans = a * xx + b
            q = f"一次関数 y={a}x{'+' if b>=0 else ''}{b} で x={xx} のときの y を求めなさい。"
            exp = f"y={a}×({xx}){'+' if b>=0 else ''}{b}={ans}。"
        elif kind == 3:  # さいころ確率
            target = rng.randint(2, 12)
            ways = sum(1 for i in range(1, 7) for j in range(1, 7) if i + j == target)
            ans = fmt_frac(Fraction(ways, 36))
            q = f"2つのさいころを投げ、目の和が{target}になる確率を求めなさい。"
            exp = f"全{36}通り中、和{target}は{ways}通り。確率={ans}。"
            dist = [fmt_frac(Fraction(ways + 1, 36)), fmt_frac(Fraction(max(1, ways - 1), 36)), fmt_frac(Fraction(ways, 12))]
            choices = shuffled_choices(rng, ans, dist)
            rows.append(make_row(grade, subject, unit, q, choices, ans, exp)); continue
        else:  # 多角形の内角の和
            n = rng.randint(3, 12)
            ans = 180 * (n - 2)
            q = f"{n}角形の内角の和を求めなさい。"
            exp = f"180×(n-2)=180×{n-2}={ans}°。"
            ans = f"{ans}°"
            base = 180 * (n - 2)
            dist = [f"{base+180}°", f"{base-180}°", f"{180*n}°"]
            choices = shuffled_choices(rng, ans, dist)
            rows.append(make_row(grade, subject, unit, q, choices, ans, exp)); continue
        choices = shuffled_choices(rng, ans, near_int_distractors(rng, ans, 6))
        rows.append(make_row(grade, subject, unit, q, choices, str(ans), exp))
    return rows


def gen_math_chu3(rng, grade, subject, unit, count):
    """中3：展開・因数分解・平方根・二次方程式・三平方"""
    rows = []
    while len(rows) < count:
        kind = rng.randint(0, 4)
        if kind == 0:  # 展開 (x+a)(x+b)
            a = rng.randint(-6, 6); b = rng.randint(-6, 6)
            s = a + b; p = a * b
            ans = f"x^2{'+' if s>=0 else ''}{s}x{'+' if p>=0 else ''}{p}".replace("+0x", "").replace("1x", "x")
            q = f"展開しなさい。 (x{'+' if a>=0 else ''}{a})(x{'+' if b>=0 else ''}{b})"
            exp = f"x^2+(a+b)x+ab = x^2{'+' if s>=0 else ''}{s}x{'+' if p>=0 else ''}{p}。"
            dist = [f"x^2{'+' if s>=0 else ''}{s}x{'+' if p>=0 else ''}{p+1}",
                    f"x^2{'+' if s+1>=0 else ''}{s+1}x{'+' if p>=0 else ''}{p}",
                    f"x^2{'+' if p>=0 else ''}{p}x{'+' if s>=0 else ''}{s}"]
            choices = shuffled_choices(rng, ans, dist)
            rows.append(make_row(grade, subject, unit, q, choices, ans, exp)); continue
        elif kind == 1:  # 因数分解
            a = rng.randint(-7, 7); b = rng.randint(-7, 7)
            s = a + b; p = a * b
            ans = f"(x{'+' if a>=0 else ''}{a})(x{'+' if b>=0 else ''}{b})"
            q = f"因数分解しなさい。 x^2{'+' if s>=0 else ''}{s}x{'+' if p>=0 else ''}{p}"
            exp = f"積が{p}、和が{s}になる2数は {a} と {b}。"
            dist = [f"(x{'+' if a>=0 else ''}{a})(x{'+' if b+1>=0 else ''}{b+1})",
                    f"(x{'+' if a-1>=0 else ''}{a-1})(x{'+' if b>=0 else ''}{b})",
                    f"(x{'+' if -a>=0 else ''}{-a})(x{'+' if -b>=0 else ''}{-b})"]
            choices = shuffled_choices(rng, ans, dist)
            rows.append(make_row(grade, subject, unit, q, choices, ans, exp)); continue
        elif kind == 2:  # 平方根の計算
            k = rng.randint(2, 9)
            ans = f"{k}√2"
            q = f"次を簡単にしなさい。 √{2*k*k}"
            exp = f"√{2*k*k}=√({k*k}×2)={k}√2。"
            dist = [f"{k}√3", f"{k+1}√2", f"{2*k}√2"]
            choices = shuffled_choices(rng, ans, dist)
            rows.append(make_row(grade, subject, unit, q, choices, ans, exp)); continue
        elif kind == 3:  # 二次方程式 x^2=k 型 / 解の積
            r1 = rng.randint(-6, 6); r2 = rng.randint(-6, 6)
            s = -(r1 + r2); p = r1 * r2
            ans = f"x={r1}, {r2}" if r1 != r2 else f"x={r1}"
            q = f"二次方程式を解きなさい。 x^2{'+' if s>=0 else ''}{s}x{'+' if p>=0 else ''}{p}=0"
            exp = f"因数分解 (x-({r1}))(x-({r2}))=0 より x={r1}, {r2}。"
            dist = [f"x={r1+1}, {r2}", f"x={-r1}, {-r2}", f"x={r1}, {r2+1}"]
            choices = shuffled_choices(rng, ans, dist)
            rows.append(make_row(grade, subject, unit, q, choices, ans, exp)); continue
        else:  # 三平方（3-4-5系の整数）
            triples = [(3, 4, 5), (5, 12, 13), (8, 15, 17), (7, 24, 25), (6, 8, 10), (9, 12, 15)]
            a, b, c = rng.choice(triples)
            ans = c
            q = f"直角をはさむ2辺が{a}cmと{b}cmの直角三角形の斜辺を求めなさい。(cm)"
            exp = f"三平方の定理 {a}^2+{b}^2={a*a+b*b}=√{a*a+b*b}^2 より斜辺{c}。"
            choices = shuffled_choices(rng, ans, near_int_distractors(rng, ans, 4))
            rows.append(make_row(grade, subject, unit, q, choices, str(ans), exp)); continue
    return rows


def gen_math_koukou(rng, grade, subject, unit, count):
    """高校：二次関数・三角比・指数対数・微分・数列の計算系"""
    rows = []
    import math
    while len(rows) < count:
        kind = rng.randint(0, 5)
        if kind == 0:  # 二次関数の頂点
            p = rng.randint(-5, 5); q0 = rng.randint(-5, 5)
            ans = f"({p}, {q0})"
            q = f"y=(x-({p}))^2{'+' if q0>=0 else ''}{q0} の頂点の座標を求めなさい。"
            exp = f"平方完成形より頂点は ({p}, {q0})。"
            dist = [f"({-p}, {q0})", f"({p}, {-q0})", f"({q0}, {p})"]
            choices = shuffled_choices(rng, ans, dist)
            rows.append(make_row(grade, subject, unit, q, choices, ans, exp)); continue
        elif kind == 1:  # 三角比の値
            tbl = {0: "0", 30: "1/2", 45: "√2/2", 60: "√3/2", 90: "1"}
            deg = rng.choice([0, 30, 45, 60, 90])
            ans = tbl[deg]
            q = f"sin{deg}° の値を求めなさい。"
            exp = f"三角比の表より sin{deg}°={ans}。"
            dist = [v for d, v in tbl.items() if d != deg]
            choices = shuffled_choices(rng, ans, rng.sample(dist, 3))
            rows.append(make_row(grade, subject, unit, q, choices, ans, exp)); continue
        elif kind == 2:  # 対数
            base = rng.choice([2, 3, 5, 10]); e = rng.randint(1, 4)
            val = base ** e
            ans = e
            q = f"log_{base} {val} の値を求めなさい。"
            exp = f"{base}^{e}={val} だから log_{base}{val}={e}。"
            choices = shuffled_choices(rng, ans, near_int_distractors(rng, ans, 3))
            rows.append(make_row(grade, subject, unit, q, choices, str(ans), exp)); continue
        elif kind == 3:  # 微分（多項式の係数）
            a = rng.randint(2, 6); b = rng.randint(1, 6); c = rng.randint(1, 9)
            ans = f"{2*a}x{'+' if b>=0 else ''}{b}"
            q = f"y={a}x^2{'+' if b>=0 else ''}{b}x{'+' if c>=0 else ''}{c} を微分しなさい。"
            exp = f"y'={2*a}x+{b}（定数項は消える）。"
            dist = [f"{a}x+{b}", f"{2*a}x+{c}", f"{2*a}x^2+{b}"]
            choices = shuffled_choices(rng, ans, dist)
            rows.append(make_row(grade, subject, unit, q, choices, ans, exp)); continue
        elif kind == 4:  # 等差数列の一般項
            a1 = rng.randint(1, 9); d = rng.randint(1, 6); n = rng.randint(3, 10)
            ans = a1 + (n - 1) * d
            q = f"初項{a1}、公差{d}の等差数列の第{n}項を求めなさい。"
            exp = f"a_n=a_1+(n-1)d={a1}+({n-1})×{d}={ans}。"
            choices = shuffled_choices(rng, ans, near_int_distractors(rng, ans, 6))
            rows.append(make_row(grade, subject, unit, q, choices, str(ans), exp)); continue
        else:  # 定積分（簡易）
            a = rng.randint(1, 4); ub = rng.randint(1, 4)
            ans = a * ub ** 2 // 2 if (a * ub ** 2) % 2 == 0 else f"{a*ub*ub}/2"
            q = f"定積分 ∫_0^{ub} {a}x dx を求めなさい。"
            exp = f"[{a}/2 x^2]_0^{ub} = {a}/2×{ub}^2 = {ans}。"
            try:
                base = int(ans)
                choices = shuffled_choices(rng, ans, near_int_distractors(rng, base, 5))
            except (ValueError, TypeError):
                choices = shuffled_choices(rng, ans, [f"{a*ub*ub}", f"{a*ub}", f"{a*ub*ub*2}"])
            rows.append(make_row(grade, subject, unit, q, choices, str(ans), exp)); continue
    return rows


# --------------------------------------------------------------------------
# 英語（文法テンプレ + 語彙プール）
# --------------------------------------------------------------------------
# 小学・中1基礎語彙プール（英→日）
ELEM_VOCAB = [
    ("apple", "りんご"), ("banana", "バナナ"), ("orange", "オレンジ"), ("dog", "犬"),
    ("cat", "ねこ"), ("bird", "鳥"), ("fish", "魚"), ("book", "本"), ("pen", "ペン"),
    ("pencil", "えんぴつ"), ("desk", "つくえ"), ("chair", "いす"), ("school", "学校"),
    ("teacher", "先生"), ("student", "生徒"), ("friend", "友だち"), ("water", "水"),
    ("milk", "牛乳"), ("bread", "パン"), ("rice", "ごはん"), ("egg", "たまご"),
    ("red", "赤"), ("blue", "青"), ("green", "緑"), ("yellow", "黄色"), ("black", "黒"),
    ("white", "白"), ("big", "大きい"), ("small", "小さい"), ("hot", "暑い"),
    ("cold", "寒い"), ("happy", "うれしい"), ("sad", "悲しい"), ("run", "走る"),
    ("walk", "歩く"), ("eat", "食べる"), ("drink", "飲む"), ("play", "遊ぶ"),
    ("study", "勉強する"), ("read", "読む"), ("write", "書く"), ("sing", "歌う"),
    ("swim", "泳ぐ"), ("jump", "跳ぶ"), ("sleep", "眠る"), ("morning", "朝"),
    ("night", "夜"), ("today", "今日"), ("tomorrow", "明日"), ("Monday", "月曜日"),
    ("Sunday", "日曜日"), ("spring", "春"), ("summer", "夏"), ("autumn", "秋"),
    ("winter", "冬"), ("mother", "母"), ("father", "父"), ("brother", "兄弟"),
    ("sister", "姉妹"), ("hand", "手"), ("foot", "足"), ("head", "頭"), ("eye", "目"),
    ("ear", "耳"), ("nose", "鼻"), ("mouth", "口"), ("car", "車"), ("train", "電車"),
    ("bus", "バス"), ("bike", "自転車"), ("house", "家"), ("room", "部屋"),
    ("door", "ドア"), ("window", "窓"), ("table", "テーブル"), ("clock", "時計"),
    ("ball", "ボール"), ("game", "ゲーム"), ("music", "音楽"), ("picture", "絵"),
    ("flower", "花"), ("tree", "木"), ("mountain", "山"), ("river", "川"),
    ("sea", "海"), ("sky", "空"), ("sun", "太陽"), ("moon", "月"), ("star", "星"),
    ("rain", "雨"), ("snow", "雪"), ("wind", "風"), ("cloud", "雲"), ("hospital", "病院"),
    ("station", "駅"), ("park", "公園"), ("library", "図書館"), ("shop", "店"),
    ("food", "食べ物"), ("name", "名前"), ("number", "数"), ("color", "色"),
    ("animal", "動物"), ("country", "国"), ("city", "都市"), ("time", "時間"),
]


def vocab_rows(rng, grade, subject, unit, count, pool, level="標準"):
    """語彙プールから 英→日 / 日→英 の選択問題を量産。answer は必ず選択肢に含む。"""
    rows = []
    jp_all = [j for _, j in pool]
    en_all = [e for e, _ in pool]
    forms = ["e2j", "j2e", "blank"]
    guard = 0
    while len(rows) < count and guard < count * 40:
        guard += 1
        en, jp = rng.choice(pool)
        form = rng.choice(forms)
        if form == "e2j":
            q = f"次の英単語の意味として正しいものを選びなさい。 {en}"
            dist = rng.sample([x for x in jp_all if x != jp], 3)
            choices = shuffled_choices(rng, jp, dist)
            ans, exp = jp, f"{en} は「{jp}」。"
        elif form == "j2e":
            q = f"「{jp}」を表す英単語を選びなさい。"
            dist = rng.sample([x for x in en_all if x != en], 3)
            choices = shuffled_choices(rng, en, dist)
            ans, exp = en, f"「{jp}」は {en}。"
        else:
            frame = rng.choice([
                "I like the ___ very much.",
                "This is a ___.",
                "Do you have a ___?",
                "I saw a ___ yesterday.",
                "She wants a ___.",
                "Look at the ___ over there.",
                "We talked about the ___.",
                "There is a ___ here.",
            ])
            q = f"空所に入る語を選びなさい。  {frame}（「{jp}」のこと）"
            dist = rng.sample([x for x in en_all if x != en], 3)
            choices = shuffled_choices(rng, en, dist)
            ans, exp = en, f"「{jp}」= {en}。"
        rows.append(make_row(grade, subject, unit, q, choices, ans, exp, level))
    return dedupe_rows(rows)


# 拡張版：1語あたりの distinct 問題数を増やすため、複数の言い回し・多数の英文フレームを用意
_E2J_FRAMES = [
    "次の英単語の意味として正しいものを選びなさい。 {en}",
    "{en} の意味に最も近いものはどれか。",
    "{en} を日本語にすると？",
]
_J2E_FRAMES = [
    "「{jp}」を表す英単語を選びなさい。",
    "「{jp}」にあたる英語はどれか。",
    "日本語「{jp}」を英語にすると？",
]
_BLANK_FRAMES = [
    "I like the ___ very much.", "This is a ___.", "Do you have a ___?",
    "I saw a ___ yesterday.", "She wants a ___.", "Look at the ___ over there.",
    "We talked about the ___.", "There is a ___ here.", "He bought a ___ last week.",
    "Can you see the ___?", "My friend has a ___.", "I need a ___ now.",
    "They found a ___ in the park.", "Where is the ___?", "This ___ is very nice.",
    "I will use the ___ tomorrow.", "We learned about the ___ at school.",
    "Please give me the ___.", "The ___ is on the table.", "I am looking for a ___.",
]


def vocab_rows_ex(rng, grade, subject, unit, count, pool, level="標準"):
    """語彙プールから 英→日 / 日→英 / 空所補充 を、多数の言い回しで量産（distinct 増）。"""
    jp_all = [j for _, j in pool]
    en_all = [e for e, _ in pool]
    jobs = []  # (form, idx, en, jp)
    for en, jp in pool:
        for i in range(len(_E2J_FRAMES)):
            jobs.append(("e2j", i, en, jp))
        for i in range(len(_J2E_FRAMES)):
            jobs.append(("j2e", i, en, jp))
        for i in range(len(_BLANK_FRAMES)):
            jobs.append(("blank", i, en, jp))
    rng.shuffle(jobs)
    rows = []
    for form, idx, en, jp in jobs:
        if len(rows) >= count:
            break
        if form == "e2j":
            q = _E2J_FRAMES[idx].format(en=en)
            dist = rng.sample([x for x in jp_all if x != jp], min(3, len(jp_all) - 1))
            choices = shuffled_choices(rng, jp, dist)
            rows.append(make_row(grade, subject, unit, q, choices, jp, f"{en} は「{jp}」。", level))
        elif form == "j2e":
            q = _J2E_FRAMES[idx].format(jp=jp)
            dist = rng.sample([x for x in en_all if x != en], min(3, len(en_all) - 1))
            choices = shuffled_choices(rng, en, dist)
            rows.append(make_row(grade, subject, unit, q, choices, en, f"「{jp}」は {en}。", level))
        else:
            frame = _BLANK_FRAMES[idx]
            q = f"空所に入る語を選びなさい。  {frame}（「{jp}」のこと）"
            dist = rng.sample([x for x in en_all if x != en], min(3, len(en_all) - 1))
            choices = shuffled_choices(rng, en, dist)
            rows.append(make_row(grade, subject, unit, q, choices, en, f"「{jp}」= {en}。", level))
    return dedupe_rows(rows)


def pool_vocab_gen_ex(pool, level="標準"):
    def f(rng, grade, subject, unit, count):
        return vocab_rows_ex(rng, grade, subject, unit, count, pool, level)
    return f


def gen_elem_eng_vocab(rng, grade, subject, unit, count):
    import pools as _p
    pool = _p.get("elem_vocab", ELEM_VOCAB)
    return vocab_rows_ex(rng, grade, subject, unit, count, pool)


# 動詞活用表: base -> (三単現, -ing, 過去, 過去分詞)
VERB_TABLE = {
    "play": ("plays", "playing", "played", "played"),
    "like": ("likes", "liking", "liked", "liked"),
    "watch": ("watches", "watching", "watched", "watched"),
    "study": ("studies", "studying", "studied", "studied"),
    "go": ("goes", "going", "went", "gone"),
    "read": ("reads", "reading", "read", "read"),
    "write": ("writes", "writing", "wrote", "written"),
    "make": ("makes", "making", "made", "made"),
    "take": ("takes", "taking", "took", "taken"),
    "see": ("sees", "seeing", "saw", "seen"),
    "eat": ("eats", "eating", "ate", "eaten"),
    "run": ("runs", "running", "ran", "run"),
    "swim": ("swims", "swimming", "swam", "swum"),
    "sing": ("sings", "singing", "sang", "sung"),
    "cook": ("cooks", "cooking", "cooked", "cooked"),
    "clean": ("cleans", "cleaning", "cleaned", "cleaned"),
    "help": ("helps", "helping", "helped", "helped"),
    "visit": ("visits", "visiting", "visited", "visited"),
    "buy": ("buys", "buying", "bought", "bought"),
    "use": ("uses", "using", "used", "used"),
    "open": ("opens", "opening", "opened", "opened"),
    "close": ("closes", "closing", "closed", "closed"),
    "build": ("builds", "building", "built", "built"),
    "speak": ("speaks", "speaking", "spoke", "spoken"),
    "teach": ("teaches", "teaching", "taught", "taught"),
    "draw": ("draws", "drawing", "drew", "drawn"),
    "wash": ("washes", "washing", "washed", "washed"),
    "enjoy": ("enjoys", "enjoying", "enjoyed", "enjoyed"),
    "carry": ("carries", "carrying", "carried", "carried"),
    "find": ("finds", "finding", "found", "found"),
}
ENG_OBJECTS = [
    "tennis", "soccer", "baseball", "the piano", "English", "math", "a book",
    "the news", "breakfast", "lunch", "dinner", "a letter", "a picture", "the room",
    "the door", "a song", "the guitar", "his homework", "a movie", "the dishes",
    "the violin", "a story", "the window", "science", "the car", "the garden",
]
SUBJ_3SG = ["He", "She", "Tom", "Mary", "My father", "My mother", "My sister",
            "My brother", "The teacher", "Ken", "Yuki", "Mr. Smith", "The boy", "The girl"]
SUBJ_PL = ["I", "You", "We", "They", "Tom and I", "My friends", "The students",
           "My parents", "The children"]
ADJ_BASE = ["a student", "happy", "from Japan", "tall", "kind", "busy", "tired",
            "hungry", "a teacher", "in the room", "at school", "ready", "young",
            "famous", "a soccer fan", "good at math"]


def _be_for(subj):
    if subj == "I":
        return "am"
    if subj in ("You", "We", "They") or subj in SUBJ_PL or subj.endswith("s") \
            or " and " in subj or subj in ("My friends", "My parents", "The children", "The students"):
        return "are"
    return "is"


def gen_elem_eng_grammar(rng, grade, subject, unit, count):
    """小学英語・文法基礎：be動詞/this-that/複数/can（スロット組合せで量産）"""
    rows = []
    verbs = list(VERB_TABLE.keys())
    guard = 0
    while len(rows) < count and guard < count * 30:
        guard += 1
        kind = rng.randint(0, 3)
        if kind == 0:  # be動詞
            s = rng.choice(SUBJ_PL + SUBJ_3SG)
            be = _be_for(s)
            n = rng.choice(ADJ_BASE)
            q = f"空所に入る語を選びなさい。  {s} ___ {n}."
            choices = shuffled_choices(rng, be, [x for x in ["am", "is", "are"] if x != be] + ["be"])
            rows.append(make_row(grade, subject, unit, q, choices, be, f"主語 {s} には be動詞 {be}。"))
        elif kind == 1:  # 複数形
            n = rng.choice(["apple", "book", "cat", "dog", "pen", "box", "bus",
                            "dish", "cup", "egg", "bird", "ball", "desk", "watch"])
            pl = n + ("es" if n.endswith(("s", "x", "ch", "sh")) else "s")
            q = f"複数形を選びなさい。 {n}"
            choices = shuffled_choices(rng, pl, [n, n + "ies", n + "'s"])
            rows.append(make_row(grade, subject, unit, q, choices, pl, f"{n} の複数形は {pl}。"))
        elif kind == 2:  # this/that
            near = rng.random() < 0.5
            word = "this" if near else "that"
            thing = rng.choice(["bag", "pen", "book", "cat", "house", "car", "ball"])
            q = f"空所に入る語を選びなさい。  ___ is my {thing}.（{'近く' if near else '遠く'}のもの）"
            choices = shuffled_choices(rng, word, ["these", "those", "that" if near else "this"])
            rows.append(make_row(grade, subject, unit, q, choices, word, f"{'近く' if near else '遠く'}は {word}。"))
        else:  # can
            v = rng.choice(verbs)
            o = rng.choice(ENG_OBJECTS)
            q = f"空所に入る語を選びなさい。  I can ___ {o}.（〜できる）"
            choices = shuffled_choices(rng, v, [VERB_TABLE[v][0], VERB_TABLE[v][1], "to " + v])
            rows.append(make_row(grade, subject, unit, q, choices, v, "can の後は動詞の原形。"))
    return dedupe_rows(rows)


def gen_eng_grammar_chu1(rng, grade, subject, unit, count):
    """中1英語：be動詞・三単現・現在進行形・can・命令文・疑問詞（スロット量産）"""
    rows = []
    verbs = list(VERB_TABLE.keys())
    guard = 0
    while len(rows) < count and guard < count * 30:
        guard += 1
        kind = rng.randint(0, 5)
        if kind == 0:  # be動詞
            s = rng.choice(SUBJ_PL + SUBJ_3SG)
            be = _be_for(s)
            n = rng.choice(ADJ_BASE)
            q = f"空所に入る語を選びなさい。  {s} ___ {n}."
            choices = shuffled_choices(rng, be, [x for x in ["am", "is", "are", "be"] if x != be])
            rows.append(make_row(grade, subject, unit, q, choices, be, f"主語 {s} には {be}。"))
        elif kind == 1:  # 三単現
            s = rng.choice(SUBJ_3SG)
            v = rng.choice(verbs)
            third = VERB_TABLE[v][0]
            o = rng.choice(ENG_OBJECTS)
            q = f"空所に入る語を選びなさい。  {s} ___ {o} every day."
            choices = shuffled_choices(rng, third, [v, VERB_TABLE[v][1], "to " + v])
            rows.append(make_row(grade, subject, unit, q, choices, third, f"三人称単数現在なので {third}。"))
        elif kind == 2:  # 現在進行形
            s = rng.choice(SUBJ_PL + SUBJ_3SG)
            be = _be_for(s)
            v = rng.choice(verbs)
            ing = VERB_TABLE[v][1]
            o = rng.choice(ENG_OBJECTS)
            q = f"空所に入る語を選びなさい。  {s} {be} ___ {o} now."
            choices = shuffled_choices(rng, ing, [v, VERB_TABLE[v][0], VERB_TABLE[v][2]])
            rows.append(make_row(grade, subject, unit, q, choices, ing, f"現在進行形は be+〜ing。{v}→{ing}。"))
        elif kind == 3:  # can
            s = rng.choice(SUBJ_PL + SUBJ_3SG)
            v = rng.choice(verbs)
            o = rng.choice(ENG_OBJECTS)
            q = f"空所に入る語を選びなさい。  {s} can ___ {o}."
            choices = shuffled_choices(rng, v, [VERB_TABLE[v][0], VERB_TABLE[v][1], "to " + v])
            rows.append(make_row(grade, subject, unit, q, choices, v, "can の後は原形。"))
        elif kind == 4:  # 命令文
            v = rng.choice(verbs)
            o = rng.choice(ENG_OBJECTS)
            cap_v = v[0].upper() + v[1:]
            q = f"空所に入る語を選びなさい。  ___ {o}, please.（〜しなさい）"
            choices = shuffled_choices(rng, cap_v, [VERB_TABLE[v][0], VERB_TABLE[v][1], "to " + v])
            rows.append(make_row(grade, subject, unit, q, choices, cap_v, "命令文は動詞の原形で始める。"))
        else:  # 疑問詞
            pairs = [("What", "何"), ("Who", "だれ"), ("Where", "どこ"),
                     ("When", "いつ"), ("How", "どのように"), ("Why", "なぜ")]
            w, jp = rng.choice(pairs)
            q = f"「{jp}」を表す疑問詞を選びなさい。"
            choices = shuffled_choices(rng, w, rng.sample([x for x, _ in pairs if x != w], 3))
            rows.append(make_row(grade, subject, unit, q, choices, w, f"「{jp}」は {w}。"))
    return dedupe_rows(rows)


def gen_eng_grammar_chu2(rng, grade, subject, unit, count):
    """中2英語：過去形・過去進行形・比較・受け身・不定詞・助動詞（スロット量産）"""
    rows = []
    verbs = list(VERB_TABLE.keys())
    adjs = {"tall": ("taller", "tallest"), "fast": ("faster", "fastest"),
            "big": ("bigger", "biggest"), "happy": ("happier", "happiest"),
            "easy": ("easier", "easiest"), "long": ("longer", "longest"),
            "old": ("older", "oldest"), "young": ("younger", "youngest"),
            "small": ("smaller", "smallest"), "high": ("higher", "highest"),
            "strong": ("stronger", "strongest"), "kind": ("kinder", "kindest")}
    guard = 0
    while len(rows) < count and guard < count * 30:
        guard += 1
        kind = rng.randint(0, 5)
        if kind == 0:  # 過去形
            s = rng.choice(SUBJ_PL + SUBJ_3SG)
            v = rng.choice(verbs)
            past = VERB_TABLE[v][2]
            o = rng.choice(ENG_OBJECTS)
            q = f"空所に入る語を選びなさい。  {s} ___ {o} yesterday.（{v} の過去形）"
            choices = shuffled_choices(rng, past, [v, v + "ed", VERB_TABLE[v][0]])
            rows.append(make_row(grade, subject, unit, q, choices, past, f"{v} の過去形は {past}。"))
        elif kind == 1:  # 比較級
            adj = rng.choice(list(adjs.keys()))
            comp = adjs[adj][0]
            q = f"比較級を選びなさい。 {adj}（より〜）"
            choices = shuffled_choices(rng, comp, [adj, "more " + adj, adjs[adj][1]])
            rows.append(make_row(grade, subject, unit, q, choices, comp, f"{adj} の比較級は {comp}。"))
        elif kind == 2:  # 最上級
            adj = rng.choice(list(adjs.keys()))
            sup = adjs[adj][1]
            q = f"最上級を選びなさい。 {adj}（最も〜）"
            choices = shuffled_choices(rng, sup, [adj, adjs[adj][0], "most " + adj])
            rows.append(make_row(grade, subject, unit, q, choices, sup, f"{adj} の最上級は {sup}。"))
        elif kind == 3:  # 受け身
            v = rng.choice(verbs)
            pp = VERB_TABLE[v][3]
            o = rng.choice(["This book", "The room", "The house", "The song",
                            "The picture", "The letter", "The bridge"])
            q = f"空所に入る語を選びなさい。  {o} was ___ by him.（受け身）"
            choices = shuffled_choices(rng, pp, [v, VERB_TABLE[v][1], VERB_TABLE[v][0]])
            rows.append(make_row(grade, subject, unit, q, choices, pp, f"受け身は be+過去分詞。{v}→{pp}。"))
        elif kind == 4:  # 不定詞 want to
            v = rng.choice(verbs)
            o = rng.choice(ENG_OBJECTS)
            q = f"空所に入る語を選びなさい。  I want ___ {o}.（〜したい）"
            choices = shuffled_choices(rng, "to " + v, [v, VERB_TABLE[v][1], VERB_TABLE[v][0]])
            rows.append(make_row(grade, subject, unit, q, choices, "to " + v, "want to do で「〜したい」。"))
        else:  # 助動詞
            pairs = [("must", "〜しなければならない"), ("should", "〜すべきだ"),
                     ("may", "〜してもよい"), ("will", "〜だろう"), ("can", "〜できる"),
                     ("would", "〜だろう(丁寧)")]
            m, jp = rng.choice(pairs)
            q = f"「{jp}」を表す助動詞を選びなさい。"
            choices = shuffled_choices(rng, m, rng.sample([x for x, _ in pairs if x != m], 3))
            rows.append(make_row(grade, subject, unit, q, choices, m, f"「{jp}」は {m}。"))
    return dedupe_rows(rows)


def gen_eng_grammar_chu3(rng, grade, subject, unit, count):
    """中3英語：現在完了・関係代名詞・仮定法・分詞後置・不定詞応用（スロット量産）"""
    rows = []
    verbs = list(VERB_TABLE.keys())
    guard = 0
    while len(rows) < count and guard < count * 30:
        guard += 1
        kind = rng.randint(0, 5)
        if kind == 0:  # 現在完了
            s = rng.choice(SUBJ_PL + SUBJ_3SG)
            have = "has" if s in SUBJ_3SG else "have"
            v = rng.choice(verbs)
            pp = VERB_TABLE[v][3]
            o = rng.choice(ENG_OBJECTS)
            q = f"空所に入る語を選びなさい。  {s} {have} ___ {o} before.（経験）"
            choices = shuffled_choices(rng, pp, [v, VERB_TABLE[v][1], VERB_TABLE[v][0]])
            rows.append(make_row(grade, subject, unit, q, choices, pp, f"現在完了は have/has+過去分詞。{v}→{pp}。"))
        elif kind == 1:  # 関係代名詞
            human = rng.random() < 0.5
            ans = "who" if human else "which"
            noun = rng.choice(["man", "woman", "boy", "girl", "teacher", "friend"]) if human \
                else rng.choice(["book", "car", "house", "dog", "movie", "song"])
            q = f"空所に入る関係代名詞を選びなさい。  This is the {noun} ___ I like.（{'人' if human else 'もの'}）"
            choices = shuffled_choices(rng, ans, ["which" if human else "who", "whose", "where"])
            rows.append(make_row(grade, subject, unit, q, choices, ans, f"{'人' if human else 'もの'}には {ans}。"))
        elif kind == 2:  # 仮定法
            things = ["a bird", "rich", "you", "there", "free", "a doctor"]
            t = rng.choice(things)
            q = f"空所に入る語を選びなさい。  If I ___ {t}, I could do it.（仮定法過去）"
            choices = shuffled_choices(rng, "were", ["am", "is", "will be"])
            rows.append(make_row(grade, subject, unit, q, choices, "were", "仮定法過去では be動詞は were。"))
        elif kind == 3:  # 分詞後置（現在分詞）
            v = rng.choice(verbs)
            ing = VERB_TABLE[v][1]
            noun = rng.choice(["girl", "boy", "man", "dog", "child", "student"])
            q = f"空所に入る語を選びなさい。  The {noun} ___ over there is my friend.（〜している）"
            choices = shuffled_choices(rng, ing, [v, VERB_TABLE[v][2], "to " + v])
            rows.append(make_row(grade, subject, unit, q, choices, ing, f"名詞を後ろから修飾する現在分詞 {ing}。"))
        elif kind == 4:  # 分詞後置（過去分詞）
            v = rng.choice(verbs)
            pp = VERB_TABLE[v][3]
            noun = rng.choice(["book", "letter", "house", "song", "picture"])
            q = f"空所に入る語を選びなさい。  This is the {noun} ___ by him.（〜された）"
            choices = shuffled_choices(rng, pp, [v, VERB_TABLE[v][1], VERB_TABLE[v][0]])
            rows.append(make_row(grade, subject, unit, q, choices, pp, f"名詞を後ろから修飾する過去分詞 {pp}。"))
        else:  # too ~ to
            adj = rng.choice(["heavy", "difficult", "hot", "tired", "young", "busy"])
            v = rng.choice(verbs)
            q = f"空所に入る語を選びなさい。  This is too {adj} ___ {v}.（〜すぎて…できない）"
            choices = shuffled_choices(rng, "to", ["for", "of", "that"])
            rows.append(make_row(grade, subject, unit, q, choices, "to", "too ~ to do の構文。"))
    return dedupe_rows(rows)


# --------------------------------------------------------------------------
# 英検・出る順 語彙（レベル別プール）
# --------------------------------------------------------------------------
EIKEN5 = ELEM_VOCAB + [
    ("breakfast", "朝食"), ("lunch", "昼食"), ("dinner", "夕食"), ("family", "家族"),
    ("English", "英語"), ("math", "数学"), ("science", "理科"), ("music", "音楽"),
    ("soccer", "サッカー"), ("baseball", "野球"), ("tennis", "テニス"), ("doctor", "医者"),
    ("nurse", "看護師"), ("police", "警察"), ("letter", "手紙"), ("phone", "電話"),
    ("computer", "コンピュータ"), ("camera", "カメラ"), ("present", "プレゼント"),
    ("birthday", "誕生日"), ("holiday", "休日"), ("vacation", "休暇"),
]

EIKEN4 = EIKEN5 + [
    ("future", "未来"), ("travel", "旅行"), ("kitchen", "台所"), ("garden", "庭"),
    ("hobby", "趣味"), ("dream", "夢"), ("idea", "考え"), ("problem", "問題"),
    ("answer", "答え"), ("question", "質問"), ("important", "重要な"),
    ("difficult", "難しい"), ("easy", "簡単な"), ("famous", "有名な"),
    ("popular", "人気のある"), ("interesting", "おもしろい"), ("delicious", "おいしい"),
    ("careful", "注意深い"), ("dangerous", "危険な"), ("quiet", "静かな"),
    ("borrow", "借りる"), ("lend", "貸す"), ("arrive", "着く"), ("invite", "招待する"),
    ("decide", "決める"), ("remember", "覚えている"), ("forget", "忘れる"),
]

EIKEN3 = EIKEN4 + [
    ("environment", "環境"), ("society", "社会"), ("culture", "文化"),
    ("communicate", "意思を伝える"), ("experience", "経験"), ("opinion", "意見"),
    ("reason", "理由"), ("result", "結果"), ("chance", "機会"), ("custom", "習慣"),
    ("foreign", "外国の"), ("local", "地元の"), ("national", "国の"),
    ("necessary", "必要な"), ("possible", "可能な"), ("special", "特別な"),
    ("similar", "似ている"), ("several", "いくつかの"), ("various", "さまざまな"),
    ("improve", "改善する"), ("increase", "増える"), ("reduce", "減らす"),
    ("produce", "生産する"), ("provide", "提供する"), ("recommend", "勧める"),
    ("introduce", "紹介する"), ("continue", "続ける"), ("realize", "気づく"),
]

EIKEN_PRE2 = EIKEN3 + [
    ("achieve", "達成する"), ("appreciate", "感謝する"), ("consider", "熟考する"),
    ("contribute", "貢献する"), ("describe", "描写する"), ("encourage", "励ます"),
    ("establish", "設立する"), ("indicate", "示す"), ("maintain", "維持する"),
    ("observe", "観察する"), ("participate", "参加する"), ("recognize", "認識する"),
    ("require", "必要とする"), ("suggest", "提案する"), ("advantage", "利点"),
    ("attention", "注意"), ("benefit", "利益"), ("condition", "状態"),
    ("decision", "決定"), ("development", "発展"), ("effort", "努力"),
    ("knowledge", "知識"), ("method", "方法"), ("purpose", "目的"),
    ("relationship", "関係"), ("situation", "状況"), ("ability", "能力"),
]

EIKEN_PRE2P = EIKEN_PRE2 + [
    ("accomplish", "成し遂げる"), ("acquire", "獲得する"), ("adapt", "適応する"),
    ("analyze", "分析する"), ("appropriate", "適切な"), ("assume", "想定する"),
    ("aware", "気づいている"), ("complex", "複雑な"), ("concept", "概念"),
    ("consequence", "結果"), ("efficient", "効率的な"), ("emphasize", "強調する"),
    ("evidence", "証拠"), ("flexible", "柔軟な"), ("function", "機能"),
    ("generate", "生み出す"), ("influence", "影響"), ("perspective", "観点"),
]

EIKEN2 = EIKEN_PRE2P + [
    ("abstract", "抽象的な"), ("accumulate", "蓄積する"), ("adequate", "十分な"),
    ("alternative", "代替の"), ("anticipate", "予期する"), ("apparent", "明らかな"),
    ("approximate", "おおよその"), ("assess", "評価する"), ("assert", "主張する"),
    ("comprehensive", "包括的な"), ("conventional", "従来の"), ("crucial", "極めて重要な"),
    ("derive", "引き出す"), ("distinguish", "区別する"), ("dominant", "支配的な"),
    ("eliminate", "除去する"), ("emerge", "現れる"), ("ensure", "確実にする"),
    ("evaluate", "評価する"), ("exception", "例外"), ("facilitate", "促進する"),
    ("fundamental", "根本的な"), ("implement", "実行する"), ("implication", "含意"),
    ("inevitable", "避けられない"), ("integrate", "統合する"), ("phenomenon", "現象"),
]

EIKEN_PRE1 = EIKEN2 + [
    ("advocate", "提唱する"), ("aggregate", "総計"), ("ambiguous", "あいまいな"),
    ("articulate", "明確に述べる"), ("coherent", "首尾一貫した"), ("compelling", "説得力のある"),
    ("conscientious", "良心的な"), ("deteriorate", "悪化する"), ("discrepancy", "不一致"),
    ("empirical", "経験的な"), ("exemplify", "例証する"), ("inherent", "固有の"),
    ("intricate", "複雑な"), ("meticulous", "細心の"), ("nuance", "微妙な差"),
    ("paradigm", "枠組み"), ("plausible", "もっともらしい"), ("profound", "深遠な"),
    ("redundant", "冗長な"), ("scrutinize", "精査する"), ("subsequent", "その後の"),
    ("substantial", "相当な"), ("susceptible", "影響を受けやすい"), ("viable", "実行可能な"),
]

EIKEN1 = EIKEN_PRE1 + [
    ("abdicate", "退位する"), ("aberration", "逸脱"), ("acquiesce", "黙従する"),
    ("alacrity", "敏速さ"), ("ameliorate", "改善する"), ("circumvent", "回避する"),
    ("clandestine", "秘密の"), ("conundrum", "難問"), ("ebullient", "熱狂的な"),
    ("egregious", "ひどい"), ("ephemeral", "つかの間の"), ("equivocal", "あいまいな"),
    ("fastidious", "気難しい"), ("garrulous", "おしゃべりな"), ("idiosyncrasy", "特異性"),
    ("inexorable", "容赦のない"), ("intransigent", "妥協しない"), ("juxtapose", "並置する"),
    ("magnanimous", "度量の大きい"), ("obfuscate", "あいまいにする"), ("perfunctory", "おざなりの"),
    ("pernicious", "有害な"), ("quintessential", "典型的な"), ("recalcitrant", "反抗的な"),
    ("sycophant", "おべっか使い"), ("taciturn", "無口な"), ("ubiquitous", "遍在する"),
]

# 神奈川 出る順（高校入試頻出）A/B/C ランク
DERU_A = [
    ("about", "〜について"), ("after", "〜の後で"), ("again", "再び"), ("always", "いつも"),
    ("answer", "答える"), ("ask", "尋ねる"), ("because", "なぜなら"), ("become", "〜になる"),
    ("before", "〜の前に"), ("begin", "始める"), ("believe", "信じる"), ("between", "〜の間に"),
    ("bring", "持ってくる"), ("build", "建てる"), ("call", "呼ぶ"), ("change", "変える"),
    ("country", "国"), ("different", "違った"), ("during", "〜の間"), ("each", "それぞれの"),
    ("enjoy", "楽しむ"), ("enough", "十分な"), ("example", "例"), ("feel", "感じる"),
    ("find", "見つける"), ("future", "未来"), ("group", "集団"), ("help", "助ける"),
    ("important", "重要な"), ("interesting", "おもしろい"), ("keep", "保つ"), ("learn", "学ぶ"),
    ("leave", "去る"), ("life", "生活"), ("mean", "意味する"), ("money", "お金"),
    ("often", "しばしば"), ("people", "人々"), ("problem", "問題"), ("remember", "覚えている"),
    ("show", "見せる"), ("started", "始めた"), ("think", "考える"), ("through", "〜を通って"),
    ("understand", "理解する"), ("usually", "ふつう"), ("world", "世界"), ("write", "書く"),
]
DERU_B = [
    ("ability", "能力"), ("activity", "活動"), ("amazing", "驚くべき"), ("appear", "現れる"),
    ("attention", "注意"), ("communicate", "意思を伝える"), ("community", "地域社会"),
    ("continue", "続ける"), ("create", "創造する"), ("culture", "文化"), ("decide", "決める"),
    ("develop", "発展させる"), ("discover", "発見する"), ("environment", "環境"),
    ("experience", "経験"), ("explain", "説明する"), ("express", "表現する"),
    ("foreign", "外国の"), ("imagine", "想像する"), ("improve", "改善する"),
    ("introduce", "紹介する"), ("knowledge", "知識"), ("local", "地元の"),
    ("opinion", "意見"), ("opportunity", "機会"), ("perhaps", "おそらく"),
    ("prepare", "準備する"), ("produce", "生産する"), ("realize", "気づく"),
    ("reason", "理由"), ("recently", "最近"), ("relationship", "関係"), ("research", "研究"),
    ("respect", "尊敬する"), ("result", "結果"), ("similar", "似ている"), ("society", "社会"),
    ("special", "特別な"), ("support", "支える"), ("though", "〜だけれども"),
    ("tradition", "伝統"), ("various", "さまざまな"), ("volunteer", "ボランティア"),
]
DERU_C = [
    ("achieve", "達成する"), ("appropriate", "適切な"), ("aware", "気づいている"),
    ("benefit", "利益"), ("challenge", "挑戦"), ("circumstance", "状況"),
    ("complex", "複雑な"), ("concept", "概念"), ("contribute", "貢献する"),
    ("convince", "納得させる"), ("decrease", "減少する"), ("define", "定義する"),
    ("demonstrate", "実証する"), ("despite", "〜にもかかわらず"), ("efficient", "効率的な"),
    ("emphasize", "強調する"), ("encourage", "励ます"), ("establish", "設立する"),
    ("evidence", "証拠"), ("function", "機能"), ("generation", "世代"),
    ("guarantee", "保証する"), ("identify", "特定する"), ("impact", "影響"),
    ("indicate", "示す"), ("influence", "影響"), ("maintain", "維持する"),
    ("method", "方法"), ("obvious", "明らかな"), ("participate", "参加する"),
    ("perspective", "観点"), ("phenomenon", "現象"), ("policy", "政策"),
    ("previous", "以前の"), ("provide", "提供する"), ("recognize", "認識する"),
    ("reduce", "減らす"), ("require", "必要とする"), ("significant", "重要な"),
    ("source", "源"), ("specific", "特定の"), ("strategy", "戦略"), ("sufficient", "十分な"),
]


def pool_vocab_gen(pool, level="標準"):
    def f(rng, grade, subject, unit, count):
        return vocab_rows(rng, grade, subject, unit, count, pool, level)
    return f


# --------------------------------------------------------------------------
# 国語（漢字・語句・文法・古典）
# --------------------------------------------------------------------------
KANJI_POOL = [
    ("学校", "がっこう"), ("先生", "せんせい"), ("勉強", "べんきょう"), ("宿題", "しゅくだい"),
    ("友達", "ともだち"), ("教室", "きょうしつ"), ("図書", "としょ"), ("運動", "うんどう"),
    ("音楽", "おんがく"), ("美術", "びじゅつ"), ("理科", "りか"), ("社会", "しゃかい"),
    ("国語", "こくご"), ("数学", "すうがく"), ("英語", "えいご"), ("時間", "じかん"),
    ("世界", "せかい"), ("自然", "しぜん"), ("環境", "かんきょう"), ("歴史", "れきし"),
    ("文化", "ぶんか"), ("政治", "せいじ"), ("経済", "けいざい"), ("産業", "さんぎょう"),
    ("交通", "こうつう"), ("情報", "じょうほう"), ("健康", "けんこう"), ("安全", "あんぜん"),
    ("家族", "かぞく"), ("地域", "ちいき"), ("将来", "しょうらい"), ("努力", "どりょく"),
    ("挑戦", "ちょうせん"), ("成功", "せいこう"), ("失敗", "しっぱい"), ("経験", "けいけん"),
    ("興味", "きょうみ"), ("関心", "かんしん"), ("発見", "はっけん"), ("観察", "かんさつ"),
    ("実験", "じっけん"), ("結果", "けっか"), ("原因", "げんいん"), ("理由", "りゆう"),
    ("意見", "いけん"), ("主張", "しゅちょう"), ("理解", "りかい"), ("説明", "せつめい"),
    ("表現", "ひょうげん"), ("想像", "そうぞう"), ("創造", "そうぞう"), ("複雑", "ふくざつ"),
]


def gen_kokugo_goi_chu1(rng, grade, subject, unit, count):
    """中1国語：漢字読み・言葉の単位・古典入門"""
    rows = []
    kanji = [(k.split()[-1] if " " in k else k, r) for k, r in KANJI_POOL]
    reads = [r for _, r in kanji]
    # 言葉の単位
    units_q = [
        ("文章を意味のまとまりで区切った最小単位は？", "文節", ["単語", "段落", "文"]),
        ("意味をもつ言葉の最小単位は？", "単語", ["文節", "文", "音節"]),
        ("句点（。）で区切られるまとまりは？", "文", ["文節", "段落", "単語"]),
        ("主語・述語の関係で、動作の主を表すのは？", "主語", ["述語", "修飾語", "接続語"]),
    ]
    # 古典かな
    kana_q = [
        ("歴史的仮名遣い「ゐ」は現代では？", "い", ["え", "う", "お"]),
        ("歴史的仮名遣い「ゑ」は現代では？", "え", ["い", "う", "わ"]),
        ("歴史的仮名遣い「を」（語中）は現代では？", "お", ["う", "を", "い"]),
        ("「けふ」を現代仮名遣いに直すと？", "きょう", ["けう", "きよう", "こう"]),
        ("「てふ」を現代仮名遣いに直すと？", "ちょう", ["てう", "ちよう", "とう"]),
    ]
    while len(rows) < count:
        kind = rng.randint(0, 2)
        if kind == 0:
            k, r = rng.choice(kanji)
            q = f"次の漢字の読みを選びなさい。 {k}"
            dist = rng.sample([x for x in reads if x != r], 3)
            choices = shuffled_choices(rng, r, dist)
            rows.append(make_row(grade, subject, unit, q, choices, r, f"「{k}」は「{r}」。"))
        elif kind == 1:
            q, a, d = rng.choice(units_q)
            choices = shuffled_choices(rng, a, d)
            rows.append(make_row(grade, subject, unit, q, choices, a, f"正解は「{a}」。"))
        else:
            q, a, d = rng.choice(kana_q)
            choices = shuffled_choices(rng, a, d)
            rows.append(make_row(grade, subject, unit, q, choices, a, f"正解は「{a}」。"))
    return dedupe_rows(rows)


def gen_kokugo_goi_chu2(rng, grade, subject, unit, count):
    """中2国語：用言の活用・助動詞・古典文法（徒然草・平家）"""
    rows = []
    katsuyo = [
        ("「書く」の活用の種類は？", "五段活用", ["上一段活用", "下一段活用", "カ行変格活用"]),
        ("「起きる」の活用の種類は？", "上一段活用", ["五段活用", "下一段活用", "サ行変格活用"]),
        ("「食べる」の活用の種類は？", "下一段活用", ["五段活用", "上一段活用", "カ行変格活用"]),
        ("「する」の活用の種類は？", "サ行変格活用", ["五段活用", "カ行変格活用", "下一段活用"]),
        ("「来る」の活用の種類は？", "カ行変格活用", ["サ行変格活用", "五段活用", "上一段活用"]),
    ]
    jodoushi = [
        ("過去を表す助動詞は？", "た", ["う", "ます", "ない"]),
        ("打ち消しを表す助動詞は？", "ない", ["た", "う", "ます"]),
        ("丁寧を表す助動詞は？", "ます", ["た", "ない", "う"]),
        ("推量・意志を表す助動詞は？", "う", ["た", "ます", "ない"]),
    ]
    kobun = [
        ("古文の助動詞「けり」の意味は？", "過去・詠嘆", ["打消", "意志", "使役"]),
        ("古文の助動詞「む」の意味は？", "推量・意志", ["過去", "打消", "完了"]),
        ("古文の助動詞「ず」の意味は？", "打消", ["過去", "推量", "完了"]),
        ("古文の助動詞「り」の意味は？", "完了・存続", ["打消", "推量", "過去"]),
        ("『徒然草』の作者は？", "兼好法師", ["清少納言", "鴨長明", "紫式部"]),
        ("『平家物語』の冒頭「祇園精舎の鐘の声」が表す思想は？", "諸行無常", ["弱肉強食", "勧善懲悪", "風流"]),
    ]
    pools = katsuyo + jodoushi + kobun
    while len(rows) < count:
        q, a, d = rng.choice(pools)
        choices = shuffled_choices(rng, a, d)
        rows.append(make_row(grade, subject, unit, q, choices, a, f"正解は「{a}」。"))
        if len(set((r[4], r[9]) for r in rows)) >= len(pools):
            # プールを使い切ったら漢字で水増し
            k, r = rng.choice([(k.split()[-1] if " " in k else k, rr) for k, rr in KANJI_POOL])
            qq = f"次の漢字の読みを選びなさい。 {k}"
            reads = [rr for _, rr in KANJI_POOL]
            choices = shuffled_choices(rng, r, rng.sample([x for x in reads if x != r], 3))
            rows.append(make_row(grade, subject, unit, qq, choices, r, f"「{k}」は「{r}」。"))
    return dedupe_rows(rows)


def gen_kokugo_goi_chu3(rng, grade, subject, unit, count):
    """中3国語：敬語・品詞識別・古典文法"""
    rows = []
    keigo = [
        ("「言う」の尊敬語は？", "おっしゃる", ["申す", "うかがう", "いたす"]),
        ("「言う」の謙譲語は？", "申す", ["おっしゃる", "なさる", "召し上がる"]),
        ("「食べる」の尊敬語は？", "召し上がる", ["いただく", "申す", "うかがう"]),
        ("「食べる」の謙譲語は？", "いただく", ["召し上がる", "なさる", "おっしゃる"]),
        ("「行く」の謙譲語は？", "うかがう", ["いらっしゃる", "おっしゃる", "なさる"]),
        ("「見る」の尊敬語は？", "ご覧になる", ["拝見する", "申す", "いたす"]),
        ("「する」の尊敬語は？", "なさる", ["いたす", "うかがう", "申す"]),
        ("「もらう」の謙譲語は？", "いただく", ["くださる", "なさる", "おっしゃる"]),
    ]
    hinshi = [
        ("「美しい」の品詞は？", "形容詞", ["形容動詞", "動詞", "副詞"]),
        ("「静かだ」の品詞は？", "形容動詞", ["形容詞", "動詞", "名詞"]),
        ("「走る」の品詞は？", "動詞", ["形容詞", "副詞", "助動詞"]),
        ("「ゆっくり」の品詞は？", "副詞", ["形容詞", "連体詞", "接続詞"]),
        ("「この」の品詞は？", "連体詞", ["副詞", "形容詞", "代名詞"]),
        ("「しかし」の品詞は？", "接続詞", ["副詞", "感動詞", "助詞"]),
    ]
    kobun = [
        ("係り結びで「ぞ・なむ・や・か」の結びは？", "連体形", ["終止形", "已然形", "未然形"]),
        ("係り結びで「こそ」の結びは？", "已然形", ["連体形", "終止形", "命令形"]),
        ("古文の「あはれ」の意味は？", "しみじみとした趣", ["かわいそう", "おもしろい", "美しい"]),
        ("古文の「をかし」の意味は？", "趣がある", ["おかしい", "気の毒だ", "つらい"]),
    ]
    pools = keigo + hinshi + kobun
    while len(rows) < count:
        q, a, d = rng.choice(pools)
        choices = shuffled_choices(rng, a, d)
        rows.append(make_row(grade, subject, unit, q, choices, a, f"正解は「{a}」。"))
        if len(set((r[4], r[9]) for r in rows)) >= len(pools):
            k, r = rng.choice([(k.split()[-1] if " " in k else k, rr) for k, rr in KANJI_POOL])
            qq = f"次の漢字の読みを選びなさい。 {k}"
            reads = [rr for _, rr in KANJI_POOL]
            choices = shuffled_choices(rng, r, rng.sample([x for x in reads if x != r], 3))
            rows.append(make_row(grade, subject, unit, qq, choices, r, f"「{k}」は「{r}」。"))
    return dedupe_rows(rows)


# --------------------------------------------------------------------------
# 一問一答（事実プール）共通ジェネレータ
# --------------------------------------------------------------------------
def qa_pool_gen(pool, level="標準"):
    """pool: [(question, answer, [distractors...]), ...] を量産。"""
    all_answers = [a for _, a, _ in pool]

    def f(rng, grade, subject, unit, count):
        rows = []
        guard = 0
        while len(rows) < count and guard < count * 50:
            guard += 1
            q, a, d = rng.choice(pool)
            dist = list(d)
            # distractor 不足は他の解答から補完
            extra = [x for x in all_answers if x != a and x not in dist]
            rng.shuffle(extra)
            dist = (dist + extra)[:3]
            choices = shuffled_choices(rng, a, dist)
            rows.append(make_row(grade, subject, unit, q, choices, a, f"正解は「{a}」。", level))
        return dedupe_rows(rows)
    return f


# --------------------------------------------------------------------------
# 拡張：事実プール・マルチプライヤ（1つの事実から複数フレーミングの類題を量産）
# --------------------------------------------------------------------------
# enriched fact 形式（dict）:
#   {"t": 解答語句, "c": 説明（手がかり）, "cat": 分野ラベル(任意), "w": [誤答語句...](任意)}
# 旧形式 (q, a, [distractors]) も _coerce_fact で取り込み可能。
def _coerce_fact(x):
    if isinstance(x, dict):
        return {
            "t": str(x.get("t", x.get("a", ""))).strip(),
            "c": str(x.get("c", "")).strip(),
            "cat": str(x.get("cat", "")).strip(),
            "w": [str(z).strip() for z in (x.get("w") or []) if str(z).strip()],
        }
    # tuple/list 旧形式: (question, answer, [distractors])
    q, a = x[0], x[1]
    d = list(x[2]) if len(x) > 2 and x[2] else []
    return {"t": str(a).strip(), "c": str(q).strip(), "cat": "", "w": [str(z).strip() for z in d]}


# 解答語句(t)を問う言い回し（{c} を埋め込む）。answer=t。
_FRAMES_T = [
    "次の説明にあてはまる語句として正しいものはどれか。 {c}",
    "一問一答：{c}。当てはまる語句を選びなさい。",
    "次の空欄に入る語句を選びなさい。 「{c}」を（　）という。",
    "{c}を表す語句として最も適切なものはどれか。",
    "次のうち、{c}にあたるものを選びなさい。",
    "重要語チェック：{c}。これを何というか。",
]
# 説明(c)を問う言い回し（{t} を埋め込む）。answer=c。
_FRAMES_C = [
    "「{t}」の説明として最も適切なものはどれか。",
    "「{t}」とは何か。正しいものを選びなさい。",
    "次のうち、「{t}」を正しく説明したものはどれか。",
]


def fact_multiplier(facts, level="標準", t_frames=None, c_frames=None):
    """enriched fact のリストから、複数フレーミングで類題を量産する generator を返す。
    distractor は同 cat を優先し、不足分は全体から補完する。"""
    facts = [_coerce_fact(x) for x in facts]
    facts = [f for f in facts if f["t"] and f["c"]]
    all_t = [f["t"] for f in facts]
    all_c = [f["c"] for f in facts]
    by_cat_t = {}
    by_cat_c = {}
    for f in facts:
        by_cat_t.setdefault(f["cat"], []).append(f["t"])
        by_cat_c.setdefault(f["cat"], []).append(f["c"])
    tf = t_frames or _FRAMES_T
    cf = c_frames or _FRAMES_C

    def _pick_distractors(rng, answer, explicit, same_cat, all_vals, n=3):
        pool, seen = [], {answer}
        for src in (explicit, same_cat, all_vals):
            cand = [x for x in src if x and x not in seen]
            rng.shuffle(cand)
            for x in cand:
                if x not in seen:
                    seen.add(x)
                    pool.append(x)
                if len(pool) >= n:
                    break
            if len(pool) >= n:
                break
        return pool[:n]

    def f(rng, grade, subject, unit, count):
        # 全 (fact, frame) 組を作り、シャッフルして count まで採用
        jobs = []
        for fa in facts:
            for fi in range(len(tf)):
                jobs.append(("t", fa, fi))
            for fi in range(len(cf)):
                jobs.append(("c", fa, fi))
        rng.shuffle(jobs)
        rows = []
        for kind, fa, fi in jobs:
            if len(rows) >= count:
                break
            if kind == "t":
                q = tf[fi].format(c=fa["c"], t=fa["t"])
                ans = fa["t"]
                dist = _pick_distractors(rng, ans, fa["w"], by_cat_t.get(fa["cat"], []), all_t)
                exp = f"正解は「{ans}」。{fa['c']}。"
            else:
                q = cf[fi].format(c=fa["c"], t=fa["t"])
                ans = fa["c"]
                dist = _pick_distractors(rng, ans, [], by_cat_c.get(fa["cat"], []), all_c)
                exp = f"「{fa['t']}」＝{fa['c']}。"
            choices = shuffled_choices(rng, ans, dist)
            rows.append(make_row(grade, subject, unit, q, choices, ans, exp, level))
        rows = dedupe_rows(rows)
        # count に満たない場合は (fact,frame) を使い切ったということ。そのまま返す。
        return rows
    return f


# 理科プール
RIKA_CHU1 = [
    ("花のつくりで、受粉後に種子になるのは？", "胚珠", ["やく", "柱頭", "花弁"]),
    ("光が水中から空気中へ出るとき折れ曲がる現象は？", "屈折", ["反射", "回折", "分散"]),
    ("音の高さを決めるのは？", "振動数", ["振幅", "音速", "波長のみ"]),
    ("物体にはたらく地球からの力は？", "重力", ["摩擦力", "弾性力", "磁力"]),
    ("マグマが地表で急に冷えてできる岩石は？", "火山岩", ["深成岩", "堆積岩", "変成岩"]),
    ("水を電気分解すると陰極に発生する気体は？", "水素", ["酸素", "窒素", "二酸化炭素"]),
    ("石灰水を白くにごらせる気体は？", "二酸化炭素", ["酸素", "水素", "アンモニア"]),
    ("光合成で植物がとり入れる気体は？", "二酸化炭素", ["酸素", "窒素", "水素"]),
    ("種子をつくらずに胞子でふえる植物は？", "シダ植物", ["被子植物", "裸子植物", "コケのみ"]),
    ("地震の最初の小さなゆれは？", "初期微動", ["主要動", "余震", "本震"]),
    ("100gの物体にはたらく重力はおよそ？", "1N", ["10N", "100N", "0.1N"]),
    ("物質が固体から直接気体になる変化は？", "昇華", ["融解", "蒸発", "凝固"]),
]
RIKA_CHU2 = [
    ("酸化銀を加熱して得られる金属は？", "銀", ["銅", "鉄", "金"]),
    ("化学変化の前後で全体の質量は？", "変わらない", ["増える", "減る", "半分になる"]),
    ("だ液に含まれデンプンを分解する消化酵素は？", "アミラーゼ", ["ペプシン", "リパーゼ", "トリプシン"]),
    ("血液中で酸素を運ぶ成分は？", "赤血球", ["白血球", "血小板", "血しょう"]),
    ("電流の大きさを測る器具は？", "電流計", ["電圧計", "抵抗器", "検流計のみ"]),
    ("抵抗R、電流I、電圧Vの関係（オームの法則）は？", "V=IR", ["V=I/R", "V=R/I", "I=VR"]),
    ("空気中の水蒸気が冷やされて水滴になり始める温度は？", "露点", ["沸点", "融点", "氷点"]),
    ("低気圧の中心付近の天気は？", "くもりや雨", ["快晴", "乾燥", "無風"]),
    ("光合成と逆に酸素を使い二酸化炭素を出すはたらきは？", "呼吸", ["蒸散", "発酵", "燃焼"]),
    ("鉄と硫黄が結びついてできる物質は？", "硫化鉄", ["酸化鉄", "硫酸", "鉄粉"]),
    ("電圧が一定のとき抵抗を大きくすると電流は？", "小さくなる", ["大きくなる", "変わらない", "ゼロ"]),
    ("セキツイ動物で体温が一定なのは？", "恒温動物", ["変温動物", "両生類のみ", "魚類"]),
]
RIKA_CHU3 = [
    ("物体が一定の速さで一直線上を進む運動は？", "等速直線運動", ["自由落下", "等加速度運動", "円運動"]),
    ("仕事の単位は？", "J（ジュール）", ["N（ニュートン）", "W（ワット）", "Pa"]),
    ("位置エネルギーと運動エネルギーの和は？", "力学的エネルギー", ["熱エネルギー", "電気エネルギー", "化学エネルギー"]),
    ("水溶液に電流を流して分解することを？", "電気分解", ["中和", "蒸留", "ろ過"]),
    ("酸とアルカリが反応して塩と水ができる反応は？", "中和", ["酸化", "還元", "電離"]),
    ("地球から見て月が太陽を隠す現象は？", "日食", ["月食", "満ち欠け", "公転"]),
    ("生物のふえ方で受精を伴うのは？", "有性生殖", ["無性生殖", "分裂", "出芽"]),
    ("遺伝子の本体である物質は？", "DNA", ["RNA", "タンパク質", "ATP"]),
    ("仕事率の単位は？", "W（ワット）", ["J", "N", "Pa"]),
    ("食物連鎖の出発点となる生物は？", "生産者", ["消費者", "分解者", "捕食者"]),
    ("酸性の水溶液で青色リトマス紙は何色になる？", "赤色", ["青色のまま", "緑色", "黄色"]),
    ("速さ＝距離÷？", "時間", ["質量", "加速度", "力"]),
]

# 社会プール
SHAKAI_CHU1 = [
    ("地球上の位置を示す、赤道に平行な線は？", "緯線", ["経線", "本初子午線", "日付変更線"]),
    ("世界で最も人口の多い州（2020年代）は？", "アジア州", ["アフリカ州", "ヨーロッパ州", "南アメリカ州"]),
    ("イスラム教徒が聖地とする都市は？", "メッカ", ["エルサレム", "ローマ", "バチカン"]),
    ("古代エジプト文明が栄えた川は？", "ナイル川", ["ティグリス川", "インダス川", "黄河"]),
    ("日本最古の貨幣の一つとされるのは？", "和同開珎", ["富本銭以外なし", "寛永通宝", "天保通宝"]),
    ("聖徳太子が定めた役人の心得は？", "十七条の憲法", ["大宝律令", "御成敗式目", "武家諸法度"]),
    ("奈良の大仏をつくらせた天皇は？", "聖武天皇", ["天智天皇", "桓武天皇", "推古天皇"]),
    ("中国文明発祥の川は？", "黄河", ["長江のみ", "ナイル川", "インダス川"]),
    ("世界三大宗教でないものは？", "ヒンドゥー教", ["仏教", "キリスト教", "イスラム教"]),
    ("赤道が通る大陸は？", "アフリカ大陸", ["ユーラシア大陸", "北アメリカ大陸", "オーストラリア大陸"]),
]
SHAKAI_CHU2 = [
    ("日本で最も面積の大きい都道府県は？", "北海道", ["岩手県", "福島県", "長野県"]),
    ("関東地方に広がる火山灰の赤土の台地は？", "関東ローム", ["シラス台地", "カルスト", "リアス海岸"]),
    ("鎌倉幕府を開いた人物は？", "源頼朝", ["足利尊氏", "徳川家康", "平清盛"]),
    ("御成敗式目を定めた執権は？", "北条泰時", ["北条時宗", "源頼朝", "後醍醐天皇"]),
    ("江戸幕府が大名を統制するために定めた法は？", "武家諸法度", ["御成敗式目", "十七条の憲法", "大宝律令"]),
    ("参勤交代を制度化した将軍は？", "徳川家光", ["徳川家康", "徳川綱吉", "徳川吉宗"]),
    ("室町幕府を開いた人物は？", "足利尊氏", ["足利義満", "源頼朝", "織田信長"]),
    ("織田信長が今川義元を破った戦いは？", "桶狭間の戦い", ["関ヶ原の戦い", "長篠の戦い", "壇ノ浦の戦い"]),
    ("豊臣秀吉が行った農民の武器を取り上げる政策は？", "刀狩", ["楽市楽座", "参勤交代", "検地のみ"]),
    ("日本アルプスがある地方は？", "中部地方", ["近畿地方", "東北地方", "九州地方"]),
]
SHAKAI_CHU3 = [
    ("日本国憲法の三大原則でないものは？", "国家主権", ["国民主権", "基本的人権の尊重", "平和主義"]),
    ("国の唯一の立法機関は？", "国会", ["内閣", "裁判所", "内閣府"]),
    ("内閣が国会に対して連帯して責任を負うしくみは？", "議院内閣制", ["大統領制", "三審制", "二院制"]),
    ("司法権を持つ機関は？", "裁判所", ["国会", "内閣", "地方議会"]),
    ("一つの裁判で三回まで裁判を受けられる制度は？", "三審制", ["陪審制", "議院内閣制", "二院制"]),
    ("国際連合の本部がある都市は？", "ニューヨーク", ["ジュネーブ", "パリ", "ロンドン"]),
    ("安全保障理事会の常任理事国でない国は？", "日本", ["アメリカ", "中国", "ロシア"]),
    ("家計が企業に提供し賃金を得るものは？", "労働力", ["資本のみ", "土地のみ", "税金"]),
    ("不景気のとき日本銀行が行う金融政策は？", "国債を買う", ["国債を売る", "増税する", "金利を上げる"]),
    ("円高になると有利になるのは？", "輸入", ["輸出", "観光客誘致", "海外への投資減"]),
]

# 高校 日本史 一問一答
NIHONSHI = [
    ("縄文時代に作られた素焼きの土偶が表すとされるのは？", "豊穣・まじない", ["武器", "貨幣", "農具"]),
    ("邪馬台国の女王は？", "卑弥呼", ["推古天皇", "持統天皇", "額田王"]),
    ("大化の改新の中心人物（後の天智天皇）は？", "中大兄皇子", ["蘇我入鹿", "聖徳太子", "藤原不比等"]),
    ("墾田永年私財法が出されたのは何時代？", "奈良時代", ["平安時代", "飛鳥時代", "鎌倉時代"]),
    ("平安京に遷都した天皇は？", "桓武天皇", ["聖武天皇", "天武天皇", "桓武天皇以外"]),
    ("摂関政治の全盛期を築いた人物は？", "藤原道長", ["藤原鎌足", "菅原道真", "平将門"]),
    ("鎌倉幕府の初代執権は？", "北条時政", ["北条義時", "北条泰時", "北条時宗"]),
    ("元寇のときの執権は？", "北条時宗", ["北条泰時", "北条時政", "足利尊氏"]),
    ("建武の新政を行った天皇は？", "後醍醐天皇", ["後白河天皇", "後鳥羽上皇", "白河上皇"]),
    ("勘合貿易を始めた将軍は？", "足利義満", ["足利義政", "足利尊氏", "徳川家光"]),
    ("鉄砲が伝来した場所は？", "種子島", ["平戸", "長崎", "堺"]),
    ("関ヶ原の戦いに勝利したのは？", "徳川家康", ["石田三成", "豊臣秀吉", "明智光秀"]),
    ("享保の改革を行った将軍は？", "徳川吉宗", ["徳川綱吉", "徳川家光", "田沼意次"]),
    ("寛政の改革を行った老中は？", "松平定信", ["田沼意次", "水野忠邦", "井伊直弼"]),
    ("天保の改革を行った老中は？", "水野忠邦", ["松平定信", "田沼意次", "井伊直弼"]),
    ("日米和親条約を結んだ年は？", "1854年", ["1858年", "1853年", "1867年"]),
    ("大政奉還を行った将軍は？", "徳川慶喜", ["徳川家茂", "徳川家定", "徳川家斉"]),
    ("明治政府が藩を廃止し県を置いた政策は？", "廃藩置県", ["版籍奉還", "地租改正", "学制"]),
    ("大日本帝国憲法が発布された年は？", "1889年", ["1890年", "1885年", "1868年"]),
    ("日清戦争の講和条約は？", "下関条約", ["ポーツマス条約", "ベルサイユ条約", "ワシントン条約"]),
    ("日露戦争の講和条約は？", "ポーツマス条約", ["下関条約", "サンフランシスコ条約", "ベルサイユ条約"]),
    ("第一次世界大戦後の国際平和機構は？", "国際連盟", ["国際連合", "三国同盟", "ワルシャワ条約機構"]),
    ("満州事変のきっかけとなった事件は？", "柳条湖事件", ["盧溝橋事件", "二・二六事件", "五・一五事件"]),
    ("太平洋戦争開戦のきっかけとなった攻撃は？", "真珠湾攻撃", ["ミッドウェー海戦", "ノルマンディー上陸", "盧溝橋事件"]),
    ("日本国憲法が施行された年は？", "1947年", ["1946年", "1945年", "1951年"]),
    ("サンフランシスコ平和条約が結ばれた年は？", "1951年", ["1956年", "1945年", "1960年"]),
    ("日本が国際連合に加盟した年は？", "1956年", ["1951年", "1945年", "1964年"]),
]

# 高校 世界史 一問一答
SEKAISHI = [
    ("メソポタミア文明で用いられた文字は？", "楔形文字", ["象形文字", "アルファベット", "甲骨文字"]),
    ("ハンムラビ法典で有名な王国は？", "バビロニア", ["アッシリア", "エジプト", "ペルシア"]),
    ("ギリシアの都市国家を何という？", "ポリス", ["コロッセオ", "アゴラ", "アクロポリス"]),
    ("アレクサンドロス大王が築いた帝国の文化融合を？", "ヘレニズム", ["ルネサンス", "ゴシック", "バロック"]),
    ("ローマ帝国を東西に分けた皇帝は？", "テオドシウス", ["カエサル", "アウグストゥス", "ネロ"]),
    ("中国で最初に統一を成し遂げた王朝は？", "秦", ["漢", "唐", "隋"]),
    ("シルクロードで東西交易が盛んだった中国の王朝は？", "唐", ["秦", "宋", "明"]),
    ("イスラム教の創始者は？", "ムハンマド", ["イエス", "ブッダ", "モーセ"]),
    ("十字軍の目的地となった聖地は？", "エルサレム", ["メッカ", "ローマ", "コンスタンティノープル"]),
    ("ルネサンスが最初に花開いた国は？", "イタリア", ["フランス", "イギリス", "ドイツ"]),
    ("宗教改革を始めた人物は？", "ルター", ["カルヴァン", "ヘンリ8世", "ロヨラ"]),
    ("新大陸に到達したとされる航海者は？", "コロンブス", ["マゼラン", "バスコ・ダ・ガマ", "クック"]),
    ("フランス革命が始まった年は？", "1789年", ["1776年", "1804年", "1815年"]),
    ("『人権宣言』が出された革命は？", "フランス革命", ["アメリカ独立革命", "名誉革命", "ロシア革命"]),
    ("産業革命が最初に起こった国は？", "イギリス", ["フランス", "ドイツ", "アメリカ"]),
    ("アメリカ独立宣言が出された年は？", "1776年", ["1789年", "1783年", "1865年"]),
    ("ナポレオンが皇帝になった年は？", "1804年", ["1789年", "1815年", "1799年"]),
    ("第一次世界大戦のきっかけとなった事件は？", "サラエボ事件", ["真珠湾攻撃", "柳条湖事件", "二月革命"]),
    ("ロシア革命を指導した人物は？", "レーニン", ["スターリン", "マルクス", "トロツキー"]),
    ("世界恐慌が始まった年は？", "1929年", ["1914年", "1939年", "1945年"]),
    ("第二次世界大戦が終わった年は？", "1945年", ["1939年", "1941年", "1948年"]),
    ("冷戦下で東西を分断した壁は？", "ベルリンの壁", ["万里の長城", "ハドリアヌスの長城", "鉄のカーテン城壁"]),
    ("国際連合が発足した年は？", "1945年", ["1920年", "1919年", "1951年"]),
]

# 古文文法
KOBUN_BUNPOU = [
    ("動詞「あり」の活用の種類は？", "ラ行変格活用", ["四段活用", "上二段活用", "下二段活用"]),
    ("助動詞「き」の意味は？", "過去（直接経験）", ["過去（伝聞）", "推量", "打消"]),
    ("助動詞「けり」の意味は？", "過去・詠嘆", ["完了", "打消", "使役"]),
    ("助動詞「つ・ぬ」の意味は？", "完了", ["過去", "推量", "打消"]),
    ("助動詞「む」の活用形「め」が現れる係助詞は？", "こそ", ["ぞ", "なむ", "や"]),
    ("助動詞「べし」の意味でないものは？", "打消", ["推量", "意志", "当然"]),
    ("助動詞「らむ」の意味は？", "現在推量", ["過去推量", "完了", "打消"]),
    ("助動詞「けむ」の意味は？", "過去推量", ["現在推量", "完了", "意志"]),
    ("助動詞「なり」（伝聞推定）の接続は？", "終止形", ["連体形", "未然形", "已然形"]),
    ("助動詞「る・らる」の意味でないものは？", "完了", ["受身", "尊敬", "自発"]),
    ("助動詞「す・さす」の意味は？", "使役・尊敬", ["打消", "過去", "完了"]),
    ("打消の助動詞「ず」の連体形は？", "ぬ", ["ね", "ざる", "ず"]),
    ("格助詞「の」の用法でないものは？", "逆接", ["主格", "連体修飾格", "同格"]),
    ("尊敬の補助動詞は？", "たまふ", ["はべり", "たてまつる", "まうす"]),
    ("謙譲の動詞「奏す」は誰に申し上げる？", "天皇・上皇", ["中宮", "大臣", "庶民"]),
    ("係り結びで「や・か」が表すのは？", "疑問・反語", ["強意", "詠嘆", "希望"]),
]

# 漢文
KANBUN = [
    ("漢文を日本語で読むための符号を？", "訓点", ["送り仮名のみ", "ルビ", "句読点のみ"]),
    ("下から上へ一字返って読む記号は？", "レ点", ["一二点", "上下点", "甲乙点"]),
    ("二字以上を隔てて返る記号は？", "一二点", ["レ点", "再読文字", "返り点なし"]),
    ("「未」のように二度読む字を？", "再読文字", ["置き字", "助字", "返読文字"]),
    ("再読文字「未」の意味は？", "まだ〜ない", ["すでに〜", "〜べき", "〜したい"]),
    ("再読文字「将・且」の意味は？", "今にも〜しようとする", ["すでに〜した", "決して〜ない", "もし〜なら"]),
    ("再読文字「当」の意味は？", "当然〜すべきだ", ["まだ〜ない", "たまたま〜", "もし〜なら"]),
    ("置き字「而」の主な役割は？", "順接・逆接の接続", ["疑問", "断定", "使役"]),
    ("「不」は何を表す助字？", "否定", ["疑問", "使役", "受身"]),
    ("使役を表す代表的な字は？", "使・令", ["不・無", "見・被", "豈・寧"]),
    ("受身を表す字は？", "見・被", ["使・令", "不・弗", "如・若"]),
    ("「豈〜乎」が表す句法は？", "反語", ["仮定", "比較", "限定"]),
    ("「如〜何」が表すのは？", "疑問（どうするか）", ["否定", "使役", "受身"]),
    ("漢詩で一句が五字のものを？", "五言", ["七言", "四言", "六言"]),
    ("四句からなる漢詩を？", "絶句", ["律詩", "古詩", "楽府"]),
    ("八句からなる漢詩を？", "律詩", ["絶句", "排律", "詞"]),
    ("孔子の言行を記した書物は？", "論語", ["老子", "孟子", "荘子"]),
]

# 高校 物理
BUTSURI = [
    ("速度の変化の割合を表す量は？", "加速度", ["速さ", "変位", "運動量"]),
    ("力の単位は？", "N（ニュートン）", ["J", "W", "Pa"]),
    ("運動の第2法則 F=？", "ma", ["mv", "m/a", "mgh"]),
    ("仕事の単位は？", "J（ジュール）", ["N", "W", "Pa"]),
    ("仕事率の単位は？", "W（ワット）", ["J", "N", "Hz"]),
    ("運動量の式は？", "mv", ["ma", "mgh", "1/2mv^2"]),
    ("運動エネルギーの式は？", "1/2mv^2", ["mgh", "mv", "ma"]),
    ("位置エネルギー（重力）の式は？", "mgh", ["1/2mv^2", "mv", "ma"]),
    ("電気抵抗の単位は？", "Ω（オーム）", ["A", "V", "W"]),
    ("オームの法則は？", "V=IR", ["V=I/R", "I=VR", "R=VI"]),
    ("波の伝わる速さ v＝？", "fλ", ["f/λ", "λ/f", "f+λ"]),
    ("音の高さに対応する量は？", "振動数", ["振幅", "波長のみ", "音速"]),
    ("凸レンズで実像ができるのは焦点の？", "外側に物体", ["内側に物体", "焦点上", "レンズ上"]),
    ("電力 P＝？", "VI", ["V/I", "I/V", "V+I"]),
    ("熱量の単位は？", "J", ["W", "N", "Pa"]),
    ("光の速さはおよそ？", "3×10^8 m/s", ["3×10^6 m/s", "3×10^5 km/s 以外", "340 m/s"]),
    ("原子核を構成する粒子は？", "陽子と中性子", ["陽子と電子", "中性子と電子", "陽子のみ"]),
]

# 高校 化学
KAGAKU = [
    ("物質量の単位は？", "mol（モル）", ["g", "L", "個"]),
    ("アボガドロ定数はおよそ？", "6.0×10^23 /mol", ["6.0×10^22 /mol", "3.0×10^23 /mol", "1.0×10^23 /mol"]),
    ("水の化学式は？", "H2O", ["H2O2", "HO", "OH"]),
    ("二酸化炭素の化学式は？", "CO2", ["CO", "C2O", "CO3"]),
    ("塩酸の化学式は？", "HCl", ["HClO", "H2Cl", "ClO"]),
    ("酸の水溶液が示す性質は？", "酸性", ["アルカリ性", "中性", "両性"]),
    ("pH7の水溶液は？", "中性", ["酸性", "アルカリ性", "強酸性"]),
    ("中和でできる物質は？", "塩と水", ["酸と塩基", "金属と水", "気体のみ"]),
    ("金属がさびるのは何という反応？", "酸化", ["還元", "中和", "電離"]),
    ("電子を受け取る変化は？", "還元", ["酸化", "中和", "電離"]),
    ("周期表の縦の列を？", "族", ["周期", "列", "段"]),
    ("周期表の横の行を？", "周期", ["族", "群", "段"]),
    ("最も軽い元素は？", "水素", ["ヘリウム", "炭素", "酸素"]),
    ("空気中に最も多い気体は？", "窒素", ["酸素", "二酸化炭素", "アルゴン"]),
    ("有機化合物に必ず含まれる元素は？", "炭素", ["窒素", "硫黄", "リン"]),
    ("メタンの化学式は？", "CH4", ["C2H6", "CH3", "C2H4"]),
    ("ベンゼンの炭素数は？", "6", ["5", "7", "12"]),
    ("水素イオン濃度が高いほどpHは？", "小さい", ["大きい", "変わらない", "7に近づく"]),
]

# 高校 生物
SEIBUTSU = [
    ("細胞の遺伝情報を担う物質は？", "DNA", ["RNA", "ATP", "タンパク質"]),
    ("細胞内でエネルギー通貨と呼ばれる物質は？", "ATP", ["DNA", "RNA", "グルコース"]),
    ("呼吸が行われる細胞小器官は？", "ミトコンドリア", ["葉緑体", "核", "リボソーム"]),
    ("光合成が行われる細胞小器官は？", "葉緑体", ["ミトコンドリア", "核", "ゴルジ体"]),
    ("タンパク質を合成する細胞小器官は？", "リボソーム", ["核", "葉緑体", "液胞"]),
    ("DNAの塩基でアデニンと対をなすのは？", "チミン", ["グアニン", "シトシン", "ウラシル"]),
    ("DNAの塩基でグアニンと対をなすのは？", "シトシン", ["チミン", "アデニン", "ウラシル"]),
    ("遺伝情報からタンパク質をつくる過程の最初は？", "転写", ["翻訳", "複製", "分裂"]),
    ("血糖値を下げるホルモンは？", "インスリン", ["グルカゴン", "アドレナリン", "チロキシン"]),
    ("体内環境を一定に保つはたらきを？", "恒常性（ホメオスタシス）", ["代謝", "適応", "進化"]),
    ("生物が共通の祖先から変化してきたことを？", "進化", ["遺伝", "変異のみ", "適応放散のみ"]),
    ("ある地域のすべての生物と環境のまとまりを？", "生態系", ["個体群", "群集のみ", "バイオーム"]),
    ("食物連鎖で植物を食べる動物は？", "一次消費者", ["生産者", "二次消費者", "分解者"]),
    ("光合成でつくられる有機物は？", "デンプン（糖）", ["タンパク質", "脂質", "核酸"]),
    ("ヒトの体細胞の染色体数は？", "46本", ["23本", "48本", "44本"]),
    ("減数分裂でできる生殖細胞の染色体数は体細胞の？", "半分", ["同じ", "2倍", "4倍"]),
    ("自律神経で興奮時にはたらくのは？", "交感神経", ["副交感神経", "運動神経", "感覚神経"]),
]


# --------------------------------------------------------------------------
# 高校 古文文法 / 漢文 / 数学 / 英文法・語彙 を qa か parametric で割り当て
# --------------------------------------------------------------------------
# 高校英文法・語法
ENG_KOUKOU_GRAMMAR = [
    ("空所補充: I look forward ___ seeing you.", "to", ["for", "of", "at"]),
    ("空所補充: She is used ___ getting up early.", "to", ["for", "with", "of"]),
    ("空所補充: He insisted ___ paying the bill.", "on", ["at", "to", "of"]),
    ("空所補充: I am not capable ___ doing it.", "of", ["to", "for", "on"]),
    ("空所補充: It is no use ___ over spilt milk.", "crying", ["to cry", "cried", "cry"]),
    ("空所補充: ___ harder, he would have passed.", "Had he worked", ["If he worked", "He had worked", "Did he work"]),
    ("空所補充: I wish I ___ rich.", "were", ["am", "was being", "will be"]),
    ("空所補充: ___ for your help, I would have failed.", "But", ["Except", "Without doubt", "Despite"]),
    ("空所補充: The number of students ___ increasing.", "is", ["are", "were", "have"]),
    ("空所補充: Hardly ___ arrived when it began to rain.", "had he", ["he had", "did he", "he did"]),
    ("空所補充: I'd rather you ___ now.", "left", ["leave", "will leave", "to leave"]),
    ("空所補充: Not until he came ___ the truth.", "did we know", ["we knew", "we did know", "knew we"]),
    ("空所補充: He is too proud ___ ask for help.", "to", ["for", "of", "that"]),
    ("空所補充: So ___ was the book that I read it twice.", "interesting", ["interested", "interest", "interestingly"]),
    ("空所補充: I have no choice but ___ accept.", "to", ["for", "of", "in"]),
    ("空所補充: Provided ___ it rains, we'll stay home.", "that", ["if", "unless", "whether"]),
]

ENG_KOUKOU_IDIOM = [
    ("熟語: give up の意味は？", "あきらめる", ["始める", "続ける", "手伝う"]),
    ("熟語: put off の意味は？", "延期する", ["着る", "消す", "始める"]),
    ("熟語: look after の意味は？", "世話をする", ["探す", "似ている", "見上げる"]),
    ("熟語: come up with の意味は？", "思いつく", ["追いつく", "立ち上がる", "現れる"]),
    ("熟語: put up with の意味は？", "我慢する", ["建てる", "提案する", "片付ける"]),
    ("熟語: take after の意味は？", "似ている", ["世話する", "追いかける", "脱ぐ"]),
    ("熟語: call off の意味は？", "中止する", ["電話する", "呼び出す", "立ち寄る"]),
    ("熟語: run out of の意味は？", "使い果たす", ["逃げ出す", "走り去る", "出会う"]),
    ("熟語: get along with の意味は？", "仲良くやる", ["追い越す", "降りる", "乗り込む"]),
    ("熟語: make up for の意味は？", "埋め合わせる", ["仲直りする", "化粧する", "でっち上げる"]),
    ("熟語: account for の意味は？", "説明する／占める", ["数える", "責める", "報告だけする"]),
    ("熟語: in terms of の意味は？", "〜の観点から", ["〜の代わりに", "〜にもかかわらず", "〜の間"]),
    ("熟語: as a result of の意味は？", "〜の結果として", ["〜の原因で始め", "〜に加えて", "〜を除いて"]),
    ("熟語: be likely to の意味は？", "〜しそうだ", ["〜してはいけない", "〜したい", "〜に似ている"]),
    ("熟語: on behalf of の意味は？", "〜を代表して", ["〜の後ろで", "〜のために働かず", "〜の前で"]),
]


# --------------------------------------------------------------------------
# [B] LLM良問プール（読解・記述・recall・作文）
# --------------------------------------------------------------------------
def gen_dokkai_setsumei(rng, grade, subject, unit, count):
    """説明的文章の読解（短い説明文＋設問をパラメトリックに合成）"""
    rows = []
    topics = [
        ("リサイクル", "資源を再利用すること", "ごみを減らし資源を大切にするため"),
        ("睡眠", "脳と体を休めること", "成長と記憶の定着を助けるため"),
        ("読書", "本を読むこと", "語彙が増え想像力が育つため"),
        ("運動", "体を動かすこと", "健康を保ち体力をつけるため"),
        ("あいさつ", "言葉を交わすこと", "人と人との関係を円滑にするため"),
        ("地産地消", "地元の産物を地元で消費すること", "輸送の負担を減らし地域を支えるため"),
        ("森林", "木が育つ場所", "二酸化炭素を吸収し水を蓄えるため"),
        ("水", "生命に欠かせない物質", "体の大部分を占め生命を維持するため"),
        ("時間", "限りある資源", "計画的に使うことで成果が上がるため"),
        ("協力", "力を合わせること", "一人では難しいことを実現できるため"),
    ]
    while len(rows) < count:
        t, what, why = rng.choice(topics)
        passage = f"【文章】{t}とは、{what}である。筆者は{t}が大切だと述べる。なぜなら、{why}からだ。"
        kind = rng.randint(0, 2)
        if kind == 0:
            q = f"{passage}\n問: 筆者が{t}を大切だと考える理由として最も適切なものは？"
            ans = why
            dist = [w for _, _, w in topics if w != why]
            choices = shuffled_choices(rng, ans, rng.sample(dist, 3))
            exp = f"本文に「なぜなら、{why}からだ」とある。"
        elif kind == 1:
            q = f"{passage}\n問: 「{t}」の説明として本文に合うものは？"
            ans = what
            dist = [w for _, w, _ in topics if w != what]
            choices = shuffled_choices(rng, ans, rng.sample(dist, 3))
            exp = f"本文冒頭に「{t}とは、{what}である」とある。"
        else:
            q = f"{passage}\n問: この文章の話題（テーマ）は？"
            ans = t
            dist = [x for x, _, _ in topics if x != t]
            choices = shuffled_choices(rng, ans, rng.sample(dist, 3))
            exp = f"全体を通して「{t}」について述べている。"
        rows.append(make_row(grade, subject, unit, q, choices, ans, exp))
    return dedupe_rows(rows)


def gen_dokkai_bungaku(rng, grade, subject, unit, count):
    """文学的文章の読解（心情・場面把握）"""
    rows = []
    scenes = [
        ("ぼく", "試合に負けた", "くやしい", "うつむいて歩いた"),
        ("わたし", "友だちと仲直りした", "うれしい", "思わず笑顔になった"),
        ("少年", "大切な犬を亡くした", "悲しい", "なみだがあふれた"),
        ("彼女", "賞をもらった", "誇らしい", "胸を張った"),
        ("ぼく", "発表で失敗した", "はずかしい", "顔が赤くなった"),
        ("少女", "迷子の子を助けた", "うれしい", "あたたかい気持ちになった"),
        ("わたし", "引っ越す友を見送った", "さびしい", "手をふり続けた"),
        ("彼", "初めて自転車に乗れた", "うれしい", "大声で叫んだ"),
    ]
    while len(rows) < count:
        who, event, feel, action = rng.choice(scenes)
        passage = f"【文章】{event}とき、{who}は{action}。"
        kind = rng.randint(0, 1)
        if kind == 0:
            q = f"{passage}\n問: このときの{who}の心情として最も適切なものは？"
            ans = feel
            dist = [f for _, _, f, _ in scenes if f != feel]
            choices = shuffled_choices(rng, ans, rng.sample(list(set(dist)), 3))
            exp = f"「{action}」という描写から「{feel}」気持ちが読み取れる。"
        else:
            q = f"{passage}\n問: {who}の様子を表す表現は？"
            ans = action
            dist = [a for _, _, _, a in scenes if a != action]
            choices = shuffled_choices(rng, ans, rng.sample(dist, 3))
            exp = f"本文に「{action}」とある。"
        rows.append(make_row(grade, subject, unit, q, choices, ans, exp))
    return dedupe_rows(rows)


def gen_sakubun_kijutsu(rng, grade, subject, unit, count):
    """作文・記述（記述式：choices空欄、模範解答を answer に）"""
    rows = []
    themes = [
        ("あなたが今いちばんがんばっていることについて、理由をふくめて80字程度で書きなさい。",
         "私が今がんばっているのは部活動である。なぜなら、仲間と協力して目標を達成する喜びを感じられるからだ。"),
        ("「読書のよさ」について、あなたの考えを理由をあげて書きなさい。",
         "読書のよさは、知らない世界を体験できることだ。本を通して多様な考え方に触れ、視野が広がるからである。"),
        ("「友だちと意見が分かれたとき、どうするか」あなたの考えを書きなさい。",
         "まず相手の意見をよく聞き、なぜそう考えるのかを理解する。その上で自分の考えも伝え、よりよい結論を一緒に探す。"),
        ("環境を守るために自分にできることを、具体例をあげて書きなさい。",
         "私にできるのは、ごみの分別とマイバッグの利用だ。小さな行動でも続ければ資源の節約につながると考えるからだ。"),
        ("「努力は必ず報われるか」について、あなたの考えを書きなさい。",
         "努力が必ず結果に結びつくとは限らない。しかし努力の過程で得た力や経験は、別の場面で必ず役立つと考える。"),
    ]
    while len(rows) < count:
        q, model = rng.choice(themes)
        # 記述式：choices空欄、answer=模範解答
        rows.append(make_row(grade, subject, unit, q, [], model,
                             "記述式。論点→理由→具体の順で書けているかを確認。"))
        if len(set((r[4], r[9]) for r in rows)) >= len(themes):
            break
    return dedupe_rows(rows)


def gen_recall_eng(rng, grade, subject, unit, count):
    """英語主要文法の再現性チェック（recall）"""
    return gen_eng_grammar_chu3(rng, grade, subject, unit, count)


def gen_recall_math(rng, grade, subject, unit, count):
    """数学 証明・考え方系 recall（記述寄り・選択式の方針確認）"""
    rows = []
    pool = [
        ("二等辺三角形の底角が等しいことを示すには、まず何を引くとよい？", "頂角の二等分線", ["外接円", "重心", "垂線の足のみ"]),
        ("合同を示す手がかりとして正しくないものは？", "3つの角が等しい(AAA)", ["3辺(SSS)", "2辺と間の角(SAS)", "1辺と両端の角(ASA)"]),
        ("平行線の同位角は？", "等しい", ["和が180°", "和が90°", "比が1:2"]),
        ("相似を示す条件で正しいものは？", "2組の角がそれぞれ等しい", ["3組の角の和が等しい", "面積が等しい", "周が等しい"]),
        ("背理法ではまず何を仮定する？", "結論の否定", ["結論そのもの", "仮定の否定", "無関係な命題"]),
        ("円周角は同じ弧の中心角の？", "半分", ["2倍", "等しい", "3倍"]),
    ]
    return qa_pool_gen(pool)(rng, grade, subject, unit, count)


def gen_recall_kobun(rng, grade, subject, unit, count):
    """古文 助動詞・敬語 recall"""
    pool = KOBUN_BUNPOU + [
        ("尊敬語「おはす」の意味は？", "いらっしゃる", ["申し上げる", "拝見する", "うけたまわる"]),
        ("謙譲語「たてまつる」の意味は？", "差し上げる", ["くださる", "おっしゃる", "いらっしゃる"]),
        ("丁寧語「はべり」の意味は？", "あります／ございます", ["いらっしゃる", "申し上げる", "ご覧になる"]),
    ]
    return qa_pool_gen(pool)(rng, grade, subject, unit, count)


def gen_cluster_btier(rng, grade, subject, unit, count):
    """語彙マスター B-tier クラスタ分け（語をテーマで分類する問題）"""
    clusters = {
        "感情を表す語": ["happy", "sad", "angry", "afraid", "excited"],
        "動作を表す語": ["run", "jump", "swim", "throw", "catch"],
        "学校に関する語": ["teacher", "student", "classroom", "homework", "subject"],
        "自然に関する語": ["mountain", "river", "forest", "ocean", "valley"],
        "時を表す語": ["morning", "noon", "evening", "yesterday", "tomorrow"],
    }
    rows = []
    items = [(w, cat) for cat, ws in clusters.items() for w in ws]
    cats = list(clusters.keys())
    while len(rows) < count:
        w, cat = rng.choice(items)
        q = f"次の語「{w}」が属するクラスタ（グループ）は？"
        choices = shuffled_choices(rng, cat, rng.sample([c for c in cats if c != cat], 3))
        rows.append(make_row(grade, subject, unit, q, choices, cat, f"「{w}」は「{cat}」に分類される。"))
    return dedupe_rows(rows)


def gen_cluster_ctier(rng, grade, subject, unit, count):
    """語彙マスター C-tier 2001-3000 高頻度クラスタ"""
    clusters = {
        "意見・主張に関する語": ["argue", "claim", "insist", "suggest", "assert"],
        "増減を表す語": ["increase", "decrease", "expand", "reduce", "decline"],
        "思考に関する語": ["analyze", "consider", "evaluate", "interpret", "assume"],
        "社会・制度に関する語": ["policy", "system", "institution", "regulation", "authority"],
        "因果に関する語": ["cause", "effect", "result", "influence", "factor"],
    }
    rows = []
    items = [(w, cat) for cat, ws in clusters.items() for w in ws]
    cats = list(clusters.keys())
    while len(rows) < count:
        w, cat = rng.choice(items)
        q = f"高頻度語「{w}」が属するテーマ・クラスタは？"
        choices = shuffled_choices(rng, cat, rng.sample([c for c in cats if c != cat], 3))
        rows.append(make_row(grade, subject, unit, q, choices, cat, f"「{w}」は「{cat}」に分類される。"))
    return dedupe_rows(rows)


def gen_kobun_dokkai(rng, grade, subject, unit, count):
    """古文読解（現代語訳）：有名古語・一文の現代語訳を選ぶ"""
    pool = [
        ("「いとをかし」の現代語訳は？", "たいへん趣がある", ["とても怒っている", "少し悲しい", "全く面白くない"]),
        ("「あはれなり」の現代語訳は？", "しみじみと心打たれる", ["かわいそうで腹立たしい", "うれしくて笑う", "退屈だ"]),
        ("「つきづきし」の現代語訳は？", "似つかわしい・ふさわしい", ["毎月のことだ", "疲れている", "珍しい"]),
        ("「ありがたし」の現代語訳は？", "めったにない・珍しい", ["感謝している", "ありふれている", "ありえない"]),
        ("「うつくし」の現代語訳は？", "かわいらしい", ["美しい景色だ", "正しい", "立派だ"]),
        ("「やうやう白くなりゆく」の現代語訳は？", "だんだん白くなっていく", ["ようやく白くなった", "急に白くなる", "白く見える"]),
        ("「ねぶたし」の現代語訳は？", "眠い", ["ねたましい", "粘り強い", "値打ちがある"]),
        ("「かなし」（愛し）の現代語訳は？", "いとしい・かわいい", ["悲しい", "金がない", "必ず"]),
        ("「をさなし」の現代語訳は？", "幼い", ["収まらない", "おさえる", "長い"]),
        ("「いそぎ」の現代語訳は？", "準備・支度", ["急ぐこと", "静かに", "怒り"]),
        ("「げに」の現代語訳は？", "なるほど・本当に", ["元気に", "原因は", "下品に"]),
        ("「さらに〜ず」の現代語訳は？", "決して〜ない", ["さらに〜する", "そのうえ〜", "再び〜する"]),
        ("「な〜そ」の現代語訳は？", "〜するな（禁止）", ["〜しよう", "〜したい", "〜だなあ"]),
        ("「かしこし」の現代語訳は？", "おそれ多い・すぐれている", ["かしこまる", "賢くない", "遠い"]),
        ("「いまめかし」の現代語訳は？", "今風で華やかだ", ["今すぐだ", "古めかしい", "まぶしい"]),
    ]
    return qa_pool_gen(pool)(rng, grade, subject, unit, count)


def gen_eng_reading(rng, grade, subject, unit, count):
    """英語長文読解：短いパッセージ＋内容一致のMCQ（合成）"""
    rows = []
    people = [("Ken", "soccer", "every Sunday", "the park"),
              ("Mary", "reading", "after dinner", "the library"),
              ("Tom", "cooking", "on weekends", "the kitchen"),
              ("Yuki", "playing the piano", "in the evening", "the music room"),
              ("Emma", "swimming", "every morning", "the pool"),
              ("Sam", "drawing pictures", "at night", "his room")]
    while len(rows) < count:
        name, hobby, when, place = rng.choice(people)
        passage = (f"[Passage] {name} likes {hobby}. {name} enjoys it {when} at {place}. "
                   f"It makes {name} very happy.")
        kind = rng.randint(0, 2)
        if kind == 0:
            q = f"{passage}\nQ: What does {name} like?"
            ans = hobby
            dist = [h for _, h, _, _ in people if h != hobby]
            choices = shuffled_choices(rng, ans, rng.sample(dist, 3))
            exp = f"本文に '{name} likes {hobby}.' とある。"
        elif kind == 1:
            q = f"{passage}\nQ: When does {name} enjoy it?"
            ans = when
            dist = [w for _, _, w, _ in people if w != when]
            choices = shuffled_choices(rng, ans, rng.sample(list(set(dist)), 3))
            exp = f"本文に 'enjoys it {when}' とある。"
        else:
            q = f"{passage}\nQ: Where does {name} do it?"
            ans = place
            dist = [p for _, _, _, p in people if p != place]
            choices = shuffled_choices(rng, ans, rng.sample(list(set(dist)), 3))
            exp = f"本文に 'at {place}' とある。"
        rows.append(make_row(grade, subject, unit, q, choices, ans, exp))
    return dedupe_rows(rows)


def gen_eng_writing(rng, grade, subject, unit, count):
    """和文英訳・自由英作文（記述式：choices空欄、模範英文をanswerに）"""
    pool = [
        ("和文英訳: 私は毎朝6時に起きます。", "I get up at six every morning."),
        ("和文英訳: 彼は3年間英語を勉強しています。", "He has studied English for three years."),
        ("和文英訳: もし時間があれば、私はあなたを手伝います。", "If I had time, I would help you."),
        ("和文英訳: この本は私の兄によって書かれました。", "This book was written by my brother."),
        ("和文英訳: 私は彼が来るのを待っています。", "I am waiting for him to come."),
        ("和文英訳: 英語を話すことは難しい。", "Speaking English is difficult."),
        ("和文英訳: 私は医者になりたい。", "I want to be a doctor."),
        ("和文英訳: 彼女は昨日から忙しい。", "She has been busy since yesterday."),
        ("自由英作文(30語程度): あなたの好きな季節とその理由を書きなさい。",
         "My favorite season is summer because I can swim in the sea and enjoy festivals with my family. The long days make me feel free and happy."),
        ("自由英作文(30語程度): 読書は大切だと思うか、理由とともに書きなさい。",
         "I think reading is important because it gives us new knowledge and ideas. Through books, we can experience many worlds and understand other people better."),
        ("自由英作文(30語程度): 学校生活で一番楽しいことは何か書きなさい。",
         "The most enjoyable thing in my school life is the sports festival. I practice hard with my friends, and working together toward one goal makes us very close."),
    ]
    rows = []
    for q, model in pool:
        rows.append(make_row(grade, subject, unit, q, [], model,
                             "記述式。文法の正確さと内容の一貫性を確認。"))
    return dedupe_rows(rows)


# --------------------------------------------------------------------------
# ディスパッチ：generator 名 → 関数
# --------------------------------------------------------------------------
import pools as _pools


def _fact_gen(name, embedded, level="標準"):
    """拡張プールがあれば fact_multiplier、無ければ埋め込みプールで qa_pool_gen。"""
    data = _pools.get(name, None)
    if data:
        return fact_multiplier(data, level)
    return fact_multiplier(embedded, level)  # 埋め込み(q,a,d)も coerce で対応


def _vocab_gen_ex(name, embedded, level="標準"):
    data = _pools.get(name, embedded)
    return pool_vocab_gen_ex(data, level)


def gen_eng_grammar_koukou(pool_name, embedded):
    """高校英文法：空所補充プールを2通りの言い回しで量産（distinct 増）。"""
    pool = _pools.get(pool_name, embedded)
    pool = [x for x in pool if isinstance(x, (list, tuple)) and len(x) >= 2]

    def f(rng, grade, subject, unit, count):
        rows = []
        for item in pool:
            q, a = item[0], item[1]
            d = list(item[2]) if len(item) > 2 and item[2] else []
            sent = re.sub(r"^空所補充[:：]\s*", "", str(q))
            variants = [
                str(q),
                f"次の英文の空所に入る最も適切なものを選びなさい。 {sent}",
            ]
            for vq in variants:
                choices = shuffled_choices(rng, a, d)
                rows.append(make_row(grade, subject, unit, vq, choices, a, f"正解は {a}。", "標準"))
        rng.shuffle(rows)
        return dedupe_rows(rows)[:count]
    return f


def _kanji_rows(rng, grade, subject, unit, kanji_pool, level="標準"):
    rows = []
    reads = [r for _, r in kanji_pool]
    kanjis = [k for k, _ in kanji_pool]
    for k, r in kanji_pool:
        q = f"次の漢字の読みを選びなさい。 {k}"
        dist = rng.sample([x for x in reads if x != r], min(3, max(1, len(reads) - 1)))
        rows.append(make_row(grade, subject, unit, q, shuffled_choices(rng, r, dist), r, f"「{k}」は「{r}」。", level))
        q2 = f"次の読みを漢字で書くとどれか。 {r}"
        dist2 = rng.sample([x for x in kanjis if x != k], min(3, max(1, len(kanjis) - 1)))
        rows.append(make_row(grade, subject, unit, q2, shuffled_choices(rng, k, dist2), k, f"「{r}」は「{k}」。", level))
    return rows


def kokugo_gen(grammar_name):
    """国語：漢字（読み・書き）＋ 文法/古典の事実プールを multiplier で量産。"""
    def f(rng, grade, subject, unit, count):
        kanji = _pools.get("kokugo_kanji", KANJI_POOL)
        gdata = _pools.get(grammar_name, None)
        rows = []
        if gdata:
            rows += fact_multiplier(gdata)(rng, grade, subject, unit, count)
        rows += _kanji_rows(rng, grade, subject, unit, kanji)
        rng.shuffle(rows)
        return dedupe_rows(rows)[:count]
    return f


# ==========================================================================
# 追加ジェネレータ：zero-stock 単元のパラメトリック量産（完全一致重複のみ排除）
# ==========================================================================
_TIMES_PRES = ["every day", "every morning", "after school", "on weekends", "every Sunday", "these days"]
_TIMES_PAST = ["yesterday", "last night", "this morning", "last week", "two days ago", "at that time"]
_TIMES_FUT  = ["tomorrow", "next week", "next Sunday", "soon", "this evening", "next month"]
_PLACES = ["in the room", "at school", "in the park", "at home", "over there", "near the door", "in the library", "by the window"]
_NUMS = [("two", 2), ("three", 3), ("four", 4), ("five", 5), ("six", 6), ("seven", 7), ("eight", 8), ("ten", 10)]
_NOUNS_CONS = ["book", "dog", "cat", "pen", "desk", "ball", "car", "bag", "cup", "box", "bird", "table",
               "chair", "clock", "flower", "train", "house", "ball", "bus", "dish"]
_NOUNS_VOWEL = ["apple", "orange", "egg", "umbrella", "idea", "hour", "animal", "island", "onion",
                "email", "artist", "engineer", "elephant", "octopus"]


def _plural(n):
    if n.endswith(("s", "x", "ch", "sh")):
        return n + "es"
    if n.endswith("y") and (len(n) < 2 or n[-2] not in "aeiou"):
        return n[:-1] + "ies"
    return n + "s"


def gen_eng_ippan(rng, grade, subject, unit, count):
    """中1英語：一般動詞（現在形・原形）"""
    rows = []; verbs = list(VERB_TABLE.keys()); guard = 0
    subs = ["I", "You", "We", "They", "My friends", "The students", "You and I"]
    while len(rows) < count and guard < count * 20:
        guard += 1
        s = rng.choice(subs); v = rng.choice(verbs); o = rng.choice(ENG_OBJECTS); t = rng.choice(_TIMES_PRES)
        if rng.random() < 0.5:
            q = f"空所に入る語を選びなさい。  {s} ___ {o} {t}.（一般動詞の現在形）"
            ans = v; exp = f"主語が{s}なので一般動詞は原形 {v}。"
            ch = shuffled_choices(rng, ans, [VERB_TABLE[v][0], VERB_TABLE[v][1], "to " + v])
        else:
            q = f"空所に入る語を選びなさい。  {s} do not ___ {o} {t}.（否定文）"
            ans = v; exp = f"do not の後は動詞の原形 {v}。"
            ch = shuffled_choices(rng, ans, [VERB_TABLE[v][0], VERB_TABLE[v][2], "to " + v])
        rows.append(make_row(grade, subject, unit, q, ch, ans, exp))
    return dedupe_rows(rows)


def gen_eng_meishi(rng, grade, subject, unit, count):
    """中1英語：名詞の複数形・冠詞(a/an)"""
    rows = []; guard = 0
    carriers = ["There are {w} ___ {pl}.", "I can see {w} ___ {pl}.", "She has {w} ___ {pl}."]
    while len(rows) < count and guard < count * 20:
        guard += 1
        kind = rng.randint(0, 2)
        if kind == 0:
            word, num = rng.choice(_NUMS); n = rng.choice(_NOUNS_CONS + _NOUNS_VOWEL)
            pl = _plural(n); place = rng.choice(_PLACES); cf = rng.choice(carriers)
            q = "空所に入る語を選びなさい。  " + cf.format(w=word, pl=place) + f"（{num}個の{n}）"
            ans = pl; exp = f"{n} の複数形は {pl}。"
            ch = shuffled_choices(rng, ans, [n, n + "'s", _plural(n) + "es", "the " + n])
        elif kind == 1:
            n = rng.choice(_NOUNS_VOWEL)
            q = f"空所に入る語を選びなさい。  I have ___ {n}.（冠詞）"
            ans = "an"; exp = f"母音の発音で始まる {n} の前は an。"
            ch = shuffled_choices(rng, ans, ["a", "the", "some", "one"])
        else:
            n = rng.choice(_NOUNS_CONS)
            q = f"空所に入る語を選びなさい。  This is ___ {n}.（冠詞）"
            ans = "a"; exp = f"子音で始まる {n} の前は a。"
            ch = shuffled_choices(rng, ans, ["an", "the", "one", "some"])
        rows.append(make_row(grade, subject, unit, q, ch, ans, exp))
    return dedupe_rows(rows)


_PRON = [("I", "me", "my", "mine", "私"), ("you", "you", "your", "yours", "あなた"),
         ("he", "him", "his", "his", "彼"), ("she", "her", "her", "hers", "彼女"),
         ("we", "us", "our", "ours", "私たち"), ("they", "them", "their", "theirs", "彼ら")]
_TVERBS = ["knows", "likes", "helps", "visits", "sees", "calls", "meets", "teaches", "loves", "invites", "misses", "trusts"]
_NAMES = ["Tom", "Mary", "Ken", "Yuki", "My father", "The teacher", "Emma", "Sam", "My sister", "Bob"]


def gen_eng_daimeishi(rng, grade, subject, unit, count):
    """中1英語：代名詞（主格・目的格・所有格・所有代名詞）"""
    rows = []; guard = 0
    while len(rows) < count and guard < count * 20:
        guard += 1
        subj, obj, padj, ppron, jp = rng.choice(_PRON)
        kind = rng.randint(0, 2)
        if kind == 0:
            name = rng.choice(_NAMES); v = rng.choice(_TVERBS); t = rng.choice(_TIMES_PRES)
            q = f"空所に入る代名詞を選びなさい。  {name} {v} ___ {t}.（{jp}を）"
            ans = obj; exp = f"動詞の目的語なので目的格 {obj}。"
            ch = shuffled_choices(rng, ans, [subj, padj, ppron, "it", "them"])
        elif kind == 1:
            n = rng.choice(_NOUNS_CONS)
            q = f"空所に入る代名詞を選びなさい。  This is ___ {n}.（{jp}の）"
            ans = padj; exp = f"名詞の前なので所有格 {padj}。"
            ch = shuffled_choices(rng, ans, [subj, obj, ppron, "its"])
        else:
            n = rng.choice(_NOUNS_CONS)
            q = f"空所に入る代名詞を選びなさい。  This {n} is ___.（{jp}のもの）"
            ans = ppron; exp = f"「〜のもの」は所有代名詞 {ppron}。"
            ch = shuffled_choices(rng, ans, [subj, obj, padj, "ours"])
        rows.append(make_row(grade, subject, unit, q, ch, ans, exp))
    return dedupe_rows(rows)


def gen_eng_kako_shinkou(rng, grade, subject, unit, count):
    """中2英語：過去進行形"""
    rows = []; verbs = list(VERB_TABLE.keys()); guard = 0
    while len(rows) < count and guard < count * 20:
        guard += 1
        s = rng.choice(SUBJ_PL + SUBJ_3SG)
        was = "was" if (s == "I" or s in SUBJ_3SG) else "were"
        v = rng.choice(verbs); ing = VERB_TABLE[v][1]; o = rng.choice(ENG_OBJECTS); t = rng.choice(_TIMES_PAST)
        if rng.random() < 0.5:
            q = f"空所に入る語を選びなさい。  {s} {was} ___ {o} {t}.（過去進行形）"
            ans = ing; exp = f"過去進行形は was/were+〜ing。{v}→{ing}。"
            ch = shuffled_choices(rng, ans, [v, VERB_TABLE[v][2], VERB_TABLE[v][0]])
        else:
            q = f"空所に入る語を選びなさい。  {s} ___ {ing} {o} {t}.（過去進行形のbe動詞）"
            ans = was; exp = f"主語 {s} に合う過去のbe動詞は {was}。"
            ch = shuffled_choices(rng, ans, [x for x in ["was", "were", "is", "are"] if x != was])
        rows.append(make_row(grade, subject, unit, q, ch, ans, exp))
    return dedupe_rows(rows)


def gen_eng_mirai(rng, grade, subject, unit, count):
    """中2英語：未来表現（will / be going to）"""
    rows = []; verbs = list(VERB_TABLE.keys()); guard = 0
    while len(rows) < count and guard < count * 20:
        guard += 1
        s = rng.choice(SUBJ_PL + SUBJ_3SG); be = _be_for(s)
        v = rng.choice(verbs); o = rng.choice(ENG_OBJECTS); t = rng.choice(_TIMES_FUT)
        if rng.random() < 0.5:
            q = f"空所に入る語を選びなさい。  {s} will ___ {o} {t}.（未来）"
            ans = v; exp = f"will の後は動詞の原形 {v}。"
            ch = shuffled_choices(rng, ans, [VERB_TABLE[v][0], VERB_TABLE[v][1], VERB_TABLE[v][2]])
        else:
            q = f"空所に入る語を選びなさい。  {s} {be} going to ___ {o} {t}.（未来）"
            ans = v; exp = f"be going to の後は原形 {v}。"
            ch = shuffled_choices(rng, ans, [VERB_TABLE[v][0], VERB_TABLE[v][1], "to " + v])
        rows.append(make_row(grade, subject, unit, q, ch, ans, exp))
    return dedupe_rows(rows)


def gen_eng_doumeishi(rng, grade, subject, unit, count):
    """中2英語：動名詞"""
    rows = []; verbs = list(VERB_TABLE.keys()); guard = 0
    gv = ["enjoy", "finish", "stop", "like", "start", "keep", "practice", "mind", "avoid", "love"]
    subs = ["I", "You", "We", "They", "My friends"]
    while len(rows) < count and guard < count * 20:
        guard += 1
        v = rng.choice(verbs); ing = VERB_TABLE[v][1]; o = rng.choice(ENG_OBJECTS)
        if rng.random() < 0.5:
            s = rng.choice(subs); ev = rng.choice(gv)
            q = f"空所に入る語を選びなさい。  {s} {ev} ___ {o}.（動名詞）"
            ans = ing; exp = f"{ev} の後は動名詞 {ing}。"
            ch = shuffled_choices(rng, ans, [v, VERB_TABLE[v][2], "to " + v])
        else:
            q = f"空所に入る語を選びなさい。  ___ {o} is a lot of fun.（動名詞が主語）"
            ans = ing; exp = f"主語になる動名詞は {ing}。"
            ch = shuffled_choices(rng, ans, [v, VERB_TABLE[v][0], "to " + v])
        rows.append(make_row(grade, subject, unit, q, ch, ans, exp))
    return dedupe_rows(rows)


_CONJ = [("〜のとき", "when"), ("もし〜ならば", "if"), ("〜なので（理由）", "because"),
         ("〜だけれども", "although"), ("〜する前に", "before"), ("〜した後で", "after")]
_EVENTS = ["it rains", "you are free", "he comes home", "the game starts", "she calls me",
           "we finish lunch", "I get home", "the bell rings", "the sun sets", "they arrive",
           "you are ready", "the train leaves", "winter comes", "he was young", "I was a child",
           "you press the button", "the light turns green", "she opens the door",
           "the movie ends", "you finish work", "she returns", "the rain stops", "we meet again",
           "he calls you", "the class begins", "you wake up", "the store opens", "they win",
           "I finish my homework", "the phone rings", "spring arrives", "you need help",
           "he gets angry", "the water boils", "the leaves fall", "you turn left"]
_MAINCL = ["I will stay home", "We will play soccer", "She will read a book", "He felt happy",
           "Please call me", "They went out", "I bought a ticket", "We can start",
           "You should rest", "I will email you", "We must hurry", "She smiled",
           "He stayed quiet", "Let's begin"]


def gen_eng_setsuzoku(rng, grade, subject, unit, count):
    """中2英語：接続詞（when/if/that/because/although ...）"""
    rows = []; guard = 0
    while len(rows) < count and guard < count * 20:
        guard += 1
        if rng.random() < 0.85:
            jp, ans = rng.choice(_CONJ); ev = rng.choice(_EVENTS); mc = rng.choice(_MAINCL)
            q = f"空所に入る接続詞を選びなさい。  {mc} ___ {ev}.（{jp}）"
            ch = shuffled_choices(rng, ans, [x for _, x in _CONJ if x != ans])
            exp = f"「{jp}」を表す接続詞は {ans}。"
        else:
            ev = rng.choice(_EVENTS)
            q = f"空所に入る接続詞を選びなさい。  I think ___ {ev}.（〜ということ）"
            ans = "that"; ch = shuffled_choices(rng, ans, ["when", "if", "because", "although"])
            exp = "「〜ということ」を表す接続詞は that。"
        rows.append(make_row(grade, subject, unit, q, ch, ans, exp))
    return dedupe_rows(rows)


def gen_eng_ukemi_fukushu(rng, grade, subject, unit, count):
    """中3英語：受け身（復習・各時制）"""
    rows = []; verbs = list(VERB_TABLE.keys()); guard = 0
    subjs = ["This book", "The room", "The house", "The song", "The picture", "The letter",
             "The bridge", "The car", "These cars", "The windows", "The story", "The dishes"]
    while len(rows) < count and guard < count * 20:
        guard += 1
        s = rng.choice(subjs); v = rng.choice(verbs); pp = VERB_TABLE[v][3]
        agent = rng.choice(["him", "her", "them", "Tom", "the students", "my father"])
        plural = s.startswith("These") or s.endswith("s") and s not in ("This book", "The dishes") or s in ("These cars", "The windows", "The dishes")
        tense = rng.randint(0, 2)
        if tense == 0:
            be = "are" if plural else "is"; tj = "現在"
        elif tense == 1:
            be = "were" if plural else "was"; tj = "過去"
        else:
            be = "will be"; tj = "未来"
        q = f"空所に入る語を選びなさい。  {s} {be} ___ by {agent}.（受け身・{tj}）"
        ans = pp; exp = f"受け身は be＋過去分詞。{v}→{pp}。"
        ch = shuffled_choices(rng, ans, [v, VERB_TABLE[v][1], VERB_TABLE[v][0], VERB_TABLE[v][2]])
        rows.append(make_row(grade, subject, unit, q, ch, ans, exp))
    return dedupe_rows(rows)


def gen_eng_kanryo_shinkou(rng, grade, subject, unit, count):
    """中3英語：現在完了進行形"""
    rows = []; verbs = list(VERB_TABLE.keys()); guard = 0
    durs = ["for two hours", "for three days", "since this morning", "since 2010",
            "for a long time", "since last week", "for ten years", "since noon"]
    while len(rows) < count and guard < count * 20:
        guard += 1
        s = rng.choice(SUBJ_PL + SUBJ_3SG); have = "has" if s in SUBJ_3SG else "have"
        v = rng.choice(verbs); ing = VERB_TABLE[v][1]; o = rng.choice(ENG_OBJECTS); d = rng.choice(durs)
        if rng.random() < 0.5:
            q = f"空所に入る語を選びなさい。  {s} {have} been ___ {o} {d}.（現在完了進行形）"
            ans = ing; exp = f"現在完了進行形は have/has been ＋〜ing。{v}→{ing}。"
            ch = shuffled_choices(rng, ans, [v, VERB_TABLE[v][3], VERB_TABLE[v][2]])
        else:
            q = f"空所に入る語を選びなさい。  {s} {have} ___ studying {d}.（現在完了進行形のbeen）"
            ans = "been"; exp = "have/has の後、進行形にするので been。"
            ch = shuffled_choices(rng, ans, ["being", "be", "was", "is"])
        rows.append(make_row(grade, subject, unit, q, ch, ans, exp))
    return dedupe_rows(rows)


_QW = [("だれ", "who"), ("どこ", "where"), ("何", "what"), ("いつ", "when"), ("なぜ", "why"), ("どのように", "how")]
_ICL = ["he is", "she lives", "they go", "it is", "the party starts", "you bought it",
        "she said so", "the museum opens", "he went", "this works", "they came", "she is crying",
        "the box is", "you did it", "the meeting ends", "he feels so", "it happened", "they left",
        "the store closes", "she chose it", "the answer is", "you are late", "he knows it", "it costs so much",
        "the bus arrives", "she is from", "he studies", "they live there", "the shop sells it",
        "you saw it", "it means that", "she became famous", "the train stops", "he chose it",
        "we should go", "the door opens", "she will come", "you can do it", "the game ended",
        "the plan failed", "he hid it", "they agreed", "the price is", "she remembers"]
_IMAIN = ["I don't know", "Tell me", "Do you know", "I wonder", "Please tell me", "Nobody knows",
          "I can't remember", "Let me know", "Could you tell me"]


def gen_eng_kansetsu_gimon(rng, grade, subject, unit, count):
    """中3英語：間接疑問文（疑問詞の選択）"""
    rows = []; guard = 0
    while len(rows) < count and guard < count * 20:
        guard += 1
        jp, ans = rng.choice(_QW); cl = rng.choice(_ICL); mc = rng.choice(_IMAIN)
        q = f"空所に入る疑問詞を選びなさい。  {mc} ___ {cl}.（{jp}）"
        ch = shuffled_choices(rng, ans, [x for _, x in _QW if x != ans])
        exp = f"間接疑問文。「{jp}」を表す疑問詞は {ans}（後は〈主語＋動詞〉の語順）。"
        rows.append(make_row(grade, subject, unit, q, ch, ans, exp))
    return dedupe_rows(rows)


def gen_math_zukei_shoumei(rng, grade, subject, unit, count):
    """中2数学：三角形と四角形（角度・性質）"""
    rows = []; guard = 0
    while len(rows) < count and guard < count * 20:
        guard += 1
        kind = rng.randint(0, 3)
        if kind == 0:
            apex = rng.randint(20, 140)
            if (180 - apex) % 2:
                continue
            base = (180 - apex) // 2
            q = f"頂角が{apex}°の二等辺三角形の底角の大きさを求めなさい。"
            exp = f"底角=(180-{apex})÷2={base}°。"; ans = f"{base}°"
            ch = shuffled_choices(rng, ans, [f"{base+10}°", f"{base-10}°", f"{apex}°"])
        elif kind == 1:
            a = rng.randint(30, 150)
            q = f"平行四辺形の1つの角が{a}°のとき、となり合う角の大きさを求めなさい。"
            exp = f"となり合う角の和は180°だから 180-{a}={180-a}°。"; ans = f"{180-a}°"
            ch = shuffled_choices(rng, ans, [f"{a}°", f"{180-a+10}°", f"{180-a-10}°"])
        elif kind == 2:
            a = rng.randint(30, 150)
            q = f"平行四辺形の1つの角が{a}°のとき、向かい合う角の大きさを求めなさい。"
            exp = "平行四辺形の対角は等しい。"; ans = f"{a}°"
            ch = shuffled_choices(rng, ans, [f"{180-a}°", f"{a+10}°", f"{a-10}°"])
        else:
            x = rng.randint(20, 90); y = rng.randint(20, 90)
            q = f"三角形の2つの内角が{x}°と{y}°のとき、これらと隣り合わない外角の大きさを求めなさい。"
            exp = f"外角=隣り合わない2内角の和={x}+{y}={x+y}°。"; ans = f"{x+y}°"
            ch = shuffled_choices(rng, ans, [f"{x+y+10}°", f"{x+y-10}°", f"{180-x-y}°"])
        rows.append(make_row(grade, subject, unit, q, ch, ans, exp))
    return dedupe_rows(rows)


def gen_math_nijikansu(rng, grade, subject, unit, count):
    """中3数学：関数 y=ax²"""
    rows = []; guard = 0
    while len(rows) < count and guard < count * 20:
        guard += 1
        a = rng.choice([x for x in range(-5, 6) if x != 0]); kind = rng.randint(0, 2)
        if kind == 0:
            x = rng.randint(-9, 9); ans = a * x * x
            q = f"関数 y={a}x^2 について、x={x} のときの y の値を求めなさい。"
            exp = f"y={a}×({x})^2={a}×{x*x}={ans}。"
            ch = shuffled_choices(rng, str(ans), near_int_distractors(rng, ans, max(4, abs(ans) // 4 + 3)))
        elif kind == 1:
            x1 = rng.randint(-9, 9); x2 = rng.randint(-9, 9)
            if x1 == x2:
                continue
            ans = a * (x1 + x2)
            q = f"関数 y={a}x^2 で、x が {x1} から {x2} まで変化するときの変化の割合を求めなさい。"
            exp = f"変化の割合 = a(x1+x2)={a}×({x1}+{x2})={ans}。"
            ch = shuffled_choices(rng, str(ans), near_int_distractors(rng, ans, 6))
        else:
            x = rng.choice([1, 2, 3, 4, 5, -2, -3, -4]); y = a * x * x
            q = f"関数 y=ax^2 のグラフが点({x}, {y}) を通るとき、a の値を求めなさい。"
            exp = f"{y}=a×({x})^2 より a={a}。"; ans = a
            ch = shuffled_choices(rng, str(ans), near_int_distractors(rng, ans, 5))
        rows.append(make_row(grade, subject, unit, q, ch, str(ans), exp))
    return dedupe_rows(rows)


def gen_math_souji(rng, grade, subject, unit, count):
    """中3数学：相似な図形（相似比・面積比・体積比・対応辺）"""
    rows = []; guard = 0
    while len(rows) < count and guard < count * 20:
        guard += 1
        kind = rng.randint(0, 2)
        if kind == 0:
            m = rng.randint(1, 9); n = rng.randint(1, 9)
            if m == n:
                continue
            ans = f"{m*m}:{n*n}"
            q = f"相似比が {m}:{n} の2つの図形の面積比を求めなさい。"
            exp = f"面積比は相似比の2乗 {m}^2:{n}^2={m*m}:{n*n}。"
            ch = shuffled_choices(rng, ans, [f"{m}:{n}", f"{m*m*m}:{n*n*n}", f"{m*n}:{n*m+1}"])
        elif kind == 1:
            m = rng.randint(1, 6); n = rng.randint(1, 6)
            if m == n:
                continue
            ans = f"{m**3}:{n**3}"
            q = f"相似比が {m}:{n} の2つの立体の体積比を求めなさい。"
            exp = f"体積比は相似比の3乗 {m}^3:{n}^3={m**3}:{n**3}。"
            ch = shuffled_choices(rng, ans, [f"{m}:{n}", f"{m*m}:{n*n}", f"{m**3}:{n**3+1}"])
        else:
            a = rng.randint(2, 9); b = rng.randint(2, 9); k = rng.randint(1, 60)
            if a == b:
                continue
            L = a * k; ans = b * k
            q = f"相似比 {a}:{b} の図形で、{a}:{b} の {a} にあたる辺が {L}cm のとき、対応する辺の長さを求めなさい。(cm)"
            exp = f"{L}×{b}/{a}={ans}。"
            ch = shuffled_choices(rng, str(ans), near_int_distractors(rng, ans, max(3, ans // 5 + 2)))
        rows.append(make_row(grade, subject, unit, q, ch, ans if kind < 2 else str(ans), exp))
    return dedupe_rows(rows)


def gen_math_enshukaku(rng, grade, subject, unit, count):
    """中3数学：円（円周角）"""
    from math import gcd
    rows = []; guard = 0
    while len(rows) < count and guard < count * 20:
        guard += 1
        kind = rng.randint(0, 3)
        if kind == 0:
            a = rng.randrange(10, 178, 2); ans = a // 2
            q = f"中心角が{a}°のとき、同じ弧に対する円周角の大きさを求めなさい。"
            exp = f"円周角は中心角の半分。{a}÷2={ans}°。"; ans = f"{ans}°"
            ch = shuffled_choices(rng, ans, [f"{a}°", f"{a//2+10}°", f"{a//2-10}°"])
        elif kind == 1:
            b = rng.randint(5, 89); ans = 2 * b
            q = f"円周角が{b}°のとき、同じ弧に対する中心角の大きさを求めなさい。"
            exp = f"中心角は円周角の2倍。{b}×2={ans}°。"; ans = f"{ans}°"
            ch = shuffled_choices(rng, ans, [f"{b}°", f"{2*b+10}°", f"{2*b-10}°"])
        elif kind == 2:
            a = rng.randint(30, 150); ans = 180 - a
            q = f"円に内接する四角形の1つの内角が{a}°のとき、その対角の大きさを求めなさい。"
            exp = f"円に内接する四角形の対角の和は180°。180-{a}={ans}°。"; ans = f"{ans}°"
            ch = shuffled_choices(rng, ans, [f"{a}°", f"{180-a+10}°", f"{(180-a)//2}°"])
        else:
            a = rng.randint(10, 80); b = rng.randint(10, 80)
            if a == b:
                continue
            gg = gcd(a, b); ans = f"{a//gg}:{b//gg}"
            q = f"1つの円で、円周角が{a}°と{b}°であるとき、それぞれが対する弧の長さの比を最も簡単な整数比で求めなさい。"
            exp = f"弧の長さは円周角に比例する。{a}:{b}={a//gg}:{b//gg}。"
            ch = shuffled_choices(rng, ans, [f"{a}:{b}", f"{b//gg}:{a//gg}", f"{a//gg}:{b//gg+1}"])
        rows.append(make_row(grade, subject, unit, q, ch, ans, exp))
    return dedupe_rows(rows)


def gen_math_hyohon(rng, grade, subject, unit, count):
    """中3数学：標本調査（比率推定・標識再捕法）"""
    rows = []; guard = 0
    while len(rows) < count and guard < count * 20:
        guard += 1
        if rng.random() < 0.5:
            n = rng.choice([20, 25, 40, 50, 80, 100, 200]); k = rng.randint(1, n - 1)
            N = n * rng.randint(5, 60); ans = N * k // n
            q = f"母集団{N}個から{n}個を無作為抽出したところ{k}個が該当した。母集団の該当数を推定しなさい。"
            exp = f"{N}×{k}/{n}={ans}（個）と推定。"
        else:
            M = rng.choice([20, 30, 40, 50, 60]); m = rng.randint(2, 20); n2 = m * rng.randint(2, 30)
            ans = M * n2 // m
            q = f"池の魚に印を{M}匹つけて放し、後日{n2}匹捕獲したところ印つきが{m}匹いた。池の魚の総数を推定しなさい。"
            exp = f"標識再捕法：{M}×{n2}/{m}={ans}（匹）と推定。"
        ch = shuffled_choices(rng, str(ans), near_int_distractors(rng, ans, max(5, ans // 6 + 3)))
        rows.append(make_row(grade, subject, unit, q, ch, str(ans), exp))
    return dedupe_rows(rows)


def gen_math_baai(rng, grade, subject, unit, count):
    """数A：場合の数・確率（順列・組合せ・確率）"""
    from math import comb, perm, gcd
    rows = []; guard = 0
    while len(rows) < count and guard < count * 30:
        guard += 1
        kind = rng.randint(0, 4)
        if kind == 0:
            n = rng.randint(4, 90); r = rng.randint(1, n - 1); ans = comb(n, r)
            q = f"異なる{n}個から{r}個を選ぶ組合せの総数 C({n}, {r}) を求めなさい。"
            exp = f"C({n}, {r})={ans}。"
        elif kind == 1:
            n = rng.randint(3, 30); r = rng.randint(1, min(n - 1, 6)); ans = perm(n, r)
            q = f"異なる{n}個から{r}個を取り出して1列に並べる順列の総数 P({n}, {r}) を求めなさい。"
            exp = f"P({n}, {r})={ans}。"
        elif kind == 4:
            ra = rng.randint(1, 12); wh = rng.randint(1, 12)
            gg = gcd(ra, ra + wh); ans = fmt_frac(Fraction(ra, ra + wh))
            q = f"赤玉{ra}個と白玉{wh}個が入った袋から1個取り出すとき、赤玉が出る確率を求めなさい。"
            exp = f"赤{ra}/(赤{ra}+白{wh})={ans}。"
            ch = shuffled_choices(rng, ans, [fmt_frac(Fraction(wh, ra + wh)),
                                             fmt_frac(Fraction(ra, ra + wh + 1)), fmt_frac(Fraction(ra + 1, ra + wh))])
            rows.append(make_row(grade, subject, unit, q, ch, ans, exp)); continue
        elif kind == 2:
            target = rng.randint(2, 12)
            ways = sum(1 for i in range(1, 7) for j in range(1, 7) if i + j == target)
            ans = fmt_frac(Fraction(ways, 36))
            q = f"2つのさいころを同時に投げるとき、目の和が{target}になる確率を求めなさい。"
            exp = f"全36通り中{ways}通り。確率={ans}。"
            ch = shuffled_choices(rng, ans, [fmt_frac(Fraction(ways + 1, 36)),
                                             fmt_frac(Fraction(max(1, ways - 1), 36)), fmt_frac(Fraction(ways, 12))])
            rows.append(make_row(grade, subject, unit, q, ch, ans, exp)); continue
        else:
            nt = rng.randint(2, 8); k = rng.randint(0, nt)
            ans = fmt_frac(Fraction(comb(nt, k), 2 ** nt))
            q = f"硬貨を{nt}枚投げるとき、表がちょうど{k}枚出る確率を求めなさい。"
            exp = f"全{2**nt}通り中 C({nt},{k})={comb(nt,k)}通り。確率={ans}。"
            ch = shuffled_choices(rng, ans, [fmt_frac(Fraction(max(1, comb(nt, k) - 1), 2 ** nt)),
                                             fmt_frac(Fraction(comb(nt, k) + 1, 2 ** nt)), fmt_frac(Fraction(k + 1, 2 ** nt))])
            rows.append(make_row(grade, subject, unit, q, ch, ans, exp)); continue
        ch = shuffled_choices(rng, str(ans), near_int_distractors(rng, ans, max(3, ans // 5 + 2)))
        rows.append(make_row(grade, subject, unit, q, ch, str(ans), exp))
    return dedupe_rows(rows)


def gen_math_seisu(rng, grade, subject, unit, count):
    """数A：整数の性質（最大公約数・最小公倍数・余り・約数の個数）"""
    from math import gcd
    rows = []; guard = 0
    while len(rows) < count and guard < count * 20:
        guard += 1
        kind = rng.randint(0, 3)
        if kind == 0:
            a = rng.randint(6, 300); b = rng.randint(6, 300); ans = gcd(a, b)
            q = f"{a} と {b} の最大公約数を求めなさい。"; exp = f"最大公約数は {ans}。"
        elif kind == 1:
            a = rng.randint(4, 120); b = rng.randint(4, 120); ans = a * b // gcd(a, b)
            q = f"{a} と {b} の最小公倍数を求めなさい。"; exp = f"最小公倍数は {ans}。"
        elif kind == 2:
            a = rng.randint(20, 500); b = rng.randint(3, 40); ans = a % b
            q = f"{a} を {b} で割った余りを求めなさい。"; exp = f"{a}÷{b} の余りは {ans}。"
        else:
            n = rng.randint(12, 300); ans = sum(1 for d in range(1, n + 1) if n % d == 0)
            q = f"{n} の正の約数の個数を求めなさい。"; exp = f"{n} の正の約数は {ans} 個。"
        ch = shuffled_choices(rng, str(ans), near_int_distractors(rng, ans, max(3, ans // 5 + 2)))
        rows.append(make_row(grade, subject, unit, q, ch, str(ans), exp))
    return dedupe_rows(rows)


def gen_math_vector(rng, grade, subject, unit, count):
    """数B：ベクトル（成分の和・差・内積・大きさ）"""
    rows = []; guard = 0
    while len(rows) < count and guard < count * 20:
        guard += 1
        a1 = rng.randint(-6, 6); a2 = rng.randint(-6, 6); b1 = rng.randint(-6, 6); b2 = rng.randint(-6, 6)
        kind = rng.randint(0, 3)
        if kind == 0:
            ans = f"({a1+b1}, {a2+b2})"
            q = f"a=({a1}, {a2}), b=({b1}, {b2}) のとき、a+b の成分を求めなさい。"
            exp = f"成分ごとに加えて ({a1}+{b1}, {a2}+{b2})=({a1+b1}, {a2+b2})。"
            ch = shuffled_choices(rng, ans, [f"({a1-b1}, {a2-b2})", f"({a1+b1}, {a2-b2})", f"({a1*b1}, {a2*b2})"])
        elif kind == 1:
            ans = f"({a1-b1}, {a2-b2})"
            q = f"a=({a1}, {a2}), b=({b1}, {b2}) のとき、a-b の成分を求めなさい。"
            exp = f"成分ごとに引いて ({a1}-{b1}, {a2}-{b2})=({a1-b1}, {a2-b2})。"
            ch = shuffled_choices(rng, ans, [f"({a1+b1}, {a2+b2})", f"({b1-a1}, {b2-a2})", f"({a1-b1}, {a2+b2})"])
        elif kind == 2:
            val = a1 * b1 + a2 * b2; ans = str(val)
            q = f"a=({a1}, {a2}), b=({b1}, {b2}) のとき、内積 a・b を求めなさい。"
            exp = f"a・b={a1}×{b1}+{a2}×{b2}={val}。"
            ch = shuffled_choices(rng, ans, near_int_distractors(rng, val, 6))
        else:
            m2 = a1 * a1 + a2 * a2; r = int(m2 ** 0.5)
            ans = str(r) if r * r == m2 else f"√{m2}"
            q = f"a=({a1}, {a2}) のとき、大きさ |a| を求めなさい。"
            exp = f"|a|=√({a1}^2+{a2}^2)=√{m2}。"
            ch = shuffled_choices(rng, ans, [f"√{m2+1}", f"{m2}", f"√{max(1, m2-1)}"])
        rows.append(make_row(grade, subject, unit, q, ch, ans, exp))
    return dedupe_rows(rows)


# 英検：級ごとに相当する文法項目のジェネレータを束ねる
_EIKEN_GRAM_MAP = {
    "英検5級": [gen_elem_eng_grammar, gen_eng_ippan, gen_eng_meishi, gen_eng_daimeishi],
    "英検4級": [gen_eng_grammar_chu1, gen_eng_ippan, gen_eng_kako_shinkou, gen_eng_mirai, gen_eng_doumeishi],
    "英検3級": [gen_eng_grammar_chu2, gen_eng_setsuzoku, gen_eng_ukemi_fukushu, gen_eng_grammar_chu3],
    "英検準2級": [gen_eng_grammar_chu3, gen_eng_kansetsu_gimon, gen_eng_kanryo_shinkou, gen_eng_grammar_chu2],
    "英検準2級プラス": [gen_eng_grammar_chu3, gen_eng_kansetsu_gimon, gen_eng_setsuzoku, gen_eng_grammar_chu2],
    "英検2級": [gen_eng_grammar_chu3, gen_eng_kanryo_shinkou, gen_eng_kansetsu_gimon, gen_eng_ukemi_fukushu],
    "英検準1級": [gen_eng_grammar_chu3, gen_eng_kanryo_shinkou, gen_eng_kansetsu_gimon, gen_eng_grammar_chu2],
    "英検1級": [gen_eng_grammar_chu3, gen_eng_kanryo_shinkou, gen_eng_kansetsu_gimon, gen_eng_ukemi_fukushu],
}


def gen_eiken_grammar(rng, grade, subject, unit, count):
    """英検：級相当の文法項目を複数ジェネレータで量産。"""
    gens = _EIKEN_GRAM_MAP.get(grade, [gen_eng_grammar_chu1])
    per = count // len(gens) + 100
    rows = []
    for gf in gens:
        rows += gf(rng, grade, subject, unit, per)
    rng.shuffle(rows)
    return dedupe_rows(rows)[:count]


GENERATORS = {
    # 数学
    "math_seisuu": gen_math_seisuu,
    "math_moji": gen_math_moji,
    "math_ichiji_eq": gen_math_ichiji_eq,
    "math_hirei": gen_math_hirei,
    "math_geometry": gen_math_geometry,
    "math_data": gen_math_data,
    "math_chu2": gen_math_chu2,
    "math_chu3": gen_math_chu3,
    "math_koukou": gen_math_koukou,
    # 英語
    "elem_eng_vocab": gen_elem_eng_vocab,
    "elem_eng_grammar": gen_elem_eng_grammar,
    "eng_chu1": gen_eng_grammar_chu1,
    "eng_chu2": gen_eng_grammar_chu2,
    "eng_chu3": gen_eng_grammar_chu3,
    "eng_koukou_grammar": gen_eng_grammar_koukou("eng_koukou_grammar", ENG_KOUKOU_GRAMMAR),
    "eng_koukou_idiom": _fact_gen("eng_koukou_idiom", ENG_KOUKOU_IDIOM),
    # 英検（拡張語彙プール＋多フレーミング）
    "eiken5": _vocab_gen_ex("eiken5", EIKEN5),
    "eiken4": _vocab_gen_ex("eiken4", EIKEN4),
    "eiken3": _vocab_gen_ex("eiken3", EIKEN3),
    "eiken_pre2": _vocab_gen_ex("eiken_pre2", EIKEN_PRE2),
    "eiken_pre2p": _vocab_gen_ex("eiken_pre2p", EIKEN_PRE2P),
    "eiken2": _vocab_gen_ex("eiken2", EIKEN2),
    "eiken_pre1": _vocab_gen_ex("eiken_pre1", EIKEN_PRE1),
    "eiken1": _vocab_gen_ex("eiken1", EIKEN1),
    # 出る順
    "deru_a": _vocab_gen_ex("deru_a", DERU_A),
    "deru_b": _vocab_gen_ex("deru_b", DERU_B),
    "deru_c": _vocab_gen_ex("deru_c", DERU_C),
    # 国語（漢字読み書き＋文法/古典 multiplier）
    "kokugo_chu1": kokugo_gen("kokugo_chu1"),
    "kokugo_chu2": kokugo_gen("kokugo_chu2"),
    "kokugo_chu3": kokugo_gen("kokugo_chu3"),
    # 理科・社会（拡張プール＋multiplier）
    "rika_chu1": _fact_gen("rika_chu1", RIKA_CHU1),
    "rika_chu2": _fact_gen("rika_chu2", RIKA_CHU2),
    "rika_chu3": _fact_gen("rika_chu3", RIKA_CHU3),
    "shakai_chu1": _fact_gen("shakai_chu1", SHAKAI_CHU1),
    "shakai_chu2": _fact_gen("shakai_chu2", SHAKAI_CHU2),
    "shakai_chu3": _fact_gen("shakai_chu3", SHAKAI_CHU3),
    # 高校 社会・古典・理科（拡張プール＋multiplier）
    "nihonshi": _fact_gen("nihonshi", NIHONSHI),
    "sekaishi": _fact_gen("sekaishi", SEKAISHI),
    "kobun_bunpou": _fact_gen("kobun_bunpou", KOBUN_BUNPOU),
    "kanbun": _fact_gen("kanbun", KANBUN),
    "butsuri": _fact_gen("butsuri", BUTSURI),
    "kagaku": _fact_gen("kagaku", KAGAKU),
    "seibutsu": _fact_gen("seibutsu", SEIBUTSU),
    # [B]読解・記述・recall・クラスタ
    "dokkai_setsumei": gen_dokkai_setsumei,
    "dokkai_bungaku": gen_dokkai_bungaku,
    "sakubun": gen_sakubun_kijutsu,
    "recall_eng": gen_recall_eng,
    "recall_math": gen_recall_math,
    "recall_kobun": gen_recall_kobun,
    "cluster_btier": gen_cluster_btier,
    "cluster_ctier": gen_cluster_ctier,
    "kobun_dokkai": gen_kobun_dokkai,
    "eng_reading": gen_eng_reading,
    "eng_writing": gen_eng_writing,
    # 追加：zero-stock 単元のパラメトリック量産
    "eng_ippan": gen_eng_ippan,
    "eng_meishi": gen_eng_meishi,
    "eng_daimeishi": gen_eng_daimeishi,
    "eng_kako_shinkou": gen_eng_kako_shinkou,
    "eng_mirai": gen_eng_mirai,
    "eng_doumeishi": gen_eng_doumeishi,
    "eng_setsuzoku": gen_eng_setsuzoku,
    "eng_ukemi_fukushu": gen_eng_ukemi_fukushu,
    "eng_kanryo_shinkou": gen_eng_kanryo_shinkou,
    "eng_kansetsu_gimon": gen_eng_kansetsu_gimon,
    "math_zukei_shoumei": gen_math_zukei_shoumei,
    "math_nijikansu": gen_math_nijikansu,
    "math_souji": gen_math_souji,
    "math_enshukaku": gen_math_enshukaku,
    "math_hyohon": gen_math_hyohon,
    "math_baai": gen_math_baai,
    "math_seisu": gen_math_seisu,
    "math_vector": gen_math_vector,
    "eiken_grammar": gen_eiken_grammar,
}


def generate(grade, subject, unit, count, seed, generator):
    rng = random.Random(seed)
    fn = GENERATORS[generator]
    rows = fn(rng, grade, subject, unit, count)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--grade")
    ap.add_argument("--subject")
    ap.add_argument("--unit")
    ap.add_argument("--count", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--generator")
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args()

    if args.all:
        from build_all import build_all
        build_all()
        return

    if not args.generator:
        raise SystemExit("--generator を指定してください（GENERATORS のキー）")
    rows = generate(args.grade, args.subject, args.unit, args.count, args.seed, args.generator)
    name, n = write_csv(args.grade, args.subject, args.unit, rows)
    print(f"{name}: {n} 問")


if __name__ == "__main__":
    main()
