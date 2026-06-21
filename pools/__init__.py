# -*- coding: utf-8 -*-
"""拡張データプールのローダ。
各データモジュール pools/<name>.py は変数 DATA を公開する。
 - FACT 系: DATA = [ {"t":..,"c":..,"cat":..,"w":[..]}, ... ]
 - VOCAB 系: DATA = [ ("english","日本語"), ... ]
存在しない/壊れている場合は default（通常は埋め込みプール）にフォールバックする。
"""
import importlib


def get(name, default=None):
    try:
        mod = importlib.import_module(f"pools.{name}")
        data = getattr(mod, "DATA", None)
        if data:
            return data
    except Exception as e:  # noqa: BLE001
        import sys
        print(f"[pools] {name} ロード失敗: {e}", file=sys.stderr)
    return default if default is not None else []
