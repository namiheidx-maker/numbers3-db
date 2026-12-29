#!/usr/bin/env python3
"""
db/numbers3.db から当選台帳ダッシュボード（docs/index.html）を生成する。
Artifactとして公開/更新する直前に実行する想定。

構成:
  - 直近30回の当選数字（チップ一覧・前回当選間隔の平均/最短/最長）＋「すべての当選履歴を見る」ボタン（全件モーダル）
  - ストレート当選傾向 上位10（＋「もっと見る」で上位/下位50まで展開）
    降順（上位50）／昇順（上位50）／昇順（全件の下から）の3モード切替・除外中の表示/非表示切替
  ボックスは購入対象外のため非掲載。ストレート／セット購入向け。
"""
from __future__ import annotations

import itertools
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from db_common import connect
from analyze import format_date_ja
from predict import (
    get_candidates, get_pickup_candidates, get_pickup_candidates_high_yield,
    save_pickup, get_number_popularity, get_recommended_area, classify_area, filter_candidates_by_area,
    get_area_stats_by_periods, get_area_streak_stats
)

PICKUP_VISIBLE = 5
PICKUP_EXPANDED = 30

ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "docs" / "index.html"

RECENT_N = 30
TOP_VISIBLE = 10
TOP_EXPANDED = 50
MIN_COUNT = 2

STYLE = """
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ナンバーズ3 当選台帳</title>
<style>
:root{
  color-scheme: light;
  --bg:#EFF1F6; --surface:#FFFFFF; --surface-2:#F3F4F8;
  --ink:#1B2338; --ink-dim:#5B6478; --ink-mute:#8891A3;
  --accent:#9A6A17; --accent-ink:#FFFFFF;
  --rule:#DDE1EA; --track:#E6E8EF; --overlay:rgba(20,24,38,.45);
  --area-1:#2a78d6; --area-2:#eb6834; --area-3:#1baf7a; --area-0:#8891A3;
}
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]){
    color-scheme: dark;
    --bg:#121826; --surface:#1B2338; --surface-2:#222B42;
    --ink:#EDEFF5; --ink-dim:#9AA3B8; --ink-mute:#6E7792;
    --accent:#E8B34A; --accent-ink:#121826;
    --rule:#2E3850; --track:#2A3350; --overlay:rgba(6,9,18,.6);
    --area-1:#3987e5; --area-2:#d95926; --area-3:#199e70; --area-0:#6E7792;
  }
}
:root[data-theme="dark"]{
  color-scheme: dark;
  --bg:#121826; --surface:#1B2338; --surface-2:#222B42;
  --ink:#EDEFF5; --ink-dim:#9AA3B8; --ink-mute:#6E7792;
  --accent:#E8B34A; --accent-ink:#121826;
  --rule:#2E3850; --track:#2A3350; --overlay:rgba(6,9,18,.6);
  --area-1:#3987e5; --area-2:#d95926; --area-3:#199e70; --area-0:#6E7792;
}
*{box-sizing:border-box;}
body{
  margin:0; background:var(--bg); color:var(--ink);
  font-family:"Zen Kaku Gothic New","Hiragino Sans","Noto Sans JP",system-ui,sans-serif;
}
.page{max-width:1080px; margin:0 auto; padding:28px 20px 56px;}

.masthead{display:flex; align-items:center; gap:16px; margin-bottom:22px;}
.mark{
  width:52px; height:52px; flex:none; border-radius:12px;
  background:var(--surface-2); border:1px solid var(--rule);
  display:flex; align-items:center; justify-content:center;
  font-family:"IBM Plex Mono",monospace; font-weight:600; font-size:1.05rem; color:var(--accent);
}
.masthead-text{flex:1; min-width:0;}
.masthead-text h1{
  margin:0; font-size:clamp(1.4rem,2.6vw,1.9rem); font-weight:700;
  text-wrap:balance; letter-spacing:.01em;
}
.masthead-text p{margin:2px 0 0; color:var(--ink-dim); font-size:.92rem;}

.stamp{
  flex:none; display:flex; flex-direction:column; align-items:center; gap:2px;
  padding:10px 18px; border:2px solid var(--accent); border-radius:10px;
  background:var(--surface-2);
}
.stamp-label{font-size:.68rem; color:var(--ink-dim); letter-spacing:.12em;}
.stamp-value{
  font-family:"IBM Plex Mono",monospace; font-weight:700; font-size:1.15rem; color:var(--accent);
  font-variant-numeric:tabular-nums;
}
.stamp-date{font-size:.72rem; color:var(--ink-mute);}

.meta-row{
  display:flex; flex-wrap:wrap; gap:0; margin-bottom:26px;
  border:1px solid var(--rule); border-radius:10px; overflow:hidden; background:var(--surface);
}
.meta-item{
  flex:1; min-width:160px; padding:12px 18px; border-right:1px solid var(--rule);
  display:flex; flex-direction:column; gap:2px;
}
.meta-item:last-child{border-right:none;}
.meta-k{font-size:.72rem; color:var(--ink-dim); letter-spacing:.06em;}
.meta-v{
  font-family:"IBM Plex Mono",monospace; font-size:1rem; font-weight:600;
  font-variant-numeric:tabular-nums;
}

.section{background:var(--surface); border:1px solid var(--rule); border-radius:12px; overflow:hidden; margin-bottom:22px;}
.section-head{
  display:flex; align-items:baseline; justify-content:space-between; gap:12px;
  padding:16px 20px; border-bottom:1px solid var(--rule);
}
.section-head h2{margin:0; font-size:1.1rem; font-weight:700;}
.section-head p{margin:4px 0 0; font-size:.8rem; color:var(--ink-dim);}
.section-body{padding:18px 20px;}

.btn{
  display:inline-flex; align-items:center; gap:6px; flex:none;
  padding:7px 14px; border:1px solid var(--accent); border-radius:999px;
  background:transparent; color:var(--accent); font:inherit; font-weight:600; font-size:.78rem;
  cursor:pointer; white-space:nowrap;
}
.btn:hover{background:var(--surface-2);}
.btn:focus-visible{outline:2px solid var(--accent); outline-offset:2px;}
.mode-btn.is-active{background:var(--accent); color:var(--accent-ink);}
.area-filter-btn{background:transparent; color:var(--ink); border:1px solid var(--rule); border-radius:4px; font-size:.85rem; padding:4px 10px; cursor:pointer;}
.area-filter-btn:hover{background:var(--surface-2);}
.area-filter-btn.is-active{background:var(--accent); color:var(--accent-ink); border-color:var(--accent); font-weight:600;}
.btn-row{display:flex; justify-content:center; padding:14px 20px 18px; border-top:1px solid var(--rule);}

.gap-summary{display:flex; flex-wrap:wrap; gap:0; margin-bottom:14px; border:1px solid var(--rule); border-radius:10px; overflow:hidden;}
.gap-stat{flex:1; min-width:160px; padding:10px 16px; border-right:1px solid var(--rule); background:var(--surface-2);}
.gap-stat:last-child{border-right:none;}
.gap-k{font-size:.7rem; color:var(--ink-dim); letter-spacing:.06em;}
.gap-v{
  display:block; font-family:"IBM Plex Mono",monospace; font-weight:700; font-size:1.05rem;
  color:var(--accent); font-variant-numeric:tabular-nums; margin-top:2px;
}
.gap-note{display:block; font-size:.7rem; color:var(--ink-mute); margin-top:2px;}

.strip{display:flex; flex-wrap:wrap; gap:8px;}
.chip{
  flex:none; width:128px; padding:9px 6px; border:1px solid var(--rule); border-radius:8px;
  background:var(--surface-2); text-align:center;
}
.chip-no{font-family:"IBM Plex Mono",monospace; font-size:.66rem; color:var(--ink-mute); font-variant-numeric:tabular-nums;}
.chip-number{
  font-family:"IBM Plex Mono",monospace; font-weight:600; font-size:1.15rem; color:var(--accent);
  font-variant-numeric:tabular-nums; margin:2px 0;
}
.chip-date{font-size:.62rem; color:var(--ink-mute);}
.chip-prev{
  margin-top:7px; padding-top:7px; border-top:1px dashed var(--rule);
  font-size:.62rem; color:var(--ink-mute); line-height:1.6;
}
.chip-prev b{color:var(--ink-dim); font-weight:700;}

.ledger{display:flex; flex-direction:column;}
.row{
  display:grid; grid-template-columns:30px auto 1fr auto; align-items:center; gap:14px;
  padding:13px 20px; border-bottom:1px solid var(--rule);
}
.ledger > .row:last-child, .ledger > div:last-child .row:last-child{border-bottom:none;}
.row:hover{background:var(--surface-2);}
.rank{font-family:"IBM Plex Mono",monospace; font-size:.78rem; color:var(--ink-mute); font-variant-numeric:tabular-nums;}
.number{
  font-family:"IBM Plex Mono",monospace; font-weight:600; font-size:1.3rem;
  color:var(--accent); letter-spacing:.03em; font-variant-numeric:tabular-nums;
}
.badge{
  flex:none; font-size:.66rem; font-weight:700; letter-spacing:.04em;
  padding:3px 8px; border-radius:999px; white-space:nowrap;
}
.badge-candidate{color:var(--accent); background:color-mix(in srgb, var(--accent) 16%, transparent); border:1px solid color-mix(in srgb, var(--accent) 45%, transparent);}
.badge-excluded{color:var(--ink-mute); background:var(--surface-2); border:1px solid var(--rule);}
.badge-hit{color:#fff; background:#1E8E5A; border:1px solid #1E8E5A;}
.badge-boxhit{color:#fff; background:#8A6D1E; border:1px solid #8A6D1E;}
.badge-miss{color:var(--ink-mute); background:var(--surface-2); border:1px solid var(--rule);}
.badge-pending{color:var(--ink-dim); background:var(--surface-2); border:1px solid var(--rule);}
.badge-type{color:var(--ink-dim); background:var(--surface); border:1px solid var(--rule);}
.badge-group{color:var(--accent); background:color-mix(in srgb, var(--accent) 14%, transparent); border:1px solid color-mix(in srgb, var(--accent) 40%, transparent);}
.buy-number{
  font-family:"IBM Plex Mono",monospace; font-weight:700; color:var(--accent);
  font-variant-numeric:tabular-nums; margin:0 10px 0 4px;
}

.pickup-summary{display:flex; flex-wrap:wrap; gap:0; margin-bottom:14px; border:1px solid var(--rule); border-radius:10px; overflow:hidden;}
.pickup-card{border:1px solid var(--rule); border-radius:10px; padding:12px 16px; margin-bottom:10px; background:var(--surface-2);}
.pickup-card:last-child{margin-bottom:0;}
.pickup-card-head{display:flex; flex-wrap:wrap; align-items:center; gap:8px; font-size:.84rem; color:var(--ink-dim); margin-bottom:8px;}
.pickup-card-head b{color:var(--ink); font-weight:700;}
.pickup-numbers{display:flex; flex-wrap:wrap; gap:6px;}
.pickup-chip{
  font-family:"IBM Plex Mono",monospace; font-weight:600; font-size:.9rem;
  padding:4px 9px; border-radius:7px; background:var(--surface); border:1px solid var(--rule);
  color:var(--ink-dim); font-variant-numeric:tabular-nums;
}
.pickup-chip-hit{color:#fff; background:#1E8E5A; border-color:#1E8E5A;}
.pickup-chip-boxhit{color:#fff; background:#8A6D1E; border-color:#8A6D1E;}
.ledger.hide-excluded .row-excluded{display:none;}
.section-head-actions{display:flex; flex-wrap:wrap; gap:8px; flex:none;}
.row-detail{display:flex; flex-direction:column; gap:6px; min-width:0;}
.row-stats{display:flex; flex-wrap:wrap; gap:4px 12px; font-size:.82rem; color:var(--ink-dim);}
.row-stats b{color:var(--ink); font-weight:700;}
.row-stats small{color:var(--ink-mute);}
.meter{display:flex; align-items:center; gap:8px;}
.meter-track{flex:1; height:7px; background:var(--track); border-radius:4px; overflow:hidden;}
.meter-fill{height:100%; background:var(--accent); border-radius:0 4px 4px 0;}
.meter-value{
  font-family:"IBM Plex Mono",monospace; font-size:.74rem; color:var(--ink-dim);
  white-space:nowrap; min-width:72px; text-align:right; font-variant-numeric:tabular-nums;
}

.is-hidden{display:none !important;}

.overlay{
  position:fixed; inset:0; background:var(--overlay); display:flex;
  align-items:center; justify-content:center; padding:24px; z-index:10;
}
.dialog{
  background:var(--surface); border:1px solid var(--rule); border-radius:12px;
  width:min(640px,100%); max-height:min(80vh,720px); display:flex; flex-direction:column; overflow:hidden;
}
.dialog-head{display:flex; align-items:center; justify-content:space-between; padding:14px 20px; border-bottom:1px solid var(--rule);}
.dialog-head h2{margin:0; font-size:1rem; font-weight:700;}
.dialog-body{overflow-y:auto; padding:0;}
.offset-box{margin:0 0 16px;}
.offset-box h3{font-size:.9rem; margin:0 0 6px;}
.offset-box .note{font-size:.78rem; color:var(--ink-dim); margin:6px 0;}
.offset-box table.history td, .offset-box table.history th{padding:7px 12px;}
table.history{width:100%; border-collapse:collapse;}
table.history th, table.history td{
  padding:9px 20px; text-align:left; font-size:.85rem; border-bottom:1px solid var(--rule);
}
table.history th{
  position:sticky; top:0; background:var(--surface); color:var(--ink-dim);
  font-size:.72rem; letter-spacing:.04em; font-weight:600;
}
table.history td.num{font-family:"IBM Plex Mono",monospace; color:var(--accent); font-weight:600; font-variant-numeric:tabular-nums;}
table.history td.no{font-family:"IBM Plex Mono",monospace; color:var(--ink-mute); font-variant-numeric:tabular-nums;}

.misc-row{font-size:.84rem; color:var(--ink-dim); line-height:1.8;}
.misc-row + .misc-row{margin-top:10px;}
.misc-row b{color:var(--ink); font-weight:700;}

.note{margin-top:4px; padding:16px 20px 0; border-top:1px solid var(--rule);}
.note p{margin:0; max-width:68ch; font-size:.78rem; color:var(--ink-mute); line-height:1.6;}

.hl-id{font-family:"IBM Plex Mono",monospace; font-size:.85rem; color:var(--ink-mute); font-variant-numeric:tabular-nums; padding:8px;}
.hl-num{font-family:"IBM Plex Mono",monospace; font-weight:600; font-size:1rem; color:var(--accent); font-variant-numeric:tabular-nums; padding:8px;}
.hl-count{font-size:.85rem; color:var(--ink-dim); padding:8px;}

.heatmap-legend{display:flex; align-items:center; gap:14px; flex-wrap:wrap; margin-bottom:12px; font-size:.8rem; color:var(--ink-dim);}
.heatmap-legend-item{display:flex; align-items:center; gap:6px;}
.heatmap-swatch{width:14px; height:14px; border-radius:3px; flex:none;}
.heatmap-strip{display:flex; flex-wrap:wrap; gap:2px;}
.heatmap-range{
  display:flex; justify-content:space-between; margin-top:8px;
  font-size:.72rem; color:var(--ink-mute); line-height:1.5;
}
.heatmap-cell{
  width:18px; height:18px; border-radius:3px; flex:none; cursor:default;
  position:relative; outline-offset:2px;
}
.heatmap-cell:hover, .heatmap-cell:focus-visible{
  outline:2px solid var(--ink); z-index:1;
}
.heatmap-cell:hover .heatmap-tip, .heatmap-cell:focus-visible .heatmap-tip{display:block;}
.heatmap-tip{
  display:none; position:absolute; bottom:calc(100% + 6px); left:50%; transform:translateX(-50%);
  background:var(--ink); color:var(--bg); font-size:.72rem; line-height:1.5; white-space:nowrap;
  padding:5px 8px; border-radius:6px; pointer-events:none; z-index:2;
}
.heatmap-tip::after{
  content:""; position:absolute; top:100%; left:50%; transform:translateX(-50%);
  border:5px solid transparent; border-top-color:var(--ink);
}

@media (prefers-reduced-motion: reduce){ *{scroll-behavior:auto !important;} }
</style>
"""

HEAD_LINK = (
    '<link rel="stylesheet" '
    'href="https://fonts.googleapis.com/css2?family=Zen+Kaku+Gothic+New:wght@400;500;700;900'
    '&family=IBM+Plex+Mono:wght@400;500;600;700&display=swap">'
)

SCRIPT = """
<script>
function toggleExtra(id, btn, moreLabel, lessLabel){
  var el = document.getElementById(id);
  var hidden = el.classList.toggle('is-hidden');
  btn.textContent = hidden ? moreLabel : lessLabel;
}
function toggleExcluded(ids, btn, hideLabel, showLabel){
  var hidden = false;
  ids.forEach(function(id){
    hidden = document.getElementById(id).classList.toggle('hide-excluded');
  });
  btn.textContent = hidden ? showLabel : hideLabel;
}
function toggleHistory(show){
  var el = document.getElementById('history-overlay');
  if(show){ el.classList.remove('is-hidden'); }
  else { el.classList.add('is-hidden'); }
}
function reorderLedger(ledgerId, extraId, visibleCount, wantAsc){
  var ledger = document.getElementById(ledgerId);
  if((ledger.dataset.asc === 'true') === wantAsc) return;
  var extra = document.getElementById(extraId);
  var rows = Array.prototype.slice.call(ledger.querySelectorAll('.row'));
  rows.reverse();
  rows.forEach(function(row, i){
    var rankEl = row.querySelector('.rank');
    if(rankEl){ rankEl.textContent = String(i + 1).padStart(2, '0'); }
    if(i < visibleCount){ ledger.insertBefore(row, extra); }
    else { extra.appendChild(row); }
  });
  ledger.dataset.asc = wantAsc ? 'true' : 'false';
}
function setStraightMode(mode, btn){
  document.querySelectorAll('.mode-btn').forEach(function(b){ b.classList.remove('is-active'); });
  btn.classList.add('is-active');
  var top = document.getElementById('straight-ledger-top');
  var bottom = document.getElementById('straight-ledger-bottom');
  var moreTopRow = document.getElementById('straight-more-top-row');
  var moreBottomRow = document.getElementById('straight-more-bottom-row');
  if(mode === 'asc-bottom'){
    top.classList.add('is-hidden');
    bottom.classList.remove('is-hidden');
    moreTopRow.classList.add('is-hidden');
    moreBottomRow.classList.remove('is-hidden');
  } else {
    bottom.classList.add('is-hidden');
    top.classList.remove('is-hidden');
    moreBottomRow.classList.add('is-hidden');
    moreTopRow.classList.remove('is-hidden');
    reorderLedger('straight-ledger-top', 'straight-extra-top', 10, mode === 'asc-top');
  }
}
</script>
"""


def chip_html(draw_no: int, draw_date: str, number: str,
              prev_draw_no: int | None, prev_draw_date: str | None, gap: int | None,
              straight_amount: int | None = None, popularity: str | None = None) -> str:
    if prev_draw_no is None:
        prev_html = '<div class="chip-prev">初当選（前回なし）</div>'
    else:
        prev_html = (
            f'<div class="chip-prev">（前回）第{prev_draw_no}回<br>'
            f'{format_date_ja(prev_draw_date)}<br>'
            f'<b>前回より{gap}回経過</b></div>'
        )

    # 配当金額とバッジを生成
    amount_badge = ""
    if straight_amount:
        amount_badge = f'<div style="font-size:.75rem; color:var(--accent); font-weight:600; margin-top:4px;">¥{straight_amount:,.0f}</div>'

    popularity_badge = ""
    if popularity == "不人気":
        popularity_badge = '<span style="display:inline-block; font-size:.65rem; color:#4A90E2; background:color-mix(in srgb, #4A90E2 16%, transparent); border:1px solid color-mix(in srgb, #4A90E2 45%, transparent); padding:2px 6px; border-radius:3px; margin-top:4px;">不人気</span>'
    elif popularity == "人気":
        popularity_badge = '<span style="display:inline-block; font-size:.65rem; color:#F5A623; background:color-mix(in srgb, #F5A623 16%, transparent); border:1px solid color-mix(in srgb, #F5A623 45%, transparent); padding:2px 6px; border-radius:3px; margin-top:4px;">人気</span>'

    return f"""<div class="chip">
  <div class="chip-no">第{draw_no}回</div>
  <div class="chip-number">{number}</div>
  <div class="chip-date">{format_date_ja(draw_date)}</div>
  {amount_badge}
  {popularity_badge}
  {prev_html}
</div>"""


def gap_summary_html(recent: list[tuple]) -> str:
    """recent（[draw_no, draw_date, number, prev_draw_no, prev_draw_date, gap], ...）から
    直近N回ぶんの「前回当選から今回当選までの経過」の平均・最短・最長をまとめたHTMLを返す。
    gapがNone（初当選で比較対象が無い行）は集計から除外する。
    """
    gapped = [r for r in recent if r[5] is not None]
    if not gapped:
        return ('<div class="gap-summary"><div class="gap-stat">'
                '<span class="gap-k">前回間隔</span><span class="gap-v">データ不足</span></div></div>')

    avg_gap = sum(r[5] for r in gapped) / len(gapped)
    min_row = min(gapped, key=lambda r: r[5])
    max_row = max(gapped, key=lambda r: r[5])

    def note(r):
        _draw_no, _draw_date, number, prev_draw_no, _prev_date, gap = r
        return f"{number}（第{prev_draw_no}回→第{_draw_no}回）"

    return f"""<div class="gap-summary">
  <div class="gap-stat"><span class="gap-k">平均間隔</span><span class="gap-v">{avg_gap:.1f}回</span></div>
  <div class="gap-stat"><span class="gap-k">最短間隔</span><span class="gap-v">{min_row[5]}回</span><span class="gap-note">{note(min_row)}</span></div>
  <div class="gap-stat"><span class="gap-k">最長間隔</span><span class="gap-v">{max_row[5]}回</span><span class="gap-note">{note(max_row)}</span></div>
</div>"""


def no_data_section_html(zero_win_numbers: list[str], one_win_rows: list[tuple]) -> str:
    """当選回数0〜1回で平均間隔を算出できない番号（ストレート当選傾向には出てこない）を列挙する。"""
    zero_html = "、".join(zero_win_numbers) if zero_win_numbers else "（該当なし）"
    one_html = "、".join(
        f"{number}（第{draw_no}回・{format_date_ja(draw_date)}）"
        for number, draw_no, draw_date in one_win_rows
    ) if one_win_rows else "（該当なし）"
    return f"""<section class="section">
    <div class="section-head">
      <div>
        <h2>判定対象外（データ不足）</h2>
        <p>当選回数が0〜1回で平均間隔を算出できない番号。上の「ストレート当選傾向」には含まれません</p>
      </div>
    </div>
    <div class="section-body">
      <div class="misc-row"><b>当選0回（一度も当選なし・{len(zero_win_numbers)}件）</b>：{zero_html}</div>
      <div class="misc-row"><b>当選1回（間隔のサンプルが無く算出不可・{len(one_win_rows)}件）</b>：{one_html}</div>
    </div>
  </section>"""


def group_pickup_rows(pickup_rows: list[tuple]) -> list[dict]:
    """v_pickup_results の行（based_on_draw_no DESC, rank ASC順）をbased_on_draw_noごとにまとめる。
    1タプル = (based_on_draw_no, target_draw_no, rank, picked_number, picked_box_key,
               win_count, avg_interval, draws_elapsed,
               target_draw_date, actual_number, actual_box_key, straight_hit, box_hit)
    """
    groups = []
    for based_on_draw_no, rows_iter in itertools.groupby(pickup_rows, key=lambda r: r[0]):
        rows = list(rows_iter)
        first = rows[0]
        groups.append({
            "based_on_draw_no": based_on_draw_no,
            "target_draw_no": first[1],
            "target_draw_date": first[8],
            "actual_number": first[9],
            "actual_box_key": first[10],
            "picks": rows,
        })
    return groups


def next_business_day(d: date) -> date:
    """ナンバーズ3は月〜金開催（土日は開催なし）のため、翌営業日を返す。
    祝日は考慮しない（休催日はupdate_data.py実行時の実データで初めて判明するため、
    ここでの日付は「土日を除けば次に来るはずの日」という見込みにとどまる）。
    """
    nxt = d + timedelta(days=1)
    while nxt.weekday() >= 5:  # 5=土, 6=日
        nxt += timedelta(days=1)
    return nxt


def digit_type_label(number: str) -> str:
    """同じ数字が何個含まれるかで「シングル目／ダブル目／トリプル目」を判定する。
    ボックス／セットボックスで的中した場合の配当倍率に関わる（並び方の数が変わるため）。
    """
    distinct = len(set(number))
    if distinct == 1:
        return "トリプル目"
    if distinct == 2:
        return "ダブル目"
    return "シングル目"


def group_by_box_key(group: dict) -> dict:
    """今日のピックアップをbox_key（3桁を昇順ソートした文字列）でグルーピングする。
    同じbox_keyを持つ候補は、どちらか一方をセットで買えば並び順違いの他方もセットボックスで
    カバーできる（セット購入はストレート一致＋ボックス一致の両方を1枚でカバーするため）。
    戻り値: {box_key: [picked_number, ...]}（グループ内は候補リストでの順位順）
    """
    by_box = {}
    for r in group["picks"]:
        picked_number, picked_box_key = r[3], r[4]
        by_box.setdefault(picked_box_key, []).append(picked_number)
    return by_box


def today_pickup_table_html(group: dict, latest_draw_date: str, high_yield_set: set = None, conn = None) -> str:
    if high_yield_set is None:
        high_yield_set = set()
    """今日のピックアップ数字を順位付きで一覧表示し、セット購入でまとめてカバーできる
    組み合わせ（同じbox_keyを持つ候補どうし）があればヒントとして添える。
    """
    by_box = group_by_box_key(group)
    number_to_partners = {}
    for box_key, numbers in by_box.items():
        if len(numbers) > 1:
            for n in numbers:
                number_to_partners[n] = [x for x in numbers if x != n]

    rows = []
    for r in group["picks"]:
        _b, _t, rank, picked_number, _box, win_count, avg_interval, draws_elapsed, *_rest = r
        partners = number_to_partners.get(picked_number)
        cover_badge = (f'<span class="badge badge-group">セットで{"・".join(partners)}もカバー</span>'
                        if partners else "")
        high_yield_badge = (f'<span class="badge" style="color:#E8B34A; background:color-mix(in srgb, #E8B34A 16%, transparent); border:1px solid color-mix(in srgb, #E8B34A 45%, transparent);">高額対象</span>'
                            if picked_number in high_yield_set else "")

        # 人気度バッジを追加
        popularity_badge = ""
        if conn:
            pop_level = get_number_popularity(conn, picked_number)
            if pop_level == "不人気":
                popularity_badge = '<span class="badge" style="color:#4A90E2; background:color-mix(in srgb, #4A90E2 16%, transparent); border:1px solid color-mix(in srgb, #4A90E2 45%, transparent);">不人気</span>'
            elif pop_level == "人気":
                popularity_badge = '<span class="badge" style="color:#F5A623; background:color-mix(in srgb, #F5A623 16%, transparent); border:1px solid color-mix(in srgb, #F5A623 45%, transparent);">人気</span>'

        rows.append(f"""<div class="row">
  <span class="rank">{rank:02d}</span>
  <span class="number">{picked_number}</span>
  <div class="row-detail">
    <div class="row-stats"><b>{win_count}回</b>当選　平均間隔{avg_interval:.1f}回　{draws_elapsed}回経過で選出　<span class="badge badge-type">{digit_type_label(picked_number)}</span>{popularity_badge}{high_yield_badge}</div>
  </div>
  {cover_badge}
</div>""")

    cover_groups = {bk: ns for bk, ns in by_box.items() if len(ns) > 1}
    if cover_groups:
        lines = "".join(
            f'<li><b class="buy-number">{numbers[0]}</b>をセットで買えば'
            f'{"・".join(numbers[1:])}もまとめてカバー（組み合わせ: {box_key}）</li>'
            for box_key, numbers in cover_groups.items()
        )
        saved = sum(len(ns) - 1 for ns in cover_groups.values())
        hint = f"""<div class="misc-row" style="margin-bottom:14px">
  <b>セット購入のまとめ買いヒント</b>：並び順違いで同じ3桁の組み合わせを持つ候補があります。
  セットはストレート一致・ボックス一致の両方を1枚でカバーするため、どちらか一方だけ買えば十分です。
  <ul style="margin:6px 0 0; padding-left:1.4em">{lines}</ul>
  実質的な購入数は{len(group['picks'])}個→{len(by_box)}個に減らせます（{saved}個分の重複を節約）。
</div>"""
    else:
        hint = ""

    next_date = next_business_day(date.fromisoformat(latest_draw_date))
    header = (f'<div class="misc-row" style="margin-bottom:10px">'
               f'<b>第{group["target_draw_no"]}回</b>の予想'
               f'（次回開催日: {format_date_ja(next_date.isoformat())}・月〜金開催のため予定、'
               f'第{group["based_on_draw_no"]}回時点のデータで算出）'
               f'</div>')
    return f"""{header}{hint}<div class="ledger">
{chr(10).join(rows)}
</div>"""


GAP_AREAS = (("all", "すべて"), ("1", "000〜333"), ("2", "334〜666"), ("3", "667〜999"))


def gap_area_of(number: str) -> str:
    n = int(number)
    return "1" if n <= 333 else ("2" if n <= 666 else "3")


def gap_filtered_pickup_html(gap_res: dict) -> dict:
    """当せん間隔の「強い／弱い区間」に経過回数が入る番号を、3エリアで絞れる形で全件グリッド表示する。
    通常ピックアップの処理（平均間隔・1桁条件・人気バッジ等）は使わない。
    戻り値: {(kind, area): html}  kind=strong|weak, area=all|1|2|3"""
    cur = gap_res["current"]
    out = {}
    area_label = dict(GAP_AREAS)
    for kind, name in (("strong", "強い"), ("weak", "弱い")):
        info = cur[kind]
        for area, _ in GAP_AREAS:
            cands = [(k, e) for k, e in info["cands"] if area == "all" or gap_area_of(k) == area]
            cells = "".join(
                f'<div class="gap-cell" data-el="{e}" style="border:1px solid var(--rule); border-top:3px solid var(--area-{gap_area_of(k)}); border-radius:8px; padding:6px 4px; text-align:center; background:var(--surface-2);">'
                f'<div style="font-family:\'IBM Plex Mono\',monospace; font-weight:600; font-size:1.05rem; color:var(--accent);">{k}</div>'
                f'<div style="font-size:.72rem; color:var(--ink-dim); font-variant-numeric:tabular-nums;">{e}回</div></div>'
                for k, e in cands
            ) or '<p style="color:var(--ink-dim); margin:0;">このエリアに該当する番号はありません</p>'
            lo, hi = (min(e for _, e in cands), max(e for _, e in cands)) if cands else (0, 0)
            strong_n = '<b style="color:var(--ink);">' + str(len(cands)) + '個</b>'
            if area == "all":
                count_txt = "　／　該当 " + strong_n
            else:
                count_txt = f"　／　エリア {area_label[area]}：{strong_n}（区間全体 {len(info['cands'])}個中）"
            range_txt = f"　／　経過回数 {lo}〜{hi}回" if cands else ""
            out[(kind, area)] = (
                f'<div style="margin-bottom:10px;"><b style="font-size:1rem;">{name}区間：{info["label"]}回</b>'
                f'<span style="color:var(--ink-dim); font-size:.85rem;">　直近{cur["W"]}回の間隔分布で理論との差 z={info["z"]:+.2f}'
                f'{count_txt}{range_txt}<span class="gap-shown" style="margin-left:8px; color:var(--accent);"></span></span></div>'
                f'<div style="display:grid; grid-template-columns:repeat(auto-fill,minmax(78px,1fr)); gap:6px;">{cells}</div>'
            )
    return out


def pickup_card_html(group: dict) -> str:
    has_result = group["actual_number"] is not None
    any_straight_hit = has_result and any(r[11] for r in group["picks"])
    any_box_hit = has_result and any(r[12] for r in group["picks"])

    if not has_result:
        status = '<span class="badge badge-pending">結果待ち</span>'
        result_text = ""
    else:
        result_text = f'→ 実際: <b>{group["actual_number"]}</b>（{format_date_ja(group["target_draw_date"])}）'
        if any_straight_hit:
            status = '<span class="badge badge-hit">ストレート的中</span>'
        elif any_box_hit:
            status = '<span class="badge badge-boxhit">ボックス一致</span>'
        else:
            status = '<span class="badge badge-miss">不的中</span>'

    chips = []
    for r in group["picks"]:
        _b, _t, _rank, picked_number, _box, _wc, _avg, _elapsed, _date, _actual, _abox, straight_hit, box_hit = r
        if has_result and straight_hit:
            cls = "pickup-chip pickup-chip-hit"
        elif has_result and box_hit:
            cls = "pickup-chip pickup-chip-boxhit"
        else:
            cls = "pickup-chip"
        chips.append(f'<span class="{cls}">{_rank}. {picked_number}</span>')

    return f"""<div class="pickup-card">
  <div class="pickup-card-head">
    <b>第{group['target_draw_no']}回</b>の予想（第{group['based_on_draw_no']}回時点算出）{result_text}
    {status}
  </div>
  <div class="pickup-numbers">
{''.join(chips)}
  </div>
</div>"""


def pickup_offset_html(conn) -> str:
    """ピックアップを「翌回のみ」でなく「N回後まで」に広げた場合の的中実績。
    開催回がずれていれば当たっていたか、を偶然の期待値と並べて確認する。
    期待値: ストレート=1/1000、ボックス=シングル目6/1000・ダブル目3/1000（1抽せんあたり）。
    """
    draws = {r[0]: (r[1], r[2]) for r in conn.execute("SELECT draw_no, number, box_key FROM draws")}
    if not draws:
        return ""
    mx = max(draws)
    picks = conn.execute("SELECT based_on_draw_no, rank, number, box_key FROM pickups").fetchall()
    windows = [(1, "翌回のみ"), (3, "3回後まで"), (5, "5回後まで"), (10, "10回後まで"), (30, "30回後まで"), (None, "最新回まで")]
    rows = []
    hit_events = []
    for w, label in windows:
        trials = s_hit = b_hit = 0
        exp_s = exp_b = 0.0
        for b, rank, num, bkey in picks:
            last = mx if w is None else min(mx, b + w)
            n = last - b
            if n <= 0:
                continue
            trials += n
            exp_s += n / 1000
            exp_b += n * (6 if len(set(num)) == 3 else 3 if len(set(num)) == 2 else 1) / 1000
            for t in range(b + 1, last + 1):
                d = draws.get(t)
                if not d:
                    continue
                if d[0] == num:
                    s_hit += 1
                if d[1] == bkey:
                    b_hit += 1
                    if w is None:
                        hit_events.append((b, num, t, d[0], d[0] == num))
        rows.append(f'<tr><td>{label}</td><td class="num">{trials}</td>'
                    f'<td class="num">{s_hit}（期待{exp_s:.2f}）</td>'
                    f'<td class="num">{b_hit}（期待{exp_b:.2f}）</td></tr>')
    if hit_events:
        ev = "、".join(f'第{b}回時点の{num}→第{t}回で{"ストレート" if st else "ボックス"}一致（{act}）'
                      for b, num, t, act, st in hit_events)
        ev_html = f'<p class="note">一致の内訳：{ev}</p>'
    else:
        ev_html = '<p class="note">最新回までの範囲でも、一致した例はありません。</p>'
    return f"""<div class="offset-box">
  <h3>開催回がずれていたら？（N回後までの的中実績）</h3>
  <p class="note">各ピックアップを「翌回」だけでなく「N回後」まで広げて照合。「延べ試行」は番号×抽せん回の数。括弧内はランダムなら見込まれる的中数（偶然の期待値）。期待値と同程度なら、ずらしても優位性はありません。</p>
  <table class="history">
    <tr><th>照合範囲</th><th>延べ試行</th><th>ストレート一致</th><th>ボックス一致（ストレート含む）</th></tr>
    {''.join(rows)}
  </table>
  {ev_html}
</div>"""


def pickup_summary_html(groups: list[dict]) -> str:
    evaluated = [g for g in groups if g["actual_number"] is not None]
    if not evaluated:
        return ('<div class="gap-summary"><div class="gap-stat">'
                '<span class="gap-k">評価済み</span><span class="gap-v">まだ結果が出ていません</span></div></div>')
    n = len(evaluated)
    straight_hits = sum(1 for g in evaluated if any(r[11] for r in g["picks"]))
    box_hits = sum(1 for g in evaluated if any(r[12] for r in g["picks"]))
    return f"""<div class="gap-summary">
  <div class="gap-stat"><span class="gap-k">評価済み回数</span><span class="gap-v">{n}回</span></div>
  <div class="gap-stat"><span class="gap-k">ストレート的中</span><span class="gap-v">{straight_hits}回</span><span class="gap-note">的中率{straight_hits / n * 100:.1f}%</span></div>
  <div class="gap-stat"><span class="gap-k">ボックス一致</span><span class="gap-v">{box_hits}回</span><span class="gap-note">一致率{box_hits / n * 100:.1f}%</span></div>
</div>"""


def row_html(rank: int, key: str, win_count: int, last_win_draw_no: int,
             last_win_date: str, draws_elapsed: int, max_elapsed: int,
             avg_interval: float, is_candidate: bool, verb: str = "当選") -> str:
    pct = max(3, round(draws_elapsed / max_elapsed * 100)) if max_elapsed > 0 else 3
    if is_candidate:
        badge = '<span class="badge badge-candidate">候補</span>'
        row_class = "row"
    else:
        remain = max(0, round(avg_interval - draws_elapsed))
        badge = f'<span class="badge badge-excluded">除外中・あと{remain}回</span>'
        row_class = "row row-excluded"
    return f"""<div class="{row_class}">
  <span class="rank">{rank:02d}</span>
  <span class="number">{key}</span>
  <div class="row-detail">
    <div class="row-stats"><b>{win_count}回</b>{verb}　最終 第{last_win_draw_no}回<small>（{format_date_ja(last_win_date)}）</small>　<small>平均間隔{avg_interval:.1f}回</small></div>
    <div class="meter">
      <div class="meter-track"><div class="meter-fill" style="width:{pct}%"></div></div>
      <span class="meter-value">{draws_elapsed}回経過</span>
    </div>
  </div>
  {badge}
</div>"""


def history_row_html(draw_no: int, draw_date: str, number: str) -> str:
    return (f'<tr><td class="no">第{draw_no}回</td>'
            f'<td>{format_date_ja(draw_date)}</td>'
            f'<td class="num">{number}</td></tr>')


def popularity_trend_summary_html(conn) -> str:
    """人気度の最近の傾向をサマリー表示"""
    try:
        # 直近100回 vs 全期間での比較
        stats_100 = conn.execute(
            "SELECT category, percentage FROM popularity_stats WHERE metric_name = '直近100回' ORDER BY category"
        ).fetchall()
        stats_all = conn.execute(
            "SELECT category, percentage FROM popularity_stats WHERE metric_name = '全期間' ORDER BY category"
        ).fetchall()

        if not stats_100 or not stats_all:
            return ""

        # カテゴリ別のパーセンテージを抽出
        pct_100 = {cat: pct for cat, pct in stats_100}
        pct_all = {cat: pct for cat, pct in stats_all}

        # 差分を計算
        diffs = {
            cat: pct_100.get(cat, 0) - pct_all.get(cat, 0)
            for cat in ["不人気", "普通", "人気"]
        }

        # 傾向を判定
        trend_lines = []
        if diffs["不人気"] > 2:
            trend_lines.append(f"📈 <b>不人気数字が増加傾向</b>（{diffs['不人気']:+.1f}pt）→ 高額狙いモードが有利")
        elif diffs["不人気"] < -2:
            trend_lines.append(f"📉 <b>不人気数字が減少傾向</b>（{diffs['不人気']:+.1f}pt）")

        if diffs["人気"] > 2:
            trend_lines.append(f"📈 <b>人気数字が増加傾向</b>（{diffs['人気']:+.1f}pt）")
        elif diffs["人気"] < -2:
            trend_lines.append(f"📉 <b>人気数字が減少傾向</b>（{diffs['人気']:+.1f}pt）→ 通常モードが有利")

        if diffs["普通"] > 2:
            trend_lines.append(f"📊 <b>普通数字が増加傾向</b>（{diffs['普通']:+.1f}pt）→ バランス型の時期")

        if not trend_lines:
            trend_lines.append("📊 <b>最近は全体的に安定傾向</b>")

        trend_html = "<br/>".join(trend_lines)

        return f"""<div class="misc-row" style="background:color-mix(in srgb, var(--accent) 8%, transparent); border-left:3px solid var(--accent); padding:12px; margin-bottom:12px; border-radius:4px; font-size:.9rem;">
  <b>📈 直近の傾向（直近100回 vs 全期間）</b><br/>
  {trend_html}
</div>"""
    except Exception:
        return ""


AREA_ORDER = ["1-333", "334-666", "667-999"]
AREA_VAR = {"1-333": "--area-1", "334-666": "--area-2", "667-999": "--area-3", "0": "--area-0"}
AREA_LABEL = {"1-333": "1-333（低）", "334-666": "334-666（中）", "667-999": "667-999（高）", "0": "000"}


def area_heatmap_html(conn, window: int = 50) -> str:
    """直近window回の当選数字をエリア別に色分けしたヒートマップ（帯状）で表示する。

    エリアは色相そのものが違う3色（カテゴリカル配色・dataviz skillの検証済みデフォルトの
    先頭3スロット）で塗り分ける。同系色の濃淡だと小さいセルでは見分けにくいため、識別を
    優先して離れた色相を採用している（スロット順はCVD検証済みで固定・循環させない）。
    """
    rows = conn.execute(
        "SELECT draw_no, draw_date, number FROM draws ORDER BY draw_no DESC LIMIT ?",
        (window,),
    ).fetchall()
    if not rows:
        return ""
    rows = list(reversed(rows))  # 古い→新しい（左から右へ時系列）

    cells = []
    for draw_no, draw_date, number in rows:
        area = classify_area(number)
        var = AREA_VAR.get(area, "--area-0")
        date_ja = format_date_ja(draw_date)
        tip = f"第{draw_no}回 {date_ja}｜{number}｜{AREA_LABEL.get(area, area)}エリア"
        cells.append(
            f'<div class="heatmap-cell" style="background:var({var});" tabindex="0" '
            f'role="img" aria-label="{tip}">'
            f'<span class="heatmap-tip">{tip}</span>'
            f'</div>'
        )

    legend_items = "".join(
        f'<div class="heatmap-legend-item">'
        f'<span class="heatmap-swatch" style="background:var({AREA_VAR[area]});"></span>{AREA_LABEL[area]}'
        f'</div>'
        for area in AREA_ORDER
    )

    first_draw_no, first_draw_date, _ = rows[0]
    last_draw_no, last_draw_date, _ = rows[-1]

    return f"""<section class="section">
  <div class="section-head">
    <div>
      <h2>エリア出現ヒートマップ</h2>
      <p>直近{window}回の当選数字を3エリア(1-333/334-666/667-999)の色で並べたもの。左が古い回・右が新しい回。
      同じ色が連続している区間ほど、そのエリアの継続が続いている（セルにマウスを乗せるか選択すると詳細を表示）</p>
    </div>
  </div>
  <div class="section-body">
    <div class="heatmap-legend">{legend_items}</div>
    <div class="heatmap-strip">{"".join(cells)}</div>
    <div class="heatmap-range">
      <span>第{first_draw_no}回<br>{format_date_ja(first_draw_date)}</span>
      <span style="text-align:right;">第{last_draw_no}回<br>{format_date_ja(last_draw_date)}</span>
    </div>
  </div>
</section>"""


def area_streak_html(streak_stats: dict) -> str:
    """エリアごとの継続回数（ランレングス）統計セクションを生成。"""
    if not streak_stats:
        return ""

    area_order = ["1-333", "334-666", "667-999"]
    by_area = streak_stats.get("by_area", {})
    current = streak_stats.get("current", {})
    current_area = current.get("area")
    current_len = current.get("length", 0)
    current_since = current.get("since_draw_no")

    rows = []
    for area in area_order:
        s = by_area.get(area, {})
        max_streak = s.get("max_streak", 0)
        avg_streak = s.get("avg_streak", 0)
        recent = s.get("recent", [])
        is_current = area == current_area

        if is_current:
            over_avg = "（平均超え）" if current_len >= avg_streak else ""
            at_max = " ／ 過去最長に到達" if current_len >= max_streak and max_streak > 0 else ""
            recent_line = "・".join(f"{n}回" for n in recent[1:]) or "履歴なし"
            recent_cell = (
                f'<b>{current_len}回継続中</b>{over_avg}{at_max}'
                f'<br><span style="font-size:.75rem; color:var(--ink-mute);">第{current_since}回から</span>'
                f'<br><span style="font-size:.75rem; color:var(--ink-mute);">直前: {recent_line}</span>'
            )
        else:
            recent_line = "・".join(f"{n}回" for n in recent) or "履歴なし"
            recent_cell = (
                '<span style="color:var(--ink-mute);">現在は非該当</span>'
                f'<br><span style="font-size:.75rem; color:var(--ink-mute);">直近: {recent_line}</span>'
            )
        bg = "background:var(--surface-2);" if is_current else ""
        rows.append(
            f'<tr style="border-bottom:1px solid var(--rule); {bg}">'
            f'<td style="padding:8px; font-weight:600;">{area}</td>'
            f'<td style="padding:8px;">{recent_cell}</td>'
            f'<td style="padding:8px;">{avg_streak:.2f}回</td>'
            f'<td style="padding:8px;">{max_streak}回</td>'
            f'</tr>'
        )

    return f"""<section class="section">
  <div class="section-head">
    <div>
      <h2>エリア継続回数</h2>
      <p>同じエリアが何回連続して出たか（全履歴対象）。各回は独立試行のため、継続回数が平均・最長に近いことは
      次回の当せん確率を変えるものではなく、過去の出現パターンの参考情報です</p>
    </div>
  </div>
  <div class="section-body">
    <div style="overflow-x:auto;">
    <table style="width:100%; border-collapse:collapse; font-size:.9rem;">
      <thead>
        <tr style="border-bottom:1px solid var(--rule); text-align:left; color:var(--ink-dim); font-size:.8rem;">
          <th style="padding:6px 8px;">エリア</th>
          <th style="padding:6px 8px;">直近の継続</th>
          <th style="padding:6px 8px;">平均継続回数</th>
          <th style="padding:6px 8px;">最長継続回数</th>
        </tr>
      </thead>
      <tbody>
        {"".join(rows)}
      </tbody>
    </table>
    </div>
  </div>
</section>"""


def area_analysis_html(area_stats_by_periods: dict) -> str:
    """複数期間のエリア分析セクションを生成（30/50/100回の並列表示）"""
    if not area_stats_by_periods:
        return ""

    area_order = ["1-333", "334-666", "667-999"]

    period_items = []
    for window in ["30", "50", "100"]:
        stats = area_stats_by_periods.get(window, {})
        recommended = stats.get("recommended", "")
        counts = stats.get("counts", {})
        total = stats.get("total", 0)

        area_bars = []
        for area in area_order:
            count = counts.get(area, 0)
            pct = (count / total * 100) if total > 0 else 0
            is_recommended = "✓ " if area == recommended else ""
            area_bars.append(
                f'<div style="margin: 6px 0;">'
                f'<div style="display: flex; justify-content: space-between; margin-bottom: 3px; font-size: 0.9rem;">'
                f'<span>{is_recommended}{area}</span>'
                f'<span style="font-weight: 600;">{pct:.1f}% ({count})</span>'
                f'</div>'
                f'<div style="width: 100%; height: 16px; background: var(--track); border-radius: 2px; overflow: hidden;">'
                f'<div style="width: {pct}%; height: 100%; background: var(--accent); transition: width 0.3s;"></div>'
                f'</div>'
                f'</div>'
            )

        period_items.append(
            f'<div style="flex: 1; min-width: 150px; padding: 12px; background: var(--surface-2); border-radius: 6px;">'
            f'<div style="font-weight: 600; margin-bottom: 2px; color: var(--accent); font-size: 0.95rem;">直近{window}回</div>'
            f'<div style="font-size: 0.85rem; color: var(--ink-dim); margin-bottom: 10px;">推奨: <span style="color: var(--ink); font-weight: 600;">{recommended or "不確定"}</span></div>'
            f'{"".join(area_bars)}'
            f'</div>'
        )

    return f"""<section class="section">
  <div class="section-head">
    <div>
      <h2>1/3 エリア分析</h2>
      <p>数字を3エリア(1-333 / 334-666 / 667-999)に分割し、複数期間の出現傾向を比較</p>
    </div>
  </div>
  <div class="section-body">
    <div style="display: flex; gap: 12px; flex-wrap: wrap;">
      {"".join(period_items)}
    </div>
    <div style="margin-top: 16px; padding: 10px; background: color-mix(in srgb, var(--ink-mute) 10%, transparent); border-radius: 4px; font-size: 0.9rem; color: var(--ink-dim);">
      💡 ピックアップセクションのエリアフィルタを切り替えて、異なる時間窓での推奨エリアで候補を絞込できます
    </div>
  </div>
</section>"""


def safe_section(name: str, fn, *args) -> str:
    """分析セクションの生成に失敗しても、ダッシュボード全体の更新（データ更新・他セクション）を止めない。
    失敗は標準エラーに出力し（Actionsのログで確認可能）、画面には生成不可の旨を表示する。"""
    try:
        return fn(*args)
    except Exception as e:  # noqa: BLE001
        print(f"[警告] セクション「{name}」の生成に失敗: {type(e).__name__}: {e}", file=sys.stderr)
        return (f'<section class="section"><div class="section-head"><div><h2>{name}</h2>'
                f'<p>今回の更新では生成できませんでした（{type(e).__name__}）。次回の更新で再試行されます。</p></div></div></section>')


def theory_vs_actual_html(conn) -> str:
    """手法別「理論値 vs 実績」検定セクション（全履歴・カイ二乗検定・Bonferroni補正）。"""
    from theory_vs_actual import run
    res = run(conn)
    badge = {
        0: ("理論値の範囲内", "var(--ink-dim)"),
        1: ("補正前のみ有意", "var(--accent)"),
        2: ("有意（補正後）", "var(--area-2)"),
    }
    items = []
    for t in res["tests"]:
        label, color = badge[t["level"]]
        mx = max(max(r["obs_pct"], r["exp_pct"]) for r in t["rows"]) or 1
        trs = []
        for r in t["rows"]:
            trs.append(
                f'<tr><td style="padding:3px 8px;">{r["label"]}</td>'
                f'<td style="padding:3px 8px; width:55%;">'
                f'<div style="height:8px; width:{r["obs_pct"] / mx * 100:.1f}%; background:var(--accent); border-radius:2px;"></div>'
                f'<div style="height:4px; margin-top:2px; width:{r["exp_pct"] / mx * 100:.1f}%; background:var(--ink-mute); border-radius:2px;"></div></td>'
                f'<td style="padding:3px 8px; text-align:right; font-variant-numeric:tabular-nums;">{r["obs_pct"]:.2f}%</td>'
                f'<td style="padding:3px 8px; text-align:right; color:var(--ink-dim); font-variant-numeric:tabular-nums;">{r["exp_pct"]:.2f}%</td></tr>'
            )
        items.append(
            f'<details style="border-top:1px solid var(--rule); padding:8px 0;">'
            f'<summary style="cursor:pointer; display:flex; gap:10px; align-items:baseline; flex-wrap:wrap;">'
            f'<span style="font-weight:600; min-width:150px;">{t["name"]}</span>'
            f'<span style="font-size:.82rem; color:var(--ink-dim); font-variant-numeric:tabular-nums;">'
            f'χ²={t["chi2"]:.1f} / df={t["df"]} / p={t["p"]:.3f}</span>'
            f'<span style="font-size:.82rem; font-weight:600; color:{color};">{label}</span></summary>'
            f'<p style="margin:6px 0; font-size:.82rem; color:var(--ink-dim);">{t["note"]}'
            f'（上段=実績 / 下段=理論、n={t["n"]}）</p>'
            f'<table style="width:100%; border-collapse:collapse; font-size:.82rem;">'
            f'<tr style="color:var(--ink-mute);"><th style="text-align:left; padding:3px 8px;">区分</th><th></th>'
            f'<th style="text-align:right; padding:3px 8px;">実績</th><th style="text-align:right; padding:3px 8px;">理論</th></tr>'
            f'{"".join(trs)}</table></details>'
        )
    sig2 = sum(1 for t in res["tests"] if t["level"] == 2)
    sig1 = sum(1 for t in res["tests"] if t["level"] == 1)
    return f"""<section class="section">
  <div class="section-head">
    <div>
      <h2>手法別 理論値 vs 実績</h2>
      <p>予想サイトで使われる手法が「偏り」と呼ぶものは、本当に理論値から外れているか（全{res["n"]}回・カイ二乗検定）</p>
    </div>
  </div>
  <div class="section-body">
    <p style="margin:0 0 10px; font-size:.9rem;">
      {res["m"]}手法を検定: 補正後に有意 <b>{sig2}</b>件 / 補正前のみ有意 <b>{sig1}</b>件 / 理論値の範囲内 <b>{res["m"] - sig1 - sig2}</b>件
      （同時に{res["m"]}件を検定するため有意水準は 0.05/{res["m"]}≒{res["threshold"]:.4f}。
      有意水準5%でも{res["m"]}件中およそ{res["m"] * 0.05:.1f}件は偶然で有意になります）
    </p>
    {"".join(items)}
    <div style="margin-top:14px; padding:10px; background:color-mix(in srgb, var(--ink-mute) 10%, transparent); border-radius:4px; font-size:.85rem; color:var(--ink-dim);">
      理論分布は「各桁が独立に一様ランダム」として000〜999（引っ張り等は連続2回の全10<sup>6</sup>通り）を厳密に列挙して算出。
      実績が理論値と整合する＝過去の偏りに次回を予測する力はありません。ナンバーズの賞金は固定額のため、どの番号を選んでも期待値は同じです。
    </div>
  </div>
</section>"""


def walk_forward_html(conn) -> str:
    """一時的な偏り（ホット/コールド）が次に続くかのウォークフォワード検証セクション。"""
    from walk_forward_bias import run
    res = run(conn)
    badge = {0: ("範囲内", "var(--ink-dim)"), 1: ("補正前のみ有意", "var(--accent)"), 2: ("有意(補正後)", "var(--area-2)")}
    trs = []
    for t in res["results"]:
        label, color = badge[t["level"]]
        unit = "" if t.get("is_r") else "%"
        fmt = "{:+.3f}" if t.get("is_r") else "{:.2f}"
        trs.append(
            f'<tr style="border-top:1px solid var(--rule);">'
            f'<td style="padding:5px 8px;">直近{t["W"]}回</td>'
            f'<td style="padding:5px 8px;">{t["kind"]}</td>'
            f'<td style="padding:5px 8px; text-align:right; font-variant-numeric:tabular-nums;">{fmt.format(t["obs"])}{unit}</td>'
            f'<td style="padding:5px 8px; text-align:right; color:var(--ink-dim); font-variant-numeric:tabular-nums;">{fmt.format(t["exp"])}{unit}</td>'
            f'<td style="padding:5px 8px; text-align:right; color:var(--ink-dim); font-variant-numeric:tabular-nums;">p={t["p"]:.3f}</td>'
            f'<td style="padding:5px 8px; font-weight:600; color:{color};">{label}</td></tr>'
        )
    blk = " / ".join(f'{b["W"]}回窓 {b["pct"]:.1f}%（{b["sig"]}/{b["tot"]}）' for b in res["blocks"])
    sig2 = sum(1 for t in res["results"] if t["level"] == 2)
    sig1 = sum(1 for t in res["results"] if t["level"] == 1)
    return f"""<section class="section">
  <div class="section-head">
    <div>
      <h2>一時的な偏りは続くか（ウォークフォワード検証）</h2>
      <p>直近の窓で最多/最少だった数字（桁別）が次に出る率、偏りが次の期間に持続する度合い（全{res["n"]}回）</p>
    </div>
  </div>
  <div class="section-body">
    <p style="margin:0 0 10px; font-size:.9rem;">
      {res["m"]}件を検定: 補正後に有意 <b>{sig2}</b>件 / 補正前のみ有意 <b>{sig1}</b>件 / 範囲内 <b>{res["m"] - sig1 - sig2}</b>件
      （有意水準 0.05/{res["m"]}≒{res["threshold"]:.4f}）
    </p>
    <div style="overflow-x:auto;">
    <table style="width:100%; border-collapse:collapse; font-size:.85rem;">
      <tr style="color:var(--ink-mute);"><th style="text-align:left; padding:4px 8px;">窓</th><th style="text-align:left; padding:4px 8px;">指標</th>
      <th style="text-align:right; padding:4px 8px;">実績</th><th style="text-align:right; padding:4px 8px;">理論</th><th></th><th></th></tr>
      {"".join(trs)}
    </table>
    </div>
    <p style="margin:12px 0 0; font-size:.85rem; color:var(--ink-dim);">
      参考: 非重複ブロックのうち「偏りあり(χ²検定 p&lt;0.05)」に見えた割合 {blk}。完全な乱数でも約5%は偏って見えます。
    </p>
    <div style="margin-top:14px; padding:10px; background:color-mix(in srgb, var(--ink-mute) 10%, transparent); border-radius:4px; font-size:.85rem; color:var(--ink-dim);">
      一時的な偏りは「窓を区切れば必ず見える」ものですが、その偏りが次に続くか（ホット数字が次も出やすいか）を測ると、理論値と区別できるかどうかがわかります。
      的中率は桁ごとに選んだ数字の次回一致率（理論10%）で、過去の情報のみで選ぶため二項検定が厳密に成り立ちます。
    </div>
  </div>
</section>"""


def popularity_ev_html(conn) -> str:
    """買う人の偏り（人気度）と期待値の検定セクション。"""
    from popularity_ev import run
    res = run(conn)
    badge = {0: ("範囲内", "var(--ink-dim)"), 1: ("補正前のみ", "var(--accent)"), 2: ("有意", "var(--area-2)")}
    mx = max(abs(f["mean"] - 1) for f in res["features"]) or 1
    trs = []
    for f in sorted(res["features"], key=lambda x: -abs(x["mean"] - 1)):
        label, color = badge[f["level"]]
        w = abs(f["mean"] - 1) / mx * 100
        bar_color = "var(--area-3)" if f["mean"] >= 1 else "var(--area-2)"
        trs.append(
            f'<tr style="border-top:1px solid var(--rule);">'
            f'<td style="padding:5px 8px;" title="{f["note"]}">{f["name"]}</td>'
            f'<td style="padding:5px 8px; text-align:right; color:var(--ink-dim); font-variant-numeric:tabular-nums;">{f["share"]:.1f}%</td>'
            f'<td style="padding:5px 8px; width:30%;"><div style="height:8px; width:{w:.1f}%; background:{bar_color}; border-radius:2px;"></div></td>'
            f'<td style="padding:5px 8px; text-align:right; font-variant-numeric:tabular-nums;">{f["mean"]:.3f}</td>'
            f'<td style="padding:5px 8px; text-align:right; font-variant-numeric:tabular-nums;">{f["ret"]:.1f}%</td>'
            f'<td style="padding:5px 8px; font-weight:600; color:{color};">{label}</td></tr>'
        )
    o = res["oos"]
    otrs = "".join(
        f'<tr style="border-top:1px solid var(--rule);"><td style="padding:5px 8px;">不人気と予測した上位{r["k"]}番号</td>'
        f'<td style="padding:5px 8px; text-align:right; font-variant-numeric:tabular-nums;">{r["mean"]:.3f}±{r["se"]:.3f}</td>'
        f'<td style="padding:5px 8px; text-align:right; font-weight:600; font-variant-numeric:tabular-nums;">{r["ret"]:.1f}%</td>'
        f'<td style="padding:5px 8px; text-align:right; color:var(--ink-dim); font-variant-numeric:tabular-nums;">{r["n"]}回</td></tr>'
        for r in o["rows"]
    )
    sp = res["split"]
    return f"""<section class="section">
  <div class="section-head">
    <div>
      <h2>人気度と期待値（買う人の偏り）</h2>
      <p>当せん番号は完全にランダムでも、「買う人」の選び方には偏りがある。当せん金から人気度を推定（全{res["n"]}回）</p>
    </div>
  </div>
  <div class="section-body">
    <p style="margin:0 0 10px; font-size:.9rem;">
      当たる確率はどの番号も1/1000で同じですが、当せん金は「売上÷当せん口数」なので、人気の番号ほど安くなります。
      相対配当＝その特徴の番号が当たったときの当せん金（時期の売上変動を補正、全体平均=1.00）＝期待値の倍率。全体の還元率は約{res["overall_return"]:.1f}%です。
    </p>
    <div style="overflow-x:auto;">
    <table style="width:100%; border-collapse:collapse; font-size:.85rem;">
      <tr style="color:var(--ink-mute);"><th style="text-align:left; padding:4px 8px;">番号の特徴</th><th style="text-align:right; padding:4px 8px;">該当率</th><th style="text-align:left; padding:4px 8px;">1.00との差</th>
      <th style="text-align:right; padding:4px 8px;">相対配当</th><th style="text-align:right; padding:4px 8px;">推定還元率</th><th></th></tr>
      {"".join(trs)}
    </table>
    </div>
    <p style="margin:10px 0 0; font-size:.82rem; color:var(--ink-dim);">
      緑=不人気（当たれば高配当）、赤=人気（当たっても安い）。{res["m"]}件を検定（有意水準 0.05/{res["m"]}≒{res["threshold"]:.4f}）。特徴は互いに重なります（誕生日型は1・2・3を含みやすい等）。
    </p>
    <h3 style="margin:18px 0 6px; font-size:.95rem;">前向き検証（過去で選び、未来で測る）</h3>
    <p style="margin:0 0 8px; font-size:.82rem; color:var(--ink-dim);">
      前半{o["train_n"]}回だけで「不人気な番号」を予測 → 後半{o["test_n"]}回の実際の相対配当を測定。個別番号の人気も前半と後半で相関（r={sp["r"]:+.2f}, 番号{sp["k"]}個）し、偶然ではなく安定した構造です。
    </p>
    <div style="overflow-x:auto;">
    <table style="width:100%; border-collapse:collapse; font-size:.85rem;">
      <tr style="color:var(--ink-mute);"><th style="text-align:left; padding:4px 8px;">選び方</th><th style="text-align:right; padding:4px 8px;">後半の相対配当</th><th style="text-align:right; padding:4px 8px;">推定還元率</th><th style="text-align:right; padding:4px 8px;">当たり標本</th></tr>
      {otrs}
      <tr style="border-top:1px solid var(--rule);"><td style="padding:5px 8px; color:var(--ink-dim);">参考: 人気と予測した100番号</td><td></td><td style="padding:5px 8px; text-align:right; color:var(--ink-dim);">{o["popular_ret"]:.1f}%</td><td></td></tr>
    </table>
    </div>
    <div style="margin-top:14px; padding:10px; background:color-mix(in srgb, var(--ink-mute) 10%, transparent); border-radius:4px; font-size:.85rem; color:var(--ink-dim);">
      これは「当たりやすくなる」話ではなく、「当たったときの額が増える」話です。人気を避けても推定還元率は約{o["rows"][1]["ret"]:.0f}%で、100%には届きません（損失が減るだけ）。
      還元率は選んだ番号を均等に買い続けた場合の平均で、1回ごとの結果は大きくぶれます。
    </div>
  </div>
</section>"""


def popularity_products_html(conn) -> str:
    """商品別（ストレート・ボックス・ミニ）の人気度と、実際に買った場合の還元率（前向き検証）。"""
    from popularity_products import run
    res = run(conn)
    badge = {0: ("範囲内", "var(--ink-dim)"), 1: ("補正前のみ", "var(--accent)"), 2: ("有意", "var(--area-2)")}
    td = 'style="padding:5px 8px; text-align:right; font-variant-numeric:tabular-nums;"'
    sum_rows = []
    for pr in res["products"]:
        fw = pr["forward"]
        cells = "".join(
            f'<td {td}>{r["ret"]:.1f}%<span style="color:var(--ink-mute);">±{r["se"]:.1f}</span> '
            f'<span style="color:var(--ink-dim); font-size:.78rem;">(p={r["p"]:.3f})</span></td>' for r in fw["rows"]
        )
        sum_rows.append(
            f'<tr style="border-top:1px solid var(--rule);"><td style="padding:5px 8px; font-weight:600;">{pr["label"]}</td>'
            f'<td {td}>{fw["base"]:.1f}%</td>{cells}<td {td}>{fw["popular_ret"]:.1f}%</td></tr>'
        )
    details = []
    for pr in res["products"]:
        if pr["key"] == "straight":
            continue
        trs = []
        for f in sorted(pr["features"], key=lambda x: -abs(x["mean"] - 1)):
            label, color = badge[f["level"]]
            ret = "-" if f["ret"] is None else f'{f["ret"]:.1f}%'
            trs.append(
                f'<tr style="border-top:1px solid var(--rule);"><td style="padding:4px 8px;">{f["name"]}</td>'
                f'<td {td}>{f["share"]:.1f}%</td><td {td}>{f["mean"]:.3f}</td><td {td}>{ret}</td>'
                f'<td style="padding:4px 8px; font-weight:600; color:{color};">{label}</td></tr>'
            )
        sp = pr["split"]
        details.append(
            f'<details style="border-top:1px solid var(--rule); padding:8px 0;"><summary style="cursor:pointer; font-weight:600;">'
            f'{pr["label"]}の特徴別（{pr["n"]}回・{len(pr["features"])}件を検定・有意水準 p&lt;{pr["threshold"]:.4f}）</summary>'
            f'<p style="margin:6px 0; font-size:.82rem; color:var(--ink-dim);">個別番号の人気の前半/後半相関 r={sp["r"]:+.2f}（{sp["k"]}個）。相対配当＝当たったときの当せん金（型ごと・時期補正済み、平均=1.00）</p>'
            f'<table style="width:100%; border-collapse:collapse; font-size:.82rem;">'
            f'<tr style="color:var(--ink-mute);"><th style="text-align:left; padding:3px 8px;">特徴</th><th style="text-align:right; padding:3px 8px;">該当率</th>'
            f'<th style="text-align:right; padding:3px 8px;">相対配当</th><th style="text-align:right; padding:3px 8px;">推定還元率</th><th></th></tr>'
            f'{"".join(trs)}</table></details>'
        )
    fw0 = res["products"][0]["forward"]
    return f"""<section class="section">
  <div class="section-head">
    <div>
      <h2>商品別の人気度（ストレート・ボックス・ミニ）</h2>
      <p>どの商品でも「買う人の偏り」は同じ形で現れるか。実際に買い続けた場合の還元率で前向き検証</p>
    </div>
  </div>
  <div class="section-body">
    <p style="margin:0 0 8px; font-size:.88rem;">
      前半60%（約{fw0["train_n"]}回）で「不人気な番号」を予測し、後半（約{fw0["test_n"]}回）で
      <b>選んだ番号を毎回すべて買い続けた場合の実際の還元率</b>を直接計算（仮定なし）。差の検定は同じ回どうしを対にして行っています。
    </p>
    <div style="overflow-x:auto;">
    <table style="width:100%; border-collapse:collapse; font-size:.85rem;">
      <tr style="color:var(--ink-mute);"><th style="text-align:left; padding:4px 8px;">商品</th><th style="text-align:right; padding:4px 8px;">全番号を買う</th>
      <th style="text-align:right; padding:4px 8px;">不人気上位10%</th><th style="text-align:right; padding:4px 8px;">上位20%</th><th style="text-align:right; padding:4px 8px;">上位50%</th>
      <th style="text-align:right; padding:4px 8px;">人気10%（逆）</th></tr>
      {"".join(sum_rows)}
    </table>
    </div>
    <p style="margin:10px 0 12px; font-size:.82rem; color:var(--ink-dim);">
      ±は標準誤差。標本が少ないほど選んだ番号の結果は運で大きくぶれます（上位10%は±3〜4ポイント）。9件を同時に検定しているため、p値は厳しめ（0.05/9≒0.0056）に見てください。
    </p>
    {"".join(details)}
    <div style="margin-top:14px; padding:10px; background:color-mix(in srgb, var(--ink-mute) 10%, transparent); border-radius:4px; font-size:.85rem; color:var(--ink-dim);">
      ストレート・ボックス・ミニのどれでも、人気の偏りは同じ向き（誕生日型・1/2/3を含む・ぞろ目は人気、0を含む・合計値が大きいは不人気）で出ます。
      不人気な番号を選ぶと還元率は数ポイント上がりますが、100%には届きません。当たる確率そのものは変わりません。
    </div>
  </div>
</section>"""


def gap_interval_html(conn, res=None) -> str:
    """当せん間隔の分布・現在の強弱・候補番号・ウォークフォワード検証セクション。"""
    if res is None:
        from gap_interval import run
        res = run(conn)
    d, cur = res["dist"], res["current"]
    mx = max(max(d["obs"]), max(d["exp"])) or 1
    dist_rows = "".join(
        f'<tr><td style="padding:3px 8px; white-space:nowrap;">{l}回</td>'
        f'<td style="padding:3px 8px; width:50%;"><div style="height:8px; width:{o / mx * 100:.1f}%; background:var(--accent); border-radius:2px;"></div>'
        f'<div style="height:4px; margin-top:2px; width:{e / mx * 100:.1f}%; background:var(--ink-mute); border-radius:2px;"></div></td>'
        f'<td style="padding:3px 8px; text-align:right; font-variant-numeric:tabular-nums;">{int(o)}</td>'
        f'<td style="padding:3px 8px; text-align:right; color:var(--ink-dim); font-variant-numeric:tabular-nums;">{e:.0f}</td></tr>'
        for l, o, e in zip(d["labels"], d["obs"], d["exp"])
    )
    zmax = max(abs(z) for z in cur["zs"]) or 1
    zrows = ""
    for i, (l, z) in enumerate(zip(d["labels"], cur["zs"])):
        tag = " ◀強い" if l == cur["strong"]["label"] else (" ◀弱い" if l == cur["weak"]["label"] else "")
        color = "var(--area-3)" if z >= 0 else "var(--area-2)"
        zrows += (
            f'<tr><td style="padding:2px 8px; white-space:nowrap;">{l}回</td>'
            f'<td style="padding:2px 8px; width:50%;"><div style="height:7px; width:{abs(z) / zmax * 100:.1f}%; background:{color}; border-radius:2px;"></div></td>'
            f'<td style="padding:2px 8px; text-align:right; font-variant-numeric:tabular-nums;">{z:+.2f}</td>'
            f'<td style="padding:2px 8px; font-weight:600;">{tag}</td></tr>'
        )

    def chips(items, limit=40):
        shown = "".join(
            f'<span style="display:inline-block; margin:2px 4px 2px 0; padding:2px 8px; border:1px solid var(--rule); border-radius:6px; '
            f'font-family:\'IBM Plex Mono\',monospace; font-size:.8rem;">{k}<span style="color:var(--ink-mute); font-size:.7rem;"> {e}回</span></span>'
            for k, e in items[:limit]
        )
        more = f'<span style="color:var(--ink-dim); font-size:.8rem;">…ほか{len(items) - limit}個</span>' if len(items) > limit else ""
        return shown + more

    trs = []
    badge = {0: ("範囲内", "var(--ink-dim)"), 1: ("補正前のみ", "var(--accent)"), 2: ("有意", "var(--area-2)")}
    for t in res["tests"]:
        label, color = badge[t["level"]]
        w = f'直近{t["W"]}回' if t["W"] else "-"
        trs.append(
            f'<tr style="border-top:1px solid var(--rule);"><td style="padding:5px 8px;">{t["name"]}</td>'
            f'<td style="padding:5px 8px; color:var(--ink-dim);">{w}</td>'
            f'<td style="padding:5px 8px; text-align:right; font-variant-numeric:tabular-nums;">{t["hits"]}</td>'
            f'<td style="padding:5px 8px; text-align:right; color:var(--ink-dim); font-variant-numeric:tabular-nums;">{t["exp"]:.1f}</td>'
            f'<td style="padding:5px 8px; text-align:right; font-variant-numeric:tabular-nums;">p={t["p"]:.3f}</td>'
            f'<td style="padding:5px 8px; font-weight:600; color:{color};">{label}</td></tr>'
        )
    return f"""<section class="section">
  <div class="section-head">
    <div>
      <h2>当せん間隔の分布と現在の強弱</h2>
      <p>同じストレート番号が再び当せんするまでの回数の分布。今どの間隔が強い／弱いか、その近くの番号は何か（第{cur["latest_draw_no"]}回時点）</p>
    </div>
  </div>
  <div class="section-body">
    <h3 style="margin:0 0 6px; font-size:.95rem;">全期間の間隔分布（{d["total"]}件）vs 理論</h3>
    <p style="margin:0 0 6px; font-size:.82rem; color:var(--ink-dim);">上段=実績 / 下段=理論（有限期間を補正した幾何分布）。χ²={d["chi2"]:.1f}（df={d["df"]}）、p={d["p"]:.2f} → 理論と整合</p>
    <div style="overflow-x:auto;"><table style="width:100%; border-collapse:collapse; font-size:.82rem;">{dist_rows}</table></div>

    <h3 style="margin:18px 0 6px; font-size:.95rem;">現在の強弱（直近{cur["W"]}回に終わった間隔・理論との差のz値）</h3>
    <p style="margin:0 0 6px; font-size:.82rem; color:var(--ink-dim);">緑=理論より多い（強い）、赤=少ない（弱い）。|z|が2未満なら偶然の範囲です。</p>
    <div style="overflow-x:auto;"><table style="width:100%; border-collapse:collapse; font-size:.82rem;">{zrows}</table></div>
    <p style="margin:12px 0 4px; font-size:.88rem;"><b>強い区間（{cur["strong"]["label"]}回, z={cur["strong"]["z"]:+.2f}）に入る番号 {len(cur["strong"]["cands"])}個</b>（経過回数の多い順）</p>
    <div>{chips(cur["strong"]["cands"])}</div>
    <p style="margin:12px 0 4px; font-size:.88rem;"><b>弱い区間（{cur["weak"]["label"]}回, z={cur["weak"]["z"]:+.2f}）に入る番号 {len(cur["weak"]["cands"])}個</b></p>
    <div>{chips(cur["weak"]["cands"])}</div>

    <h3 style="margin:18px 0 6px; font-size:.95rem;">過去で選び、未来で測る（次回当せんが候補に入った回数）</h3>
    <p style="margin:0 0 6px; font-size:.82rem; color:var(--ink-dim);">各時点で候補を選び、次回の当せん番号が入った回数を理論値（Σ 候補数÷1000）と比較。{len(res["tests"])}件を検定（有意水準 0.05/{len(res["tests"])}≒{res["threshold"]:.4f}）。</p>
    <div style="overflow-x:auto;"><table style="width:100%; border-collapse:collapse; font-size:.85rem;">
      <tr style="color:var(--ink-mute);"><th style="text-align:left; padding:4px 8px;">選び方</th><th style="text-align:left; padding:4px 8px;">窓</th>
      <th style="text-align:right; padding:4px 8px;">的中</th><th style="text-align:right; padding:4px 8px;">理論</th><th></th><th></th></tr>
      {"".join(trs)}
    </table></div>
    <div style="margin-top:14px; padding:10px; background:color-mix(in srgb, var(--ink-mute) 10%, transparent); border-radius:4px; font-size:.85rem; color:var(--ink-dim);">
      同じ番号の再当せんは、前回から何回経っても確率が変わりません（無記憶）。そのため強弱は窓ごとに必ず現れますが次回を予測せず、
      検証でも的中は理論値と区別できません。候補番号を選んでも、当たる確率はどの番号も 1/1000 のままです。
    </div>
  </div>
</section>"""


def popularity_database_html(conn) -> str:
    """人気度データベースセクションを生成"""
    try:
        # 全期間、直近30/50/100回の統計を取得
        periods = ["全期間", "直近100回", "直近50回", "直近30回"]

        stats = {}
        for period in periods:
            rows = conn.execute(
                "SELECT category, percentage, count, total FROM popularity_stats WHERE metric_name = ? ORDER BY CASE WHEN category='不人気' THEN 0 WHEN category='普通' THEN 1 ELSE 2 END",
                (period,)
            ).fetchall()
            stats[period] = {cat: (pct, count, total) for cat, pct, count, total in rows}

        # テーブル行を生成
        table_rows = []
        for category in ["不人気", "普通", "人気"]:
            cells = [f'<td style="font-weight:500;">{category}</td>']
            for period in periods:
                if category in stats[period]:
                    pct, count, total = stats[period][category]
                    cells.append(f'<td>{pct:.1f}% ({count}/{total})</td>')
                else:
                    cells.append('<td>-</td>')
            table_rows.append(f'<tr>{"".join(cells)}</tr>')

        table_html = "\n".join(table_rows)

        return f"""<section class="section">
  <div class="section-head">
    <div>
      <h2>人気度データベース</h2>
      <p>配当金額に基づいた人気度分類（不人気=高配当、普通=中程度、人気=低配当）の出現割合</p>
    </div>
  </div>
  <div class="section-body">
    <table style="width:100%; border-collapse:collapse; font-size:.9rem;">
      <thead>
        <tr style="border-bottom:2px solid var(--rule);">
          <th style="text-align:left; padding:10px; font-weight:600;">カテゴリ</th>
          <th style="text-align:center; padding:10px;">全期間</th>
          <th style="text-align:center; padding:10px;">直近100回</th>
          <th style="text-align:center; padding:10px;">直近50回</th>
          <th style="text-align:center; padding:10px;">直近30回</th>
        </tr>
      </thead>
      <tbody style="border-bottom:1px solid var(--rule);">
        {table_html}
      </tbody>
    </table>
  </div>
</section>"""
    except Exception as e:
        return ""


def main():
    conn = connect()
    total, min_date, max_date = conn.execute(
        "SELECT COUNT(*), MIN(draw_date), MAX(draw_date) FROM draws"
    ).fetchone()
    latest_draw_no = conn.execute("SELECT MAX(draw_no) FROM draws").fetchone()[0]

    recent = conn.execute(
        """SELECT vng.draw_no, vng.draw_date, vng.number, vng.prev_draw_no, vng.prev_draw_date, vng.gap, d.straight_amount
           FROM v_number_gaps vng
           LEFT JOIN draws d ON vng.draw_no = d.draw_no
           ORDER BY vng.draw_no DESC LIMIT ?""",
        (RECENT_N,),
    ).fetchall()

    candidates, excluded, _latest = get_candidates(conn, "straight", min_count=MIN_COUNT)
    digit_candidates, digit_excluded, _latest_digit = get_candidates(conn, "digit", min_count=MIN_COUNT)

    appeared = {r[0] for r in conn.execute("SELECT DISTINCT number FROM draws").fetchall()}
    zero_win_numbers = sorted(f"{i:03d}" for i in range(1000) if f"{i:03d}" not in appeared)
    one_win_rows = conn.execute(
        "SELECT number, last_win_draw_no, last_win_date FROM v_number_stats "
        "WHERE win_count = 1 ORDER BY number"
    ).fetchall()

    all_draws = conn.execute(
        "SELECT draw_no, draw_date, number FROM draws ORDER BY draw_no DESC"
    ).fetchall()

    pickup_matched, _pickup_digit_set = get_pickup_candidates(conn, min_count=MIN_COUNT, top=10)
    pickup_high_yield, _ = get_pickup_candidates_high_yield(conn, min_count=MIN_COUNT, top=10)
    high_yield_set = {e["key"] for e in pickup_high_yield}  # 高額狙い候補のセット

    # エリア分析（複数期間）
    area_stats_by_periods = get_area_stats_by_periods(conn)

    # 各期間のエリアフィルタ適用版ピックアップ候補を事前計算
    pickup_filtered_by_window = {}
    pickup_filtered_by_window["none"] = pickup_matched  # フィルタなし
    for window in [30, 50, 100]:
        recommended_area_window, _ = get_recommended_area(conn, window)
        pickup_filtered_by_window[str(window)] = (
            filter_candidates_by_area(pickup_matched, recommended_area_window)
            if recommended_area_window and recommended_area_window != "0"
            else pickup_matched
        )

    save_pickup(conn, pickup_matched, latest_draw_no)

    pickup_rows = conn.execute(
        """SELECT based_on_draw_no, target_draw_no, rank, picked_number, picked_box_key,
                  win_count, avg_interval, draws_elapsed,
                  target_draw_date, actual_number, actual_box_key, straight_hit, box_hit
           FROM v_pickup_results
           ORDER BY based_on_draw_no DESC, rank ASC"""
    ).fetchall()

    today_ja = format_date_ja(date.today().isoformat())

    chips = "\n".join(
        chip_html(
            r[0], r[1], r[2], r[3], r[4], r[5],
            straight_amount=r[6],
            popularity=get_number_popularity(conn, r[2])
        )
        for r in recent
    )
    # gap_summary には最初の6要素だけを渡す（straight_amount は不要）
    recent_for_gap = [r[:6] for r in recent]
    gap_summary = gap_summary_html(recent_for_gap)

    candidate_keys = {e["key"] for e in candidates}
    all_entries = candidates + excluded
    elapsed_list = [e["draws_elapsed"] for e in all_entries]
    max_elapsed = max(elapsed_list) if elapsed_list else 1

    def build_rows(entries):
        visible, extra = [], []
        for rank, e in enumerate(entries, start=1):
            html = row_html(rank, e["key"], e["win_count"], e["last_win_draw_no"], e["last_win_date"],
                             e["draws_elapsed"], max_elapsed, e["avg_interval"], e["key"] in candidate_keys)
            (visible if rank <= TOP_VISIBLE else extra).append(html)
        return visible, extra

    top_sorted = sorted(all_entries, key=lambda e: (-e["win_count"], e["last_win_draw_no"]))[:TOP_EXPANDED]
    bottom_sorted = sorted(all_entries, key=lambda e: (e["win_count"], e["last_win_draw_no"]))[:TOP_EXPANDED]
    top_visible_rows, top_extra_rows = build_rows(top_sorted)
    bottom_visible_rows, bottom_extra_rows = build_rows(bottom_sorted)
    no_data_section = no_data_section_html(zero_win_numbers, one_win_rows)

    digit_candidate_keys = {e["key"] for e in digit_candidates}
    digit_entries = sorted(digit_candidates + digit_excluded, key=lambda e: -e["draws_elapsed"])
    digit_max_elapsed = max((e["draws_elapsed"] for e in digit_entries), default=1)
    digit_rows = "\n".join(
        row_html(rank, e["key"], e["win_count"], e["last_win_draw_no"], e["last_win_date"],
                 e["draws_elapsed"], digit_max_elapsed, e["avg_interval"],
                 e["key"] in digit_candidate_keys, verb="出現")
        for rank, e in enumerate(digit_entries, start=1)
    )

    history_rows = "\n".join(history_row_html(*r) for r in all_draws)

    pickup_groups = group_pickup_rows(pickup_rows)
    today_pickup_group = pickup_groups[0] if pickup_groups else None

    # エリアフィルタ版のテーブルを複数生成
    pickup_area_versions = {}
    if today_pickup_group:
        # フィルタなし版
        pickup_area_versions["none"] = today_pickup_table_html(today_pickup_group, max_date, high_yield_set, conn)

        # エリアフィルタ版（30/50/100）
        for window in [30, 50, 100]:
            recommended_area_window, _ = get_recommended_area(conn, window)
            area_filtered = filter_candidates_by_area(pickup_matched, recommended_area_window)

            if area_filtered:
                # フィルタ後の picks に対応する行を構築
                filtered_group = {**today_pickup_group}
                filtered_group["picks"] = [p for p in today_pickup_group["picks"]
                                          if any(p[3] == c["key"] for c in area_filtered)]
                if filtered_group["picks"]:
                    pickup_area_versions[str(window)] = today_pickup_table_html(filtered_group, max_date, high_yield_set, conn)
                else:
                    pickup_area_versions[str(window)] = f"<p>直近{window}回の推奨エリアに候補がありません</p>"
            else:
                pickup_area_versions[str(window)] = f"<p>直近{window}回の推奨エリアに候補がありません</p>"

    # 当せん間隔フィルタ版（強い区間／弱い区間）
    try:
        from gap_interval import run as gap_run
        gap_res = gap_run(conn)
        gap_pickup = gap_filtered_pickup_html(gap_res)
    except Exception as e:  # noqa: BLE001
        print(f"[警告] 当せん間隔の分析に失敗: {type(e).__name__}: {e}", file=sys.stderr)
        gap_res, gap_pickup = None, {}
    gap_blocks = "".join(
        f'<div id="gapblk-{k}-{a}" style="display:{"block" if (k, a) == ("strong", "all") else "none"};">{h}</div>'
        for (k, a), h in gap_pickup.items()
    ) or "<p>今回の更新では生成できませんでした。次回の更新で再試行されます。</p>"

    # デフォルト表示（フィルタなし）
    if today_pickup_group:
        today_pickup_card = pickup_area_versions.get("none", "<p>ピックアップ対象がありません</p>")
    else:
        today_pickup_card = "<p>ピックアップ対象がありません</p>"
        pickup_area_versions = {}

    # 高額狙いモード用
    if pickup_high_yield:
        # セット購入のグルーピング
        from db_common import box_key_of
        by_box_high = {}
        for e in pickup_high_yield:
            bk = box_key_of(e["key"])
            by_box_high.setdefault(bk, []).append(e["key"])

        # セット購入のまとめ買いヒント
        cover_groups_high = {bk: ns for bk, ns in by_box_high.items() if len(ns) > 1}
        if cover_groups_high:
            lines_high = "".join(
                f'<li><b class="buy-number">{numbers[0]}</b>をセットで買えば'
                f'{"・".join(numbers[1:])}もまとめてカバー（組み合わせ: {box_key}）</li>'
                for box_key, numbers in cover_groups_high.items()
            )
            saved_high = sum(len(ns) - 1 for ns in cover_groups_high.values())
            hint_high = f"""<div class="misc-row" style="margin-bottom:14px">
  <b>セット購入のまとめ買いヒント</b>：並び順違いで同じ3桁の組み合わせを持つ候補があります。
  セットはストレート一致・ボックス一致の両方を1枚でカバーするため、どちらか一方だけ買えば十分です。
  <ul style="margin:6px 0 0; padding-left:1.4em">{lines_high}</ul>
  実質的な購入数は{len(pickup_high_yield)}個→{len(by_box_high)}個に減らせます（{saved_high}個分の重複を節約）。
</div>"""
        else:
            hint_high = ""

        next_date = next_business_day(date.fromisoformat(max_date))
        header_high = (f'<div class="misc-row" style="margin-bottom:10px">'
                       f'<b>第{latest_draw_no + 1}回</b>の予想'
                       f'（次回開催日: {format_date_ja(next_date.isoformat())}・月〜金開催のため予定、'
                       f'第{latest_draw_no}回時点のデータで算出）'
                       f'</div>')

        high_yield_html_rows = "\n".join(
            f'<tr><td class="hl-id">{rank}</td><td class="hl-num">{e["key"]}</td><td class="hl-count">{e["win_count"]}回<br/><span style="font-size:.8rem; color:var(--ink-mute);">{get_number_popularity(conn, e["key"])}</span></td></tr>'
            for rank, e in enumerate(pickup_high_yield, start=1)
        )
        today_pickup_card_high_yield = (
            f"<p style='font-size:.85rem; color:var(--ink-dim); margin-bottom:12px;'>"
            f"人気数字（ぞろ目・連番・8含む等）を除外した候補。配当が高くなる可能性あり。</p>"
            f"{header_high}{hint_high}"
            f"<table style='width:100%; border-collapse:collapse;'>"
            f"<thead><tr style='border-bottom:1px solid var(--rule);'><th style='text-align:left; padding:8px; font-size:.85rem;'>順位</th>"
            f"<th style='text-align:left; padding:8px; font-size:.85rem;'>数字</th><th style='text-align:left; padding:8px; font-size:.85rem;'>当選</th></tr></thead>"
            f"<tbody>{high_yield_html_rows}</tbody></table>"
        )
    else:
        today_pickup_card_high_yield = "<p>高額狙いの候補がありません</p>"

    # 傾向サマリーを生成
    trend_summary = popularity_trend_summary_html(conn)

    # エリア分析セクションを生成
    area_section = area_analysis_html(area_stats_by_periods)
    area_heatmap_section = area_heatmap_html(conn, window=50)
    area_streak_stats = get_area_streak_stats(conn)
    area_streak_section = area_streak_html(area_streak_stats)

    # 人気度データベースセクションを生成
    popularity_db_section = popularity_database_html(conn)
    theory_section = safe_section("手法別 理論値 vs 実績", theory_vs_actual_html, conn)
    walk_forward_section = safe_section("一時的な偏りは続くか（ウォークフォワード検証）", walk_forward_html, conn)
    popularity_ev_section = safe_section("人気度と期待値（買う人の偏り）", popularity_ev_html, conn)
    popularity_products_section = safe_section("商品別の人気度（ストレート・ボックス・ミニ）", popularity_products_html, conn)
    gap_interval_section = (safe_section("当せん間隔の分布と現在の強弱", gap_interval_html, conn, gap_res) if gap_res
                            else safe_section("当せん間隔の分布と現在の強弱", lambda: (_ for _ in ()).throw(RuntimeError("分析結果なし"))))

    pickup_summary = pickup_summary_html(pickup_groups) + pickup_offset_html(conn)
    pickup_history_visible = [pickup_card_html(g) for g in pickup_groups[1:1 + PICKUP_VISIBLE]]
    pickup_history_extra = [pickup_card_html(g) for g in pickup_groups[1 + PICKUP_VISIBLE:1 + PICKUP_EXPANDED]]

    body = f"""{STYLE}
{HEAD_LINK}
<div class="page">
  <header class="masthead">
    <div class="mark">N3</div>
    <div class="masthead-text">
      <h1>当選台帳</h1>
      <p>ナンバーズ3 ストレート・セット購入向けトラッカー</p>
    </div>
    <div class="stamp">
      <span class="stamp-label">最新回号</span>
      <span class="stamp-value">第{latest_draw_no}回</span>
      <span class="stamp-date">{format_date_ja(max_date)}</span>
    </div>
  </header>

  <div class="meta-row">
    <div class="meta-item"><span class="meta-k">総抽せん回数</span><span class="meta-v">{total}回</span></div>
    <div class="meta-item"><span class="meta-k">収録期間</span><span class="meta-v" style="font-size:.85rem">{format_date_ja(min_date)} 〜 {format_date_ja(max_date)}</span></div>
    <div class="meta-item"><span class="meta-k">更新日</span><span class="meta-v">{today_ja}</span></div>
  </div>

  {area_section}

  {area_heatmap_section}

  {area_streak_section}

  {theory_section}

  {walk_forward_section}

  {popularity_ev_section}

  {popularity_products_section}

  {gap_interval_section}

  {popularity_db_section}

  <section class="section">
    <div class="section-head">
      <div>
        <h2>ピックアップ数字</h2>
        <p>「ストレート当選傾向」の候補（平均出現間隔以上経過した数字）</p>
      </div>
      <div style="display:flex; gap:8px;">
        <button class="mode-btn is-active" onclick="switchPickupMode('normal')" style="font-size:.9rem; padding:6px 12px;">通常モード<br/>（的中率重視）</button>
        <button class="mode-btn" onclick="switchPickupMode('high_yield')" style="font-size:.9rem; padding:6px 12px;">高額狙い<br/>（配当重視）</button>
      </div>
    </div>
    {trend_summary}

    <!-- 通常モード -->
    <div class="section-body" id="pickup-normal">
      <!-- エリアフィルタタブ -->
      <div style="display:flex; gap:6px; margin-bottom:12px; border-bottom:1px solid var(--rule); padding-bottom:8px;">
        <button class="area-filter-btn is-active" onclick="switchAreaFilter('none')">フィルタなし</button>
        <button class="area-filter-btn" onclick="switchAreaFilter('30')">直近30回推奨</button>
        <button class="area-filter-btn" onclick="switchAreaFilter('50')">直近50回推奨</button>
        <button class="area-filter-btn" onclick="switchAreaFilter('100')">直近100回推奨</button>
      </div>

      <!-- 各フィルタ版のコンテンツ -->
      <div id="area-filter-none" style="display:block;">{today_pickup_card}</div>
      <div id="area-filter-30" style="display:none;">{pickup_area_versions.get("30", "<p>直近30回の推奨エリアに候補がありません</p>")}</div>
      <div id="area-filter-50" style="display:none;">{pickup_area_versions.get("50", "<p>直近50回の推奨エリアに候補がありません</p>")}</div>
      <div id="area-filter-100" style="display:none;">{pickup_area_versions.get("100", "<p>直近100回の推奨エリアに候補がありません</p>")}</div>
    </div>

    <!-- 高額狙いモード -->
    <div class="section-body" id="pickup-high-yield" style="display:none;">
      {today_pickup_card_high_yield}
    </div>
  </section>

  <script>
    function switchPickupMode(mode) {{
      document.getElementById('pickup-normal').style.display = mode === 'normal' ? 'block' : 'none';
      document.getElementById('pickup-high-yield').style.display = mode === 'high_yield' ? 'block' : 'none';
      document.querySelectorAll('.mode-btn').forEach(btn => btn.classList.remove('is-active'));
      event.target.closest('.mode-btn').classList.add('is-active');
    }}

    var gapState = {{kind: 'strong', area: 'all'}};
    function applyGapElFilter() {{
      var minV = parseInt(document.getElementById('gap-el-min').value, 10);
      var maxV = parseInt(document.getElementById('gap-el-max').value, 10);
      var active = !isNaN(minV) || !isNaN(maxV);
      document.querySelectorAll('[id^="gapblk-"]').forEach(function(blk) {{
        var cells = blk.querySelectorAll('.gap-cell'), shown = 0;
        cells.forEach(function(c) {{
          var e = parseInt(c.dataset.el, 10);
          var ok = (isNaN(minV) || e >= minV) && (isNaN(maxV) || e <= maxV);
          c.style.display = ok ? '' : 'none';
          if (ok) shown++;
        }});
        var lbl = blk.querySelector('.gap-shown');
        if (lbl) lbl.textContent = active ? '→ 経過回数フィルタ後 ' + shown + '個' : '';
      }});
    }}
    function resetGapElFilter() {{
      document.getElementById('gap-el-min').value = '';
      document.getElementById('gap-el-max').value = '';
      applyGapElFilter();
    }}
    function setGap(which, value, btn) {{
      gapState[which] = value;
      document.querySelectorAll('[id^="gapblk-"]').forEach(el => el.style.display = 'none');
      document.getElementById('gapblk-' + gapState.kind + '-' + gapState.area).style.display = 'block';
      document.querySelectorAll(which === 'kind' ? '.gap-kind-btn' : '.gap-area-btn').forEach(b => b.classList.remove('is-active'));
      btn.classList.add('is-active');
    }}

    function switchAreaFilter(window_type) {{
      document.querySelectorAll('[id^="area-filter-"]').forEach(el => el.style.display = 'none');
      document.getElementById('area-filter-' + window_type).style.display = 'block';
      document.querySelectorAll('.area-filter-btn').forEach(btn => btn.classList.remove('is-active'));
      event.target.classList.add('is-active');
    }}
  </script>

  <section class="section">
    <div class="section-head">
      <div>
        <h2>ピックアップ数字（間隔フィルタ版）</h2>
        <p>最後の当せんからの経過回数が、現在の「強い／弱い間隔」の区間に入るストレート番号（全件・経過回数の多い順、第{latest_draw_no}回時点）</p>
      </div>
    </div>
    <div class="section-body" id="pickup-gap">
      <div style="display:flex; gap:6px; margin-bottom:8px; flex-wrap:wrap;">
        <button class="gap-kind-btn area-filter-btn is-active" onclick="setGap('kind','strong',this)">強い区間</button>
        <button class="gap-kind-btn area-filter-btn" onclick="setGap('kind','weak',this)">弱い区間</button>
      </div>
      <div style="display:flex; gap:6px; margin-bottom:12px; border-bottom:1px solid var(--rule); padding-bottom:8px; flex-wrap:wrap; align-items:center;">
        <span style="font-size:.8rem; color:var(--ink-dim);">エリア</span>
        <button class="gap-area-btn area-filter-btn is-active" onclick="setGap('area','all',this)">すべて</button>
        <button class="gap-area-btn area-filter-btn" onclick="setGap('area','1',this)"><span style="color:var(--area-1);">●</span> 000〜333</button>
        <button class="gap-area-btn area-filter-btn" onclick="setGap('area','2',this)"><span style="color:var(--area-2);">●</span> 334〜666</button>
        <button class="gap-area-btn area-filter-btn" onclick="setGap('area','3',this)"><span style="color:var(--area-3);">●</span> 667〜999</button>
      </div>
      <div style="display:flex; gap:6px; margin-bottom:12px; flex-wrap:wrap; align-items:center;">
        <span style="font-size:.8rem; color:var(--ink-dim);">経過回数で絞り込み</span>
        <input id="gap-el-min" type="number" min="0" placeholder="下限" oninput="applyGapElFilter()" style="width:80px; padding:4px 6px; border:1px solid var(--rule); border-radius:6px; background:var(--surface-2); color:var(--ink);">
        <span style="color:var(--ink-dim);">〜</span>
        <input id="gap-el-max" type="number" min="0" placeholder="上限" oninput="applyGapElFilter()" style="width:80px; padding:4px 6px; border:1px solid var(--rule); border-radius:6px; background:var(--surface-2); color:var(--ink);">
        <span style="font-size:.8rem; color:var(--ink-dim);">回</span>
        <button class="area-filter-btn" onclick="resetGapElFilter()">リセット</button>
      </div>
      {gap_blocks}
      <div style="margin-top:12px; padding:10px; background:color-mix(in srgb, var(--ink-mute) 10%, transparent); border-radius:4px; font-size:.85rem; color:var(--ink-dim);">
        次に当たると、その番号の再当せん間隔がこの区間になる番号の一覧です（通常ピックアップの条件は使っていません）。検証では、強い／弱い区間の近くの番号が次回当たりやすい証拠はありませんでした（的中は理論値と区別できず）。
        当たる確率は、どの番号も 1/1000 です。この版は履行履歴には記録されません。
      </div>
    </div>
  </section>

  <section class="section">
    <div class="section-head">
      <div>
        <h2>ピックアップ履行履歴</h2>
        <p>過去のピックアップと実際の当選数字の答え合わせ。対象回が未抽せんの場合は「結果待ち」</p>
      </div>
    </div>
    <div class="section-body">
      {pickup_summary}
      <div id="pickup-ledger">
{chr(10).join(pickup_history_visible) if pickup_history_visible else '<p>まだ履歴がありません</p>'}
        <div id="pickup-extra" class="is-hidden">
{chr(10).join(pickup_history_extra)}
        </div>
      </div>
    </div>
    <div class="btn-row">
      <button class="btn" onclick="toggleExtra('pickup-extra', this, 'もっと見る（上位{PICKUP_EXPANDED}件）', '閉じる')">もっと見る（上位{PICKUP_EXPANDED}件）</button>
    </div>
  </section>

  <section class="section">
    <div class="section-head">
      <div>
        <h2>直近{RECENT_N}回の当選数字</h2>
        <p>新しい回ほど左上・第{latest_draw_no}回から遡って{RECENT_N}回分</p>
      </div>
    </div>
    <div class="section-body">
      {gap_summary}
      <div class="strip">
{chips}
      </div>
    </div>
    <div class="btn-row">
      <button class="btn" onclick="toggleHistory(true)">すべての当選履歴を見る（全{total}回）</button>
    </div>
  </section>

  <section class="section">
    <div class="section-head">
      <div>
        <h2>ストレート当選傾向</h2>
        <p>並び順まで一致／「候補」=最終当選から平均間隔以上経過、「除外中」=まだ平均間隔未達（候補{len(candidates)}件・除外{len(excluded)}件）</p>
      </div>
      <div class="section-head-actions">
        <button class="btn mode-btn is-active" onclick="setStraightMode('desc-top', this)">降順（上位{TOP_EXPANDED}）</button>
        <button class="btn mode-btn" onclick="setStraightMode('asc-top', this)">昇順（上位{TOP_EXPANDED}）</button>
        <button class="btn mode-btn" onclick="setStraightMode('asc-bottom', this)">昇順（全件の下から）</button>
        <button class="btn" onclick="toggleExcluded(['straight-ledger-top','straight-ledger-bottom'], this, '除外中を隠す', '除外中を表示')">除外中を隠す</button>
      </div>
    </div>
    <div id="straight-ledger-top" class="ledger" data-asc="false">
{chr(10).join(top_visible_rows)}
      <div id="straight-extra-top" class="is-hidden">
{chr(10).join(top_extra_rows)}
      </div>
    </div>
    <div id="straight-ledger-bottom" class="ledger is-hidden" data-asc="true">
{chr(10).join(bottom_visible_rows)}
      <div id="straight-extra-bottom" class="is-hidden">
{chr(10).join(bottom_extra_rows)}
      </div>
    </div>
    <div id="straight-more-top-row" class="btn-row">
      <button class="btn" onclick="toggleExtra('straight-extra-top', this, '上位{TOP_EXPANDED}まで見る', '閉じる')">上位{TOP_EXPANDED}まで見る</button>
    </div>
    <div id="straight-more-bottom-row" class="btn-row is-hidden">
      <button class="btn" onclick="toggleExtra('straight-extra-bottom', this, '下位{TOP_EXPANDED}まで見る', '閉じる')">下位{TOP_EXPANDED}まで見る</button>
    </div>
  </section>

  {no_data_section}

  <footer class="note">
    <p>各回の抽せんは独立試行です。出現回数・経過回数・平均間隔・候補／除外の判定は過去{total}回の実績に生じた数字の偏り（サンプリング変動）の可視化であり、将来の当せんを予測するものではありません。ボックスは購入対象外のため非掲載（ストレート／セット購入向け）。</p>
  </footer>
</div>

<div id="history-overlay" class="overlay is-hidden">
  <div class="dialog">
    <div class="dialog-head">
      <h2>全当選履歴（第1回〜第{latest_draw_no}回・{total}回）</h2>
      <button class="btn" onclick="toggleHistory(false)">閉じる</button>
    </div>
    <div class="dialog-body">
      <table class="history">
        <thead><tr><th>回号</th><th>抽せん日</th><th>当選数字</th></tr></thead>
        <tbody>
{history_rows}
        </tbody>
      </table>
    </div>
  </div>
</div>
{SCRIPT}
"""

    conn.close()

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(body, encoding="utf-8")
    print(f"生成完了: {OUT_PATH}（{OUT_PATH.stat().st_size:,} bytes）")


if __name__ == "__main__":
    main()
