# -*- coding: utf-8 -*-
"""rebuild_upgraded.py — マルチプライヤ拡張で強化した単元のみ再生成する。
既存ファイルは上書きせず _v2 を付与（削除・リネームは行わない）。
"""
from gen_engine import generate, write_csv
from build_all import TASKS

UPGRADED = {
    "elem_eng_vocab",
    "eiken5", "eiken4", "eiken3", "eiken_pre2", "eiken_pre2p", "eiken2", "eiken_pre1", "eiken1",
    "deru_a", "deru_b", "deru_c",
    "kokugo_chu1", "kokugo_chu2", "kokugo_chu3",
    "rika_chu1", "rika_chu2", "rika_chu3",
    "shakai_chu1", "shakai_chu2", "shakai_chu3",
    "nihonshi", "sekaishi", "kobun_bunpou", "kanbun", "butsuri", "kagaku", "seibutsu",
    "eng_koukou_grammar", "eng_koukou_idiom",
}

if __name__ == "__main__":
    total = 0
    results = []
    for phase, key, grade, subject, unit, count, seed in TASKS:
        if key not in UPGRADED:
            continue
        rows = generate(grade, subject, unit, max(count, 12000), seed, key)
        fname, n = write_csv(grade, subject, unit, rows)
        results.append((fname, n))
        total += n
        print(f"[{phase}] {fname}: {n} 問")
    print(f"\n再生成 {len(results)} ファイル / 合計 {total} 問")
