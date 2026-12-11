"""同じ人の別のセッションが同時に走っているか(並行度)を数える道具。CCC5(analyses/parallel/)で使う。

並行度の決め方: セッションの始まり〜終わりの重なりでは測らない(セッションは開いたまま何日も続くことがある)。
呼び出しの時刻で測る。
  conc_back(主)  = 時刻 t の直前 W 分 [t−W, t] に呼び出しのある、同じ人の「別の」セッションの数
  conc_sym(参考) = [t−W, t+W] の同じ数
主な比べは conc_back を使う。人がこのセッションで待たされた「後」に別のセッションへ移った場合、
conc_sym はその結果を原因として数えてしまう(返事の遅れを測るときに循環する)。

注意
  - 時刻(timestamp)の無い行は呼ぶ前に落とすこと。落とさないと二点走査の窓が壊れる。
  - 時刻はナノ秒に直してから使う(_ns)。このデータの timestamp は datetime64[us] なので、
    astype("int64") をそのまま使うとマイクロ秒になり、窓が 1000 倍(5 分 → 3.5 日)になる。
"""
import numpy as np
import pandas as pd


def _ns(x):
    """datetime の列を、分解能によらずナノ秒の int64 にする。"""
    return pd.to_datetime(x, utc=True).astype("datetime64[ns, UTC]").astype("int64").to_numpy()


def _scan_one(ts, sid, own, is_q, w_back_ns, w_fwd_ns, nsess):
    """[t−w_back, t+w_fwd] にある「own 以外のセッション」の数。is_q の行(問い合わせ点)は窓の中身に数えない。"""
    n = len(ts)
    cnt = np.zeros(nsess + 1, dtype=np.int32)
    out = np.zeros(n, dtype=np.int16)
    distinct = 0
    lo = hi = 0
    for i in range(n):
        tb, tf = ts[i] - w_back_ns, ts[i] + w_fwd_ns
        while hi < n and ts[hi] <= tf:
            if not is_q[hi]:
                if cnt[sid[hi]] == 0:
                    distinct += 1
                cnt[sid[hi]] += 1
            hi += 1
        while lo < i and ts[lo] < tb:
            if not is_q[lo]:
                cnt[sid[lo]] -= 1
                if cnt[sid[lo]] == 0:
                    distinct -= 1
            lo += 1
        out[i] = distinct - (1 if cnt[own[i]] > 0 else 0)
    return out


def _scan(a, nsess, windows, verbose=True, kinds=("back", "sym")):
    res = {}
    for w in windows:
        wn = int(w * 60 * 1e9)
        for kind, wb, wf in [kv for kv in (("back", wn, 0), ("sym", wn, wn)) if kv[0] in kinds]:
            vals = np.zeros(len(a), dtype=np.int16)
            for _, g in a.groupby("user_id", sort=False):
                idx = g.index.to_numpy()
                vals[idx] = _scan_one(g._t.to_numpy(), g._s.to_numpy(), g._s.to_numpy(),
                                      g._q.to_numpy(), wb, wf, nsess)
            res[f"conc_{kind}_{w}"] = vals
            if verbose:
                print(f"    conc_{kind}_{w} 済み", flush=True)
    return res


def for_calls(calls, windows=(2, 5, 10), verbose=True, kinds=("back", "sym")):
    """呼び出しそのものの並行度。calls は user_id, session_id, ts(時刻の無い行は落としておく)。"""
    a = calls[["user_id", "session_id", "ts"]].copy()
    a["_s"] = pd.factorize(a.session_id, sort=True)[0] + 1
    a["_t"] = _ns(a.ts)
    a["_q"] = False
    a = a.sort_values(["user_id", "_t"], kind="mergesort")
    order = a.index.to_numpy()
    a = a.reset_index(drop=True)
    res = _scan(a, int(a._s.max()), windows, verbose, kinds)
    out = calls.copy()
    inv = np.empty(len(order), dtype=np.int64)   # もとの行 j → 並べ替え後の位置
    inv[order] = np.arange(len(order))
    for k, v in res.items():
        out[k] = v[inv]
    return out


def for_points(points, calls, windows=(5,), verbose=True, kinds=("back",)):
    """呼び出し以外の時刻(人の発話・聞いた場面・行の書き込み)の並行度。points は user_id, session_id, ts。"""
    p = points[["user_id", "session_id", "ts"]].copy()
    p["_q"] = True
    p["_i"] = np.arange(len(p))
    c = calls[["user_id", "session_id", "ts"]].copy()
    c["_q"] = False
    c["_i"] = -1
    a = pd.concat([c, p], ignore_index=True)
    a["_s"] = pd.factorize(a.session_id, sort=True)[0] + 1
    a["_t"] = _ns(a.ts)
    a = a.sort_values(["user_id", "_t", "_q"], kind="mergesort").reset_index(drop=True)
    res = _scan(a, int(a._s.max()), windows, verbose, kinds)
    a = a.assign(**res)
    q = a[a._q].sort_values("_i")
    out = points.copy()
    for k in res:
        out[k] = q[k].to_numpy()
    return out
