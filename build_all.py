# -*- coding: utf-8 -*-
"""
build_all.py — tasks.md の各タスクを gen_engine の generator に割り当てて一括生成する。
実行: python build_all.py   （または python gen_engine.py --all）
出力: ./bank_out/ に CSV。標準出力に Phase 別サマリーを表示。

各エントリ: (phase, gen_key, grade, subject, unit, count, seed)
 - [A] パラメトリック: count を大きく設定（数学は実数到達、語彙/事実プールは distinct 上限まで）
 - [B] LLM良問: count=500 目安（プール上限で頭打ち）
"""
from gen_engine import generate, write_csv

A = 12000   # [A] 目標（プール上限で頭打ちするものあり。数学は実到達）
M = 1600    # 数学・単元ごと（中1の細分単元用）
B = 500     # [B] 目標

TASKS = [
    # ---- Phase 1 小学生 ----
    ("P1", "elem_eng_vocab", "小学生", "英語", "語彙", A, 11),
    ("P1", "elem_eng_grammar", "小学生", "英語", "文法", A, 12),

    # ---- Phase 1 中1（数学は単元別に分割して計1万超） ----
    ("P1", "math_seisuu", "中1", "数学", "正負の数", M, 101),
    ("P1", "math_moji", "中1", "数学", "文字と式", M, 102),
    ("P1", "math_ichiji_eq", "中1", "数学", "一次方程式", M, 103),
    ("P1", "math_hirei", "中1", "数学", "比例と反比例", M, 104),
    ("P1", "math_geometry", "中1", "数学", "平面図形", M, 105),
    ("P1", "math_geometry", "中1", "数学", "空間図形", M, 106),
    ("P1", "math_data", "中1", "数学", "データの活用", M, 107),

    ("P1", "eng_chu1", "中1", "英語", "英文法（be動詞〜現在進行形・can・命令文）", A, 121),
    ("P1", "kokugo_chu1", "中1", "国語", "語彙・文法", A, 122),
    ("P1", "dokkai_setsumei", "中1", "国語", "読解（説明的文章）", B, 123),
    ("P1", "dokkai_bungaku", "中1", "国語", "読解（文学的文章）", B, 124),
    ("P1", "rika_chu1", "中1", "理科", "植物・物質・光音力・大地の変化", A, 125),
    ("P1", "shakai_chu1", "中1", "社会", "世界の姿・暮らし・古代史", A, 126),

    # ---- Phase 1 中2 ----
    ("P1", "math_chu2", "中2", "数学", "式の計算・連立・一次関数・確率", 8400, 201),
    ("P1", "math_data", "中2", "数学", "データの活用・箱ひげ図", 1700, 202),
    ("P1", "eng_chu2", "中2", "英語", "英文法（過去形〜受け身・比較・不定詞）", A, 203),
    ("P1", "kokugo_chu2", "中2", "国語", "語彙・文法（用言活用・助動詞・古典）", A, 204),
    ("P1", "dokkai_setsumei", "中2", "国語", "読解（説明的文章）", B, 205),
    ("P1", "dokkai_bungaku", "中2", "国語", "読解（文学的文章）", B, 206),
    ("P1", "rika_chu2", "中2", "理科", "化学変化・生物のからだ・電流・天気", A, 207),
    ("P1", "shakai_chu2", "中2", "社会", "日本地理・中世近世史・近代入口", A, 208),

    # ---- Phase 1 中3 ----
    ("P1", "math_chu3", "中3", "数学", "展開因数分解〜三平方・標本調査", 10500, 301),
    ("P1", "eng_chu3", "中3", "英語", "英文法（現在完了・関係代名詞・仮定法・分詞）", A, 302),
    ("P1", "deru_a", "中3", "英語", "出る順単語マスター 神奈川A", A, 303),
    ("P1", "deru_b", "中3", "英語", "出る順単語マスター 神奈川B", A, 304),
    ("P1", "deru_c", "中3", "英語", "出る順単語マスター 神奈川C", A, 305),
    ("P1", "kokugo_chu3", "中3", "国語", "語彙・文法（敬語・品詞識別・古典）", A, 306),
    ("P1", "dokkai_setsumei", "中3", "国語", "読解（説明的文章）", B, 307),
    ("P1", "dokkai_bungaku", "中3", "国語", "読解（文学的文章）", B, 308),
    ("P1", "sakubun", "中3", "国語", "作文・記述", B, 309),
    ("P1", "rika_chu3", "中3", "理科", "運動とエネルギー〜天体・自然環境", A, 310),
    ("P1", "shakai_chu3", "中3", "社会", "公民・国際・近現代総整理", A, 311),

    # ---- Phase 1 高校 ----
    ("P1", "nihonshi", "高校", "日本史", "一問一答（原始〜近現代・文化史）", A, 401),
    ("P1", "sekaishi", "高校", "世界史", "一問一答（古代〜現代・文化史）", A, 402),
    ("P1", "kobun_bunpou", "高校", "古文", "文法（活用・助動詞・助詞・敬語・識別）", A, 403),
    ("P1", "kobun_dokkai", "高校", "古文", "読解（現代語訳）", B, 404),
    ("P1", "kanbun", "高校", "漢文", "訓読・再読・句法・重要語・漢詩", A, 405),
    ("P1", "eng_koukou_grammar", "高校", "英語", "文法・語法", A, 406),
    ("P1", "eng_koukou_idiom", "高校", "英語", "語彙・イディオム", A, 407),
    ("P1", "eng_reading", "高校", "英語", "長文読解", B, 408),
    ("P1", "eng_writing", "高校", "英語", "自由英作文・和文英訳", B, 409),
    ("P1", "math_koukou", "高校", "数学", "数I〜数III 計算系", 10500, 410),
    ("P1", "dokkai_setsumei", "高校", "現代文", "読解（評論）", B, 411),
    ("P1", "dokkai_bungaku", "高校", "現代文", "読解（小説）", B, 412),
    ("P1", "sakubun", "高校", "現代文", "記述・要約", B, 413),
    ("P1", "kokugo_chu3", "高校", "現代文", "漢字・語彙", A, 414),
    ("P1", "butsuri", "高校", "物理", "力学〜原子（用語・計算）", A, 415),
    ("P1", "kagaku", "高校", "化学", "理論・無機・有機・高分子", A, 416),
    ("P1", "seibutsu", "高校", "生物", "細胞代謝〜生態進化", A, 417),

    # ---- Phase 1 英検 ----
    ("P1", "eiken5", "英検5級", "英語", "語彙・文法", A, 501),
    ("P1", "eiken4", "英検4級", "英語", "語彙・文法", A, 502),
    ("P1", "eiken3", "英検3級", "英語", "語彙・文法", A, 503),
    ("P1", "eiken_pre2", "英検準2級", "英語", "語彙・文法", A, 504),
    ("P1", "eiken_pre2p", "英検準2級プラス", "英語", "語彙・文法", A, 505),
    ("P1", "eiken2", "英検2級", "英語", "語彙・文法", A, 506),
    ("P1", "eiken_pre1", "英検準1級", "英語", "語彙・文法", A, 507),
    ("P1", "eiken1", "英検1級", "英語", "語彙・文法", A, 508),

    # ---- Phase 3 recall ----
    ("P3", "recall_eng", "中3", "英語", "主要文法recall（現在完了・関係代名詞・仮定法・分詞）", B, 601),
    ("P3", "recall_math", "中3", "数学", "証明・考え方recall", B, 602),
    ("P3", "recall_kobun", "高校", "古文", "助動詞・敬語recall", B, 603),

    # ---- Phase 4 語彙クラスタ ----
    ("P4", "cluster_btier", "高校", "英語", "語彙マスターB-tierクラスタ", B, 701),
    ("P4", "cluster_ctier", "高校", "英語", "語彙マスターC-tier(2001-3000)クラスタ", B, 702),
]


def build_all():
    results = []
    for phase, key, grade, subject, unit, count, seed in TASKS:
        rows = generate(grade, subject, unit, count, seed, key)
        fname, n = write_csv(grade, subject, unit, rows)
        results.append((phase, fname, n))
        print(f"[{phase}] {fname}: {n} 問")

    # Phase 別サマリー
    print("\n===== Phase 別 総問数 =====")
    from collections import defaultdict
    agg = defaultdict(lambda: [0, 0])
    for phase, fname, n in results:
        agg[phase][0] += 1
        agg[phase][1] += n
    total_files = total_q = 0
    for phase in sorted(agg):
        files, q = agg[phase]
        total_files += files
        total_q += q
        print(f"{phase}: {files} ファイル / {q} 問")
    print(f"合計: {total_files} ファイル / {total_q} 問")
    return results


if __name__ == "__main__":
    build_all()
