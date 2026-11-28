"""Compiles outputs/*.json into a sleek, minimalistic Apple/Linear-grade evidence viewer.

Follows clean-ui-design strictly:
- Pure white (#FFFFFF) canvas, alabaster (#F8FAFC) hover & callout strips, 1px solid #E2E8F0 borders
- Monochrome #0F172A primary actions & crisp scannable single-row timelines/tables
- Progressive disclosure: 12 rows shown initially + modal inspection on click
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT_DIR / "outputs"
VIEWER_DIR = ROOT_DIR / "viewer"
VIEWER_DIR.mkdir(parents=True, exist_ok=True)

# Pre-built Tailwind CSS, inlined so the viewer works with no internet (venue Wi-Fi).
# Rebuild after adding new utility classes to HTML_TEMPLATE:
#   npx tailwindcss@3.4.17 -i src/viewer_assets/tailwind.in.css --content ./src/build_viewer.py -o src/viewer_assets/tailwind.css --minify
TAILWIND_CSS_PATH = Path(__file__).resolve().parent / "viewer_assets" / "tailwind.css"

# Shared contract with analysis/ (format: docs/scorecard_format.md). Optional: viewer falls back to engine numbers.
SCORECARD_PATH = OUT_DIR / "scorecard.json"
LIVE_LIST_PREVIEW_ROWS = 8


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>SignalBefore — Pre-Tender Intelligence</title>
  <style>__TAILWIND_CSS__</style>
  <style>
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", Roboto, sans-serif;
      background-color: #FFFFFF;
      color: #0F172A;
      -webkit-font-smoothing: antialiased;
    }
    .tab-btn[aria-selected="true"] {
      color: #0F172A;
      font-weight: 600;
      border-bottom: 2px solid #0F172A;
    }
    .tab-btn[aria-selected="false"] {
      color: #64748B;
      border-bottom: 2px solid transparent;
    }
    .chip-btn[aria-pressed="true"] {
      background-color: #0F172A;
      color: #FFFFFF;
      border-color: #0F172A;
    }
    .chip-btn[aria-pressed="false"] {
      background-color: #FFFFFF;
      color: #475569;
      border-color: #E2E8F0;
    }
  </style>
</head>
<body class="min-h-screen bg-white text-[#0F172A]">
  <!-- Minimal Light Header -->
  <header class="bg-white border-b border-slate-200 sticky top-0 z-30">
    <div class="max-w-5xl mx-auto px-6 h-14 flex items-center justify-between gap-6">
      <div class="flex items-center gap-2.5 shrink-0">
        <span class="w-2 h-2 rounded-full bg-emerald-500"></span>
        <span class="text-sm font-bold tracking-tight text-[#0F172A]">SignalBefore</span>
      </div>
      <nav class="flex items-center gap-6 h-full overflow-x-auto" role="tablist">
        <button class="tab-btn h-full text-sm whitespace-nowrap transition-colors" role="tab" aria-selected="true" data-tab="story">Story</button>
        <button class="tab-btn h-full text-sm whitespace-nowrap transition-colors" role="tab" aria-selected="false" data-tab="watchlist">2027 Watchlist</button>
        <button class="tab-btn h-full text-sm whitespace-nowrap transition-colors" role="tab" aria-selected="false" data-tab="proof">Past Proof (X → Y)</button>
        <button class="tab-btn h-full text-sm whitespace-nowrap transition-colors" role="tab" aria-selected="false" data-tab="rules">Rules</button>
        <button class="tab-btn h-full text-sm whitespace-nowrap transition-colors" role="tab" aria-selected="false" data-tab="live">Live Scan &amp; Agent</button>
      </nav>
    </div>
  </header>

  <main class="max-w-5xl mx-auto px-6 py-8">
    <!-- Compact Hero + 4 Minimal Telemetry Tiles -->
    <section class="mb-8">
      <div class="flex items-center gap-2 mb-1">
        <h1 class="text-2xl font-bold tracking-tight text-[#0F172A]">Spot public purchases before the tender drops.</h1>
        <span id="draft-badge" class="hidden text-xs font-medium text-amber-700 bg-amber-50 border border-amber-200 rounded-md px-2 py-0.5 whitespace-nowrap">Draft numbers</span>
      </div>
      <p id="hero-sub" class="text-sm text-[#64748B] mb-5">Early signals across 8 public-sector streams, verified on dated historical cases.</p>
      <div id="stat-grid" class="grid grid-cols-2 md:grid-cols-4 gap-3"></div>
    </section>

    <!-- TAB 0: OPENING STORY (DEFAULT) -->
    <section id="panel-story" class="tab-panel space-y-6">
      <div id="story-card" class="border border-slate-200 rounded-2xl p-6 bg-white"></div>
      <div id="live-lists" class="space-y-6"></div>
    </section>

    <!-- TAB 1: 2027 WATCHLIST -->
    <section id="panel-watchlist" class="tab-panel hidden">
      <div class="flex flex-col md:flex-row md:items-center justify-between gap-3 mb-4">
        <div id="watch-chips" class="flex flex-wrap items-center gap-1.5"></div>
        <input id="watch-search" type="text" placeholder="Search buyer or signal" class="w-full md:w-56 bg-white border border-slate-200 rounded-lg px-3 py-1.5 text-sm text-[#0F172A] focus:outline-none focus:border-[#0F172A]" />
      </div>

      <div class="border border-slate-200 rounded-2xl overflow-hidden bg-white">
        <div class="hidden md:grid grid-cols-12 gap-4 px-5 py-2.5 bg-[#F8FAFC] border-b border-slate-200 text-xs font-medium text-[#64748B]">
          <div class="col-span-3">Buyer</div>
          <div class="col-span-5">Public Signal</div>
          <div class="col-span-2">Expected Buy</div>
          <div class="col-span-2 text-right">Window</div>
        </div>
        <div id="watch-rows" class="divide-y divide-slate-200"></div>
      </div>
      <div id="watch-more-wrap" class="mt-3 text-center"></div>
    </section>

    <!-- TAB 2: PAST PROOF (X -> Y) -->
    <section id="panel-proof" class="tab-panel hidden">
      <div id="proof-scorecard" class="space-y-4 mb-8"></div>
      <h2 class="text-base font-semibold tracking-tight text-[#0F172A] mb-3">Engine cases (hits only, not yet placebo-checked)</h2>
      <div class="flex flex-col md:flex-row md:items-center justify-between gap-3 mb-4">
        <div id="proof-chips" class="flex flex-wrap items-center gap-1.5"></div>
        <input id="proof-search" type="text" placeholder="Search buyer or tender" class="w-full md:w-56 bg-white border border-slate-200 rounded-lg px-3 py-1.5 text-sm text-[#0F172A] focus:outline-none focus:border-[#0F172A]" />
      </div>

      <div class="border border-slate-200 rounded-2xl overflow-hidden bg-white">
        <div class="hidden md:grid grid-cols-12 gap-4 px-5 py-2.5 bg-[#F8FAFC] border-b border-slate-200 text-xs font-medium text-[#64748B]">
          <div class="col-span-3">Buyer</div>
          <div class="col-span-4">Signal (Date X)</div>
          <div class="col-span-1 text-center">Lead</div>
          <div class="col-span-4">Tender (Date Y)</div>
        </div>
        <div id="proof-rows" class="divide-y divide-slate-200"></div>
      </div>
      <div id="proof-more-wrap" class="mt-3 text-center"></div>
    </section>

    <!-- TAB 3: EXPLICIT RULES -->
    <section id="panel-rules" class="tab-panel hidden">
      <div id="rules-tiers" class="space-y-6 mb-8"></div>
      <h2 id="engine-rules-title" class="text-base font-semibold tracking-tight text-[#0F172A] mb-3">Engine rules (lift vs buyer baseline)</h2>
      <div class="border border-slate-200 rounded-2xl overflow-hidden bg-white mb-6">
        <div class="hidden md:grid grid-cols-12 gap-4 px-5 py-2.5 bg-[#F8FAFC] border-b border-slate-200 text-xs font-medium text-[#64748B]">
          <div class="col-span-2">Rule</div>
          <div class="col-span-5">Public Stream → Tender Target</div>
          <div class="col-span-2 text-right">Hit Rate</div>
          <div class="col-span-1 text-right">Lift</div>
          <div class="col-span-2 text-right">Median Lead</div>
        </div>
        <div id="rules-rows" class="divide-y divide-slate-200"></div>
      </div>

      <div class="border border-slate-200 rounded-2xl overflow-hidden bg-white">
        <div class="px-5 py-3 bg-[#F8FAFC] border-b border-slate-200 flex items-center justify-between">
          <span class="text-xs font-semibold text-[#0F172A]">Discovered Cross-CPV Cascades (PB-01)</span>
          <span class="text-xs text-[#64748B]">Learned on ≤ 2024 data</span>
        </div>
        <div class="overflow-x-auto">
          <table class="w-full text-left border-collapse text-sm">
            <thead>
              <tr class="border-b border-slate-200 text-[#64748B] text-xs">
                <th class="py-2.5 px-5 font-medium">Upstream</th>
                <th class="py-2.5 pr-4 font-medium">Downstream</th>
                <th class="py-2.5 pr-4 font-medium">Mechanism</th>
                <th class="py-2.5 pr-4 font-medium text-right">Lift</th>
                <th class="py-2.5 px-5 font-medium text-right">Median Lag</th>
              </tr>
            </thead>
            <tbody id="cascade-tbody" class="divide-y divide-slate-200"></tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- TAB 4: LIVE SCAN & 24/7 MARITIME AGENT -->
    <section id="panel-live" class="tab-panel hidden space-y-6">
      <!-- Live TED Buyer Scan -->
      <div class="border border-slate-200 rounded-2xl p-6 bg-white">
        <div class="flex flex-col md:flex-row md:items-center justify-between gap-2 mb-4">
          <div>
            <h2 class="text-base font-semibold tracking-tight text-[#0F172A]">Live TED Buyer Scan</h2>
            <p class="text-xs text-[#64748B] mb-0">Query api.ted.europa.eu on the spot and execute SignalBefore rules live.</p>
          </div>
          <div class="flex flex-wrap gap-3 text-xs text-[#64748B]">
            <button type="button" class="scan-preset underline hover:text-[#0F172A]" data-q="Västra Götalandsregionen">VGR</button>
            <button type="button" class="scan-preset underline hover:text-[#0F172A]" data-q="Turun kaupunki">Turun kaupunki</button>
            <button type="button" class="scan-preset underline hover:text-[#0F172A]" data-q="Region Stockholm">Region Stockholm</button>
            <button type="button" class="scan-preset underline hover:text-[#0F172A]" data-q="Helsingin kaupunki">Helsinki</button>
            <button type="button" class="scan-preset underline hover:text-[#0F172A]" data-q="HUS">HUS</button>
            <button type="button" class="scan-preset underline hover:text-[#0F172A]" data-q="PagoPA">PagoPA</button>
          </div>
        </div>

        <form id="scan-form" class="flex gap-2.5 mb-3">
          <input id="scan-input" type="text" value="Turun kaupunki" placeholder="Enter European public buyer name" class="flex-1 bg-white border border-slate-200 rounded-lg px-3.5 py-2 text-sm text-[#0F172A] focus:outline-none focus:border-[#0F172A]" />
          <button type="submit" class="bg-[#0F172A] text-white hover:bg-black px-4 py-2 rounded-lg text-sm font-medium transition-colors whitespace-nowrap">Scan TED</button>
        </form>
        <div id="scan-status" class="text-xs text-[#64748B]"></div>
        <div id="scan-results" class="mt-4 divide-y divide-slate-200 border border-slate-200 rounded-xl overflow-hidden hidden"></div>
      </div>

      <!-- 24/7 Watchdog Agent on Maritime -->
      <div class="border border-slate-200 rounded-2xl p-6 bg-[#F8FAFC]">
        <div class="flex flex-col md:flex-row md:items-center justify-between gap-3 mb-4">
          <div>
            <div class="flex items-center gap-2">
              <span id="mar-dot" class="w-2 h-2 rounded-full bg-slate-400"></span>
              <h2 class="text-base font-semibold tracking-tight text-[#0F172A]">24/7 Supplier Watchdogs (Maritime)</h2>
              <span id="mar-state" class="text-xs text-[#64748B]">Checking…</span>
            </div>
            <p class="text-xs text-[#64748B] mt-0.5 mb-0">Isolated Agent Boxes keep state in /data, sleep when idle, and wake every 6h on cron.</p>
          </div>
          <div class="flex items-center gap-3">
            <button id="mar-key-toggle" type="button" class="text-xs text-[#64748B] underline hover:text-[#0F172A]">Set API key</button>
            <button id="mar-sweep-btn" type="button" class="bg-[#0F172A] text-white hover:bg-black px-3.5 py-1.5 rounded-lg text-xs font-medium transition-colors whitespace-nowrap">Sweep Live in VM</button>
          </div>
        </div>

        <div id="mar-personas" class="flex flex-wrap gap-1.5 mb-3">
          <button type="button" class="chip-btn border rounded-full px-3 py-1 text-xs transition-colors" aria-pressed="true" data-agent="watchdog-nordic-cloud">Nordic Cloud &amp; AI</button>
          <button type="button" class="chip-btn border rounded-full px-3 py-1 text-xs transition-colors" aria-pressed="false" data-agent="watchdog-medtech-lab">MedTech &amp; Lab</button>
          <button type="button" class="chip-btn border rounded-full px-3 py-1 text-xs transition-colors" aria-pressed="false" data-agent="watchdog-infra-energy">Infra &amp; Energy</button>
        </div>

        <form id="mar-key-form" class="hidden flex gap-2 mb-4">
          <input id="mar-key-input" type="password" placeholder="Enter MARITIME_API_KEY" class="flex-1 bg-white border border-slate-200 rounded-lg px-3 py-1.5 text-xs text-[#0F172A] focus:outline-none focus:border-[#0F172A]" />
          <button type="submit" class="bg-white text-[#0F172A] border border-slate-300 hover:bg-slate-50 px-3 py-1.5 rounded-lg text-xs font-medium">Save key</button>
        </form>

        <form id="mar-chat-form" class="flex gap-2.5 mb-2">
          <input id="mar-chat-input" type="text" placeholder="Ask watchdog (e.g. Which Finnish buyers need Art. 40 outreach this week?)" class="flex-1 bg-white border border-slate-200 rounded-lg px-3.5 py-2 text-sm text-[#0F172A] focus:outline-none focus:border-[#0F172A]" />
          <button type="submit" class="bg-[#0F172A] text-white hover:bg-black px-4 py-2 rounded-lg text-sm font-medium transition-colors whitespace-nowrap">Ask Agent</button>
        </form>
        <div class="flex flex-wrap gap-3 text-xs text-[#64748B] mb-3">
          <button type="button" class="mar-preset underline hover:text-[#0F172A]" data-m="Which Finnish buyers have open 2027 signals right now?">Finnish 2027 leads</button>
          <button type="button" class="mar-preset underline hover:text-[#0F172A]" data-m="Show uncontested 0-bid or 1-bid tenders we can contest">Contestable 0/1-bid targets</button>
        </div>
        <div id="mar-reply" class="hidden bg-white border border-slate-200 rounded-xl p-4 text-sm text-[#334155] whitespace-pre-line leading-relaxed"></div>
      </div>
    </section>
  </main>

  <!-- Progressive-Disclosure Modal -->
  <div id="detail-modal" class="fixed inset-0 z-50 hidden items-center justify-center bg-slate-900/40 p-4">
    <div class="bg-white rounded-3xl max-w-[640px] w-[92vw] max-h-[90dvh] overflow-y-auto p-7 border border-slate-200 shadow-lg relative">
      <div class="flex items-start justify-between gap-4 pb-4 mb-5 border-b border-slate-200">
        <div>
          <div id="modal-meta" class="text-xs text-[#64748B] whitespace-nowrap mb-1"></div>
          <h3 id="modal-title" class="text-lg font-bold tracking-tight text-[#0F172A]"></h3>
        </div>
        <button id="modal-close" type="button" class="text-sm text-[#64748B] hover:text-[#0F172A] px-2 py-1" aria-label="Close modal">✕</button>
      </div>
      <div id="modal-body" class="space-y-4 text-sm text-[#334155] leading-relaxed"></div>
    </div>
  </div>

  <script>
    const SUMMARY = __SUMMARY_JSON__;
    const RULES = __RULES_JSON__;
    const CASES = __CASES_JSON__;
    const WATCHLIST = __WATCHLIST_JSON__;
    const SCORECARD = __SCORECARD_JSON__;
    const LIVE_ROWS = __LIVE_ROWS_JSON__;

    const STREAMS = [
      ["ALL", "All"],
      ["PB-03", "EU Grants"],
      ["PB-04", "Gov GitHub"],
      ["PB-06", "Hiring"],
      ["PB-07", "Policy & RFI"],
      ["PB-08", "0-Bid Rescue"],
      ["PB-05", "1-Bid Expiry"],
      ["PB-02", "Distress"],
      ["PB-01", "Cascades"],
    ];

    let watchFilter = "ALL";
    let watchShowAll = false;
    let proofFilter = "ALL";
    let proofShowAll = false;
    let lastScanSignals = [];

    function esc(s) {
      return String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
    }

    function fmtWindow(startStr, endStr) {
      if (!startStr || !endStr) return "";
      const m = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
      const s = startStr.split("-"), e = endStr.split("-");
      return `${m[Number(s[1])-1]} '${s[0].slice(2)} – ${m[Number(e[1])-1]} '${e[0].slice(2)}`;
    }

    const pct = x => (x === null || x === undefined) ? "–" : `${(x * 100).toFixed(1)}%`;
    const num = x => (x === null || x === undefined) ? "–" : x;
    const TIERS = [
      ["use", "Use: tells you when to call", "Beats a placebo or comparison group and holds on held-out data."],
      ["who", "Who to watch", "Tells you which buyers will buy more, not when."],
      ["not_proven", "Tested and rejected", "Weak, inconclusive, or no better than the comparison group."],
      ["pending", "Engine rules not yet placebo-tested", "Lift here is against the buyer's own baseline, which is not the same test."],
    ];

    // 1. Minimal 4-Tile Telemetry Strip (scorecard numbers when present)
    const hm = SUMMARY.headline_metrics;
    if (SCORECARD) {
      const h = SCORECARD.headline;
      if (SCORECARD.status !== "final") document.getElementById("draft-badge").classList.remove("hidden");
      document.getElementById("hero-sub").textContent =
        `${h.signals_tested} public signals tested against a placebo or comparison group; ${h.signals_passed} pass. Every number links to dated TED notices.`;
      document.getElementById("stat-grid").innerHTML = `
      <div class="bg-[#0F172A] text-white rounded-xl px-4 py-3.5">
        <div class="text-xl font-bold tracking-tight">${pct(h.best_hit_rate)} <span class="text-sm font-medium text-slate-300">vs ${pct(h.best_baseline_rate)}</span></div>
        <div class="text-xs text-slate-300 whitespace-nowrap">No-winner tenders re-run in 9 months</div>
      </div>
      <div class="bg-[#F8FAFC] border border-slate-200 rounded-xl px-4 py-3.5">
        <div class="text-xl font-bold tracking-tight text-[#0F172A]">${num(h.best_median_lead_months)} mo</div>
        <div class="text-xs text-[#64748B] whitespace-nowrap">Median time to re-run</div>
      </div>
      <div class="bg-[#F8FAFC] border border-slate-200 rounded-xl px-4 py-3.5">
        <div class="text-xl font-bold tracking-tight text-[#0F172A]">${h.signals_passed} of ${h.signals_tested}</div>
        <div class="text-xs text-[#64748B] whitespace-nowrap">Signals that pass the test</div>
      </div>
      <div class="bg-[#F8FAFC] border border-slate-200 rounded-xl px-4 py-3.5">
        <div class="text-xl font-bold tracking-tight text-[#0F172A]">${Number(h.open_live_count).toLocaleString()}</div>
        <div class="text-xs text-[#64748B] whitespace-nowrap">Open no-winner procedures now</div>
      </div>`;
    } else document.getElementById("stat-grid").innerHTML = `
      <div class="bg-[#0F172A] text-white rounded-xl px-4 py-3.5">
        <div class="text-xl font-bold tracking-tight">+${hm.median_advance_warning_days}d</div>
        <div class="text-xs text-slate-300 whitespace-nowrap">Median lead before drop</div>
      </div>
      <div class="bg-[#F8FAFC] border border-slate-200 rounded-xl px-4 py-3.5">
        <div class="text-xl font-bold tracking-tight text-[#0F172A]">${hm.mean_lift_vs_baseline}×</div>
        <div class="text-xs text-[#64748B] whitespace-nowrap">Lift over baseline</div>
      </div>
      <div class="bg-[#F8FAFC] border border-slate-200 rounded-xl px-4 py-3.5">
        <div class="text-xl font-bold tracking-tight text-[#0F172A]">${hm.confirmed_dated_hits.toLocaleString()}</div>
        <div class="text-xs text-[#64748B] whitespace-nowrap">Dated X→Y hits proven</div>
      </div>
      <div class="bg-[#F8FAFC] border border-slate-200 rounded-xl px-4 py-3.5">
        <div class="text-xl font-bold tracking-tight text-[#0F172A]">${WATCHLIST.length}</div>
        <div class="text-xs text-[#64748B] whitespace-nowrap">Open 2027 leads</div>
      </div>
    `;

    function buildChips(containerId, currentVal, onSelect) {
      const el = document.getElementById(containerId);
      el.innerHTML = STREAMS.map(([id, label]) => `
        <button type="button" class="chip-btn border rounded-full px-2.5 py-1 text-xs transition-colors" aria-pressed="${currentVal === id ? "true" : "false"}" data-id="${id}">${esc(label)}</button>
      `).join("");
      el.querySelectorAll("button").forEach(b => b.addEventListener("click", () => onSelect(b.dataset.id)));
    }

    // 2. Watchlist Single-Row Renderer
    function renderWatchlist() {
      buildChips("watch-chips", watchFilter, id => { watchFilter = id; watchShowAll = false; renderWatchlist(); });
      const q = document.getElementById("watch-search").value.trim().toLowerCase();
      const filtered = WATCHLIST.filter(w => {
        if (watchFilter !== "ALL" && w.playbook_id !== watchFilter) return false;
        if (!q) return true;
        return (w.buyer_name + " " + (w.signal_short || w.signal_title) + " " + (w.category_short || "") + " " + w.country).toLowerCase().includes(q);
      });

      const shown = watchShowAll ? filtered : filtered.slice(0, 12);
      const rowsEl = document.getElementById("watch-rows");
      if (!shown.length) {
        rowsEl.innerHTML = `<div class="px-5 py-6 text-sm text-[#64748B]">No matching leads.</div>`;
      } else {
        rowsEl.innerHTML = shown.map(w => {
          const idx = WATCHLIST.indexOf(w);
          return `
          <button type="button" onclick="openWatchModal(${idx})" class="w-full text-left px-5 py-3.5 hover:bg-[#F8FAFC] transition-colors grid grid-cols-1 md:grid-cols-12 gap-2 md:gap-4 items-center">
            <div class="md:col-span-3 min-w-0">
              <div class="text-sm font-medium text-[#0F172A] truncate">${esc(w.buyer_name)}</div>
              <div class="text-xs text-[#64748B] whitespace-nowrap">${esc(w.country)} · ${esc(w.stream_label || w.playbook_id)}</div>
            </div>
            <div class="md:col-span-5 min-w-0">
              <div class="text-sm text-[#334155] truncate">${esc(w.signal_short || w.signal_title)}</div>
              <div class="text-xs text-[#64748B] whitespace-nowrap">${esc(w.signal_date)}</div>
            </div>
            <div class="md:col-span-2 min-w-0">
              <div class="text-sm text-[#0F172A] truncate">${esc(w.category_short || w.predicted_category)}</div>
            </div>
            <div class="md:col-span-2 flex md:justify-end items-center gap-2 text-xs whitespace-nowrap">
              <span class="text-[#475569]">${esc(fmtWindow(w.expected_window_start, w.expected_window_end))}</span>
              <span class="font-medium text-[#0F172A]">→</span>
            </div>
          </button>`;
        }).join("");
      }

      const moreWrap = document.getElementById("watch-more-wrap");
      moreWrap.innerHTML = (!watchShowAll && filtered.length > 12)
        ? `<button type="button" class="text-xs text-[#64748B] underline hover:text-[#0F172A]" onclick="showAllWatch()">Show all ${filtered.length} leads</button>`
        : "";
    }
    window.showAllWatch = () => { watchShowAll = true; renderWatchlist(); };
    document.getElementById("watch-search").addEventListener("input", renderWatchlist);

    // 3. Past Proof Single-Row Timeline Renderer
    function renderProofs() {
      buildChips("proof-chips", proofFilter, id => { proofFilter = id; proofShowAll = false; renderProofs(); });
      const q = document.getElementById("proof-search").value.trim().toLowerCase();
      const filtered = CASES.filter(c => {
        if (proofFilter !== "ALL" && c.playbook_id !== proofFilter) return false;
        if (!q) return true;
        return (c.buyer_name + " " + (c.signal_short || c.signal_title) + " " + (c.tender_short || c.tender_title) + " " + c.country).toLowerCase().includes(q);
      });

      const shown = proofShowAll ? filtered : filtered.slice(0, 12);
      const rowsEl = document.getElementById("proof-rows");
      if (!shown.length) {
        rowsEl.innerHTML = `<div class="px-5 py-6 text-sm text-[#64748B]">No matching cases.</div>`;
      } else {
        rowsEl.innerHTML = shown.map(c => {
          const idx = CASES.indexOf(c);
          return `
          <button type="button" onclick="openProofModal(${idx})" class="w-full text-left px-5 py-3.5 hover:bg-[#F8FAFC] transition-colors grid grid-cols-1 md:grid-cols-12 gap-2 md:gap-4 items-center">
            <div class="md:col-span-3 min-w-0">
              <div class="text-sm font-medium text-[#0F172A] truncate">${esc(c.buyer_name)}</div>
              <div class="text-xs text-[#64748B] whitespace-nowrap">${esc(c.country)} · ${esc(c.stream_label || c.playbook_id)}</div>
            </div>
            <div class="md:col-span-4 min-w-0">
              <div class="text-sm text-[#334155] truncate">${esc(c.signal_short || c.signal_title)}</div>
              <div class="text-xs text-[#64748B] whitespace-nowrap">${esc(c.signal_date)}</div>
            </div>
            <div class="md:col-span-1 flex md:justify-center">
              <span class="text-xs font-semibold text-[#0F172A] bg-[#F8FAFC] border border-slate-200 rounded-md px-2 py-0.5 whitespace-nowrap">+${c.lead_time_days}d</span>
            </div>
            <div class="md:col-span-4 min-w-0">
              <div class="text-sm text-[#0F172A] truncate">${esc(c.tender_short || c.tender_title)}</div>
              <div class="text-xs text-[#64748B] whitespace-nowrap">${esc(c.tender_date)} · ${esc(c.category_short || "")}</div>
            </div>
          </button>`;
        }).join("");
      }

      const moreWrap = document.getElementById("proof-more-wrap");
      moreWrap.innerHTML = (!proofShowAll && filtered.length > 12)
        ? `<button type="button" class="text-xs text-[#64748B] underline hover:text-[#0F172A]" onclick="showAllProof()">Show all ${filtered.length} cases</button>`
        : "";
    }
    window.showAllProof = () => { proofShowAll = true; renderProofs(); };
    document.getElementById("proof-search").addEventListener("input", renderProofs);

    // 4. Rules Table Renderer
    function renderRules() {
      document.getElementById("rules-rows").innerHTML = RULES.map((r, idx) => `
        <button type="button" onclick="openRuleModal(${idx})" class="w-full text-left px-5 py-3.5 hover:bg-[#F8FAFC] transition-colors grid grid-cols-1 md:grid-cols-12 gap-2 md:gap-4 items-center">
          <div class="md:col-span-2 text-xs font-semibold text-[#0F172A] whitespace-nowrap">${esc(r.playbook_id)}</div>
          <div class="md:col-span-5 text-sm font-medium text-[#0F172A] truncate">${esc(r.name)}</div>
          <div class="md:col-span-2 md:text-right text-sm text-[#334155] whitespace-nowrap">${(r.test_precision * 100).toFixed(1)}% <span class="text-xs text-[#64748B]">(${r.test_hits}/${r.test_n})</span></div>
          <div class="md:col-span-1 md:text-right text-sm font-semibold text-[#0F172A] whitespace-nowrap">${r.lift}×</div>
          <div class="md:col-span-2 md:text-right text-sm text-[#475569] whitespace-nowrap">+${r.median_lead_days}d →</div>
        </button>
      `).join("");

      const pb1 = RULES.find(r => r.playbook_id === "PB-01");
      const subs = (pb1 && pb1.subrules_discovered) || [];
      document.getElementById("cascade-tbody").innerHTML = subs.map(s => `
        <tr>
          <td class="py-2.5 px-5 font-medium text-[#0F172A] whitespace-nowrap">CPV ${esc(s.upstream_div)}</td>
          <td class="py-2.5 pr-4 font-medium text-[#0F172A] whitespace-nowrap">CPV ${esc(s.downstream_div)}</td>
          <td class="py-2.5 pr-4 text-[#475569]">${esc(s.mechanism)}</td>
          <td class="py-2.5 pr-4 text-right font-semibold text-[#0F172A] whitespace-nowrap">${s.train_lift}×</td>
          <td class="py-2.5 px-5 text-right text-[#64748B] whitespace-nowrap">${s.lag_median}d</td>
        </tr>
      `).join("");
    }

    // 4b. Scorecard renderers: opening story + live lists
    function link(url, label) {
      return url ? `<a href="${esc(url)}" target="_blank" rel="noopener" class="underline text-[#0F172A]">${esc(label)} ↗</a>` : esc(label || "");
    }

    function renderStory() {
      const card = document.getElementById("story-card");
      const s = SCORECARD && SCORECARD.story;
      if (!s) {
        card.innerHTML = `<p class="text-sm text-[#64748B] mb-0">No outputs/scorecard.json yet. Open the 2027 Watchlist tab.</p>`;
        return;
      }
      const val = s.value ? `${s.currency} ${Number(s.value).toLocaleString()}` : "";
      card.innerHTML = `
        <div class="text-xs text-[#64748B] mb-1">${esc(s.country)} · Closed with no winner on ${esc(s.signal_date)}${val ? " · " + esc(val) : ""}</div>
        <h2 class="text-xl font-bold tracking-tight text-[#0F172A] mb-4">${esc(s.buyer)}: ${esc(s.title)}</h2>
        <ol class="space-y-2 text-sm text-[#334155] mb-5 list-decimal pl-5">${(s.pitch || []).map(p => `<li>${esc(p)}</li>`).join("")}</ol>
        <div class="grid grid-cols-1 md:grid-cols-3 gap-3 mb-5">
          <div class="bg-[#F8FAFC] border border-slate-200 rounded-xl px-4 py-3">
            <div class="text-xs text-[#64748B]">Signal (Date X)</div>
            <div class="text-sm font-medium">${link(s.signal_url, "TED " + s.signal_ref)}</div>
          </div>
          <div class="bg-[#F8FAFC] border border-slate-200 rounded-xl px-4 py-3">
            <div class="text-xs text-[#64748B]">Expected re-run window</div>
            <div class="text-sm font-medium text-[#0F172A]">${esc(fmtWindow(s.expected_window_start, s.expected_window_end))}</div>
          </div>
          <div class="bg-[#F8FAFC] border border-slate-200 rounded-xl px-4 py-3">
            <div class="text-xs text-[#64748B]">Median re-run date</div>
            <div class="text-sm font-medium text-[#0F172A]">${esc(s.expected_median_date || "")}</div>
          </div>
        </div>
        <div class="font-semibold text-sm text-[#0F172A] mb-1.5">What the supplier does now</div>
        <ul class="space-y-1 text-sm text-[#475569]">${(s.next_steps || []).map(x => `<li>✓ ${esc(x)}</li>`).join("")}</ul>`;
    }

    function renderLiveLists() {
      const el = document.getElementById("live-lists");
      const lists = (SCORECARD && SCORECARD.live_lists) || [];
      el.innerHTML = lists.map(l => {
        const rows = LIVE_ROWS[l.id] || [];
        const cols = rows.length ? Object.keys(rows[0]) : [];
        const body = rows.length ? `
          <div class="overflow-x-auto"><table class="w-full text-left border-collapse text-xs">
            <thead><tr class="border-b border-slate-200 text-[#64748B]">${cols.map(c => `<th class="py-2 px-4 font-medium whitespace-nowrap">${esc(c)}</th>`).join("")}</tr></thead>
            <tbody class="divide-y divide-slate-200">${rows.map(r => `<tr>${cols.map(c => {
              const v = r[c];
              const cell = (c === "nid" || c === "award") && v ? link(`https://ted.europa.eu/en/notice/-/detail/${v}`, v) : esc(v ?? "");
              return `<td class="py-2 px-4 text-[#334155] whitespace-nowrap">${cell}</td>`;
            }).join("")}</tr>`).join("")}</tbody>
          </table></div>` : `<div class="px-5 py-4 text-xs text-[#64748B]">${esc(l.path)} not found on this machine (merge the analysis branch).</div>`;
        return `
        <div class="border border-slate-200 rounded-2xl overflow-hidden bg-white">
          <div class="px-5 py-3 bg-[#F8FAFC] border-b border-slate-200 flex items-center justify-between gap-3">
            <span class="text-xs font-semibold text-[#0F172A]">${esc(l.title)} · ${Number(l.count).toLocaleString()}</span>
            <span class="text-xs text-[#64748B] truncate">${esc(l.note || l.path)}</span>
          </div>${body}
        </div>`;
      }).join("");
    }

    // 4c. Scorecard renderers: tiered rules
    const has = x => x !== null && x !== undefined;
    function ruleNumbers(r) {
      const parts = [];
      if (has(r.hit_rate)) {
        const base = has(r.baseline_rate) ? ` vs ${pct(r.baseline_rate)}` : "";
        const n = r.n_events ? ` <span class="text-xs text-[#64748B]">(${has(r.n_hits) ? r.n_hits + "/" : "n="}${Number(r.n_events).toLocaleString()})</span>` : "";
        parts.push(`<span>Right <strong class="text-[#0F172A]">${pct(r.hit_rate)}</strong>${base}${n}</span>`);
      }
      if (has(r.lift)) parts.push(`<span>Lift <strong class="text-[#0F172A]">${r.lift}×</strong> <span class="text-xs text-[#64748B]">vs ${esc(r.lift_basis || "")}</span></span>`);
      if (r.median_lead_months) parts.push(`<span>Median lead <strong class="text-[#0F172A]">${r.median_lead_months} mo</strong></span>`);
      return parts.join(`<span class="text-slate-300">·</span>`);
    }

    function verdictClass(tier) {
      if (tier === "use") return "bg-emerald-50 text-emerald-700 border-emerald-200";
      if (tier === "not_proven") return "bg-slate-50 text-[#64748B] border-slate-200";
      return "bg-amber-50 text-amber-700 border-amber-200";
    }

    function renderTiers() {
      const el = document.getElementById("rules-tiers");
      if (!SCORECARD) { el.innerHTML = ""; return; }
      document.getElementById("engine-rules-title").textContent = "Engine rules, original numbers (lift vs buyer baseline, before the placebo check)";
      el.innerHTML = TIERS.map(([tier, title, sub]) => {
        const rs = SCORECARD.rules.filter(r => r.tier === tier);
        if (!rs.length) return "";
        return `
        <div>
          <div class="flex items-baseline justify-between gap-3 mb-2">
            <h2 class="text-base font-semibold tracking-tight text-[#0F172A]">${esc(title)} <span class="text-xs font-normal text-[#64748B]">(${rs.length})</span></h2>
            <span class="text-xs text-[#64748B] hidden md:inline">${esc(sub)}</span>
          </div>
          <div class="border border-slate-200 rounded-2xl overflow-hidden bg-white divide-y divide-slate-200">
            ${rs.map(r => `
            <div class="px-5 py-3.5">
              <div class="flex flex-wrap items-center justify-between gap-2 mb-1">
                <div class="text-sm font-medium text-[#0F172A]">${esc(r.name)}${r.engine_rule ? ` <span class="text-xs text-[#64748B]">· ${esc(r.engine_rule)}${r.engine_lift && r.source !== "engine" ? ` (engine said ${r.engine_lift}×)` : ""}</span>` : ""}</div>
                <span class="text-xs font-medium border rounded-md px-2 py-0.5 whitespace-nowrap ${verdictClass(tier)}">${esc(r.verdict)}</span>
              </div>
              <div class="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-[#475569]">${ruleNumbers(r)}</div>
              ${r.heldout ? `<div class="text-xs text-[#64748B] mt-1">Held-out: ${r.heldout_passed === true ? "✓ " : r.heldout_passed === false ? "✗ " : ""}${esc(r.heldout)}</div>` : ""}
              ${r.sample ? `<div class="text-xs text-[#64748B] mt-0.5">${esc(r.sample)}</div>` : ""}
            </div>`).join("")}
          </div>
        </div>`;
      }).join("");
    }

    // 4d. Scorecard renderers: hits next to misses
    function exampleRow(e, isHit) {
      const tender = isHit
        ? `${link(e.tender_url, e.tender_ref || "")} <span class="text-[#64748B]">${esc(e.tender_date || "")}</span><div class="text-[#334155] truncate">${esc(e.tender_title || "")}</div>`
        : `<span class="text-[#64748B]">${esc(e.note || "No re-tender found")}</span>`;
      return `
        <div class="px-4 py-2.5 grid grid-cols-1 md:grid-cols-12 gap-2 text-xs items-center">
          <div class="md:col-span-1"><span class="font-semibold ${isHit ? "text-emerald-700" : "text-[#64748B]"}">${isHit ? "Hit" : "Miss"}</span></div>
          <div class="md:col-span-3 min-w-0"><div class="font-medium text-[#0F172A] truncate">${esc(e.buyer)}</div><div class="text-[#64748B]">${esc(e.country || "")}</div></div>
          <div class="md:col-span-4 min-w-0">${e.signal_ref ? link(e.signal_url, e.signal_ref) + " " : ""}<span class="text-[#64748B]">${esc(e.signal_date || "")}</span><div class="text-[#334155] truncate">${esc(e.signal_title || "")}</div></div>
          <div class="md:col-span-1 text-center">${isHit && e.lag_days ? `<span class="font-semibold text-[#0F172A]">+${e.lag_days}d</span>` : ""}</div>
          <div class="md:col-span-3 min-w-0">${tender}</div>
        </div>`;
    }

    function renderProofScorecard() {
      const el = document.getElementById("proof-scorecard");
      if (!SCORECARD) { el.innerHTML = ""; return; }
      const withEx = SCORECARD.rules.filter(r => r.examples && ((r.examples.hits || []).length || (r.examples.misses || []).length));
      el.innerHTML = `<h2 class="text-base font-semibold tracking-tight text-[#0F172A]">Hits and misses per rule</h2>` + withEx.map(r => {
        const hits = (r.examples.hits || []).slice(0, 5), misses = (r.examples.misses || []).slice(0, 5);
        const missNote = has(r.hit_rate) ? `${pct(1 - r.hit_rate)} of signals had no re-run in the window.` : "";
        return `
        <div class="border border-slate-200 rounded-2xl overflow-hidden bg-white">
          <div class="px-5 py-3 bg-[#F8FAFC] border-b border-slate-200 flex flex-wrap items-center justify-between gap-2">
            <span class="text-xs font-semibold text-[#0F172A]">${esc(r.name)}</span>
            <span class="text-xs text-[#64748B]">${ruleNumbers(r)}</span>
          </div>
          <div class="divide-y divide-slate-200">
            ${hits.map(e => exampleRow(e, true)).join("")}
            ${misses.map(e => exampleRow(e, false)).join("")}
            ${!misses.length ? `<div class="px-4 py-2.5 text-xs text-[#64748B]">Misses: ${esc(missNote)} Dated miss cases pending from analysis.</div>` : ""}
            ${!hits.length ? `<div class="px-4 py-2.5 text-xs text-[#64748B]">Dated hit cases pending from analysis.</div>` : ""}
          </div>
        </div>`;
      }).join("");
    }

    // 5. Modals (Escape + backdrop click)
    const modal = document.getElementById("detail-modal");
    function closeModal() {
      modal.classList.add("hidden");
      modal.classList.remove("flex");
    }
    document.getElementById("modal-close").addEventListener("click", closeModal);
    modal.addEventListener("click", e => { if (e.target === modal) closeModal(); });
    document.addEventListener("keydown", e => { if (e.key === "Escape") closeModal(); });

    window.openWatchModal = function(idx) {
      const w = WATCHLIST[idx];
      const pb = w.supplier_playbook || {};
      document.getElementById("modal-meta").textContent = `${w.playbook_id} · ${w.buyer_name} (${w.country}) · ${fmtWindow(w.expected_window_start, w.expected_window_end)}`;
      document.getElementById("modal-title").textContent = w.category_short || w.predicted_category;
      const whyList = (w.why_flagged || []).map(x => `<li>• ${esc(x)}</li>`).join("");
      const actList = (pb.action_steps || []).map(x => `<li>✓ ${esc(x)}</li>`).join("");
      document.getElementById("modal-body").innerHTML = `
        <div>
          <div class="font-semibold text-[#0F172A] mb-1">Public Signal (${esc(w.signal_date)})</div>
          <p class="mb-2">${esc(w.signal_title)}</p>
          <a href="${esc(w.signal_url)}" target="_blank" rel="noopener" class="text-xs underline text-[#0F172A]">Open primary source (${esc(w.signal_source)}) ↗</a>
        </div>
        <ul class="space-y-1 text-[#475569]">${whyList}</ul>
        <div class="pt-4 border-t border-slate-200">
          <div class="font-semibold text-[#0F172A] mb-1">Supplier Playbook: ${esc(pb.strategy_name || "")}</div>
          <p class="text-xs text-[#64748B] mb-2">${esc(pb.eu_legal_basis || "")}</p>
          <ul class="space-y-1.5">${actList}</ul>
        </div>
      `;
      modal.classList.remove("hidden");
      modal.classList.add("flex");
    };

    window.openProofModal = function(idx) {
      const c = CASES[idx];
      document.getElementById("modal-meta").textContent = `${c.playbook_id} · ${c.buyer_name} (${c.country}) · +${c.lead_time_days}d lead`;
      document.getElementById("modal-title").textContent = `${c.signal_date} → ${c.tender_date}`;
      const steps = (c.rule_trace || []).map(st => `<li>✓ ${esc(st)}</li>`).join("");
      document.getElementById("modal-body").innerHTML = `
        <div>
          <div class="font-semibold text-[#0F172A] mb-1">Signal (Date X: ${esc(c.signal_date)})</div>
          <p class="mb-1">${esc(c.signal_title)}</p>
          <a href="${esc(c.signal_url)}" target="_blank" rel="noopener" class="text-xs underline text-[#0F172A]">Open source (${esc(c.signal_source)}) ↗</a>
        </div>
        <div>
          <div class="font-semibold text-[#0F172A] mb-1">TED Tender (Date Y: ${esc(c.tender_date)})</div>
          <p class="mb-1">${esc(c.tender_title)}</p>
          <a href="${esc(c.tender_url)}" target="_blank" rel="noopener" class="text-xs underline text-[#0F172A]">Open TED ${esc(c.tender_pub_number)} ↗</a>
        </div>
        <div class="pt-3 border-t border-slate-200">
          <div class="font-semibold text-[#0F172A] mb-1.5">Traceable Rule Steps</div>
          <ul class="space-y-1 text-[#475569]">${steps}</ul>
        </div>
      `;
      modal.classList.remove("hidden");
      modal.classList.add("flex");
    };

    window.openRuleModal = function(idx) {
      const r = RULES[idx];
      const ci = r.ci_95 || [0, 0];
      document.getElementById("modal-meta").textContent = `${r.playbook_id} · ${r.category}`;
      document.getElementById("modal-title").textContent = r.name;
      document.getElementById("modal-body").innerHTML = `
        <div class="bg-[#F8FAFC] border border-slate-200 rounded-xl p-3.5 text-xs font-mono text-[#0F172A]">${esc(r.trigger_formula)}</div>
        <p class="mb-0">${esc(r.causal_mechanism)}</p>
        <div class="pt-3 border-t border-slate-200 flex flex-wrap gap-6 text-xs text-[#475569]">
          <span>Hit rate: <strong class="text-[#0F172A]">${(r.test_precision*100).toFixed(1)}%</strong> (${(ci[0]*100).toFixed(1)}–${(ci[1]*100).toFixed(1)}% CI)</span>
          <span>Lift: <strong class="text-[#0F172A]">${r.lift}×</strong></span>
          <span>Median lead: <strong class="text-[#0F172A]">+${r.median_lead_days}d</strong></span>
        </div>
      `;
      modal.classList.remove("hidden");
      modal.classList.add("flex");
    };

    window.openScanModal = function(idx) {
      const s = lastScanSignals[idx];
      if (!s) return;
      const pb = s.playbook || {};
      document.getElementById("modal-meta").textContent = `${s.playbook_id} · ${s.buyer_name} · ${s.expected_window}`;
      document.getElementById("modal-title").textContent = s.category_short || s.predicted_category;
      const trace = (s.trace || []).map(x => `<li>• ${esc(x)}</li>`).join("");
      const steps = (pb.action_steps || []).map(x => `<li>✓ ${esc(x)}</li>`).join("");
      document.getElementById("modal-body").innerHTML = `
        <div>
          <p class="mb-1">${esc(s.signal_title)}</p>
          <a href="${esc(s.signal_url)}" target="_blank" rel="noopener" class="text-xs underline text-[#0F172A]">Open TED trigger notice ↗</a>
        </div>
        <ul class="space-y-1 text-[#475569]">${trace}</ul>
        <div class="pt-3 border-t border-slate-200">
          <div class="font-semibold text-[#0F172A] mb-1">Supplier Playbook</div>
          <ul class="space-y-1.5">${steps}</ul>
        </div>
      `;
      modal.classList.remove("hidden");
      modal.classList.add("flex");
    };

    // 6. Tabs
    document.querySelectorAll(".tab-btn").forEach(btn => {
      btn.addEventListener("click", () => {
        const target = btn.dataset.tab;
        document.querySelectorAll(".tab-btn").forEach(b => b.setAttribute("aria-selected", b === btn ? "true" : "false"));
        document.querySelectorAll(".tab-panel").forEach(p => p.classList.toggle("hidden", p.id !== `panel-${target}`));
        if (target === "live") refreshMaritimeStatus();
      });
    });

    // 7. Live TED Scan
    async function runScan(q) {
      const statusEl = document.getElementById("scan-status");
      const resEl = document.getElementById("scan-results");
      statusEl.textContent = `Scanning live TED notices for "${q}"…`;
      resEl.classList.add("hidden");
      resEl.innerHTML = "";
      try {
        const r = await fetch(`/api/scan?q=${encodeURIComponent(q)}`);
        if (!r.ok) throw new Error("Unavailable");
        const data = await r.json();
        lastScanSignals = data.signals || [];
        const srcTxt = data.cached ? `saved scan from ${data.cached_at} (${data.fallback_reason})` : "live TED notices";
        statusEl.textContent = `Scanned ${data.notices_scanned} ${srcTxt} for "${data.query}" · ${lastScanSignals.length} open triggers · ${(data.historical_proofs || []).length} historical pairs.`;
        if (!lastScanSignals.length) return;
        resEl.innerHTML = lastScanSignals.map((s, idx) => `
          <button type="button" onclick="openScanModal(${idx})" class="w-full text-left px-4 py-3 hover:bg-[#F8FAFC] transition-colors grid grid-cols-1 md:grid-cols-12 gap-2 items-center">
            <div class="md:col-span-2 text-xs font-semibold text-[#0F172A]">${esc(s.playbook_id)}</div>
            <div class="md:col-span-5 text-sm text-[#334155] truncate">${esc(s.signal_short || s.signal_title)}</div>
            <div class="md:col-span-3 text-sm text-[#0F172A] truncate">${esc(s.category_short || s.predicted_category)}</div>
            <div class="md:col-span-2 md:text-right text-xs text-[#64748B] whitespace-nowrap">${esc(s.expected_window)}</div>
          </button>
        `).join("");
        resEl.classList.remove("hidden");
      } catch (e) {
        statusEl.textContent = `Start local server with "uv run python radar.py serve" to run live TED queries.`;
      }
    }

    document.getElementById("scan-form").addEventListener("submit", e => {
      e.preventDefault();
      const q = document.getElementById("scan-input").value.trim();
      if (q) runScan(q);
    });
    document.querySelectorAll(".scan-preset").forEach(b => {
      b.addEventListener("click", () => {
        document.getElementById("scan-input").value = b.dataset.q;
        runScan(b.dataset.q);
      });
    });

    // 8. Maritime 24/7 Watchdog Controls
    let selectedMaritimeAgent = "watchdog-nordic-cloud";
    document.querySelectorAll("#mar-personas button").forEach(btn => {
      btn.addEventListener("click", () => {
        selectedMaritimeAgent = btn.dataset.agent;
        document.querySelectorAll("#mar-personas button").forEach(b => b.setAttribute("aria-pressed", b === btn ? "true" : "false"));
      });
    });

    async function refreshMaritimeStatus() {
      const dot = document.getElementById("mar-dot");
      const st = document.getElementById("mar-state");
      try {
        const r = await fetch("/api/maritime/status");
        const d = await r.json();
        if (d.configured && d.mode === "maritime_cloud") {
          dot.className = "w-2 h-2 rounded-full bg-emerald-500";
          const count = (d.agents || []).length;
          st.textContent = `Maritime Cloud · ${count} Agent Boxes · Cron ${d.cron || "0 */6 * * *"}`;
        } else {
          dot.className = "w-2 h-2 rounded-full bg-amber-400";
          st.textContent = "Local preview (add Maritime key for 24/7 cloud)";
        }
      } catch (e) {
        st.textContent = "Server offline";
      }
    }

    document.getElementById("mar-key-toggle").addEventListener("click", () => {
      document.getElementById("mar-key-form").classList.toggle("hidden");
    });

    document.getElementById("mar-key-form").addEventListener("submit", async e => {
      e.preventDefault();
      const apiKey = document.getElementById("mar-key-input").value.trim();
      await fetch("/api/maritime/action", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({action: "set_key", apiKey})
      });
      document.getElementById("mar-key-form").classList.add("hidden");
      refreshMaritimeStatus();
    });

    document.getElementById("mar-sweep-btn").addEventListener("click", async () => {
      const replyEl = document.getElementById("mar-reply");
      replyEl.textContent = `Waking ${selectedMaritimeAgent} on Maritime and sweeping TED v3 into /data…`;
      replyEl.classList.remove("hidden");
      const r = await fetch("/api/maritime/action", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({action: "sweep", agentName: selectedMaritimeAgent})
      });
      const d = await r.json();
      replyEl.textContent = d.reply || d.message || "Done.";
      refreshMaritimeStatus();
    });

    async function askWatchdog(msg) {
      const replyEl = document.getElementById("mar-reply");
      replyEl.textContent = `Waking ${selectedMaritimeAgent} on Maritime…`;
      replyEl.classList.remove("hidden");
      const r = await fetch("/api/maritime/action", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({action: "chat", message: msg, agentName: selectedMaritimeAgent})
      });
      const d = await r.json();
      const badge = d.model_used ? `[${selectedMaritimeAgent} · ${d.model_used}]\n` : "";
      replyEl.textContent = badge + (d.reply || d.message || "No response.");
    }

    document.getElementById("mar-chat-form").addEventListener("submit", e => {
      e.preventDefault();
      const m = document.getElementById("mar-chat-input").value.trim();
      if (m) askWatchdog(m);
    });
    document.querySelectorAll(".mar-preset").forEach(b => {
      b.addEventListener("click", () => {
        document.getElementById("mar-chat-input").value = b.dataset.m;
        askWatchdog(b.dataset.m);
      });
    });

    renderStory();
    renderLiveLists();
    renderTiers();
    renderProofScorecard();
    renderWatchlist();
    renderProofs();
    renderRules();
  </script>
</body>
</html>
"""


def _safe_json(obj: Any) -> str:
    """JSON for embedding inside <script>: no NaN, and no literal '</' that could close the tag."""
    return json.dumps(obj, ensure_ascii=False, allow_nan=False).replace("</", "<\\/")


def _load_scorecard() -> Tuple[Optional[Dict[str, Any]], Dict[str, List[Dict[str, Any]]]]:
    """Read outputs/scorecard.json (owned by analysis/) plus the first rows of each live list it points to."""
    if not SCORECARD_PATH.exists():
        return None, {}
    scorecard = json.loads(SCORECARD_PATH.read_text(encoding="utf-8"))
    live_rows: Dict[str, List[Dict[str, Any]]] = {}
    for lst in scorecard.get("live_lists", []):
        path = ROOT_DIR / str(lst.get("path", ""))
        if not path.is_file():
            continue
        df = pd.read_csv(path).head(LIVE_LIST_PREVIEW_ROWS)
        live_rows[str(lst["id"])] = json.loads(df.to_json(orient="records", force_ascii=False))
    return scorecard, live_rows


def build_viewer_html() -> Path:
    summary = (OUT_DIR / "metrics_summary.json").read_text(encoding="utf-8")
    rules = (OUT_DIR / "rules.json").read_text(encoding="utf-8")
    cases = (OUT_DIR / "backtest_cases.json").read_text(encoding="utf-8")
    watchlist = (OUT_DIR / "watchlist_live.json").read_text(encoding="utf-8")
    tailwind_css = TAILWIND_CSS_PATH.read_text(encoding="utf-8")
    scorecard, live_rows = _load_scorecard()

    html = (
        HTML_TEMPLATE.replace("__TAILWIND_CSS__", tailwind_css)
        .replace("__SUMMARY_JSON__", summary)
        .replace("__RULES_JSON__", rules)
        .replace("__CASES_JSON__", cases)
        .replace("__WATCHLIST_JSON__", watchlist)
        .replace("__SCORECARD_JSON__", _safe_json(scorecard))
        .replace("__LIVE_ROWS_JSON__", _safe_json(live_rows))
    )
    out_file = VIEWER_DIR / "index.html"
    out_file.write_text(html, encoding="utf-8")
    print(f"Built minimalist evidence viewer: {out_file}")
    return out_file


if __name__ == "__main__":
    build_viewer_html()
