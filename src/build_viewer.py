"""Compiles outputs/*.json into a sleek, minimalistic Apple/Linear-grade evidence viewer.

Follows clean-ui-design strictly:
- Pure white (#FFFFFF) canvas, alabaster (#F8FAFC) hover & callout strips, 1px solid #E2E8F0 borders
- Monochrome #0F172A primary actions & crisp scannable single-row timelines/tables
- Progressive disclosure: 12 rows shown initially + modal inspection on click
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from datetime import datetime, timezone

import pandas as pd

from src.pipeline import pipeline_payload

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
  <meta name="signalbefore-build-input-sha256" content="__BUILD_FINGERPRINT__" />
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
        <button class="tab-btn h-full text-sm whitespace-nowrap transition-colors" role="tab" aria-selected="true" data-tab="story">Live Story</button>
        <button class="tab-btn h-full text-sm whitespace-nowrap transition-colors" role="tab" aria-selected="false" data-tab="watchlist">More Leads</button>
        <button class="tab-btn h-full text-sm whitespace-nowrap transition-colors" role="tab" aria-selected="false" data-tab="proof">Past Proof (hits + misses)</button>
        <button class="tab-btn h-full text-sm whitespace-nowrap transition-colors" role="tab" aria-selected="false" data-tab="rules">Rules</button>
        <button class="tab-btn h-full text-sm whitespace-nowrap transition-colors" role="tab" aria-selected="false" data-tab="live">Live TED Scan</button>
        <button class="tab-btn h-full text-sm whitespace-nowrap transition-colors" role="tab" aria-selected="false" data-tab="maritime">Maritime demo</button>
      </nav>
    </div>
  </header>

  <main class="max-w-5xl mx-auto px-6 py-8">
    <!-- Compact, corpus-scoped introduction -->
    <section class="mb-4">
      <div class="flex items-center gap-2 mb-1">
        <h1 class="text-2xl font-bold tracking-tight text-[#0F172A]">Spot public purchases before the tender drops.</h1>
        <span id="draft-badge" class="hidden text-xs font-medium text-amber-700 bg-amber-50 border border-amber-200 rounded-md px-2 py-0.5 whitespace-nowrap">Draft numbers</span>
      </div>
      <p id="hero-sub" class="text-sm text-[#64748B] mb-1">Start with one dated public signal, inspect the notice, then compare the rule against both hits and misses.</p>
      <p id="snapshot-meta" class="text-xs text-[#64748B] mb-0"></p>
    </section>

    <!-- TAB 1: LIVE STORY (DEFAULT) -->
    <section id="panel-story" class="tab-panel space-y-6">
      <div id="story-card" class="border border-slate-200 rounded-2xl p-6 bg-white"></div>
      <!-- Compact supplier matcher follows the opening story so the IVF proof stays first on stage. -->
      <div class="border-2 border-[#0F172A] rounded-2xl p-3 bg-white">
        <form id="sell-form" class="flex flex-col md:flex-row gap-2 items-start md:items-center">
          <label for="sell-input" class="text-sm font-semibold text-[#0F172A] whitespace-nowrap">What does your company sell?</label>
          <input id="sell-input" type="text" autocomplete="off" placeholder="e.g. hospital imaging &amp; lab equipment in the Nordics" class="flex-1 w-full bg-white border border-slate-300 rounded-lg px-3 py-1.5 text-sm text-[#0F172A] focus:outline-none focus:border-[#0F172A]" />
          <button id="sell-clear" type="button" class="hidden text-xs text-[#64748B] underline hover:text-[#0F172A] px-2">Clear</button>
        </form>
        <div class="flex flex-wrap gap-x-3 gap-y-1 text-xs text-[#64748B] mt-1.5">
          <span>Try:</span>
          <button type="button" class="sell-preset underline hover:text-[#0F172A]">hospital imaging &amp; lab equipment in the Nordics</button>
          <button type="button" class="sell-preset underline hover:text-[#0F172A]">cloud security consulting in Finland</button>
          <button type="button" class="sell-preset underline hover:text-[#0F172A]">construction and engineering design in Sweden</button>
          <button type="button" class="sell-preset underline hover:text-[#0F172A]">cleaning and waste services in Denmark</button>
        </div>
        <div id="sell-results" class="hidden mt-3"></div>
      </div>
      <div id="stat-grid" class="grid grid-cols-2 md:grid-cols-4 gap-3"></div>

      <article class="hidden border border-slate-200 rounded-2xl overflow-hidden bg-white" aria-hidden="true">
        <div class="px-6 py-5 bg-[#F8FAFC] border-b border-slate-200">
          <div class="flex items-center gap-2 mb-2"><span class="text-[10px] uppercase tracking-wider font-semibold text-emerald-800 bg-emerald-100 rounded-full px-2 py-1">2 · Second live example · Region Stockholm</span><span id="story-rule-label" class="text-xs text-[#64748B]"></span></div>
          <h2 id="story-title" class="text-xl font-bold tracking-tight text-[#0F172A]"></h2>
          <p id="story-summary" class="text-sm text-[#475569] mt-2 mb-0 max-w-3xl"></p>
        </div>
        <div class="p-6">
          <div class="grid grid-cols-1 md:grid-cols-3 gap-3 mb-5" id="story-metrics"></div>
          <div class="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div>
              <h3 class="text-xs font-semibold uppercase tracking-wide text-[#64748B] mb-2">What the source says</h3>
              <p id="story-description" class="text-sm text-[#334155] mb-3"></p>
              <div class="flex flex-wrap gap-3 items-center">
                <a id="story-source-link" href="#" target="_blank" rel="noopener" class="inline-flex items-center bg-[#0F172A] text-white hover:bg-black px-3.5 py-2 rounded-lg text-xs font-medium">Open TED notice · specs + buyer contact ↗</a>
                <button id="story-proof-btn" type="button" class="text-xs underline text-[#0F172A]">See this rule's hits and misses</button>
              </div>
              <p class="text-xs text-[#64748B] mt-3 mb-0">The local corpus has the notice description, not the attached tender documents or parsed contact fields. Open the TED record for the full specification and the current official buyer contact or consultation route.</p>
            </div>
            <div class="border border-slate-200 rounded-xl p-4 bg-white">
              <div class="text-xs font-semibold uppercase tracking-wide text-[#64748B] mb-2">Comparable past proof</div>
              <div id="story-comparison" class="text-sm text-[#334155]"></div>
            </div>
          </div>
          <div id="story-next-step" class="mt-5 border-t border-slate-200 pt-4 text-sm text-[#334155]"></div>
        </div>
      </article>
      <div id="live-lists" class="space-y-6"></div>
    </section>

    <!-- TAB 2: WATCHLIST -->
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
      <h2 class="text-base font-semibold tracking-tight text-[#0F172A] mb-2">Engine cases (out-of-time hits + misses)</h2>
      <p class="text-xs text-[#64748B] mb-3">Each rule shows dated out-of-time hits and misses with fully observed windows. A miss means no qualifying event appeared in this local corpus during the stated window; it does not prove no activity happened elsewhere.</p>
      <div class="flex flex-col md:flex-row md:items-center justify-between gap-3 mb-4">
        <div id="proof-chips" class="flex flex-wrap items-center gap-1.5"></div>
        <input id="proof-search" type="text" placeholder="Search buyer or tender" class="w-full md:w-56 bg-white border border-slate-200 rounded-lg px-3 py-1.5 text-sm text-[#0F172A] focus:outline-none focus:border-[#0F172A]" />
      </div>

      <div class="border border-slate-200 rounded-2xl overflow-hidden bg-white">
        <div class="hidden md:grid grid-cols-12 gap-4 px-5 py-2.5 bg-[#F8FAFC] border-b border-slate-200 text-xs font-medium text-[#64748B]">
          <div class="col-span-3">Buyer</div>
          <div class="col-span-4">Signal (Date X)</div>
          <div class="col-span-1 text-center">Outcome</div>
          <div class="col-span-4">Tender / observed window</div>
        </div>
        <div id="proof-rows" class="divide-y divide-slate-200"></div>
      </div>
      <div id="proof-more-wrap" class="mt-3 text-center"></div>
    </section>

    <!-- TAB 3: EXPLICIT RULES -->
    <section id="panel-rules" class="tab-panel hidden">
      <div id="rules-tiers" class="space-y-6 mb-8"></div>
      <details class="border border-slate-200 rounded-2xl overflow-hidden bg-white mb-6">
        <summary id="engine-rules-title" class="px-5 py-3.5 bg-[#F8FAFC] text-xs font-medium text-[#475569] cursor-pointer select-none">Original 8-stream engine numbers (lift vs buyer baseline, before placebo testing)</summary>
        <div class="border-t border-slate-200">
          <p class="px-5 py-2.5 text-xs text-[#64748B] bg-white border-b border-slate-200 mb-0">Shown for auditability only: badges below reflect the final placebo verdict from the scorecard above (e.g. PB-05 and PB-02 were rejected by placebo).</p>
          <div class="hidden md:grid grid-cols-12 gap-4 px-5 py-2.5 bg-[#F8FAFC] border-b border-slate-200 text-xs font-medium text-[#64748B]">
            <div class="col-span-2">Rule</div>
            <div class="col-span-5">Playbook name</div>
            <div class="col-span-2 text-right">Engine hit / base</div>
            <div class="col-span-1 text-right">Engine lift</div>
            <div class="col-span-2 text-right">Median Lead</div>
          </div>
          <div id="rules-rows" class="divide-y divide-slate-200"></div>
        </div>
      </details>

      <div class="border border-slate-200 rounded-2xl overflow-hidden bg-white">
        <div class="px-5 py-3 bg-[#F8FAFC] border-b border-slate-200 flex items-center justify-between">
          <span class="text-xs font-semibold text-[#0F172A]">Discovered category cascades (old method: lift vs buyer baseline; timing not proven)</span>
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

    <!-- TAB 4: LIVE TED SCAN -->
    <section id="panel-live" class="tab-panel hidden space-y-6">
      <!-- Live TED Buyer Scan -->
      <div class="border border-slate-200 rounded-2xl p-6 bg-white">
        <div class="flex flex-col md:flex-row md:items-center justify-between gap-2 mb-4">
          <div>
            <h2 class="text-base font-semibold tracking-tight text-[#0F172A]">Live TED Buyer Scan</h2>
            <p class="text-xs text-[#64748B] mb-0">Try TED live first; preset buyers have dated local snapshots if the API or venue network is slow.</p>
          </div>
          <div class="flex flex-wrap gap-3 text-xs text-[#64748B]">
            <button type="button" class="scan-preset underline hover:text-[#0F172A]" data-q="Västra Götalandsregionen">VGR</button>
            <button type="button" class="scan-preset underline hover:text-[#0F172A]" data-q="Turun kaupunki">Turun kaupunki</button>
            <button type="button" class="scan-preset underline hover:text-[#0F172A]" data-q="Region Stockholm">Region Stockholm</button>
            <button type="button" class="scan-preset underline hover:text-[#0F172A]" data-q="City of Helsinki">City of Helsinki</button>
            <button type="button" class="scan-preset underline hover:text-[#0F172A]" data-q="Helsingin kaupunki">Helsingin kaupunki</button>
            <button type="button" class="scan-preset underline hover:text-[#0F172A]" data-q="HUS">HUS</button>
            <button type="button" class="scan-preset underline hover:text-[#0F172A]" data-q="PagoPA">PagoPA</button>
          </div>
        </div>

        <form id="scan-form" class="flex gap-2.5 mb-3">
          <input id="scan-input" type="text" value="Region Stockholm" placeholder="Enter European public buyer name" class="flex-1 bg-white border border-slate-200 rounded-lg px-3.5 py-2 text-sm text-[#0F172A] focus:outline-none focus:border-[#0F172A]" />
          <button type="submit" class="bg-[#0F172A] text-white hover:bg-black px-4 py-2 rounded-lg text-sm font-medium transition-colors whitespace-nowrap">Scan TED</button>
        </form>
        <div id="scan-status" class="text-xs text-[#64748B]"></div>
        <div id="scan-results" class="mt-4 divide-y divide-slate-200 border border-slate-200 rounded-xl overflow-hidden hidden"></div>
      </div>

    </section>

    <!-- TAB 5: OPTIONAL MARITIME DEMO -->
    <section id="panel-maritime" class="tab-panel hidden space-y-6">
      <p class="text-xs text-[#64748B]">Separate prototype; this feature is not part of the Viran challenge evidence or score. The local alert runs saved supplier rules and does not claim a Maritime Cloud call.</p>
      <!-- 24/7 Watchdog Agent on Maritime -->
      <div class="border border-slate-200 rounded-2xl p-6 bg-[#F8FAFC]">
        <div class="flex flex-col md:flex-row md:items-center justify-between gap-3 mb-4">
          <div>
            <div class="flex items-center gap-2">
              <span id="mar-dot" class="w-2 h-2 rounded-full bg-slate-400"></span>
              <h2 class="text-base font-semibold tracking-tight text-[#0F172A]">24/7 Supplier Watchdogs (Maritime)</h2>
              <span id="mar-state" class="text-xs text-[#64748B]">Checking…</span>
            </div>
            <p class="text-xs text-[#64748B] mt-0.5 mb-0">Isolated Agent Boxes keep state in /data, sleep when idle, and wake every 6h on cron (0 */6 * * *, autonomous wake verified 2026-11-28 18:00 UTC after reloading ZeroClaw OpenRouter config; manual sweeps also available).</p>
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
      <!-- Persistent agent memory read from /data inside each agent box -->
      <div class="border border-slate-200 rounded-2xl p-6 bg-white">
        <div class="flex flex-col md:flex-row md:items-center justify-between gap-3 mb-3">
          <div>
            <h2 class="text-base font-semibold tracking-tight text-[#0F172A]">Agent memory on /data</h2>
            <p id="mar-mem-sub" class="text-xs text-[#64748B] mb-0">Run history and briefings each agent wrote to its own persistent disk.</p>
          </div>
          <button id="mar-mem-btn" type="button" class="bg-white text-[#0F172A] border border-slate-300 hover:bg-slate-50 px-3.5 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap">Read live from agent</button>
        </div>
        <div id="mar-mem" class="text-sm text-[#334155]"></div>
      </div>
      <div class="border border-slate-200 rounded-2xl p-5 bg-white">
        <div class="flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div><h2 class="text-sm font-semibold text-[#0F172A] mb-1">One local watchdog alert</h2><p class="text-xs text-[#64748B] mb-0">A deterministic sweep of saved signals filtered through the selected supplier profile.</p></div>
          <button id="mar-demo-sweep-btn" type="button" class="bg-[#0F172A] text-white hover:bg-black px-3.5 py-2 rounded-lg text-xs font-medium">Run local demo alert</button>
        </div>
        <div id="mar-demo-alert" class="hidden mt-4 border border-slate-200 rounded-xl p-4 bg-[#F8FAFC]"></div>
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
    const NOTICE_DETAILS = __NOTICE_DETAILS_JSON__;
    const MARITIME_MEMORY = __MARITIME_MEMORY_JSON__;
    const PIPELINE = __PIPELINE_JSON__;
    const BUILD_META = __BUILD_META_JSON__;

    document.getElementById("snapshot-meta").textContent =
      `Saved demo snapshot · evidence as of ${BUILD_META.snapshot_as_of}; viewer built ${BUILD_META.built_at} UTC.`;
    // Signal-count and corpus details live in the Rules tab and analysis/README.md, not on the opening screen.

    // "What does your company sell?" matcher. Explicit term lists from src/pipeline.py; no model, no server call.
    // Written without backslash escapes because this template is a normal Python string.
    const LETTERS = "abcdefghijklmnopqrstuvwxyzåäöæøü0123456789&";
    function normText(s) {
      let out = "";
      for (const ch of String(s || "").toLowerCase()) out += LETTERS.includes(ch) ? ch : " ";
      return " " + out.split(" ").filter(Boolean).join(" ") + " ";
    }
    function termHit(text, term) {
      const t = normText(term).trim();
      if (!t) return false;
      if (t.length >= 5) return text.includes(" " + t);                       // stem: "batter" matches "batteries"
      return text.includes(" " + t + " ") || text.includes(" " + t + "s ");   // short: whole word (+ plural)
    }
    function matchProfile(desc) {
      const text = normText(desc);
      const cpvs = {}, countries = {};
      for (const [term, divs] of Object.entries(PIPELINE.lexicon || {})) {
        if (termHit(text, term)) divs.forEach(d => (cpvs[d] = cpvs[d] || []).push(term));
      }
      for (const [term, isos] of Object.entries(PIPELINE.countries || {})) {
        if (termHit(text, term)) isos.forEach(c => (countries[c] = countries[c] || []).push(term));
      }
      const hasLocationQualifier = /\\b(in|within|across)\\s+[a-z]/.test(text);
      const outsideRegion = /\\b(europe|european|eu)\\b/.test(text);
      return { cpvs, countries, hasLocationQualifier, outsideRegion };
    }
    function fmtMoney(v, cur) {
      if (v >= 1e9) return `${cur} ${(v / 1e9).toFixed(1)}bn`;
      if (v >= 1e6) return `${cur} ${(v / 1e6).toFixed(1)}M`;
      if (v >= 1e3) return `${cur} ${Math.round(v / 1e3)}k`;
      return `${cur} ${Math.round(v)}`;
    }
    let currentProfile = null;
    function pipelineScope(desc) {
      const m = matchProfile(desc);
      const divs = Object.keys(m.cpvs), isos = Object.keys(m.countries);
      const nordics = PIPELINE.nordic_open_list_countries || ["FIN", "SWE", "DNK", "NOR"];
      const outside = m.outsideRegion || isos.some(c => !nordics.includes(c));
      const unknownLocation = !isos.length && m.hasLocationQualifier;
      const locationState = outside ? "outside" : unknownLocation ? "unknown" : isos.length ? "matched" : "unspecified";
      const effectiveCountries = locationState === "unspecified" ? nordics : locationState === "matched" ? isos : [];
      const inScope = (div, c) => divs.includes(div) && effectiveCountries.includes(c);
      const open = (PIPELINE.open_list || []).filter(r => inScope(r[3], r[1]));
      const pins = (PIPELINE.upcoming_pins || []).filter(r => inScope(r[4], r[2]));
      const expectedReruns = open.reduce((acc, r) => acc + (typeof r[9] === "number" ? r[9] : 0.216), 0);
      const leads = WATCHLIST.filter(w => inScope(String(w.predicted_cpv || "").slice(0, 2), w.country));
      const totals = {};
      open.forEach(r => { if (r[5] != null && r[6]) totals[r[6]] = (totals[r[6]] || 0) + r[5]; });
      const scopeMessage = locationState === "outside"
        ? "Location outside Nordic open-list corpus (FIN/SWE/DNK/NOR). Change the location before reviewing these leads."
        : locationState === "unknown"
          ? "Location not recognized. The open-list corpus covers FIN/SWE/DNK/NOR only; change the location before reviewing these leads."
          : locationState === "unspecified"
            ? "No location specified. Results are limited to the Nordic open-list corpus (FIN/SWE/DNK/NOR)."
            : `Matched location ${isos.join(", ")}. Open-list data covers only the Nordic corpus (FIN/SWE/DNK/NOR).`;
      return { m, divs, isos, effectiveCountries, locationState, scopeMessage, open, pins, expectedReruns, leads, totals,
               withValue: open.filter(r => r[5] != null && r[6]).length,
               comps: (PIPELINE.comparables || []).filter(c => divs.includes(c.div)),
               canDeploy: divs.length > 0 && effectiveCountries.length > 0 };
    }
    function renderPipeline(desc) {
      const box = document.getElementById("sell-results");
      const clearBtn = document.getElementById("sell-clear");
      if (!desc.trim()) { box.classList.add("hidden"); clearBtn.classList.add("hidden"); currentProfile = null; return; }
      box.classList.remove("hidden"); clearBtn.classList.remove("hidden");
      const s = pipelineScope(desc);
      if (!s.divs.length) {
        currentProfile = null;
        box.innerHTML = `<p class="text-xs text-[#64748B] mb-1">No product or service words recognised yet. Try words like imaging, laboratory, cloud, construction, cleaning, insurance, catering.</p>${s.locationState === "outside" || s.locationState === "unknown" ? `<p class="text-xs font-medium text-rose-800 mb-0">${esc(s.scopeMessage)}</p>` : ""}`;
        return;
      }
      currentProfile = { description: desc.trim(), cpvs: s.divs, countries: s.effectiveCountries, scope_confirmed: false };
      const label = d => (PIPELINE.cpv_labels || {})[d] || ("CPV " + d);
      const chips = s.divs.map(d => `<span class="text-xs border border-slate-300 rounded-full px-2.5 py-0.5 text-[#0F172A]">CPV ${esc(d)} ${esc(label(d))} <span class="text-[#94A3B8]">← ${esc(s.m.cpvs[d].join(", "))}</span></span>`).join("")
        + s.effectiveCountries.map(c => `<span class="text-xs bg-[#0F172A] text-white rounded-full px-2.5 py-0.5">${esc(c)}</span>`).join("");
      const money = Object.entries(s.totals).sort((a, b) => b[1] - a[1]).map(([c, v]) => esc(fmtMoney(v, c))).join(" · ") || "–";
      box.innerHTML = `
        <div class="flex flex-wrap items-center gap-1.5 mb-3"><span class="text-xs text-[#64748B] mr-1">Matched:</span>${chips}</div>
        <p class="text-xs ${s.locationState === "outside" || s.locationState === "unknown" ? "font-semibold text-rose-800" : "text-[#64748B]"} mb-3">${esc(s.scopeMessage)}</p>
        <div class="grid grid-cols-1 md:grid-cols-4 gap-3 mb-3">
          <div class="bg-[#0F172A] text-white rounded-xl px-4 py-3"><div class="text-2xl font-bold">${s.open.length.toLocaleString()}</div><div class="text-xs text-slate-300">open no-winner procedures</div></div>
          <div class="bg-[#F8FAFC] border border-slate-200 rounded-xl px-4 py-3"><div class="text-2xl font-bold text-[#0F172A]">${s.pins.length.toLocaleString()}</div><div class="text-xs text-[#64748B]">upcoming PINs with BT-127 launch date</div></div>
          <div class="bg-[#F8FAFC] border border-slate-200 rounded-xl px-4 py-3"><div class="text-2xl font-bold text-[#0F172A]">~${Math.round(s.expectedReruns)}</div><div class="text-xs text-[#64748B]">expected 9-mo re-runs (BT-144 reason-stratified: 11%–33%)</div></div>
          <div class="bg-[#F8FAFC] border border-slate-200 rounded-xl px-4 py-3"><div class="text-sm font-bold text-[#0F172A]">${money}</div><div class="text-xs text-[#64748B]">disclosed value (${s.withValue}/${s.open.length}, native currency)</div></div>
        </div>
        ${s.canDeploy ? pipelineTable(s) + pipelineFooter(s) : `<p class="text-xs text-rose-800 mb-0">${esc(s.scopeMessage)} No Nordic leads or Maritime deployment are shown for this location.</p>`}
        <div id="deploy-profile-out" class="hidden mt-3 bg-[#F8FAFC] border border-slate-200 rounded-xl p-3 text-xs text-[#334155] whitespace-pre-line"></div>`;
      box.querySelectorAll(".brief-btn").forEach(b => b.addEventListener("click", () => openBrief(b.dataset.ref)));
      const confirmScope = box.querySelector("#confirm-nordic-scope");
      const deployBtn = box.querySelector("#deploy-profile-btn");
      if (confirmScope && deployBtn) {
        confirmScope.addEventListener("change", () => {
          if (currentProfile) currentProfile.scope_confirmed = confirmScope.checked;
          deployBtn.disabled = !confirmScope.checked;
        });
        deployBtn.addEventListener("click", deployProfile);
      }
    }

    const BT144_SHORT = {
      "rev-buyer": "buyer review", "tch-pr-error": "doc/proc error", "rev-body": "review body",
      "one-admis": "1 valid bid", "chan-need": "need revised", "all-rej": "bids rejected",
      "ins-fund": "budget cap", "no-rece": "0 bids", "no-signed": "unsigned", "other": "other", "unstated": "unstated"
    };
    function pipelineTable(s) {
      const openBlock = !s.open.length
        ? `<p class="text-xs text-[#64748B] mb-2">No open no-winner procedures in this scope right now.</p>`
        : (() => {
          const ordered = [...s.open].sort((a, b) => ((b[9] || 0) - (a[9] || 0)) || String(b[0]).localeCompare(String(a[0])));
          const rows = ordered.slice(0, 8).map(r => {
            const ratePct = typeof r[9] === "number" ? `${(r[9] * 100).toFixed(1)}%` : "21.6%";
            const rLabel = BT144_SHORT[r[8]] || r[8] || "clos-nw";
            const hi = (r[9] || 0) >= 0.25;
            return `
            <tr class="border-t border-slate-200">
              <td class="py-1.5 pr-3 whitespace-nowrap text-[#64748B]">${esc(r[0])}</td>
              <td class="py-1.5 pr-3 whitespace-nowrap">${esc(r[1])}</td>
              <td class="py-1.5 pr-3 font-medium text-[#0F172A]">${esc(r[2])}</td>
              <td class="py-1.5 pr-3">${esc(r[4])}</td>
              <td class="py-1.5 pr-3 whitespace-nowrap"><span class="px-1.5 py-0.5 rounded border text-[10px] font-medium ${hi ? "bg-emerald-50 text-emerald-700 border-emerald-200" : "bg-[#F8FAFC] text-[#475569] border-slate-200"}">${esc(ratePct)} · ${esc(rLabel)}</span></td>
              <td class="py-1.5 pr-3 whitespace-nowrap text-right">${r[5] != null && r[6] ? esc(fmtMoney(r[5], r[6])) : "–"}</td>
              <td class="py-1.5 whitespace-nowrap text-right"><button type="button" class="brief-btn underline text-[#0F172A]" data-ref="${esc(r[7])}">Art. 40 brief</button></td>
            </tr>`;
          }).join("");
          return `<div class="overflow-x-auto mb-3"><table class="w-full text-xs text-left">
            <thead><tr class="text-[#64748B]"><th class="py-1 pr-3 font-medium">Closed</th><th class="py-1 pr-3 font-medium">Country</th><th class="py-1 pr-3 font-medium">Buyer</th><th class="py-1 pr-3 font-medium">Procedure</th><th class="py-1 pr-3 font-medium">BT-144 re-run rate</th><th class="py-1 pr-3 font-medium text-right">Value</th><th></th></tr></thead>
            <tbody>${rows}</tbody></table>
            ${s.open.length > 8 ? `<div class="text-xs text-[#64748B] mt-1">Top 8 by BT-144 re-run rate shown; ${s.open.length - 8} more in ${esc(PIPELINE.open_list_source)}</div>` : ""}</div>`;
        })();
      const pinBlock = !s.pins.length ? "" : (() => {
        const pRows = s.pins.slice(0, 5).map(p => `
          <tr class="border-t border-slate-200">
            <td class="py-1.5 pr-3 whitespace-nowrap font-medium text-emerald-700">${esc(p[1])}</td>
            <td class="py-1.5 pr-3 whitespace-nowrap">${esc(p[2])}</td>
            <td class="py-1.5 pr-3 font-medium text-[#0F172A]">${esc(p[3])}</td>
            <td class="py-1.5 pr-3">${esc(p[5])}</td>
            <td class="py-1.5 whitespace-nowrap text-right">${link(`https://ted.europa.eu/en/notice/-/detail/${p[8]}`, "TED " + p[8])}</td>
          </tr>`).join("");
        return `<div class="overflow-x-auto mb-3 pt-2 border-t border-slate-200">
          <div class="text-xs font-semibold text-[#0F172A] mb-1">Upcoming planned tenders in scope (PINs with buyer-stated BT-127 launch date · ~2× timing lift)</div>
          <table class="w-full text-xs text-left">
            <thead><tr class="text-[#64748B]"><th class="py-1 pr-3 font-medium">Stated launch (BT-127)</th><th class="py-1 pr-3 font-medium">Country</th><th class="py-1 pr-3 font-medium">Buyer</th><th class="py-1 pr-3 font-medium">Planned procurement</th><th></th></tr></thead>
            <tbody>${pRows}</tbody></table>
          ${s.pins.length > 5 ? `<div class="text-xs text-[#64748B] mt-1">Next 5 launch dates shown; ${s.pins.length - 5} more in ${esc(PIPELINE.upcoming_pins_source || "analysis/results/pin_bt127_radar_now.csv")}</div>` : ""}</div>`;
      })();
      return openBlock + pinBlock;
    }
    function pipelineFooter(s) {
      const leadRows = s.leads.slice(0, 4).map(w => `<li><button type="button" class="underline text-[#0F172A]" onclick="openWatchModal(${WATCHLIST.indexOf(w)})">${esc(w.buyer_name)}</button> · ${esc(w.category_short || w.predicted_category)} · ${esc(fmtWindow(w.expected_window_start, w.expected_window_end))} <span class="text-[#94A3B8]">[${esc(w.playbook_id)}]</span></li>`).join("");
      return `
        <div class="flex flex-col md:flex-row md:items-start justify-between gap-3">
          <div class="text-xs text-[#334155]">${s.leads.length ? `<div class="font-semibold text-[#0F172A] mb-1">${s.leads.length} watchlist lead(s) in scope</div><ul class="space-y-0.5">${leadRows}</ul>` : `<span class="text-[#64748B]">No watchlist leads in this scope.</span>`}
            <div class="text-[#64748B] mt-1">${s.comps.length} dated past re-runs in these categories (used in each Art. 40 brief).</div></div>
          <div class="md:text-right">
            <label class="flex md:justify-end items-start gap-2 text-[10px] text-[#64748B] mb-2"><input id="confirm-nordic-scope" type="checkbox" class="mt-0.5" /> I confirm this is a Nordic-only profile (${esc(s.effectiveCountries.join(", "))}).</label>
            <button id="deploy-profile-btn" type="button" disabled class="bg-[#0F172A] text-white disabled:opacity-40 disabled:cursor-not-allowed hover:bg-black px-3.5 py-2 rounded-lg text-xs font-medium whitespace-nowrap">Deploy Maritime watchdog for this profile</button>
            <div class="text-[10px] text-[#94A3B8] mt-1 max-w-xs md:ml-auto">Stores the profile and its own memory on an existing Maritime agent box and runs the first sweep now; box wakes every 6h on 0 */6 * * * cron or on demand.</div>
          </div>
        </div>`;
    }

    // Art. 40 brief: neutral market-dialogue questions picked from facts in the TED XML (reason, lots, bids,
    // framework, procedure). Wording is deliberately non-steering: Art. 40 dialogue must not distort competition.
    function art40Questions(d) {
      const q = [];
      const add = s => { if (!q.includes(s) && q.length < 3) q.push(s); };
      const r = d.non_award_reason;
      if (r === "no-rece") add("Which requirement or qualification threshold would you consider revisiting so that more suppliers can bid in the re-run?");
      if (r === "all-rej") add("Which qualification or format requirements were most often not met, and will the re-run clarify them?");
      if (r === "one-admis" || d.bids_received === 1) add("Would you consider a longer tender period, or splitting the scope, so that more admissible tenders reach you?");
      if (r === "ins-fund") add("Is the budget or the scope being revised for the re-run, and is there an indicative value you can share?");
      if (r === "chan-need") add("How has the need changed, and is a prior information notice planned before the new call?");
      if (r === "tch-pr-error" || r === "rev-body" || r === "rev-buyer") add("Which parts of the documents will change in the corrected procedure, and when do you expect to publish it?");
      if (d.lots_without_winner > 1 || d.lots_total > 1) add("Would a different division into lots (by region or product group) suit the market better?");
      else add("Would you consider dividing the scope into lots so that specialised suppliers can bid?");
      if (d.framework) add("Would a framework with more than one supplier, or a shorter term with renewal options, fit the re-run?");
      if (d.contract_nature === "supplies") add("Which standards or interoperability requirements must offered products meet, and would equivalent standards be accepted?");
      if (d.contract_nature === "services") add("What lead time from award to service start do you need, and how will it be reflected in the timeline?");
      if (d.contract_nature === "works") add("Is the planned works timeline and site-access schedule feasible for the market, and could phasing be considered?");
      add("Do you plan a market consultation or a prior information notice before the re-run, and how can suppliers take part?");
      add("What is the expected timeline for the new procedure (publication, tender period, contract start)?");
      return q;
    }
    function briefFor(ref, d) {
      const row = (PIPELINE.open_list || []).find(r => r[7] === ref);
      const w = WATCHLIST.find(x => pubFromUrl(x.signal_url) === ref);
      const div = String(d.cpv_main || (row && row[3]) || (w && w.predicted_cpv) || "").slice(0, 2);
      // Same CPV division first, preferring the same country; never silently borrow another category.
      const comps = (PIPELINE.comparables || []).filter(c => c.div === div && c.fail_ref !== ref);
      const country = (row && row[1]) || (w && w.country) || "";
      const comp = comps.find(c => c.country === country) || comps[0] || null;
      const u = d.buyer_unit || {}, rb = d.review_body || {};
      const title = (row && row[4]) || (w && (w.signal_short || w.signal_title)) || ref;
      const lines = [];
      lines.push(`ART. 40 MARKET-DIALOGUE BRIEF: ${u.name || (row && row[2]) || "Buyer"}, ${title}`);
      lines.push(`TED ${ref} · ${d.ted_url}`);
      lines.push("");
      lines.push("1. WHY IT FAILED (TED eForms BT-142 / BT-144)");
      lines.push(`- ${d.result_status_label || "No winner"}: ${d.non_award_reason_label || "reason not stated"}`);
      if (d.bids_received != null) lines.push(`- Tenders received: ${d.bids_received}${d.lots_total > 1 ? ` · lots without winner: ${d.lots_without_winner} of ${d.lots_total}` : ""}`);
      lines.push(`- Procedure: ${d.procedure_type || "n/a"} · ${d.contract_nature || "n/a"}${d.framework ? " · framework agreement" : ""}${d.estimated_value ? ` · estimated ${fmtMoney(d.estimated_value, d.estimated_currency || "")}` : ""}`);
      if (d.scope) lines.push(`- Scope (buyer's words): ${d.scope.split(String.fromCharCode(10)).join(" ").slice(0, 280)}`);
      if (d.supplier_angle) lines.push(`- What it means for a supplier: ${d.supplier_angle}`);
      lines.push("");
      lines.push("2. OFFICIAL CONTACT ROUTE (organisation level)");
      lines.push(`- ${u.name || "Buyer"}${u.department ? `, ${u.department}` : ""}${u.city ? `, ${u.city}` : ""}`);
      if (u.website) lines.push(`- Website / procurement portal: ${u.website}`);
      if (u.shared_mailbox) lines.push(`- Shared mailbox: ${u.shared_mailbox}`);
      if (u.switchboard) lines.push(`- Switchboard: ${u.switchboard}`);
      if (u.personal_contact_withheld) lines.push("- The named procurement officer is on the TED notice; not copied here.");
      if (rb.name) lines.push(`- Review body: ${rb.name}`);
      lines.push("");
      lines.push("3. NEUTRAL QUESTIONS FOR A MARKET DIALOGUE (Art. 40, Directive 2014/24/EU)");
      art40Questions(d).forEach((x, i) => lines.push(`${i + 1}) ${x}`));
      lines.push("- Note: the buyer must share information given to one supplier with all candidates (Art. 41). Ask, don't steer the spec.");
      lines.push("");
      lines.push("4. COMPARABLE PAST RE-RUN");
      if (comp) {
        lines.push(`- ${comp.buyer} (${comp.country}): "${comp.fail_title}" failed with 0 bids on ${comp.fail_date} (TED ${comp.fail_ref}); the same buyer re-ran it on ${comp.rerun_date} (TED ${comp.rerun_ref}), ${comp.lag_days} days later.`);
        if (comps.length > 1) {
          const lags = comps.map(c => c.lag_days).sort((a, b) => a - b);
          lines.push(`- ${comps.length} dated re-runs in CPV ${div} in the corpus; median ${lags[Math.floor(lags.length / 2)]} days (range ${lags[0]}-${lags[lags.length - 1]}).`);
        }
      } else {
        lines.push(`- No dated 0-bid re-run in CPV ${div || "?"} in the local corpus (46 pairs across 17 categories).`);
      }
      lines.push(`- Pooled Nordic benchmark: 21.6% of no-winner procedures are re-run by the same buyer within 9 months (4.5% for awarded ones); not calibrated per segment. Median 2.3 months.`);
      return { text: lines.join(String.fromCharCode(10)), comps: comps.length, comp, questions: art40Questions(d) };
    }

    function art40Facts(ref, d) {
      const sources = d.field_sources || {};
      const facts = [
        ["Result status", d.result_status_label, sources.result_status || "TED eForms XML: LotResult/TenderResultCode (BT-142)"],
        ["Non-award reason", d.non_award_reason_label, sources.non_award_reason || "TED eForms XML: DecisionReasonCode (BT-144)"],
        ["Tenders received", d.bids_received == null ? "" : String(d.bids_received), sources.bids_received || "TED eForms XML: ReceivedSubmissionsStatistics"],
        ["Procedure", d.procedure_type, sources.procedure_type || "TED eForms XML: TenderingProcess/ProcedureCode"],
        ["Contract nature", d.contract_nature, sources.contract_nature || "TED eForms XML: ProcurementProject/ProcurementTypeCode"],
        ["CPV", d.cpv_main, sources.cpv_main || "TED eForms XML: MainCommodityClassification/ItemClassificationCode"],
        ["Estimated value", d.estimated_value == null ? "" : fmtMoney(d.estimated_value, d.estimated_currency || ""), sources.estimated_value || "TED eForms XML: RequestedTenderTotal/EstimatedOverallContractAmount"],
        ["Scope", d.scope, sources.scope || "TED eForms XML: ProcurementProject/Description"],
        ["Buyer unit", (d.buyer_unit || {}).name, sources.buyer_unit || "TED eForms XML: ContractingParty/Party"],
      ].filter(([, value]) => value != null && String(value).trim());
      return facts.map(([label, value, source]) => `<li class="py-2 border-t border-slate-200"><div class="font-medium text-[#0F172A]">${esc(label)}: ${esc(value)}</div><div class="text-[10px] text-[#64748B]">${esc(source)} · TED ${esc(ref)}</div></li>`).join("");
    }

    async function openBrief(ref) {
      document.getElementById("modal-meta").textContent = `Art. 40 brief · TED ${ref}`;
      document.getElementById("modal-title").textContent = "Market-dialogue brief";
      const body = document.getElementById("modal-body");
      body.innerHTML = `<p class="text-xs text-[#64748B]">Reading TED ${esc(ref)}…</p>`;
      modal.classList.remove("hidden"); modal.classList.add("flex");
      let d = NOTICE_DETAILS[ref];
      if (!d || !("procedure_type" in d)) {
        try {
          const r = await fetch(`/api/notice?ref=${encodeURIComponent(ref)}`);
          const j = await r.json();
          if (j.ok) d = j.details;
        } catch (e) { /* offline + not cached: fall through */ }
      }
      if (!d) {
        body.innerHTML = `<p class="text-sm">This notice is not in the offline cache and the local server is not reachable. ${link(`https://ted.europa.eu/en/notice/-/detail/${ref}`, "Open it on TED")}.</p>`;
        return;
      }
      const b = briefFor(ref, d);
      body.innerHTML = `
        <section class="border border-slate-200 rounded-xl p-4 bg-white">
          <h4 class="text-sm font-semibold text-[#0F172A] mb-1">Sourced TED XML facts</h4>
          <p class="text-xs text-[#64748B] mb-2">Each item cites its source field in the public notice XML.</p>
          <ul class="text-xs">${art40Facts(ref, d)}</ul>
        </section>
        <section class="border border-amber-200 bg-amber-50 rounded-xl p-4">
          <div class="flex flex-wrap items-center justify-between gap-2"><h4 class="text-sm font-semibold text-amber-950 mb-0">Generated drafting questions</h4><span class="text-[10px] font-semibold text-amber-900">Drafting aid only, not legal advice.</span></div>
          <ol class="list-decimal pl-5 mt-3 mb-0 space-y-2 text-xs text-[#334155]">${b.questions.map(q => `<li>${esc(q)}</li>`).join("")}</ol>
        </section>
        <details class="border border-slate-200 rounded-xl p-4 bg-[#F8FAFC]"><summary class="cursor-pointer text-xs font-semibold text-[#0F172A]">Show complete copy-ready brief</summary>
          <pre id="brief-text" class="mt-3 mb-0 text-xs text-[#334155] whitespace-pre-wrap leading-relaxed">${esc(b.text)}</pre>
        </details>
        <div class="flex flex-wrap items-center gap-3">
          <button id="brief-copy" type="button" class="bg-[#0F172A] text-white hover:bg-black px-3.5 py-2 rounded-lg text-xs font-medium">Copy brief</button>
          ${link(d.ted_url, "Open the TED notice")}
          <span id="brief-copied" class="text-xs text-emerald-700"></span>
        </div>
        <p class="text-[10px] text-[#64748B] mb-0">Sourced facts and generated questions are shown separately. Corpus comparisons are historical context. Drafting aid only, not legal advice. Organisation-level contact details only.</p>`;
      document.getElementById("brief-copy").addEventListener("click", async () => {
        const out = document.getElementById("brief-copied");
        try { await navigator.clipboard.writeText(b.text); out.textContent = "Copied."; }
        catch (e) {
          const range = document.createRange(); range.selectNodeContents(document.getElementById("brief-text"));
          const sel = window.getSelection(); sel.removeAllRanges(); sel.addRange(range);
          out.textContent = "Selected; press Ctrl+C.";
        }
      });
    }
    window.openBrief = openBrief;

    async function deployProfile() {
      const out = document.getElementById("deploy-profile-out");
      out.classList.remove("hidden");
      if (!currentProfile) { out.textContent = "Type what you sell first."; return; }
      if (!currentProfile.scope_confirmed) { out.textContent = "Confirm the Nordic-only scope before deploying this profile."; return; }
      out.textContent = "Writing the profile to a Maritime agent box and running its first TED sweep…";
      try {
        const r = await postMaritimeAction({action: "deploy_profile", profile: currentProfile});
        const d = await r.json();
        if (!d.ok) { out.textContent = d.reply || "Deploy failed."; return; }
        out.textContent = `${d.reply}\n\n${(d.memory && d.memory.latest_briefing) || ""}`;
      } catch (e) { out.textContent = `Deploy needs the local server (uv run python radar.py serve): ${e.message}`; }
    }

    // Organisation-level "why it failed + who to contact" block from the public TED eForms XML.
    // Named officers are never stored; a sales team opens the TED notice for the full contact point.
    function pubFromUrl(url) {
      const m = new RegExp("ted[.]europa[.]eu/.*?([0-9]{3,8}-[0-9]{4})").exec(url || "");
      return m ? m[1] : "";
    }
    function contactBlock(pub, opts) {
      const d = NOTICE_DETAILS[pub];
      if (!d) return "";
      const compact = opts && opts.compact;
      const u = d.buyer_unit || {}, rb = d.review_body || {};
      const reason = d.non_award_reason_label
        ? `<div><div class="text-xs font-semibold uppercase tracking-wide text-[#64748B] mb-1">Why it failed</div>
             <p class="mb-1 text-[#0F172A]"><strong>${esc(d.result_status_label || "No winner")}:</strong> ${esc(d.non_award_reason_label)}${d.bids_received != null ? ` · ${esc(d.bids_received)} tender(s) received` : ""}${d.lots_without_winner > 1 ? ` · ${esc(d.lots_without_winner)} of ${esc(d.lots_total)} lots` : ""}</p>
             ${d.supplier_angle ? `<p class="text-xs text-[#475569] mb-0">${esc(d.supplier_angle)}</p>` : ""}</div>`
        : "";
      const line = (label, val) => val ? `<div><span class="text-[#64748B]">${label}:</span> ${val}</div>` : "";
      const unit = u.name ? `
        <div><div class="text-xs font-semibold uppercase tracking-wide text-[#64748B] mb-1">Who to contact (organisation level)</div>
          <div class="text-xs space-y-0.5 text-[#334155]">
            <div class="font-medium text-[#0F172A]">${esc(u.name)}</div>
            ${line("Unit", esc(u.department))}
            ${line("City", esc(u.city))}
            ${line("Switchboard", esc(u.switchboard))}
            ${line("Shared mailbox", u.shared_mailbox ? `<a class="underline" href="${esc(safeMailto(u.shared_mailbox) || "#")}">${esc(u.shared_mailbox)}</a>` : "")}
            ${line("Website", u.website ? link(u.website, u.website.replace(new RegExp("^https?://"), "")) : "")}
            ${u.personal_contact_withheld ? `<div class="text-[#64748B]">Named procurement officer: on the ${link(d.ted_url, "TED notice")} (not copied here).</div>` : ""}
            ${!compact && rb.name ? `<div class="pt-1"><span class="text-[#64748B]">Review body:</span> ${esc(rb.name)}${rb.shared_mailbox ? ` · ${esc(rb.shared_mailbox)}` : ""}</div>` : ""}
          </div></div>` : "";
      if (!reason && !unit) return "";
      const briefBtn = d.result_status === "clos-nw" || d.result_status === "open-nw" || d.non_award_reason
        ? `<button type="button" onclick="openBrief('${esc(pub)}')" class="mt-3 bg-[#0F172A] text-white hover:bg-black px-3 py-1.5 rounded-lg text-xs font-medium">Generate Art. 40 brief</button>` : "";
      return `<div class="${compact ? "" : "pt-4 border-t border-slate-200 "}grid grid-cols-1 ${reason && unit ? "md:grid-cols-2" : ""} gap-4 text-sm">${reason}${unit}</div>${briefBtn}
        <p class="text-[10px] text-[#94A3B8] mt-2 mb-0">Parsed from the public TED eForms XML of ${esc(pub)} on ${esc(d.fetched_at)}. Use the official contact route; do not use it for marketing campaigns.</p>`;
    }

    const STREAMS = [
      ["ALL", "All"],
      ["PB-03", "EU Grants"],
      ["PB-04", "Gov GitHub"],
      ["PB-06", "Hiring"],
      ["PB-07", "Policy & RFI"],
      ["PB-08", "0-Bid Rescue"],
      ["PB-01", "Cascades"],
    ];

    const SUPPLIER_NEXT_STEP = {
      "PB-01": "Use the upstream award to map likely dependencies, then monitor the buyer's published plans, PINs, and open market consultations. Prepare relevant capability and delivery evidence.",
      "PB-02": "Review the public modification or VEAT record and track the buyer's procurement notices. Prepare continuity and migration evidence; engage through an official market consultation if one is offered.",
      "PB-03": "Use the grant record to understand the funded project and likely needs. Prepare technical fit and budgetary evidence, and monitor for a published PIN or open consultation.",
      "PB-04": "Map the public repository's stack to your delivery evidence and references. Monitor the buyer's procurement plans and participate only through published or open engagement channels.",
      "PB-05": "Review the published award and contract term, then prepare a differentiated, interoperable offer. Use any public market consultation to explain viable alternatives fairly.",
      "PB-06": "Map the public role or programme scope to your capabilities. Track the buyer's published plans and prepare to respond to any open market engagement.",
      "PB-07": "Follow the public mandate or PIN timeline, prepare relevant delivery evidence, and contribute through announced hearings or open consultations.",
      "PB-08": "Read the failed tender and result notice to understand participation barriers. Monitor for a corrected call and provide feedback only through an official consultation."
    };

    function renderLiveStory() {
      const lead = WATCHLIST.find(w => w.playbook_id === "PB-08" && /stockholm/i.test(w.buyer_name))
        || WATCHLIST.find(w => w.playbook_id === "PB-08");
      const rule = RULES.find(r => r.playbook_id === "PB-08");
      const comparison = CASES.find(c => c.playbook_id === "PB-08" && c.outcome === "hit" && /city of helsinki/i.test(c.buyer_name))
        || CASES.find(c => c.playbook_id === "PB-08" && c.outcome === "hit" && /helsinki/i.test(c.buyer_name))
        || CASES.find(c => c.playbook_id === "PB-08" && c.outcome === "hit");
      if (!lead) {
        document.getElementById("story-title").textContent = "No current zero-bid lead is available in this snapshot.";
        document.getElementById("story-summary").textContent = "Open More Leads or run a TED scan to inspect the saved public signals.";
        return;
      }
      const windowText = `${lead.expected_window_start} to ${lead.expected_window_end}`;
      document.getElementById("story-rule-label").textContent = `${lead.playbook_id} · ${lead.buyer_name} · signal ${lead.signal_date}`;
      const tenderLabel = /stockholm/i.test(lead.buyer_name) ? "battery framework tender" : `${lead.category_short || "public tender"} procurement`;
      document.getElementById("story-title").textContent = `${lead.buyer_name}'s ${tenderLabel} closed with zero bids.`;
      document.getElementById("story-summary").textContent = `The result notice was published ${lead.signal_date}. The local TED corpus has no later same-category call from this buyer as of ${SUMMARY.generated_at}; the modeled watch window is ${windowText}. This is an open lead, not a claim that a replacement is certain.`;
      document.getElementById("story-description").textContent = (lead.signal_description || lead.signal_title).split(" | ")[0].trim();
      document.getElementById("story-source-link").href = safeExternalUrl(lead.signal_url) || "#";
      const scNoWinner = SCORECARD && (SCORECARD.rules || []).find(x => x.id === "no_winner");
      const hitRate = scNoWinner && has(scNoWinner.hit_rate) ? (scNoWinner.hit_rate * 100).toFixed(1) : (rule ? (rule.test_precision * 100).toFixed(1) : "—");
      const baseline = scNoWinner && has(scNoWinner.baseline_rate) ? (scNoWinner.baseline_rate * 100).toFixed(1) : (rule ? (rule.baseline_rate * 100).toFixed(1) : "—");
      const lift = scNoWinner && has(scNoWinner.lift) ? `${Number(scNoWinner.lift).toFixed(1)}×` : (rule ? `${Number(rule.lift).toFixed(2)}×` : "—");
      const sampleLabel = scNoWinner && scNoWinner.n_events
        ? `Strict title-matched re-run rate · n=${Number(scNoWinner.n_events).toLocaleString()} Nordic procedures`
        : `Holdout hit rate · ${rule ? `${rule.test_hits}/${rule.test_n} signals` : "sample unavailable"}`;
      const engineSub = rule ? ` (broader same-CPV buyer activity in PB-08: ${(rule.test_precision * 100).toFixed(1)}%, ${rule.test_hits}/${rule.test_n})` : "";
      document.getElementById("story-metrics").innerHTML = `
        <div class="border border-slate-200 rounded-xl p-4"><div class="text-2xl font-bold text-[#0F172A]">${hitRate}%</div><div class="text-xs text-[#64748B]">${esc(sampleLabel)}</div></div>
        <div class="border border-slate-200 rounded-xl p-4"><div class="text-2xl font-bold text-[#0F172A]">${baseline}%</div><div class="text-xs text-[#64748B]">Awarded-procedure comparator</div></div>
        <div class="border border-slate-200 rounded-xl p-4"><div class="text-2xl font-bold text-[#0F172A]">${lift}</div><div class="text-xs text-[#64748B]">Lift vs comparator${esc(engineSub)}</div></div>`;
      document.getElementById("story-next-step").innerHTML = `${contactBlock(pubFromUrl(lead.signal_url), {compact: true})}<div class="mt-4"><strong class="text-[#0F172A]">What to do next:</strong> ${esc(SUPPLIER_NEXT_STEP[lead.playbook_id] || "Review the notice and monitor the buyer's published procurement channels.")}</div>`;
      const comparisonEl = document.getElementById("story-comparison");
      comparisonEl.innerHTML = comparison
        ? `<p><strong>${esc(comparison.buyer_name)}</strong> had a comparable zero-bid signal on ${esc(comparison.signal_date)}, followed by a same-category tender on ${esc(comparison.tender_date)} (${Number(comparison.lead_time_days)} days later).</p>${link(comparison.tender_url, "Open the later TED notice " + comparison.tender_pub_number)}<p class="text-xs text-[#64748B] mt-2 mb-0">This is a separate historical buyer example, not the future outcome of the Stockholm lead.</p>`
        : `<p>No PB-08 hit example was selected for this snapshot. Open Past Proof to inspect the full test sample.</p>`;
    }

    let watchFilter = "ALL";
    let watchShowAll = false;
    let watchShowRejected = false;
    let proofFilter = "ALL";
    let proofShowAll = false;
    let lastScanSignals = [];
    let apiSessionToken = null;

    function esc(s) {
      return String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
    }

    function safeExternalUrl(raw) {
      const value = String(raw || "").trim();
      if (!/^https?:\\/\\//i.test(value)) return "";
      try {
        const parsed = new URL(value);
        if (!["http:", "https:"].includes(parsed.protocol) || parsed.username || parsed.password) return "";
        return parsed.href;
      } catch (e) { return ""; }
    }

    function safeMailto(raw) {
      const value = String(raw || "").trim();
      return /^[A-Z0-9._%+-]+@[A-Z0-9.-]+\\.[A-Z]{2,}$/i.test(value) ? `mailto:${value}` : "";
    }

    async function postMaritimeAction(payload) {
      if (!apiSessionToken) {
        const sessionResponse = await fetch("/api/session", {cache: "no-store"});
        if (!sessionResponse.ok) throw new Error("Local session unavailable; start radar.py serve.");
        const session = await sessionResponse.json();
        apiSessionToken = session.token;
      }
      return fetch("/api/maritime/action", {
        method: "POST",
        headers: {"Content-Type": "application/json", "X-Session-Token": apiSessionToken},
        body: JSON.stringify(payload)
      });
    }

    function fmtWindow(startStr, endStr) {
      if (!startStr || !endStr) return "";
      const m = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
      const s = startStr.split("-"), e = endStr.split("-");
      return `${m[Number(s[1])-1]} '${s[0].slice(2)} – ${m[Number(e[1])-1]} '${e[0].slice(2)}`;
    }

    const pct = x => (x === null || x === undefined) ? "–" : `${(x * 100).toFixed(1)}%`;
    const num = x => (x === null || x === undefined) ? "–" : x;
    const has = x => x !== null && x !== undefined;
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
        `${h.signals_tested} public signals tested against a placebo or comparison group; ${h.signals_passed} predict when a tender is coming. Every number links to dated TED notices.`;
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
        <div class="text-xs text-[#64748B] whitespace-nowrap">Signals that predict timing</div>
      </div>
      <div class="bg-[#F8FAFC] border border-slate-200 rounded-xl px-4 py-3.5">
        <div class="text-xl font-bold tracking-tight text-[#0F172A]">${Number(h.open_live_count).toLocaleString()}</div>
        <div class="text-xs text-[#64748B] whitespace-nowrap">Open no-winner procedures now</div>
      </div>`;
    } else document.getElementById("stat-grid").innerHTML = `
      <div class="bg-[#0F172A] text-white rounded-xl px-4 py-3.5">
        <div class="text-xl font-bold tracking-tight">+${num(hm.median_playbook_lead_days ?? hm.median_advance_warning_days)}d</div>
        <div class="text-xs text-slate-300 whitespace-nowrap">Median lead before drop</div>
      </div>
      <div class="bg-[#F8FAFC] border border-slate-200 rounded-xl px-4 py-3.5">
        <div class="text-xl font-bold tracking-tight text-[#0F172A]">${has(hm.mean_lift_vs_baseline) ? hm.mean_lift_vs_baseline + "×" : `${hm.playbooks_validated} rules`}</div>
        <div class="text-xs text-[#64748B] whitespace-nowrap">${has(hm.mean_lift_vs_baseline) ? "Lift over baseline" : "Playbooks validated"}</div>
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

    // Lead-level badge: the proven planning-notice rule covers only TED PINs that state a launch date (BT-127).
    // Ministry mandates (Hankeikkuna) and PINs without a stated date were never timing-tested.
    function leadMeta(w) {
      if (w.playbook_id === "PB-07" && !w.planned_date) {
        return { rank: 1, label: "Not timing-tested", cls: "bg-slate-50 text-[#64748B] border-slate-200",
                 note: "Ministry project or planning notice without a stated launch date. Only notices that state a launch date were tested (~2× more likely to land near it)." };
      }
      return placeboMeta(w.playbook_id);
    }

    function placeboMeta(playbookId) {
      const scRule = SCORECARD && (SCORECARD.rules || []).find(x => x.engine_rule === playbookId);
      if (scRule) {
        if (scRule.tier === "use") return { rank: 0, label: "Use · proven timing", cls: "bg-emerald-50 text-emerald-700 border-emerald-200", note: scRule.verdict };
        if (scRule.tier === "who") return { rank: 1, label: "Who to watch", cls: "bg-amber-50 text-amber-700 border-amber-200", note: "Identifies active buyers, not exact tender month." };
        if (scRule.tier === "not_proven") return { rank: 2, label: "Rejected by placebo", cls: "bg-slate-50 text-[#64748B] border-slate-200", note: `Placebo check rejected timing claim (${scRule.verdict}).` };
      }
      return { rank: 1, label: "Monitor", cls: "bg-slate-50 text-[#64748B] border-slate-200", note: "" };
    }

    // 2. Watchlist Single-Row Renderer (sorted by placebo tier: proven Use leads first; rejected hidden by default under ALL)
    function renderWatchlist() {
      buildChips("watch-chips", watchFilter, id => { watchFilter = id; watchShowAll = false; renderWatchlist(); });
      const q = document.getElementById("watch-search").value.trim().toLowerCase();
      const allMatching = WATCHLIST.filter(w => {
        if (watchFilter !== "ALL" && w.playbook_id !== watchFilter) return false;
        if (!q) return true;
        return (w.buyer_name + " " + (w.signal_short || w.signal_title) + " " + (w.category_short || "") + " " + w.country).toLowerCase().includes(q);
      }).sort((a, b) => (leadMeta(a).rank - leadMeta(b).rank) || String(b.signal_date || "").localeCompare(String(a.signal_date || "")));

      const hiddenRejectedCount = (watchFilter === "ALL" && !watchShowRejected)
        ? allMatching.filter(w => leadMeta(w).rank >= 2).length
        : 0;
      const filtered = (watchFilter === "ALL" && !watchShowRejected)
        ? allMatching.filter(w => leadMeta(w).rank < 2)
        : allMatching;

      const shown = watchShowAll ? filtered : filtered.slice(0, 12);
      const rowsEl = document.getElementById("watch-rows");
      if (!shown.length) {
        rowsEl.innerHTML = `<div class="px-5 py-6 text-sm text-[#64748B]">No matching leads.</div>`;
      } else {
        rowsEl.innerHTML = shown.map(w => {
          const idx = WATCHLIST.indexOf(w);
          const pm = leadMeta(w);
          return `
          <button type="button" onclick="openWatchModal(${idx})" class="w-full text-left px-5 py-3.5 hover:bg-[#F8FAFC] transition-colors grid grid-cols-1 md:grid-cols-12 gap-2 md:gap-4 items-center">
            <div class="md:col-span-3 min-w-0">
              <div class="text-sm font-medium text-[#0F172A] truncate">${esc(w.buyer_name)}</div>
              <div class="flex flex-wrap items-center gap-1.5 mt-0.5 text-xs text-[#64748B]"><span class="whitespace-nowrap">${esc(w.country)} · ${esc(w.stream_label || w.playbook_id)}</span><span class="text-[10px] font-medium border rounded px-1.5 py-0 whitespace-nowrap ${pm.cls}">${esc(pm.label)}</span></div>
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
      const btns = [];
      if (!watchShowAll && filtered.length > 12) {
        btns.push(`<button type="button" class="text-xs text-[#64748B] underline hover:text-[#0F172A]" onclick="showAllWatch()">Show all ${filtered.length} active leads</button>`);
      }
      if (hiddenRejectedCount > 0) {
        btns.push(`<button type="button" class="text-xs text-[#64748B] underline hover:text-[#0F172A]" onclick="toggleWatchRejected(true)">Show ${hiddenRejectedCount} leads from placebo-rejected rules (audit only)</button>`);
      } else if (watchFilter === "ALL" && watchShowRejected) {
        btns.push(`<button type="button" class="text-xs text-[#64748B] underline hover:text-[#0F172A]" onclick="toggleWatchRejected(false)">Hide placebo-rejected rules</button>`);
      }
      moreWrap.innerHTML = btns.join(" · ");
    }
    window.showAllWatch = () => { watchShowAll = true; renderWatchlist(); };
    window.toggleWatchRejected = (val) => { watchShowRejected = Boolean(val); if (val) watchShowAll = true; renderWatchlist(); };
    document.getElementById("watch-search").addEventListener("input", renderWatchlist);

    // 3. Past Proof Single-Row Timeline Renderer
    function renderProofs() {
      buildChips("proof-chips", proofFilter, id => { proofFilter = id; proofShowAll = false; renderProofs(); });
      const q = document.getElementById("proof-search").value.trim().toLowerCase();
      const filtered = CASES.filter(c => {
        if (placeboMeta(c.playbook_id).rank >= 2) return false;  // rejected by the placebo test: not shown as proof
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
              <span class="text-xs font-semibold ${c.outcome === "miss" ? "text-rose-800" : "text-[#0F172A]"} bg-[#F8FAFC] border border-slate-200 rounded-md px-2 py-0.5 whitespace-nowrap">${c.outcome === "miss" ? `MISS · through ${esc(c.window_end_date)}` : `HIT · +${c.lead_time_days}d`}</span>
            </div>
            <div class="md:col-span-4 min-w-0">
              <div class="text-sm text-[#0F172A] truncate">${c.outcome === "miss" ? "No qualifying tender in local corpus" : esc(c.tender_short || c.tender_title)}</div>
              <div class="text-xs text-[#64748B] whitespace-nowrap">${c.outcome === "miss" ? `Observed window ${esc(c.window_start_date)} to ${esc(c.window_end_date)}` : `${esc(c.tender_date)} · ${esc(c.category_short || "")}`}</div>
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

    // 4. Rules Table Renderer (collapsed audit view; badges synced to placebo scorecard)
    function renderRules() {
      const orderedRules = [...RULES].sort((a, b) => (placeboMeta(a.playbook_id).rank - placeboMeta(b.playbook_id).rank) || a.playbook_id.localeCompare(b.playbook_id));
      document.getElementById("rules-rows").innerHTML = orderedRules.map(r => {
        const idx = RULES.indexOf(r);
        const pm = placeboMeta(r.playbook_id);
        return `
        <button type="button" onclick="openRuleModal(${idx})" class="w-full text-left px-5 py-3.5 hover:bg-[#F8FAFC] transition-colors grid grid-cols-1 md:grid-cols-12 gap-2 md:gap-4 items-center">
          <div class="md:col-span-2"><div class="text-xs font-semibold text-[#0F172A] whitespace-nowrap">${esc(r.playbook_id)}</div><span class="inline-flex mt-1 text-[10px] font-medium border rounded px-1.5 py-0.5 whitespace-nowrap ${pm.cls}">${esc(pm.label)}</span></div>
          <div class="md:col-span-5 text-sm font-medium text-[#0F172A] truncate">${esc(r.name)}</div>
          <div class="md:col-span-2 md:text-right text-sm text-[#334155] whitespace-nowrap">${(r.test_precision * 100).toFixed(1)}% <span class="text-xs text-[#64748B]">(${r.test_hits}/${r.test_n}; base ${(r.baseline_rate * 100).toFixed(1)}%)</span></div>
          <div class="md:col-span-1 md:text-right text-sm font-semibold text-[#0F172A] whitespace-nowrap">${r.lift}×</div>
          <div class="md:col-span-2 md:text-right text-sm text-[#475569] whitespace-nowrap">+${r.median_lead_days}d →</div>
        </button>
      `;
      }).join("");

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
      const safe = safeExternalUrl(url);
      return safe ? `<a href="${esc(safe)}" target="_blank" rel="noopener noreferrer" class="underline text-[#0F172A]">${esc(label)} ↗</a>` : esc(label || "");
    }

    function renderScorecardStory() {
      const card = document.getElementById("story-card");
      const s = SCORECARD && SCORECARD.story;
      if (!s) {
        card.innerHTML = `<p class="text-sm text-[#64748B] mb-0">No outputs/scorecard.json yet. Open More Leads.</p>`;
        return;
      }
      const val = s.value ? `${s.currency} ${Number(s.value).toLocaleString()}` : "";
      card.innerHTML = `
        <div class="flex items-center gap-2 mb-2"><span class="text-[10px] uppercase tracking-wider font-semibold text-white bg-[#0F172A] rounded-full px-2 py-1">1 · Lead story</span><span class="text-xs text-[#64748B]">Numbers tested on 4,761 past Nordic procedures</span></div>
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
        <div class="mb-5">${contactBlock(String(s.signal_ref || ""), {})}</div>
        <div class="font-semibold text-sm text-[#0F172A] mb-1.5">What the supplier does now</div>
        <ul class="space-y-1 text-sm text-[#475569]">${(s.next_steps || []).map(x => `<li>✓ ${esc(x)}</li>`).join("")}</ul>`;
    }

    // Plain column names for the live lists (CSV headers stay as they are for scripts).
    const COL_LABEL = { pub: "Published", planned: "Planned launch", predicted_end: "Contract ends", country: "Country", buyer: "Buyer",
      div: "Category", title_short: "Tender", winner: "Current supplier", value: "Value", currency: "Currency", nid: "TED notice",
      award: "TED award", pin: "TED notice", bt144: "Why it failed", bids: "Bids", renewals: "Renewals", score: "Score", months_to_end: "Months to end" };
    const HIDE_COLS = new Set(["div", "d", "ren"]);
    const REASON_PLAIN = { "one-admis": "Only one valid bid", "tch-pr-error": "Buyer's procedural error", "rev-buyer": "Reversed after a complaint",
      "rev-body": "Overturned by review body", "all-rej": "All bids rejected", "chan-need": "Buyer's needs changed", "ins-fund": "Not enough funding",
      "no-rece": "No bids received", "no-signed": "Winner refused to sign", "mixed": "Different reasons per lot", "other": "Other reason", "unpublished": "No reason stated" };

    function renderLiveLists() {
      const el = document.getElementById("live-lists");
      const lists = (SCORECARD && SCORECARD.live_lists) || [];
      el.innerHTML = lists.map(l => {
        const rows = LIVE_ROWS[l.id] || [];
        const cols = rows.length ? Object.keys(rows[0]).filter(c => !HIDE_COLS.has(c)) : [];
        const body = rows.length ? `
          <div class="overflow-x-auto"><table class="w-full text-left border-collapse text-xs">
            <thead><tr class="border-b border-slate-200 text-[#64748B]">${cols.map(c => `<th class="py-2 px-4 font-medium whitespace-nowrap">${esc(COL_LABEL[c] || c)}</th>`).join("")}</tr></thead>
            <tbody class="divide-y divide-slate-200">${rows.map(r => `<tr>${cols.map(c => {
              const v = r[c];
              const cell = (c === "nid" || c === "award" || c === "pin") && v ? link(`https://ted.europa.eu/en/notice/-/detail/${v}`, v)
                : (c === "bt144" || c === "reason") && v ? esc(REASON_PLAIN[v] || v) : esc(v ?? "");
              return `<td class="py-2 px-4 text-[#334155] whitespace-nowrap">${cell}</td>`;
            }).join("")}</tr>`).join("")}</tbody>
          </table></div>` : `<div class="px-5 py-4 text-xs text-[#64748B]">${esc(l.path)} not found on this machine (merge the analysis branch).</div>`;
        return `
        <div class="border border-slate-200 rounded-2xl overflow-hidden bg-white">
          <div class="px-5 py-3 bg-[#F8FAFC] border-b border-slate-200 flex items-center justify-between gap-3">
            <span class="text-xs font-semibold text-[#0F172A]">${esc(l.title)} · ${Number(l.count).toLocaleString()}</span>
            <span class="text-xs text-[#64748B]">${esc(l.note || "")}</span>
          </div>${body}
        </div>`;
      }).join("");
    }

    // 4c. Scorecard renderers: tiered rules
    function ruleNumbers(r) {
      if (r.tier === "who" && has(r.lift)) {
        return `<span class="text-xs text-[#64748B]">These buyers tender ${r.lift}× as often as similar-size buyers in the same country${has(r.hit_rate) && has(r.baseline_rate) ? ` (${pct(r.hit_rate)} vs ${pct(r.baseline_rate)})` : ""}. <strong class="text-[#475569] font-medium">Does not predict when</strong> (same-buyer timing ≈ 1.0×).</span>`;
      }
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

    function verdictClass(tier, verdict) {
      if (tier === "use" || String(verdict || "").toLowerCase().startsWith("use")) return "bg-emerald-50 text-emerald-700 border-emerald-200";
      if (tier === "not_proven") return "bg-slate-50 text-[#64748B] border-slate-200";
      return "bg-amber-50 text-amber-700 border-amber-200";
    }

    function renderTiers() {
      const el = document.getElementById("rules-tiers");
      if (!SCORECARD) { el.innerHTML = ""; return; }
      document.getElementById("engine-rules-title").textContent = "Original 8-stream engine numbers (lift vs buyer baseline, before placebo testing — click to expand)";
      const groupedIds = new Set(((SCORECARD.signal_counting && SCORECARD.signal_counting.grouped_rows) || []).map(g => g.id));
      const sigCount = rs => rs.reduce((acc, r) => acc + (groupedIds.has(r.id) ? 2 : 1), 0);
      const summaryBanner = `<div class="bg-[#F8FAFC] border border-slate-200 rounded-xl px-4 py-2.5 text-xs text-[#334155]">
        <strong class="text-[#0F172A]">How the 18 tested signals add up:</strong>
        <strong>3 pass</strong>: they predict <em>when</em> to call
        · <strong>6</strong> <em>Who to watch</em>: they show which buyers will buy or sign, not when (buyer reforms: 2 reforms, examples only, not a tested lift)
        · <strong>9</strong> <em>Tested &amp; rejected</em> across 8 rows (<em>Buyer size; advisor hired first</em> are 2 signals in 1 row).
      </div>`;
      el.innerHTML = summaryBanner + TIERS.map(([tier, title, sub]) => {
        const rs = SCORECARD.rules.filter(r => r.tier === tier);
        if (!rs.length) return "";
        const nSigs = sigCount(rs);
        const countLabel = tier === "use"
          ? `${nSigs} signals · Use #1–#3`
          : tier === "who"
            ? `${nSigs} signals`
            : nSigs !== rs.length
              ? `${nSigs} signals in ${rs.length} rows`
              : `${nSigs} signals`;
        return `
        <div>
          <div class="flex items-baseline justify-between gap-3 mb-2">
            <h2 class="text-base font-semibold tracking-tight text-[#0F172A]">${esc(title)} <span class="text-xs font-normal text-[#64748B]">(${esc(countLabel)})</span></h2>
            <span class="text-xs text-[#64748B] hidden md:inline">${esc(sub)}</span>
          </div>
          <div class="border border-slate-200 rounded-2xl overflow-hidden bg-white divide-y divide-slate-200">
            ${rs.map(r => `
            <div class="px-5 py-3.5">
              <div class="flex flex-wrap items-center justify-between gap-2 mb-1">
                <div class="text-sm font-medium text-[#0F172A]">${esc(r.name)}${groupedIds.has(r.id) ? ` <span class="text-xs font-normal text-[#64748B]">· 2 signals grouped in 1 row</span>` : ""}${r.engine_rule ? ` <span class="text-xs text-[#64748B]">· ${esc(r.engine_rule)}${r.engine_lift && r.source !== "engine" ? ` (engine said ${r.engine_lift}×)` : ""}</span>` : ""}</div>
                <span class="text-xs font-medium border rounded-md px-2 py-0.5 whitespace-nowrap ${verdictClass(tier, r.verdict)}">${esc(r.verdict)}</span>
              </div>
              <div class="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-[#475569]">${ruleNumbers(r)}</div>
          ${r.example_selection ? `<div class="text-xs text-[#64748B] mt-1">Example selection: ${esc(r.example_selection)}</div>` : ""}
              ${r.heldout ? `<div class="text-xs text-[#64748B] mt-1">Held-out: ${r.heldout_passed === true ? "✓ " : r.heldout_passed === false ? "✗ " : ""}${esc(r.heldout)}</div>` : ""}
              ${r.sample ? `<div class="text-xs text-[#64748B] mt-0.5">${esc(r.sample)}</div>` : ""}
            </div>`).join("")}
          </div>
        </div>`;
      }).join("");
    }

    // 4d. Scorecard renderers: hits next to misses
    function exampleRow(e, isHit) {
        const signalDateLabel = e.signal_date ? `Signal date ${e.signal_date}` : e.predicted_end_date ? `Predicted contract end ${e.predicted_end_date}` : "Signal date unavailable";
      const tender = isHit
        ? `${link(e.tender_url, e.tender_ref || "")} <span class="text-[#64748B]">${esc(e.tender_date || "")}</span><div class="text-[#334155] truncate">${esc(e.tender_title || "")}</div>`
        : `<span class="text-[#64748B]">${esc(e.note || "No re-tender found")}</span>`;
      return `
        <div class="px-4 py-2.5 grid grid-cols-1 md:grid-cols-12 gap-2 text-xs items-center">
          <div class="md:col-span-1"><span class="font-semibold ${isHit ? "text-emerald-700" : "text-[#64748B]"}">${isHit ? "Hit" : "Miss"}</span></div>
          <div class="md:col-span-3 min-w-0"><div class="font-medium text-[#0F172A] truncate">${esc(e.buyer)}</div><div class="text-[#64748B]">${esc(e.country || "")}</div></div>
          <div class="md:col-span-4 min-w-0">${e.signal_ref ? link(e.signal_url, e.signal_ref) + " " : ""}<span class="text-[#64748B]">${esc(signalDateLabel)}</span><div class="text-[#334155] truncate">${esc(e.signal_title || "")}</div></div>
          <div class="md:col-span-1 text-center">${isHit && e.lag_days ? `<span class="font-semibold text-[#0F172A]">+${e.lag_days}d</span>` : ""}</div>
          <div class="md:col-span-3 min-w-0">${tender}</div>
        </div>`;
    }

    function renderProofScorecard() {
      const el = document.getElementById("proof-scorecard");
      if (!SCORECARD) { el.innerHTML = ""; return; }
      // Rejected rules get no example hits: showing hits for a rule that failed would look like cherry-picking.
      const withEx = SCORECARD.rules.filter(r => r.tier !== "not_proven" && r.examples && ((r.examples.hits || []).length || (r.examples.misses || []).length));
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
            ${!misses.length && missNote ? `<div class="px-4 py-2.5 text-xs text-[#64748B]">Misses: ${esc(missNote)}</div>` : ""}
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
      const pm = leadMeta(w);
      document.getElementById("modal-meta").textContent = `${w.playbook_id} · ${pm.label} · ${w.buyer_name} (${w.country}) · ${fmtWindow(w.expected_window_start, w.expected_window_end)}`;
      document.getElementById("modal-title").textContent = w.category_short || w.predicted_category;
      const whyList = (w.why_flagged || []).map(x => `<li>• ${esc(x)}</li>`).join("");
      const actList = (pb.action_steps || []).map(x => `<li>✓ ${esc(x)}</li>`).join("");
      document.getElementById("modal-body").innerHTML = `
        <div>
          <div class="font-semibold text-[#0F172A] mb-1">Public Signal (${esc(w.signal_date)})</div>
          <p class="mb-2">${esc(w.signal_title)}</p>
          <a href="${esc(safeExternalUrl(w.signal_url) || "#")}" target="_blank" rel="noopener" class="text-xs underline text-[#0F172A]">Open primary source (${esc(w.signal_source)}) ↗</a>
        </div>
        <ul class="space-y-1 text-[#475569]">${whyList}</ul>
        ${contactBlock(pubFromUrl(w.signal_url), {})}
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
      const isMiss = c.outcome === "miss";
      document.getElementById("modal-meta").textContent = `Out-of-time test · ${c.playbook_id} · ${c.buyer_name} (${c.country}) · ${isMiss ? "MISS" : `+${c.lead_time_days}d lead`}`;
      document.getElementById("modal-title").textContent = isMiss ? `${c.signal_date} · no qualifying tender by ${c.window_end_date}` : `${c.signal_date} → ${c.tender_date}`;
      const steps = (c.rule_trace || []).map(st => `<li>✓ ${esc(st)}</li>`).join("");
      document.getElementById("modal-body").innerHTML = `
        <div>
          <div class="font-semibold text-[#0F172A] mb-1">Signal (Date X: ${esc(c.signal_date)})</div>
          <p class="mb-1">${esc(c.signal_title)}</p>
          <a href="${esc(safeExternalUrl(c.signal_url) || "#")}" target="_blank" rel="noopener" class="text-xs underline text-[#0F172A]">Open source (${esc(c.signal_source)}) ↗</a>
        </div>
        ${isMiss ? `<div class="border border-rose-200 bg-rose-50 rounded-xl p-3"><div class="font-semibold text-rose-900 mb-1">Miss · fully observed window</div><p class="mb-1">${esc(c.miss_reason || "No qualifying same-buyer tender was found in this corpus during the stated window.")}</p><p class="text-xs mb-0">${esc(c.window_start_date)} to ${esc(c.window_end_date)} · no future outcome is implied beyond this window.</p></div>` : `<div><div class="font-semibold text-[#0F172A] mb-1">TED Tender (Date Y: ${esc(c.tender_date)})</div><p class="mb-1">${esc(c.tender_title)}</p><a href="${esc(safeExternalUrl(c.tender_url) || "#")}" target="_blank" rel="noopener" class="text-xs underline text-[#0F172A]">Open TED ${esc(c.tender_pub_number)} ↗</a></div>`}
        <div class="pt-3 border-t border-slate-200">
          <div class="font-semibold text-[#0F172A] mb-1.5">Traceable Rule Steps</div>
          <ul class="space-y-1 text-[#475569]">${steps}</ul>
        </div>
        ${isMiss ? "" : `<div class="pt-3 border-t border-slate-200">
          <div class="font-semibold text-[#0F172A] mb-1">Potential supplier next step</div>
          <p class="mb-0 text-[#475569]">${esc(SUPPLIER_NEXT_STEP[c.playbook_id] || "Monitor published procurement information and prepare a compliant response.")}</p>
          <p class="mt-2 mb-0 text-xs text-[#64748B]">Use public plans and open consultation channels; this is a lead, not evidence that a tender is certain.</p>
        </div>`}
      `;
      modal.classList.remove("hidden");
      modal.classList.add("flex");
    };

    window.openRuleModal = function(idx) {
      const r = RULES[idx];
      const ci = r.ci_95 || [0, 0];
      const pm = placeboMeta(r.playbook_id);
      document.getElementById("modal-meta").textContent = `${r.playbook_id} · ${r.category}`;
      document.getElementById("modal-title").textContent = r.name;
      document.getElementById("modal-body").innerHTML = `
        <div class="border border-slate-200 rounded-xl p-3 bg-[#F8FAFC]"><span class="font-semibold text-[#0F172A]">Placebo verdict: ${esc(pm.label)}</span><p class="text-xs mt-1 mb-0">${esc(pm.note || r.tier_reason || "Original engine metric shown below for comparison.")}</p></div>
        <div class="bg-[#F8FAFC] border border-slate-200 rounded-xl p-3.5 text-xs font-mono text-[#0F172A]">${esc(r.trigger_formula)}</div>
        <p class="mb-0">${esc(r.causal_mechanism)}</p>
        <div class="pt-3 border-t border-slate-200 flex flex-wrap gap-6 text-xs text-[#475569]">
          <span>Hit rate: <strong class="text-[#0F172A]">${(r.test_precision*100).toFixed(1)}%</strong> (${(ci[0]*100).toFixed(1)}–${(ci[1]*100).toFixed(1)}% CI)</span>
          <span>Holdout: <strong class="text-[#0F172A]">${r.test_hits}/${r.test_n}</strong></span>
          <span>Lift: <strong class="text-[#0F172A]">${r.lift}×</strong></span>
          <span>Baseline: <strong class="text-[#0F172A]">${(r.baseline_rate*100).toFixed(1)}%</strong></span>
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
      const ref = s.pub_number || pubFromUrl(s.signal_url);
      document.getElementById("modal-meta").textContent = `${s.rule_badge || s.playbook_id} · ${s.buyer_name} · ${s.expected_window}`;
      document.getElementById("modal-title").textContent = s.category_short || s.predicted_category;
      const trace = (s.trace || []).map(x => `<li>• ${esc(x)}</li>`).join("");
      const steps = (pb.action_steps || []).map(x => `<li>✓ ${esc(x)}</li>`).join("");
      const briefBtn = s.playbook_id === "PB-08" && ref
        ? `<button type="button" onclick="openBrief('${esc(ref)}')" class="bg-[#0F172A] text-white hover:bg-black px-3 py-1.5 rounded-lg text-xs font-medium">Generate Art. 40 brief</button>`
        : "";
      document.getElementById("modal-body").innerHTML = `
        <div>
          <p class="mb-2">${esc(s.signal_title)}</p>
          <div class="flex flex-wrap items-center gap-3">
            ${briefBtn}
            <a href="${esc(safeExternalUrl(s.signal_url) || "#")}" target="_blank" rel="noopener" class="text-xs underline text-[#0F172A]">Open TED trigger notice ↗</a>
          </div>
        </div>
        <ul class="space-y-1 text-[#475569]">${trace}</ul>
        ${ref ? contactBlock(ref, {}) : ""}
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
        if (target === "maritime") refreshMaritimeStatus();
      });
    });
    document.getElementById("story-proof-btn").addEventListener("click", () => {
      proofFilter = "PB-08";
      proofShowAll = false;
      renderProofs();
      document.querySelector('.tab-btn[data-tab="proof"]').click();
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
        let srcLabel = "live TED notices";
        if (data.cache_status === "saved_demo") {
          srcLabel = `saved demo snapshot as of ${data.cache_as_of}${data.fallback_reason ? ` (${data.fallback_reason})` : ""}`;
        } else if (data.cache_status === "cached" || data.cached) {
          srcLabel = `saved scan from ${data.cached_at || data.cache_as_of}${data.fallback_reason ? ` (${data.fallback_reason})` : ""}`;
        } else if (data.cache_status === "unavailable") {
          srcLabel = `unavailable (${data.fallback_reason || data.error || "no response"})`;
        }
        const countTxt = data.notices_scanned == null ? "saved corpus" : `${data.notices_scanned} notices`;
        const hist = data.historical_proofs || [];
        statusEl.textContent = `Scanned ${countTxt} (${srcLabel}) for "${data.query}" using only placebo-validated Use rules · ${lastScanSignals.length} open trigger(s) · ${hist.length} historical pair(s).`;
        const openHtml = lastScanSignals.length
          ? `<div class="px-4 py-2 bg-[#F8FAFC] border-b border-slate-200 text-xs font-semibold text-[#0F172A]">Open pre-tender triggers (${lastScanSignals.length} · proven Use rules only)</div>`
            + lastScanSignals.map((s, idx) => `
            <button type="button" onclick="openScanModal(${idx})" class="w-full text-left px-4 py-3 hover:bg-[#F8FAFC] transition-colors grid grid-cols-1 md:grid-cols-12 gap-2 items-center border-b border-slate-100 last:border-b-0">
              <div class="md:col-span-2 flex flex-col items-start gap-0.5"><span class="text-[10px] font-medium border rounded px-1.5 py-0.5 bg-emerald-50 text-emerald-700 border-emerald-200 whitespace-nowrap">${esc(s.rule_badge || "Use · proven")}</span><span class="text-[11px] text-[#64748B]">${esc(s.signal_date || "")}</span></div>
              <div class="md:col-span-5 text-sm text-[#0F172A] font-medium truncate">${esc(s.signal_short || s.signal_title)}</div>
              <div class="md:col-span-3 text-xs text-[#475569] truncate">${esc(s.category_short || s.predicted_category)}</div>
              <div class="md:col-span-2 md:text-right text-xs text-[#64748B] whitespace-nowrap">${esc(s.expected_window)} →</div>
            </button>`).join("")
          : `<div class="px-4 py-3.5 text-xs text-[#64748B] ${hist.length ? "border-b border-slate-200" : ""}">No open triggers from proven <em>Use</em> rules (un-rerun no-winner procedures, upcoming BT-127 PINs, or CPV 66 contract expiries) for "${esc(data.query)}" right now.</div>`;

        const histHtml = hist.length
          ? `<div class="px-4 py-2 bg-[#F8FAFC] border-b border-slate-200 text-xs font-semibold text-[#0F172A]">Past examples for this buyer (re-runs of the same tender first; same-category calls are context, not proof) (${hist.length})</div>`
            + hist.map(h => `
            <div class="px-4 py-2.5 grid grid-cols-1 md:grid-cols-12 gap-2 items-center text-xs border-b border-slate-100 last:border-b-0">
              <div class="md:col-span-3 font-medium text-[#0F172A]">${esc(h.rule)}</div>
              <div class="md:col-span-3 text-[#475569]">${link(h.signal_url, h.signal_ref)} · ${esc(h.signal_date)}</div>
              <div class="md:col-span-1 text-center font-semibold text-emerald-700">+${esc(h.lead_days)}d</div>
              <div class="md:col-span-5 truncate">${link(h.tender_url, h.tender_ref)} (${esc(h.tender_date)}) · <span class="text-[#334155]">${esc(h.tender_title)}</span></div>
            </div>`).join("")
          : "";

        resEl.innerHTML = openHtml + histHtml;
        resEl.classList.remove("hidden");
      } catch (e) {
        statusEl.textContent = `Scan unavailable. Start the local server or choose a saved demo buyer. ${e.message || ""}`;
      }
    }

    document.getElementById("scan-form").addEventListener("submit", e => {
      e.preventDefault();
      const q = document.getElementById("scan-input").value.trim();
      if (q) runScan(q);
    });

    document.getElementById("mar-demo-sweep-btn").addEventListener("click", async () => {
      const box = document.getElementById("mar-demo-alert");
      box.classList.remove("hidden");
      box.textContent = `Checking saved signals for ${selectedMaritimeAgent}…`;
      try {
        const r = await postMaritimeAction({action: "demo_sweep", agentName: selectedMaritimeAgent});
        const d = await r.json();
        if (!d.ok || !d.alert) { box.textContent = d.reply || d.error || "No matching saved signal."; return; }
        const a = d.alert;
        const steps = (a.supplier_playbook?.action_steps || []).slice(0, 3).map(s => `<li>${esc(s)}</li>`).join("");
        box.innerHTML = `<div class="flex items-center gap-2 mb-2"><span class="text-[10px] uppercase tracking-wider font-semibold text-amber-900 bg-amber-100 rounded-full px-2 py-1">Local demo agent · no cloud call</span><span class="text-xs text-[#64748B]">${esc(a.agent_label)}</span></div><h3 class="text-sm font-semibold text-[#0F172A] mb-1">${esc(a.buyer_name)} · ${esc(a.playbook_id)}</h3><p class="text-sm text-[#334155] mb-2">${esc(a.signal_title)}</p><p class="text-xs text-[#64748B] mb-3">${esc(a.country)} · signal date ${esc(a.signal_date)} · expected ${esc(a.expected_window_start)} to ${esc(a.expected_window_end)}</p><a class="text-xs underline text-[#0F172A]" href="${esc(safeExternalUrl(a.signal_url) || "#")}" target="_blank" rel="noopener">Open the public signal source ↗</a><div class="mt-3 text-xs text-[#334155]"><strong>Next step</strong><ul class="list-disc pl-5 mt-1 space-y-1">${steps}</ul></div>`;
      } catch (e) { box.textContent = `Local alert failed: ${e.message || "server unavailable"}`; }
    });
    document.querySelectorAll(".scan-preset").forEach(b => {
      b.addEventListener("click", () => {
        document.getElementById("scan-input").value = b.dataset.q;
        runScan(b.dataset.q);
      });
    });

    // 8. Maritime 24/7 Watchdog Controls
    let selectedMaritimeAgent = "watchdog-nordic-cloud";

    // 8b. Persistent memory panel: saved snapshot first (offline), "Read live" re-runs --memory inside the box.
    function renderMemory(mem, source) {
      const el = document.getElementById("mar-mem");
      if (!mem || mem.error || !mem.runs_total) {
        el.innerHTML = `<p class="text-xs text-[#64748B] mb-0">${esc((mem && mem.error) || "No run history saved yet. Run: uv run python radar.py maritime --snapshot")}</p>`;
        return;
      }
      const d = mem.diff_last_two_runs;
      const rows = (mem.runs || []).slice().reverse().map(r => {
        const cov = r.ted_coverage || null;
        const checkedStr = cov && cov.total_available != null
          ? `${esc(r.ted_checked)}/${esc(cov.total_available)}${r.actionable_notice_count != null ? ` (${esc(r.actionable_notice_count)} act.)` : ""}`
          : esc(r.ted_checked);
        return `
        <tr class="border-t border-slate-200">
          <td class="py-1.5 pr-3 font-medium text-[#0F172A]">#${esc(r.run_no)}</td>
          <td class="py-1.5 pr-3 whitespace-nowrap">${esc(r.swept_at)}</td>
          <td class="py-1.5 pr-3">${esc(r.trigger)}</td>
          <td class="py-1.5 pr-3 text-right whitespace-nowrap">${checkedStr}</td>
          <td class="py-1.5 pr-3 text-right">${esc(r.matched_count)}</td>
          <td class="py-1.5 pr-3 text-right font-semibold ${r.new_seen ? "text-emerald-700" : ""}">+${esc(r.new_seen)}</td>
          <td class="py-1.5 text-right">${esc(r.total_tracked_on_disk)}</td>
        </tr>`;
      }).join("");
      el.innerHTML = `
        <div class="text-xs text-[#64748B] mb-3">${esc(source)} · ${esc(mem.runs_total)} sweeps since ${esc(mem.first_run_at)} · ${esc(mem.tracked_on_disk)} TED notices remembered · ${esc(mem.briefings_on_disk)} briefings on disk</div>
        ${d ? `<div class="bg-[#F8FAFC] border border-slate-200 rounded-xl px-4 py-3 mb-3 text-xs"><strong class="text-[#0F172A]">Diff run #${esc(d.from_run)} → #${esc(d.to_run)}</strong> (${esc(d.from_at)} → ${esc(d.to_at)}): tracked ${esc(d.tracked_before)} → ${esc(d.tracked_after)}; ${d.new_notices.length ? `new (${d.new_notices.length} shown up to 6): ${d.new_notices.slice(0, 6).map(p => link(`https://ted.europa.eu/en/notice/-/detail/${p}`, p)).join(", ")}${d.new_notices.length > 6 ? ` · +${d.new_notices.length - 6} more` : ""}` : "no new TED notices: already-seen notices are not alerted twice"}.</div>` : ""}
        <div class="overflow-x-auto mb-3"><table class="w-full text-xs text-left">
          <thead><tr class="text-[#64748B]"><th class="py-1 pr-3 font-medium">Run</th><th class="py-1 pr-3 font-medium">Swept at (UTC)</th><th class="py-1 pr-3 font-medium">Trigger</th><th class="py-1 pr-3 font-medium text-right">TED checked</th><th class="py-1 pr-3 font-medium text-right">Matched</th><th class="py-1 pr-3 font-medium text-right">New</th><th class="py-1 font-medium text-right">On disk</th></tr></thead>
          <tbody>${rows}</tbody></table></div>
        <div class="text-xs font-semibold uppercase tracking-wide text-[#64748B] mb-1">Latest briefing · /data/briefings/${esc(mem.latest_briefing_name)}</div>
        <pre class="bg-[#F8FAFC] border border-slate-200 rounded-xl p-3 text-xs text-[#334155] whitespace-pre-wrap max-h-72 overflow-y-auto">${esc(mem.latest_briefing)}</pre>`;
    }
    function savedMemory(agent) {
      const a = MARITIME_MEMORY && (MARITIME_MEMORY.agents || []).find(x => x.agent === agent);
      return a ? [a, `Saved snapshot ${MARITIME_MEMORY.generated_at}`] : [null, ""];
    }
    function showSavedMemory() { const [m, s] = savedMemory(selectedMaritimeAgent); renderMemory(m, s); }
    document.getElementById("mar-mem-btn").addEventListener("click", async () => {
      const el = document.getElementById("mar-mem");
      el.innerHTML = `<p class="text-xs text-[#64748B] mb-0">Waking ${esc(selectedMaritimeAgent)} and reading /data…</p>`;
      try {
        const r = await postMaritimeAction({action: "memory", agentName: selectedMaritimeAgent});
        const d = await r.json();
        if (!d.ok) throw new Error(d.error || "unavailable");
        renderMemory(d.memory, d.mode === "maritime_cloud" ? `Live from ${selectedMaritimeAgent} at ${d.read_at}` : `Saved snapshot ${d.read_at} (live read failed: ${d.error})`);
      } catch (e) {
        const [m, s] = savedMemory(selectedMaritimeAgent);
        renderMemory(m, `${s || "No snapshot"} (live read unavailable: ${e.message})`);
      }
    });
    showSavedMemory();

    document.querySelectorAll("#mar-personas button").forEach(btn => {
      btn.addEventListener("click", () => {
        selectedMaritimeAgent = btn.dataset.agent;
        showSavedMemory();
        document.querySelectorAll("#mar-personas button").forEach(b => b.setAttribute("aria-pressed", b === btn ? "true" : "false"));
      });
    });

    async function refreshMaritimeStatus() {
      const dot = document.getElementById("mar-dot");
      const st = document.getElementById("mar-state");
      try {
        const r = await fetch("/api/maritime/status");
        const d = await r.json();
        if (d.mode === "maritime_cloud" || d.mode === "partial") {
          dot.className = `w-2 h-2 rounded-full ${d.mode === "maritime_cloud" ? "bg-emerald-500" : "bg-amber-400"}`;
          const count = (d.agents || []).filter(a => a.id).length;
          st.textContent = `Maritime Cloud · ${count}/${(d.agents || []).length} named agents · Schedule configured ${d.schedule_configured || "unknown"} · Last successful run (saved snapshot) ${d.last_successful_run || "not recorded"} · Delivery ${d.delivery_status || "unknown"}`;
        } else {
          dot.className = "w-2 h-2 rounded-full bg-amber-400";
          st.textContent = `${d.mode === "offline_snapshot" ? "Offline saved snapshot" : "Saved Maritime snapshot"} · as of ${d.snapshot_as_of || "date unavailable"} · Schedule configured ${d.schedule_configured || "unknown"} · Last successful run ${d.last_successful_run || "not recorded"} · Delivery ${d.delivery_status || "unknown"}`;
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
      await postMaritimeAction({action: "set_key", apiKey});
      document.getElementById("mar-key-form").classList.add("hidden");
      refreshMaritimeStatus();
    });

    document.getElementById("mar-sweep-btn").addEventListener("click", async () => {
      const replyEl = document.getElementById("mar-reply");
      replyEl.textContent = `Waking ${selectedMaritimeAgent} on Maritime and sweeping TED v3 into /data…`;
      replyEl.classList.remove("hidden");
      const r = await postMaritimeAction({action: "sweep", agentName: selectedMaritimeAgent});
      const d = await r.json();
      replyEl.textContent = d.reply || d.message || "Done.";
      refreshMaritimeStatus();
    });

    async function askWatchdog(msg) {
      const replyEl = document.getElementById("mar-reply");
      replyEl.textContent = `Waking ${selectedMaritimeAgent} on Maritime…`;
      replyEl.classList.remove("hidden");
      const r = await postMaritimeAction({action: "chat", message: msg, agentName: selectedMaritimeAgent});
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

    // "What do you sell?" wiring: re-filter on every keystroke (all data is in the page, so it is instant).
    const sellInput = document.getElementById("sell-input");
    sellInput.addEventListener("input", () => renderPipeline(sellInput.value));
    document.getElementById("sell-form").addEventListener("submit", e => { e.preventDefault(); renderPipeline(sellInput.value); });
    document.getElementById("sell-clear").addEventListener("click", () => { sellInput.value = ""; renderPipeline(""); sellInput.focus(); });
    document.querySelectorAll(".sell-preset").forEach(b => b.addEventListener("click", () => {
      sellInput.value = b.textContent.trim(); renderPipeline(sellInput.value);
    }));

    renderScorecardStory();
    renderLiveStory();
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


def viewer_input_paths() -> List[Path]:
    """Tracked files whose content is embedded into viewer/index.html (excludes gitignored runtime caches)."""
    paths: List[Path] = [
        Path(__file__),
        Path(__file__).with_name("pipeline.py"),
        Path(__file__).with_name("notice_details.py"),
        TAILWIND_CSS_PATH,
        ROOT_DIR / "data" / "ted_notices.parquet",
        OUT_DIR / "metrics_summary.json",
        OUT_DIR / "rules.json",
        OUT_DIR / "backtest_cases.json",
        OUT_DIR / "watchlist_live.json",
        SCORECARD_PATH,
        OUT_DIR / "notice_details.json",
        OUT_DIR / "maritime_memory.json",
        ROOT_DIR / "analysis" / "results" / "cancel_radar_now.csv",
        ROOT_DIR / "analysis" / "results" / "pin_bt127_radar_now.csv",
        ROOT_DIR / "analysis" / "results" / "bt144_rates.csv",
    ]
    if SCORECARD_PATH.is_file():
        try:
            sc = json.loads(SCORECARD_PATH.read_text(encoding="utf-8"))
            for lst in sc.get("live_lists", []):
                if lst.get("path"):
                    paths.append(ROOT_DIR / str(lst["path"]))
        except (OSError, json.JSONDecodeError):
            pass
    return sorted(
        {path.resolve() for path in paths if path.is_file()},
        key=lambda p: p.relative_to(ROOT_DIR).as_posix().lower(),
    )


def viewer_input_fingerprint() -> str:
    """Line-ending-normalized SHA-256 across text inputs so Windows (CRLF) and macOS/Linux (LF) match."""
    text_exts = {".py", ".css", ".json", ".csv", ".md", ".txt", ".html", ".js"}
    digest = hashlib.sha256()
    for path in viewer_input_paths():
        digest.update(path.relative_to(ROOT_DIR).as_posix().encode("utf-8"))
        digest.update(b"\0")
        if path.suffix.lower() in text_exts:
            digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
        else:
            with path.open("rb") as fh:
                for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                    digest.update(chunk)
        digest.update(b"\0")
    return digest.hexdigest()


def viewer_is_current(path: Optional[Path] = None) -> bool:
    """Return false if the HTML is absent or any builder/data input hash changed."""
    html_path = path or (VIEWER_DIR / "index.html")
    if not html_path.is_file():
        return False
    try:
        content = html_path.read_text(encoding="utf-8")
    except OSError:
        return False
    match = re.search(r'<meta name="signalbefore-build-input-sha256" content="([0-9a-f]{64})"', content)
    return bool(match and match.group(1) == viewer_input_fingerprint())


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


def _load_optional_json(path: Path, key: Optional[str] = None, default: Any = None) -> Any:
    """Optional outputs (notice_details.json, maritime_memory.json): missing or broken files just hide their panel."""
    if not path.exists():
        return default
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default
    return data.get(key, default) if key else data


def _lead_notice_details(watchlist: List[Dict[str, Any]], scorecard: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Embed only the notices behind the page's own leads (~22). Briefs for the 1,208 open procedures are served
    from the same cache by /api/notice, which also works with `serve --offline`; this keeps the page small."""
    from src.notice_details import lead_pub_numbers

    allowed = _load_optional_json(OUT_DIR / "notice_details.json", "notices", {}) or {}
    story_ref = str(((scorecard or {}).get("story") or {}).get("signal_ref") or "")
    refs = lead_pub_numbers(watchlist, [story_ref] if story_ref else [])
    return {r: allowed[r] for r in refs if r in allowed}


def build_viewer_html() -> Path:
    summary = json.loads((OUT_DIR / "metrics_summary.json").read_text(encoding="utf-8"))
    rules = json.loads((OUT_DIR / "rules.json").read_text(encoding="utf-8"))
    cases = json.loads((OUT_DIR / "backtest_cases.json").read_text(encoding="utf-8"))
    watchlist = json.loads((OUT_DIR / "watchlist_live.json").read_text(encoding="utf-8"))
    tailwind_css = TAILWIND_CSS_PATH.read_text(encoding="utf-8")
    scorecard, live_rows = _load_scorecard()
    fingerprint = viewer_input_fingerprint()
    build_meta = {
        "snapshot_as_of": str((scorecard or {}).get("generated_at") or summary.get("generated_at") or "unknown"),
        "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
    }

    html = (
        HTML_TEMPLATE.replace("__TAILWIND_CSS__", tailwind_css)
        .replace("__BUILD_FINGERPRINT__", fingerprint)
        .replace("__SUMMARY_JSON__", _safe_json(summary))
        .replace("__RULES_JSON__", _safe_json(rules))
        .replace("__CASES_JSON__", _safe_json(cases))
        .replace("__WATCHLIST_JSON__", _safe_json(watchlist))
        .replace("__SCORECARD_JSON__", _safe_json(scorecard))
        .replace("__LIVE_ROWS_JSON__", _safe_json(live_rows))
        .replace("__NOTICE_DETAILS_JSON__", _safe_json(_lead_notice_details(watchlist, scorecard)))
        .replace("__MARITIME_MEMORY_JSON__", _safe_json(_load_optional_json(OUT_DIR / "maritime_memory.json")))
        .replace("__PIPELINE_JSON__", _safe_json(pipeline_payload()))
        .replace("__BUILD_META_JSON__", _safe_json(build_meta))
    )
    out_file = VIEWER_DIR / "index.html"
    out_file.write_text(html, encoding="utf-8")
    print(f"Built minimalist evidence viewer: {out_file}")
    return out_file


if __name__ == "__main__":
    build_viewer_html()
