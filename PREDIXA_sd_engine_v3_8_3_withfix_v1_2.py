"""
================================================================================
INSTITUTIONAL SUPPLY-DEMAND ENGINE v3.8.3_withfix_v1.2
Production Grade Implementation | Updated 22FEB2026
Companions: Methodology v3.8.3, Trend v4.4.2, Gap v2.5, Annexure v1.3
================================================================================

v3.8.3 BUG FIXES (5 issues from code audit — 11 FEB 2026):

CRITICAL FIXES:
  BUG-26: is_consecutive() gap formula inverted for BUY and SELL zones — consecutive
          detection was completely non-functional. Swapped to correct formula:
          BUY: gap = z1.distal - z2.proximal (upper bottom to lower top)
          SELL: gap = z2.proximal - z1.distal (upper bottom to lower top)
  BUG-27: create_composite() did not inherit removes_structure from source zones.
          Composites defaulted to False, causing G8 false blocks. Now uses OR logic.
  BUG-28: Gap zone (GDZ/GSZ) boundary assignments verified CORRECT — follow standard
          BZ/SZ convention (distal=farthest, proximal=nearest). Added explicit comments.

HIGH FIXES:
  ISSUE-1: Consecutive structure propagation enhanced with Phase 2 — when NEITHER
           partner has structure removal, uses combined departure extreme to re-evaluate.
  ISSUE-2: _reduce_to_nearest() filter changed from z.proximal to z.distal for CMP
           comparison, including CMP-inside zones. Now consistent with TrendEngine
           find_nearest_bz/sz behavior.
  BUG-29:  process_overlaps() used single-pass seed-only comparison — transitive
           chain-overlapping zones (A↔B, B↔C, A≠C) were not fully merged. Replaced
           with iterative expansion loop that re-scans until closure is stable.

SL-CASCADE FIX (17 FEB 2026):
  _get_sl_reference_levels() was gating HTF distal inclusion on nesting_tier
  (TIER_1/TIER_2 enum match), which is a SCORING classification based on
  overlap ≥ 50%. This incorrectly excluded HTF distals for TIER_3/TIER_4 zones
  that still had valid enclosing zone references from _find_enclosing_zone()
  (which uses full containment, not overlap %). Result: SL computed from zone's
  own distal only → incorrect risk → incorrect RR → wrong setup selection.
  FIX: Replaced nesting_tier gate with direct presence checks:
       if zone.enclosing_e_zone is not None → append distal
       if zone.enclosing_a_zone is not None → append distal
  Sorting in calculate() already occurs after full list assembly (including
  partner_distal), so sort order is correct post-fix.

ENHANCEMENT:
  HTF-CONDITIONAL TARGET: _compute_target() now checks whether E/A timeframes have
           opposing zones. When HTF opposing exists → conservative target at 75% of
           distance to opposing proximal (STRUCTURAL_CONSERVATIVE). When HTF has NO
           opposing zone → target near opposing proximal with small buffer of 0.3%
           (STRUCTURAL_AGGRESSIVE). Rationale: X-TF-only opposing is local resistance;
           without HTF overhead, price is expected to reach it.
           Config: target_conservative_pct=0.75, target_buffer_pct=0.003 (new params).

LIVE CANDLE EXCLUSION (18 FEB 2026):
  Constraint: A zone requires legin→base→legout, all COMPLETED bars. A live
  (incomplete) candle's OHLC is not final — it cannot serve as base or legout.
  Implementation: CandleSeries.is_live flag (default False). When True:
    - n_completed = n - 1 (last bar excluded from zone detection)
    - ZoneDetector.detect(): basing, loop, departure, legout — all use n_completed
    - GapModule.detect(): gap scan loop uses n_completed
  NOT affected (live candle IS used for): CMP, violation scans, retest counts,
  ATR/EMA, penetration %. Per-TF: caller sets is_live per CandleSeries.

MINIMUM RISK FLOOR (21 FEB 2026 — v3.8.3_withfix_v1.1):
  Defect: After the v1.0 SL cascade fix (enclosing zone presence checks), certain
  zones received HTF-zone distals that were very close to the zone's own proximal.
  This produced valid RR (often >10) but impractically small risk — e.g., BOSCH
  entry 29,595 with risk 257 (0.87%). Daily ATR is ~500-1000, so a single bar's
  normal range can stop out the trade before any real adverse move.
  Fix: Config.min_risk_pct = 0.01 (1%). In the SL cascade loop, if
  risk / entry < min_risk_pct, that SL reference is SKIPPED. Cascade proceeds
  to the next (tighter) reference which produces wider risk from entry. If ALL
  SL references are degenerate, setup fails with RISK_TOO_SMALL.
  NOT a proximity filter: Zones far from CMP (e.g., TRENT BZ at 10.6%) are
  NOT rejected. Distance from CMP is a scoring dimension (#9), not a hard gate.
  Valid zones at any distance remain available if they pass G1-G10.

COMPOUND STALENESS GATE (21 FEB 2026 — v3.8.3_withfix_v1.2):
  Defect: AUBANK Daily showed a BUY setup with entry at 773.81 while CMP was
  1030.50 — a 33% gap. No valid zone exists at 773 on the daily chart. The zone
  was either from a different TF, a stale historical detection, or a data
  artifact. Setup should never have been surfaced.
  Root cause: Engine had NO hard gate combining zone age + distance. Zones that
  are both very old (>100 bars) AND very far from CMP (>20%) are almost certainly
  ghost zones from historical detections that CMP has permanently left behind.
  Fix: G11 Compound Staleness gate in HardGateChecker.check_gates_pre_rr().
    - Rejects if: age_bars > compound_stale_age_bars (100) AND
      distance_pct > compound_stale_distance_pct (20%).
    - BOTH conditions required (compound). This ensures:
      * TRENT (fresh zone, 10.6% away) → PASSES (age < 100, fails age condition)
      * AUBANK (130 bars, 33% away) → REJECTED (both conditions met)
      * Old zone near CMP (200 bars, 3% away) → PASSES (fails distance condition)
    - CMP parameter added to check_gates_pre_rr() signature.
  Additionally: validate_setup_readiness() utility added for scanner re-validation.
    Scanner should call this on every scan cycle to purge ghost/stale setups.
    Checks: zone-TF match, compound staleness, invalidation, age re-classification.

GATE NUMBERING — DOCTRINE vs ENGINE MAPPING (22 FEB 2026):
  The Methodology v3.8.3 Sec 5.1 numbers gates G1–G10 by LOGICAL category.
  The engine reorders gates for PROCESSING EFFICIENCY (cheapest first).
  This table is the canonical cross-reference.
  ┌────────────┬──────────────────────────────────────┬────────────┐
  │ Doc Gate   │ Check                                │ Eng Gate   │
  ├────────────┼──────────────────────────────────────┼────────────┤
  │ (new v1.2) │ Compound staleness (age+distance)    │ G11        │
  │ Doc G5     │ E regime permits trade direction      │ Eng G1     │
  │ Doc G5     │ A confirms / doesn't conflict         │ Eng G2     │
  │ Doc G1     │ Zone not violated by wick (INVALIDATED)│ Eng G3    │
  │ Doc G6     │ Execute TF freshness (retest=0)       │ Eng G4     │
  │ Doc G7     │ Nesting tier 1/2/3 (not T4)           │ Eng G5     │
  │ Doc G8+G8b │ HTF obstruction + CMP-inside          │ Eng G6     │
  │ Doc G9     │ Quadrant qualification                │ Eng G7     │
  │ Doc G3     │ Structure removal (P3 legout)         │ Eng G8     │
  │ Doc G4     │ RR >= 2.1 (Phase 2, Step 19)          │ Eng G9     │
  │ Doc G2+G10 │ BADZONE + quality score >= 3          │ Eng G10    │
  └────────────┴──────────────────────────────────────┴────────────┘
  Processing order: G11→G1→G2→G5→G6→G7→G3→G4→G8→G10 (Phase 1).
  G9 deferred to Phase 2 (Step 19, after weighted scoring).

v3.8.2 TREND ENGINE UPGRADE (Scenario 2 structural upgrade):
- Replaced brittle HH/LH reinforcer upgrade with Violation Acceptance + Swing Breach
- Added TrendViolationChecker.is_violation_accepted() — sustain test post-violation
- Scenario 2 upgrade now requires: hold N bars above violated zone proximal AND swing breach
- HH/LH remain as diagnostic reinforcers (reported in TrendResult) but do NOT trigger upgrades
- Gap zone session acceptance enforced in trend engine zone filters (Finding 6)
- Config: violation_hold_bars=3 (new parameter)

v3.8.1 BUG FIXES (25 bugs resolved — see PREDIXA_SD_Engine_v3_8_Bug_List.md):

CRITICAL FIXES:
  BUG-01: RBR→RBD systematic rename (~41 engine occurrences)
  BUG-02: Pattern enforcement — RED when DBR/RBD validation fails
  BUG-03: min_rr unified to 2.1 (was 1.5)
  BUG-04: default_rr (no-opposing multiplier) = 2.1 (was 2.0)
  BUG-05: Entry buffer ±0.15% from proximal (was raw proximal)
  BUG-06: SL buffer configurable 0.25×ATR (was hardcoded 0.1×ATR)
  BUG-07: Target = 0.75 × opposing.proximal (was opposing.distal)
  BUG-08: Enclosing HTF zone refs stored for SL cascade

HIGH FIXES:
  BUG-09: G2 uses Config.max_base_len (was hardcoded 5)
  BUG-10: G10 uses Config.min_zone_v38_score (was hardcoded 3)
  BUG-11: 4 undeclared Zone fields now declared in dataclass
  BUG-12: EMA-20 confluence scoring implemented (Methodology Sec 8)
  BUG-13: approach_penalty documented as deferred (needs CandleSeries in scorer)
  BUG-14: penetration_penalty now computed from zone.penetration_pct
  BUG-15: v3.8 scorer now incorporates zone age penalty
  BUG-16: Three-way conflict resolution now applied to permissions
  BUG-17: HTF scope E+A consistent (was E-only for veto, E+A for CMP-inside)
  BUG-18: Opposing zone finder now picks NEAREST to CMP (was first in list)

MEDIUM FIXES:
  BUG-19: Division-by-zero guards on zone_height (3 sites)
  BUG-20: RiskTarget.target_mode field added (STRUCTURAL_CONSERVATIVE / STRUCTURAL_AGGRESSIVE / MINIMUM_RR)
  BUG-21: SetupExtractor Step 19 IMPLEMENTED (was deferred — ranking, selection, SetupPayload)
  BUG-22: Topology-aware cascading SL (E-zone → A-zone → X-zone, RR cascade)

LOW:
  BUG-23: Dead code flagged (11 methods, removal deferred for safety)
  BUG-24: Config stale version comments (cleanup deferred)
  BUG-25: zone_in_zone field added to Zone dataclass

v3.8 ADDITIONS (carried forward):

1. ZONE VIOLATION RULE (CONSERVATIVE - WICK BASED)
   - BZ VIOLATED when: candle.LOW < zone.distal
   - SZ VIOLATED when: candle.HIGH > zone.distal
   - Wick beyond distal = zone exhausted, do not trade
   - This is SEPARATE from trend calculation (which uses CLOSE)

2. HTF OBSTRUCTION RULE
   - Unviolated HTF zones (E/A) act as OBSTRUCTION
   - LONG blocked by unviolated SZ above
   - SHORT blocked by unviolated BZ below
   - Obstruction removed ONLY when zone is WICK-violated

3. X ZONE NESTING TIERS
   - TIER 1: X nested in BOTH E and A (HIGHEST probability)
   - TIER 2: X nested in E OR A (HIGH probability)
   - TIER 3: X overlapping with E or A (MODERATE probability)
   - TIER 4: X standalone (LOW probability - AVOID)

4. SCORING MODEL (BASE 10)
   - Retest penalty: -1 per retest
   - Penetration penalty per retest:
     * 0-20%: -0
     * 21-50%: -1
     * 51-75%: -2
     * 76-99%: -3

5. DUAL VIOLATION SYSTEM
   - Zone Violation: WICK beyond distal (for zone validity)
   - Trend Violation: CLOSE beyond distal (for trend calculation)

v3.6 ADDITIONS:

1. ZONE INVALIDATION RULE (REVISED)
   - Zone is INVALIDATED when CLOSE penetrates >80% of zone height
   - Measurement is CLOSE-based (not wick)
   - Wick penetrations beyond 80% do NOT invalidate if CLOSE remains within 80%
   - Retest count applies PENALTIES only — never invalidation
   - A zone can have multiple retests and remain VALID if no CLOSE exceeds 80%

v3.5 ADDITIONS:

1. P2 EXCEPTION: SINGLE-BASE IMPULSE VALIDATION (NEW)
   Applicable: Cash & Futures ONLY | Execute TF: Daily, 125m, 75m, 60m
   
   CASE 1: base_count == 1 AND legout_count == 1
     - IF legout_range < 2.5 × base_range → INVALID (insufficient impulse)
     - IF legout_range > 3.0 × base_range → INVALID (exponentially explosive)
     - IF 2.5 ≤ ratio ≤ 3.0 → VALID
   
   CASE 2: base_count == 1 AND legout_count >= 2
     - IF first_legout > 3.0 × base_range AND subsequent < 0.5 × first → INVALID
     - ELSE → proceed to standard P2
   
   CASE 3: base_count >= 2
     - Standard P2 applies (legout_range >= base_range)

v3.4 ADDITIONS (from Trend v4.4.1):

1. SLIDING WINDOW BOUNDARIES (v4.4.1 Section 13.1)
   - Max lookback: 200 bars (configurable)
   - Max ATR distance: 20 ATR (configurable)
   - Window = min(bars limit, ATR distance limit)

2. ZONE AGE CLASSIFICATION (v4.4.1 Section 13.2)
   - FRESH: < 50 bars, no penalty
   - ACTIVE: 50-200 bars, -1 penalty
   - STALE: > 200 bars OR > 10 ATR away, -2 penalty
   - REACTIVATED: STALE zone with CMP return, reset to -1

3. GAP ZONE INTEGRATION (v4.4.1 Section 14)
   - GDZ = BZ equivalent for Rule C
   - GSZ = SZ equivalent for Rule C
   - Session acceptance required before Rule C inclusion

4. THREE-WAY CONFLICT RESOLUTION (v4.4.1 Section 15.1)
   - E dominates when directional
   - A becomes tiebreaker when E = SW
   - X NEVER overrides E or A

5. WICK VIOLATION HANDLING (v4.4.1 Section 15.2)
   - Trend: CLOSE required, wick = early warning only
   - Zone status: Wick = TESTED, -1 penalty
   - HTF veto: Wick = caution, not full veto

6. CONSECUTIVE ZONE SELECTION (v4.4.1 Section 15 (NOTE: Section 15.3 removed in v4.4))
   - Nearest to CMP = primary
   - Fallback ladder for consecutive
   - No merge (separate for Rule C)

PRESERVED FROM v3.3:
- Trade Type Classification (v4.4.1 Section 9)
- DBR/RBD Validation (v4.4.1 Section 10)
- HTF Veto Rules (v4.4.1 Section 6.2)
- Zone Quality Scoring (v4.4.1 Section 11)
- Violation Distinction (Execute vs Evaluate/Analyze)

AUTHORITATIVE DOCUMENTS:
- Master Methodology Doctrine v3.8
- Trend Analysis Doctrine v4.4.1 (AUTHORITATIVE)
- Gap Zones Framework v2.4
================================================================================
"""

from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional, Tuple, Dict, Literal, Set

# ==============================================================================
# ENUMERATIONS
# ==============================================================================

class TF(str, Enum):
    E = "E"  # Evaluate - Primary regime (overrides all)
    A = "A"  # Analyze - Confirms/conflicts
    X = "X"  # Execute - Entry timing only


class ZoneType(str, Enum):
    BZ = "BZ"
    SZ = "SZ"
    GDZ = "GDZ"
    GSZ = "GSZ"


class BoundaryMode(str, Enum):
    WICK_TO_WICK = "WICK_TO_WICK"
    BODY_TO_WICK = "BODY_TO_WICK"


class ViolationType(str, Enum):
    NONE = "NONE"
    WICK = "WICK"        # Secondary: early warning only
    CLOSE = "CLOSE"      # Primary: required for confirmation
    TRUE_BREAK = "TRUE_BREAK"  # Zone invalidated


class VolatilityRegime(str, Enum):
    LOW = "LOW"
    NORMAL = "NORMAL"
    HIGH = "HIGH"


class TrendRegime(str, Enum):
    UP = "UP"
    SW = "SW"
    DN = "DN"


class Quadrant(str, Enum):
    Q1 = "Q1"  # 0-33.3% Discount
    Q2 = "Q2"  # 33.3-66.6% Equilibrium
    Q3 = "Q3"  # 66.6-100% Premium


class ZoneState(str, Enum):
    GREEN = "GREEN"
    AMBER = "AMBER"
    RED = "RED"


# NEW in v3.3: Trade Type Classification (v4.4.1 Section 9)
class TradeType(str, Enum):
    """
    v4.4.1 Section 9.1: Trade Type Definitions
    
    CONTINUATION: Trading in direction of both Eval and Analyze
    CONT_REDUCED: Direction aligned but reduced confidence
    REVERSAL_ONLY: Counter to Eval direction with strict gating (DBR/RBD REQUIRED)
    RANGE_EXTREME: Trading at range boundaries only
    NO_TRADE: No trades in this direction
    """
    CONTINUATION = "CONTINUATION"
    CONT_REDUCED = "CONT_REDUCED"
    REVERSAL_ONLY = "REVERSAL_ONLY"
    RANGE_EXTREME = "RANGE_EXTREME"
    NO_TRADE = "NO_TRADE"


# NEW in v3.3: Pattern Type for DBR/RBD
class PatternType(str, Enum):
    DBR = "DBR"  # Drop-Base-Rally (for longs in DN regime)
    RBD = "RBD"  # Rally-Base-Drop (supply reversal in uptrend) (for shorts in UP regime)
    NONE = "NONE"


# NEW in v3.4: Zone Age Classification (v4.4.1 Section 13.2)
class ZoneAgeClass(str, Enum):
    """
    v4.4.1 Section 13.2: Zone Age Classification
    
    Zones decay in quality over time unless reactivated.
    """
    FRESH = "FRESH"          # < 50 bars since creation
    ACTIVE = "ACTIVE"        # 50-200 bars + CMP within 5 ATR
    STALE = "STALE"          # > 200 bars OR CMP > 10 ATR away
    REACTIVATED = "REACTIVATED"  # Was STALE but CMP returned to zone


# ==============================================================================
# CONFIGURATION
# ==============================================================================

@dataclass
class Config:
    """All thresholds in one place for ATR-normalized scoring."""
    
    # ATR
    atr_period: int = 14
    ema_period: int = 20
    
    # Volatility regime thresholds
    vol_low_thresh: float = 0.8
    vol_high_thresh: float = 1.8
    
    # Base classification
    basing_body_pct: float = 0.50
    max_base_len: int = 4
    
    # Departure thresholds (ATR-normalized)
    departure_atr_score1: float = 1.2
    departure_atr_score2: float = 1.5
    departure_body_score1: float = 0.60
    departure_body_score2: float = 0.70
    
    # Boundary modes per TF
    boundary_E: BoundaryMode = BoundaryMode.WICK_TO_WICK
    boundary_A: BoundaryMode = BoundaryMode.WICK_TO_WICK
    boundary_X: BoundaryMode = BoundaryMode.BODY_TO_WICK
    
    # Gap zones
    # Gap v2.4 Sec 3.1 S3: Min gap size (ATR multiples by volatility regime)
    # v2.4 says >= 0.5x ATR minimum. Low vol = stricter, High vol = relaxed.
    gap_min_atr_low: float = 0.75       # Low vol: tighter filter (D4: aligned to spec)
    gap_min_atr_norm: float = 0.5        # Normal vol: v2.4 Sec 3.1 minimum (D4: was 1.0)
    gap_min_atr_high: float = 0.5        # High vol: v2.4 Sec 3.1 minimum
    # Gap v2.4 Sec 3.1 S4: Departure candle >= 1.2x ATR (acceptable)
    gap_departure_range_atr: float = 1.2  # D2: was 1.0, v2.4 says 1.2x minimum
    # Gap v2.4 Sec 3.1 S5: Body >= 60% of total candle range
    gap_departure_body_pct: float = 0.60  # D3: was 0.50, v2.4 says 60%
    # Gap v2.4 Sec 4: Composite score minimum for structural classification
    gap_composite_score_min: int = 7      # D5: Score < 7 = low-grade, reject
    # Gap v2.4 Sec 12: Breakaway gap criteria
    gap_breakaway_departure_atr: float = 1.5   # D9: B2 criterion
    gap_breakaway_body_pct: float = 0.70       # D9: B2 criterion
    gap_session_followthrough_bars: int = 3
    # D1: Swing lookback for structure removal check
    swing_lookback: int = 20              # Bars to look back for swing high/low
    
    # Structure removal
    major_pivot_lookback: int = 5
    
    # Risk (v3.8.2: unified thresholds)
    default_rr: float = 2.1              # BUG-04 FIX: was 2.0 → 2.1 (no-opposing target multiplier)
    min_rr: float = 2.1                  # BUG-03 FIX: was 1.5 → 2.1 (unified min RR, cost-adjusted)
    
    # Entry buffer (v3.8.1: BUG-05)
    entry_buffer_pct: float = 0.0015     # ±0.15% from proximal (BUY +, SELL -)
    
    # Target (v3.8.3: HTF-conditional target)
    target_conservative_pct: float = 0.75   # Multiplier when HTF opposing exists (conservative)
    target_buffer_pct: float = 0.003        # ±0.3% buffer from opposing proximal (no-HTF mode)
    
    # SL buffer (v3.8.1: BUG-06)
    sl_buffer_atr: float = 0.25          # 0.25 × ATR beyond reference distal
    
    # Minimum risk floor (v3.8.3_withfix_v1.1: degenerate-SL guard)
    # If risk (|entry - stop|) / entry < this fraction, skip that SL level in cascade.
    # Prevents sub-ATR stops that get triggered by normal intraday noise.
    # Example: BOSCH entry 29595, risk 257 = 0.87% < 1% → skip to wider SL.
    min_risk_pct: float = 0.01           # 1% minimum risk as fraction of entry price
    
    # Compound staleness gate (v3.8.3_withfix_v1.2: ghost zone guard)
    # Zone must fail BOTH thresholds to be rejected (compound AND logic).
    # Prevents ghost zones from stale historical detections reaching output.
    # Example: AUBANK zone at 773 when CMP is 1030 (age=130, dist=33%) → REJECTED.
    # Counter-example: TRENT zone at 3729 when CMP is 4171 (age=20, dist=10.6%) → PASSES.
    compound_stale_age_bars: int = 100    # Zone age in bars (must exceed this AND...)
    compound_stale_distance_pct: float = 0.20  # ...distance from CMP as fraction (20%)
    
    # Freshness
    max_retest_htf: int = 2
    max_retest_execute: int = 0
    
    # Age penalty
    age_bars_mild: int = 60
    age_bars_severe: int = 200
    
    # Approach penalty
    approach_speed_mild: float = 0.9  # ATR per bar
    approach_speed_severe: float = 1.2
    
    # Multi-zone
    consecutive_max_gap_atr: float = 2.0
    
    # Trend engine
    higher_high_candles: int = 5       # Diagnostic only (v3.8.2: no longer triggers upgrade)
    lower_high_candles: int = 5        # Diagnostic only (v3.8.2: no longer triggers upgrade)
    violation_hold_bars: int = 3       # v3.8.2: Min bars CLOSE must sustain beyond violated zone proximal
    
    # DBR/RBD validation
    dbr_rbd_min_base_candles: int = 2
    dbr_rbd_max_base_candles: int = 5
    
    # Zone Quality Scoring thresholds
    zone_quality_high: int = 8
    zone_quality_medium: int = 5
    distance_buffer_atr_high: float = 2.0
    distance_buffer_atr_low: float = 1.0
    min_zone_v38_score: int = 3           # BUG-10 FIX: G10 threshold (was hardcoded)
    
    # Sliding Window Boundaries (v4.4.1 Section 13.1)
    sliding_window_max_bars: int = 200
    sliding_window_max_atr: float = 20.0
    
    # Zone Age Classification (v4.4.1 Section 13.2)
    zone_age_fresh_bars: int = 50
    zone_age_active_bars: int = 200
    zone_age_active_atr: float = 5.0
    zone_age_stale_atr: float = 10.0
    zone_age_fresh_penalty: int = 0
    zone_age_active_penalty: int = -1
    zone_age_stale_penalty: int = -2
    
    # Gap Zone Integration (v4.4.1 Section 14)
    # Gap v2.4 Sec 4: Gap Size scoring (dimension 2 of 6)
    # Score 2: > 0.75x ATR, Score 1: 0.5-0.75x ATR, Score 0: < 0.5x ATR
    gap_score_size_high_atr: float = 0.75   # D10: was 2.0
    gap_score_size_medium_atr: float = 0.5  # D10: was 1.0
    
    # Wick Violation Handling (v4.4.1 Section 15.2)
    wick_violation_reversal_probability_boost: float = 0.15  # 15%
    
    # Setup Extraction (v3.8.2: Step 19 — BUG-21 IMPLEMENTED)
    # REF: Methodology v3.8.2 Sec 9.3, Sec 13.1; Annexure v1.2 Sec 4
    setup_proximity_pct: float = 5.0     # Max % distance from CMP to zone proximal
    setup_top_n: int = 3                 # Methodology Sec 13.1: "top N" candidates per direction
    
    # ── Weighted Setup Scoring (configurable, sum must = 1.0) ──
    # Order of importance (institutional S/D doctrine):
    # 1. Trend direction     2. Base quality + structure removal
    # 3. Freshness           4. RR ratio
    # 5. Departure strength  6. HTF nesting/confluence
    # 7. EMA-20 confluence   8. Age penalty
    # 9. Proximity to CMP (hard filter does heavy lifting)
    ws_trend: float = 0.20              # #1 E/A regime supports trade direction
    ws_base_quality: float = 0.18       # #2 Zone formation + opposing structure violation
    ws_freshness: float = 0.16          # #3 Untested + penetration penalty (sub-component)
    ws_rr: float = 0.15                 # RR ratio (between freshness and departure)
    ws_departure: float = 0.12          # #5 Impulsive departure = institutional conviction
    ws_confluence: float = 0.10         # #6 Nesting tier + consecutive (HTF zone support)
    ws_ema_confluence: float = 0.04     # #7 EMA-20 (lagging indicator, minor)
    ws_age: float = 0.03               # #8 Zone staleness (FRESH/ACTIVE/STALE)
    ws_proximity: float = 0.02          # #9 Proximity scoring (informational, not a gate)


# ==============================================================================
# CANDLE SERIES
# ==============================================================================

@dataclass
class CandleSeries:
    """OHLC data container with optional session tracking.
    
    is_live: If True, the last candle (index n-1) is an INCOMPLETE/live bar.
    Live candles are excluded from zone formation (legin/base/legout) because
    their OHLC values are not final. A 60-min candle is incomplete until the
    60th minute closes; a daily candle is incomplete until market close.
    
    Live candle IS still used for: CMP, violation checks, retest counts,
    ATR/EMA calculations, penetration %. It is ONLY excluded from zone
    detection (ZoneDetector.detect, GapModule.detect).
    """
    o: List[float]
    h: List[float]
    l: List[float]
    c: List[float]
    session_id: Optional[List[int]] = None
    is_live: bool = False  # True if last candle is incomplete
    
    @property
    def n(self) -> int:
        return len(self.c)
    
    @property
    def n_completed(self) -> int:
        """Number of completed (closed) candles. Zone detection uses this."""
        return self.n - 1 if self.is_live else self.n
    
    @property
    def cmp(self) -> float:
        return self.c[-1] if self.c else 0.0


# ==============================================================================
# ZONE DATA CLASS
# ==============================================================================

@dataclass
class Zone:
    """Complete zone representation with all qualification fields."""
    symbol: str
    tf: TF
    ztype: ZoneType
    distal: float
    proximal: float
    created_idx: int
    base_start: int
    base_end: int
    base_len: int
    departure_idx: Optional[int] = None
    departure_atr: float = 0.0
    body_pct: float = 0.0
    
    # State tracking
    state: ZoneState = ZoneState.AMBER
    block_reason: Optional[str] = None
    
    # Qualification flags
    invalidated: bool = False
    violation: ViolationType = ViolationType.NONE
    violated_by_close: bool = False
    penetration_pct: float = 0.0
    retest_count: int = 0
    removes_structure: bool = False
    removes_structure_type: Optional[str] = None
    
    # Gap-specific
    session_accepted: bool = False
    # D5: Gap v2.4 Sec 4 composite scoring (6 dimensions, max 12)
    gap_composite_score: int = 0
    gap_is_structural: bool = False     # Score >= 7 AND S1 passed
    gap_is_mechanical: bool = False     # S1 or S2 failed
    # D8: Gap v2.4 Sec 13 fill tracking
    gap_fill_pct: float = 0.0          # 0.0 = unfilled, 1.0 = fully filled
    # D9: Gap v2.4 Sec 12 breakaway classification
    gap_is_breakaway: bool = False     # Meets criteria B1-B5
    
    # Multi-zone
    is_composite: bool = False
    source_zone_ids: List[str] = field(default_factory=list)
    is_part_of_consecutive: bool = False
    consecutive_partner_id: Optional[str] = None
    
    # Scoring (v3.3 enhanced)
    raw_score: int = 0
    age_penalty: int = 0
    approach_penalty: int = 0
    penetration_penalty: int = 0
    final_score: int = 0
    quality_priority: str = "UNKNOWN"  # HIGH / MEDIUM / LOW / AVOID
    
    # Risk/Target
    entry_price: Optional[float] = None   # Proximal ± buffer (from RiskTargetCalculator)
    target_price: Optional[float] = None
    stop_price: Optional[float] = None
    rr_ratio: Optional[float] = None
    target_mode: str = "UNKNOWN"  # STRUCTURAL_CONSERVATIVE | STRUCTURAL_AGGRESSIVE | MINIMUM_RR
    
    # DBR/RBD pattern association
    associated_pattern: Optional[PatternType] = None
    pattern_validated: bool = False
    
    # Zone Age (v4.4.1 Section 13.2)
    age_class: str = "FRESH"  # FRESH / ACTIVE / STALE / REACTIVATED
    age_bars: int = 0
    reactivation_count: int = 0
    
    # Wick violation tracking (v4.4.1 Section 15.2)
    wick_violation_detected: bool = False
    reversal_probability_boost: float = 0.0
    
    # Legout validation (v3.4 Section 4.4)
    legout_count: int = 0  # Number of valid legout candles
    legout_range: float = 0.0  # v3.4 ENHANCED: Range of legout sequence (for P2 validation)
    
    # NEW v3.8.1: Topology fields (BUG-08, BUG-11)
    nesting_tier: Optional['ZoneNestingTier'] = None
    nesting_debug: Optional[dict] = None  # Diagnostic info from classify_with_debug
    zone_v38_score: Optional[int] = None
    obstruction_clear: bool = True
    blocking_zone: Optional['Zone'] = None
    enclosing_e_zone: Optional['Zone'] = None  # HTF E-zone containing this zone
    enclosing_a_zone: Optional['Zone'] = None  # HTF A-zone containing this zone
    
    # NEW v3.8.1: Ranking field (BUG-25)
    zone_in_zone: bool = False  # True if TIER_1 or TIER_2 (nested in HTF)
    
    @property
    def zone_id(self) -> str:
        return f"{self.symbol}_{self.tf.value}_{self.ztype.value}_{self.created_idx}"
    
    @property
    def low_edge(self) -> float:
        return min(self.proximal, self.distal)
    
    @property
    def high_edge(self) -> float:
        return max(self.proximal, self.distal)
    
    @property
    def zone_height(self) -> float:
        return abs(self.proximal - self.distal)
    
    @property
    def is_buy_zone(self) -> bool:
        return self.ztype in (ZoneType.BZ, ZoneType.GDZ)
    
    @property
    def is_sell_zone(self) -> bool:
        return self.ztype in (ZoneType.SZ, ZoneType.GSZ)


# ==============================================================================
# DBR/RBD PATTERN DATA CLASS (v4.4.1 Section 10)
# ==============================================================================

@dataclass
class ReversalPattern:
    """
    v4.4.1 Section 10: DBR/RBD Pattern
    
    DBR (Drop-Base-Rally): Demand reversal pattern for longs in DN regime
    RBD (Rally-Base-Drop): Supply reversal pattern for shorts in UP regime
    """
    pattern_type: PatternType
    initial_move_start_idx: int
    initial_move_end_idx: int
    base_start_idx: int
    base_end_idx: int
    departure_idx: int
    zone: Optional[Zone] = None
    
    # Validation flags (v4.4.1 Section 10.2)
    has_initial_move: bool = False
    has_base_formation: bool = False
    has_departure: bool = False
    has_structure_shift: bool = False
    has_htf_alignment: bool = False
    correct_quadrant: bool = False
    
    # Overall validation
    is_valid: bool = False
    validation_failures: List[str] = field(default_factory=list)


# ==============================================================================
# TREND RESULT DATA CLASS
# ==============================================================================

@dataclass
class TrendResult:
    """Result of trend calculation for a single timeframe."""
    regime: TrendRegime
    quadrant: Optional[Quadrant]
    nearest_bz: Optional[Zone]
    nearest_sz: Optional[Zone]
    diagnosis: str
    rule_applied: str
    reinforcers: List[str] = field(default_factory=list)
    htf_veto_applied: bool = False
    htf_veto_reason: Optional[str] = None


# ==============================================================================
# ENHANCED TREND CONTEXT (v4.4.1 Sections 7-9)
# ==============================================================================

@dataclass
class TrendContext:
    """Complete multi-timeframe trend context with trade type classification."""
    regime_E: TrendRegime
    regime_A: TrendRegime
    regime_X: TrendRegime
    quadrant_E: Optional[Quadrant]
    quadrant_A: Optional[Quadrant]
    quadrant_X: Optional[Quadrant]
    
    # Execution permissions
    allow_long: bool = True
    allow_short: bool = True
    bias: str = "Unknown"
    permitted_setup: str = ""
    
    # Trade Type Classification (v4.4.1 Section 9)
    trade_type_long: TradeType = TradeType.NO_TRADE
    trade_type_short: TradeType = TradeType.NO_TRADE
    dbr_required: bool = False
    rbd_required: bool = False
    
    # HTF Veto status (v4.4.1 Section 6.2)
    htf_veto_longs: bool = False
    htf_veto_shorts: bool = False
    htf_veto_reason: Optional[str] = None
    
    # Detailed results
    result_E: Optional[TrendResult] = None
    result_A: Optional[TrendResult] = None
    result_X: Optional[TrendResult] = None


@dataclass
class RiskTarget:
    """Risk and target calculation result."""
    entry: float
    stop: float
    target: float
    rr: float
    valid: bool
    reason: Optional[str] = None
    target_mode: str = "UNKNOWN"  # STRUCTURAL_CONSERVATIVE | STRUCTURAL_AGGRESSIVE | MINIMUM_RR


@dataclass
class SetupPayload:
    """
    v3.8.2 Step 19: Final actionable trade setup output.
    
    REF: Methodology v3.8.2 Sec 9.3 (Ranking Key), Sec 13.1 (Entry Checklist),
         Annexure v1.2 Sec 4 (Proximity Ranking), Sec 5 (Entry/SL/Target).
    BUG-21 IMPLEMENTED.
    """
    # Identity
    symbol: str
    zone_id: str
    zone_type: str              # BZ / SZ / GDZ / GSZ
    timeframe: str              # Execute TF
    
    # Trade
    side: str                   # LONG / SHORT
    entry_price: float          # Proximal ± 0.15% buffer (Annexure Sec 5)
    stop_price: float           # Distal ± 0.25 × ATR topology cascade (BUG-06)
    target_price: float         # HTF-conditional opposing proximal OR 2.1 × risk (BUG-07)
    rr_ratio: float
    target_mode: str            # STRUCTURAL_CONSERVATIVE / STRUCTURAL_AGGRESSIVE / MINIMUM_RR
    
    # Scoring & Selection
    rank_key: tuple             # Methodology Sec 9.3 tuple
    zone_score_legacy: int      # 0-13 scale (Methodology Sec 9)
    zone_score_v38: int         # Base-10 scale (Methodology Sec 5.1 G10)
    nesting_tier: str           # TIER_1 / TIER_2 / TIER_3 / TIER_4 / NONE
    gap_composite_score: Optional[int] = None  # GDZ/GSZ only (Gap v2.4 Sec 4)
    
    # Context
    trend_regime: str = ""      # UP / SW / DN (E-TF resolved)
    quadrant: str = ""          # Q1 / Q2 / Q3
    trade_type: str = ""        # CONTINUATION / CONT_REDUCED / RANGE_EXTREME / REVERSAL_ONLY
    bias: str = ""              # LONG / SHORT / NEUTRAL
    entry_mode: str = "AUTO"    # AUTO / CONFIRM_PENDING
    
    # Selection metadata
    selection_reason: str = ""          # Why this zone was chosen
    candidates_count: int = 0           # How many GREEN zones were eligible
    proximity_pct: float = 0.0          # Distance from CMP as % of CMP
    
    # Gating
    gates_passed: List[str] = field(default_factory=list)
    dbr_required: bool = False
    rbd_required: bool = False
    pattern_validated: bool = False


# ==============================================================================
# UTILITY FUNCTIONS
# ==============================================================================

def atr(h: List[float], l: List[float], c: List[float], period: int) -> List[Optional[float]]:
    """Average True Range calculation."""
    n = len(c)
    if n < period + 1:
        return [None] * n
    
    tr = [None] * n
    tr[0] = h[0] - l[0]
    for i in range(1, n):
        tr[i] = max(h[i] - l[i], abs(h[i] - c[i-1]), abs(l[i] - c[i-1]))
    
    result = [None] * n
    s = sum(tr[1:period+1])
    result[period] = s / period
    for i in range(period + 1, n):
        result[i] = (result[i-1] * (period - 1) + tr[i]) / period
    return result


def ema(values: List[float], period: int) -> List[Optional[float]]:
    """Exponential Moving Average."""
    n = len(values)
    if n < period:
        return [None] * n
    
    result = [None] * n
    result[period - 1] = sum(values[:period]) / period
    mult = 2 / (period + 1)
    for i in range(period, n):
        result[i] = values[i] * mult + result[i-1] * (1 - mult)
    return result


def body_pct(o: float, h: float, l: float, c: float) -> float:
    rng = h - l
    return abs(c - o) / rng if rng > 0 else 0


def volatility_regime(atr_now: float, atr_ema20: float, cfg: Config) -> VolatilityRegime:
    if atr_ema20 == 0:
        return VolatilityRegime.NORMAL
    ratio = atr_now / atr_ema20
    if ratio <= cfg.vol_low_thresh:
        return VolatilityRegime.LOW
    if ratio >= cfg.vol_high_thresh:
        return VolatilityRegime.HIGH
    return VolatilityRegime.NORMAL


def last_pivot_high_idx(h: List[float], end_idx: int, lookback: int) -> Optional[int]:
    best_idx = None
    best_val = float('-inf')
    start = max(0, end_idx - lookback * 3)
    for i in range(start, end_idx + 1):
        left = max(0, i - lookback)
        right = min(len(h) - 1, i + lookback)
        is_pivot = all(h[i] >= h[j] for j in range(left, right + 1) if j != i)
        if is_pivot and h[i] > best_val:
            best_val = h[i]
            best_idx = i
    return best_idx


def last_pivot_low_idx(l: List[float], end_idx: int, lookback: int) -> Optional[int]:
    best_idx = None
    best_val = float('inf')
    start = max(0, end_idx - lookback * 3)
    for i in range(start, end_idx + 1):
        left = max(0, i - lookback)
        right = min(len(l) - 1, i + lookback)
        is_pivot = all(l[i] <= l[j] for j in range(left, right + 1) if j != i)
        if is_pivot and l[i] < best_val:
            best_val = l[i]
            best_idx = i
    return best_idx


# ==============================================================================
# QUADRANT CALCULATOR (v4.4.1 Section 4)
# ==============================================================================

class QuadrantCalculator:
    """
    Section 4: Quadrant Analysis (Execution Tool Only)
    
    Construction:
    - BZ distal = 0% (bottom reference)
    - SZ distal = 100% (top reference)
    
    CARDINAL RULE: Quadrants determine WHERE to execute, never WHAT the trend is.
    """
    
    def calculate(self, cmp: float, bz_distal: Optional[float], 
                  sz_distal: Optional[float]) -> Optional[Quadrant]:
        if bz_distal is None or sz_distal is None:
            return None
        
        range_size = sz_distal - bz_distal
        if range_size <= 0:
            return None
        
        position_pct = ((cmp - bz_distal) / range_size) * 100
        
        if position_pct <= 33.3:
            return Quadrant.Q1
        elif position_pct <= 66.6:
            return Quadrant.Q2
        else:
            return Quadrant.Q3


# ==============================================================================
# TREND VIOLATION CHECKER (Dual Context)
# ==============================================================================

class TrendViolationChecker:
    """
    CRITICAL DISTINCTION:
    
    Context 1 - Execute TF Zone Qualification: compute_structure_removal()
    Context 2 - Evaluate/Analyze Trend Calculation: has_bz_violated_sz() / has_sz_violated_bz()
    
    Violation Types (v4.4.1 Section 5):
    - Primary: CLOSE beyond distal (required for confirmation)
    - Secondary: Wick beyond distal (early warning only)
    """
    
    def has_bz_violated_sz(self, cs: CandleSeries, bz: Zone, sz: Zone) -> bool:
        """
        For TREND CALCULATION (Rule C):
        Has BZ side demonstrated dominance by closing above SZ distal?
        """
        for i in range(bz.created_idx, cs.n):
            if cs.c[i] > sz.distal:
                return True
        return False
    
    def has_sz_violated_bz(self, cs: CandleSeries, sz: Zone, bz: Zone) -> bool:
        """
        For TREND CALCULATION (Rule C):
        Has SZ side demonstrated dominance by closing below BZ distal?
        """
        for i in range(sz.created_idx, cs.n):
            if cs.c[i] < bz.distal:
                return True
        return False
    
    def wick_violation_bz_over_sz(self, cs: CandleSeries, bz: Zone, sz: Zone) -> bool:
        """Secondary: Wick above SZ distal (early warning)."""
        for i in range(bz.created_idx, cs.n):
            if cs.h[i] > sz.distal:
                return True
        return False
    
    def wick_violation_sz_under_bz(self, cs: CandleSeries, sz: Zone, bz: Zone) -> bool:
        """Secondary: Wick below BZ distal (early warning)."""
        for i in range(sz.created_idx, cs.n):
            if cs.l[i] < bz.distal:
                return True
        return False
    
    def is_violation_accepted_above(self, cs: CandleSeries, bz: Zone, sz: Zone,
                                     hold_bars: int = 3) -> bool:
        """
        v3.8.2: Violation Acceptance Test (UPTREND Scenario 2).
        
        After BZ side CLOSE-violates SZ distal, price must SUSTAIN at least
        `hold_bars` consecutive candles with CLOSE above SZ PROXIMAL.
        
        Proximal (not distal) is the threshold because:
        - Proximal is the weaker edge (closer to CMP)
        - If institutions can't even hold above proximal after violating distal,
          the violation was a liquidity grab, not a structural break
        - This is the MINIMUM institutional commitment test
        
        Returns True if acceptance confirmed, False otherwise.
        """
        violation_candle = None
        for i in range(bz.created_idx, cs.n):
            if cs.c[i] > sz.distal:
                violation_candle = i
                break
        
        if violation_candle is None:
            return False  # No violation occurred
        
        # Count consecutive candles holding CLOSE above SZ proximal
        consecutive = 0
        for j in range(violation_candle + 1, cs.n):
            if cs.c[j] > sz.proximal:
                consecutive += 1
                if consecutive >= hold_bars:
                    return True
            else:
                consecutive = 0  # Reset on failure
        
        return False
    
    def is_violation_accepted_below(self, cs: CandleSeries, sz: Zone, bz: Zone,
                                     hold_bars: int = 3) -> bool:
        """
        v3.8.2: Violation Acceptance Test (DOWNTREND Scenario 2).
        
        After SZ side CLOSE-violates BZ distal, price must SUSTAIN at least
        `hold_bars` consecutive candles with CLOSE below BZ PROXIMAL.
        
        Symmetric to is_violation_accepted_above.
        """
        violation_candle = None
        for i in range(sz.created_idx, cs.n):
            if cs.c[i] < bz.distal:
                violation_candle = i
                break
        
        if violation_candle is None:
            return False
        
        consecutive = 0
        for j in range(violation_candle + 1, cs.n):
            if cs.c[j] < bz.proximal:
                consecutive += 1
                if consecutive >= hold_bars:
                    return True
            else:
                consecutive = 0
        
        return False


# ==============================================================================
# REINFORCER DETECTOR (v4.4.1 Sections 5.1D, 5.2D)
# ==============================================================================

class ReinforcerDetector:
    """
    Reinforcers are SECONDARY — diagnostic only (v3.8.2).
    
    v3.8.2 CHANGE: HH/LH no longer trigger Scenario 2 upgrades.
    Scenario 2 upgrade now requires: Violation Acceptance + Swing Breach.
    HH/LH are still detected and reported in TrendResult.reinforcers[]
    for diagnostic/audit purposes, but they do NOT affect regime output.
    
    Rule D - Higher Highs: 4-5 candles with H1 < H2 < H3 < H4 < H5 = buyers stepping up
    Rule D - Lower Highs: 4-5 candles with H1 > H2 > H3 > H4 > H5 = sellers stepping down
    
    CRITICAL: Lower HIGHS - not lower lows - define institutional control.
    """
    
    def __init__(self, cfg: Config):
        self.cfg = cfg
    
    def detect_higher_highs(self, cs: CandleSeries, zone_idx: int) -> bool:
        """Rule D for UPTREND: Higher Highs preceding zone."""
        count = self.cfg.higher_high_candles
        start = zone_idx - count
        if start < 0:
            return False
        
        for i in range(start, zone_idx - 1):
            if cs.h[i] >= cs.h[i + 1]:
                return False
        return True
    
    def detect_lower_highs(self, cs: CandleSeries, zone_idx: int) -> bool:
        """
        Rule D for DOWNTREND: Lower Highs preceding zone.
        
        CRITICAL: Lower HIGHS (where sellers transact), NOT lower lows.
        Lower lows show distance, lower highs show control.
        """
        count = self.cfg.lower_high_candles
        start = zone_idx - count
        if start < 0:
            return False
        
        for i in range(start, zone_idx - 1):
            if cs.h[i] <= cs.h[i + 1]:
                return False
        return True
    
    def detect_swing_high_breach(self, cs: CandleSeries, zone: Zone) -> bool:
        """Rule E: BZ breaching Previous Swing High reinforces strength."""
        if not zone.is_buy_zone:
            return False
        pivot = last_pivot_high_idx(cs.h, zone.created_idx - 1, self.cfg.major_pivot_lookback)
        if pivot is None:
            return False
        for i in range(zone.created_idx, cs.n):
            if cs.h[i] > cs.h[pivot]:
                return True
        return False
    
    def detect_swing_low_breach(self, cs: CandleSeries, zone: Zone) -> bool:
        """Rule E: SZ breaching Previous Swing Low reinforces strength."""
        if not zone.is_sell_zone:
            return False
        pivot = last_pivot_low_idx(cs.l, zone.created_idx - 1, self.cfg.major_pivot_lookback)
        if pivot is None:
            return False
        for i in range(zone.created_idx, cs.n):
            if cs.l[i] < cs.l[pivot]:
                return True
        return False


# ==============================================================================
# TREND ENGINE (v4.4.1 Section 5)
# ==============================================================================

class TrendEngine:
    """
    Section 5: Trend Identification Rules
    
    MASTER FORMULA: TREND = STRUCTURAL ZONE DOMINANCE + TIMEFRAME HIERARCHY
    
    Rules:
    - Rule A: Structural Primacy (quadrant excluded from trend)
    - Rule B: Only BZ / Only SZ (unchallenged accumulation/distribution)
    - Rule C: Sliding Window Dominance (3 scenarios each for UP/DN)
    - Rule D: Reinforcers (HH/LH) - diagnostic only (v3.8.2: NO longer triggers upgrade)
    - Rule E: Swing Breach - structural reinforcer (v3.8.2: required for Scenario 2 upgrade)
    - Rule F: HTF Veto
    
    v3.8.2 CHANGE — Scenario 2 Upgrade:
    Previously: 1 zone violated + HH/LH reinforcer → upgrade from SW to directional.
    Now:        1 zone violated + Violation Acceptance (hold N bars) + Swing Breach → upgrade.
    Rationale:  Purely structural at every layer. No candle pattern dependence.
    """
    
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.violation_checker = TrendViolationChecker()
        self.reinforcer_detector = ReinforcerDetector(cfg)
        self.quadrant_calc = QuadrantCalculator()
    
    def find_nearest_bz(self, zones: List[Zone], cmp: float) -> Optional[Zone]:
        """Find nearest valid BZ below CMP.
        
        v3.8.2: Gap zones (GDZ) require session_accepted=True to participate
        in trend calculation (Trend v4.4.1 Sec 14).
        """
        valid_bzs = [z for z in zones if z.is_buy_zone and not z.invalidated and z.distal < cmp
                     and not (z.ztype in (ZoneType.GDZ, ZoneType.GSZ) and not z.session_accepted)]
        if not valid_bzs:
            return None
        return max(valid_bzs, key=lambda z: z.distal)
    
    def find_nearest_sz(self, zones: List[Zone], cmp: float) -> Optional[Zone]:
        """Find nearest valid SZ above CMP.
        
        v3.8.2: Gap zones (GSZ) require session_accepted=True to participate
        in trend calculation (Trend v4.4.1 Sec 14).
        """
        valid_szs = [z for z in zones if z.is_sell_zone and not z.invalidated and z.distal > cmp
                     and not (z.ztype in (ZoneType.GDZ, ZoneType.GSZ) and not z.session_accepted)]
        if not valid_szs:
            return None
        return min(valid_szs, key=lambda z: z.distal)
    
    def find_next_sz_above(self, zones: List[Zone], reference_sz: Zone) -> Optional[Zone]:
        """Find next SZ above the reference SZ for Rule C Scenario 2/3.
        v3.8.2: Excludes unaccepted gap zones."""
        valid_szs = [z for z in zones if z.is_sell_zone and not z.invalidated 
                     and z.distal > reference_sz.distal and z.zone_id != reference_sz.zone_id
                     and not (z.ztype in (ZoneType.GDZ, ZoneType.GSZ) and not z.session_accepted)]
        if not valid_szs:
            return None
        return min(valid_szs, key=lambda z: z.distal)
    
    def find_next_bz_below(self, zones: List[Zone], reference_bz: Zone) -> Optional[Zone]:
        """Find next BZ below the reference BZ for Rule C Scenario 2/3.
        v3.8.2: Excludes unaccepted gap zones."""
        valid_bzs = [z for z in zones if z.is_buy_zone and not z.invalidated 
                     and z.distal < reference_bz.distal and z.zone_id != reference_bz.zone_id
                     and not (z.ztype in (ZoneType.GDZ, ZoneType.GSZ) and not z.session_accepted)]
        if not valid_bzs:
            return None
        return max(valid_bzs, key=lambda z: z.distal)
    
    def calculate_trend(self, tf: TF, cs: CandleSeries, zones: List[Zone],
                        htf_regime: Optional[TrendRegime] = None,
                        htf_sz_overhead: bool = False,
                        htf_bz_below: bool = False) -> TrendResult:
        """
        Calculate trend for a single timeframe.
        
        v4.4.1 Section 5: Rules A-F
        """
        cmp = cs.cmp
        
        # Rule A: Structural Primacy (quadrant excluded)
        nearest_bz = self.find_nearest_bz(zones, cmp)
        nearest_sz = self.find_nearest_sz(zones, cmp)
        
        # Calculate quadrant (for execution only, NOT trend)
        bz_distal = nearest_bz.distal if nearest_bz else None
        sz_distal = nearest_sz.distal if nearest_sz else None
        quadrant = self.quadrant_calc.calculate(cmp, bz_distal, sz_distal)
        
        reinforcers = []
        
        # Rule B: Only BZ (Unchallenged Accumulation)
        if nearest_bz and not nearest_sz:
            # HTF Safeguard (Rule F)
            if htf_regime == TrendRegime.DN or htf_sz_overhead:
                return TrendResult(
                    regime=TrendRegime.SW,
                    quadrant=quadrant,
                    nearest_bz=nearest_bz,
                    nearest_sz=None,
                    diagnosis="Only BZ exists but HTF is DN or SZ overhead",
                    rule_applied="Rule B + Rule F (HTF Veto)",
                    htf_veto_applied=True,
                    htf_veto_reason="HTF_DN or SZ_OVERHEAD"
                )
            return TrendResult(
                regime=TrendRegime.UP,
                quadrant=quadrant,
                nearest_bz=nearest_bz,
                nearest_sz=None,
                diagnosis="Only BZ exists, no opposing SZ above",
                rule_applied="Rule B (Only BZ)"
            )
        
        # Rule B: Only SZ (Unchallenged Distribution)
        if nearest_sz and not nearest_bz:
            # HTF Safeguard (Rule F)
            if htf_regime == TrendRegime.UP or htf_bz_below:
                return TrendResult(
                    regime=TrendRegime.SW,
                    quadrant=quadrant,
                    nearest_bz=None,
                    nearest_sz=nearest_sz,
                    diagnosis="Only SZ exists but HTF is UP or BZ below",
                    rule_applied="Rule B + Rule F (HTF Veto)",
                    htf_veto_applied=True,
                    htf_veto_reason="HTF_UP or BZ_BELOW"
                )
            return TrendResult(
                regime=TrendRegime.DN,
                quadrant=quadrant,
                nearest_bz=None,
                nearest_sz=nearest_sz,
                diagnosis="Only SZ exists, no opposing BZ below",
                rule_applied="Rule B (Only SZ)"
            )
        
        # Neither BZ nor SZ
        if not nearest_bz and not nearest_sz:
            return TrendResult(
                regime=TrendRegime.SW,
                quadrant=None,
                nearest_bz=None,
                nearest_sz=None,
                diagnosis="No valid zones found",
                rule_applied="No zones"
            )
        
        # Rule C: Sliding Window Dominance (both BZ and SZ exist)
        bz_violated_sz = self.violation_checker.has_bz_violated_sz(cs, nearest_bz, nearest_sz)
        sz_violated_bz = self.violation_checker.has_sz_violated_bz(cs, nearest_sz, nearest_bz)
        
        # Check reinforcers (Rule D/E) — DIAGNOSTIC ONLY (v3.8.2)
        # HH/LH are reported in TrendResult but do NOT trigger Scenario 2 upgrades
        if self.reinforcer_detector.detect_higher_highs(cs, nearest_bz.created_idx):
            reinforcers.append("Higher Highs")
        if self.reinforcer_detector.detect_swing_high_breach(cs, nearest_bz):
            reinforcers.append("Swing High Breach")
        if self.reinforcer_detector.detect_lower_highs(cs, nearest_sz.created_idx):
            reinforcers.append("Lower Highs")
        if self.reinforcer_detector.detect_swing_low_breach(cs, nearest_sz):
            reinforcers.append("Swing Low Breach")
        
        # v3.8.2: Structural Scenario 2 upgrade criteria
        # Computed here, used only in Scenario 2 branches below
        hold_bars = self.cfg.violation_hold_bars
        
        # UPTREND upgrade: Violation Acceptance + Swing High Breach
        up_violation_accepted = self.violation_checker.is_violation_accepted_above(
            cs, nearest_bz, nearest_sz, hold_bars
        )
        up_swing_breach = self.reinforcer_detector.detect_swing_high_breach(cs, nearest_bz)
        
        # DOWNTREND upgrade: Violation Acceptance + Swing Low Breach
        dn_violation_accepted = self.violation_checker.is_violation_accepted_below(
            cs, nearest_sz, nearest_bz, hold_bars
        )
        dn_swing_breach = self.reinforcer_detector.detect_swing_low_breach(cs, nearest_sz)
        
        # UPTREND scenarios (v4.4.1 Section 5.1 Rule C)
        if bz_violated_sz and not sz_violated_bz:
            sz2 = self.find_next_sz_above(zones, nearest_sz)
            
            # Scenario 1: No SZ above -> UPTREND
            if sz2 is None:
                if htf_regime == TrendRegime.DN or htf_sz_overhead:
                    return TrendResult(
                        regime=TrendRegime.SW,
                        quadrant=quadrant,
                        nearest_bz=nearest_bz,
                        nearest_sz=nearest_sz,
                        diagnosis="BZ violated SZ, no SZ above, but HTF veto",
                        rule_applied="Rule C Scenario 1 + Rule F (HTF Veto)",
                        reinforcers=reinforcers,
                        htf_veto_applied=True,
                        htf_veto_reason="HTF_DN or SZ_OVERHEAD"
                    )
                return TrendResult(
                    regime=TrendRegime.UP,
                    quadrant=quadrant,
                    nearest_bz=nearest_bz,
                    nearest_sz=nearest_sz,
                    diagnosis="BZ CLOSE-violated SZ, no SZ above",
                    rule_applied="Rule C Scenario 1",
                    reinforcers=reinforcers
                )
            
            # Check if BZ also violated SZ2
            bz_violated_sz2 = self.violation_checker.has_bz_violated_sz(cs, nearest_bz, sz2)
            
            # Scenario 3: BZ violated both SZ1 and SZ2 -> UPTREND
            if bz_violated_sz2:
                if htf_regime == TrendRegime.DN or htf_sz_overhead:
                    return TrendResult(
                        regime=TrendRegime.SW,
                        quadrant=quadrant,
                        nearest_bz=nearest_bz,
                        nearest_sz=nearest_sz,
                        diagnosis="BZ violated SZ1 and SZ2, but HTF veto",
                        rule_applied="Rule C Scenario 3 + Rule F (HTF Veto)",
                        reinforcers=reinforcers,
                        htf_veto_applied=True,
                        htf_veto_reason="HTF_DN or SZ_OVERHEAD"
                    )
                return TrendResult(
                    regime=TrendRegime.UP,
                    quadrant=quadrant,
                    nearest_bz=nearest_bz,
                    nearest_sz=nearest_sz,
                    diagnosis="BZ CLOSE-violated both SZ1 and SZ2 (multi-zone dominance)",
                    rule_applied="Rule C Scenario 3",
                    reinforcers=reinforcers
                )
            
            # Scenario 2: SZ2 intact -> SIDEWAYS by default
            # v3.8.2: Upgrade to UPTREND ONLY if BOTH conditions met:
            #   1. Violation Acceptance: CLOSE sustains above SZ1 proximal for N bars
            #   2. Swing High Breach: BZ departure broke a major swing high
            # Plus: HTF must not veto
            if (up_violation_accepted and up_swing_breach 
                    and htf_regime != TrendRegime.DN and not htf_sz_overhead):
                return TrendResult(
                    regime=TrendRegime.UP,
                    quadrant=quadrant,
                    nearest_bz=nearest_bz,
                    nearest_sz=nearest_sz,
                    diagnosis=(
                        "BZ violated SZ1, SZ2 intact — upgraded via "
                        "Violation Acceptance + Swing High Breach (v3.8.2)"
                    ),
                    rule_applied="Rule C Scenario 2 + Structural Upgrade (v3.8.2)",
                    reinforcers=reinforcers
                )
            
            return TrendResult(
                regime=TrendRegime.SW,
                quadrant=quadrant,
                nearest_bz=nearest_bz,
                nearest_sz=nearest_sz,
                diagnosis="BZ violated SZ1, but SZ2 above remains intact",
                rule_applied="Rule C Scenario 2",
                reinforcers=reinforcers
            )
        
        # DOWNTREND scenarios (v4.4.1 Section 5.2 Rule C)
        if sz_violated_bz and not bz_violated_sz:
            bz2 = self.find_next_bz_below(zones, nearest_bz)
            
            # Scenario 1: No BZ below -> DOWNTREND
            if bz2 is None:
                if htf_regime == TrendRegime.UP or htf_bz_below:
                    return TrendResult(
                        regime=TrendRegime.SW,
                        quadrant=quadrant,
                        nearest_bz=nearest_bz,
                        nearest_sz=nearest_sz,
                        diagnosis="SZ violated BZ, no BZ below, but HTF veto",
                        rule_applied="Rule C Scenario 1 + Rule F (HTF Veto)",
                        reinforcers=reinforcers,
                        htf_veto_applied=True,
                        htf_veto_reason="HTF_UP or BZ_BELOW"
                    )
                return TrendResult(
                    regime=TrendRegime.DN,
                    quadrant=quadrant,
                    nearest_bz=nearest_bz,
                    nearest_sz=nearest_sz,
                    diagnosis="SZ CLOSE-violated BZ, no BZ below",
                    rule_applied="Rule C Scenario 1",
                    reinforcers=reinforcers
                )
            
            # Check if SZ also violated BZ2
            sz_violated_bz2 = self.violation_checker.has_sz_violated_bz(cs, nearest_sz, bz2)
            
            # Scenario 3: SZ violated both BZ1 and BZ2 -> DOWNTREND
            if sz_violated_bz2:
                if htf_regime == TrendRegime.UP or htf_bz_below:
                    return TrendResult(
                        regime=TrendRegime.SW,
                        quadrant=quadrant,
                        nearest_bz=nearest_bz,
                        nearest_sz=nearest_sz,
                        diagnosis="SZ violated BZ1 and BZ2, but HTF veto",
                        rule_applied="Rule C Scenario 3 + Rule F (HTF Veto)",
                        reinforcers=reinforcers,
                        htf_veto_applied=True,
                        htf_veto_reason="HTF_UP or BZ_BELOW"
                    )
                return TrendResult(
                    regime=TrendRegime.DN,
                    quadrant=quadrant,
                    nearest_bz=nearest_bz,
                    nearest_sz=nearest_sz,
                    diagnosis="SZ CLOSE-violated both BZ1 and BZ2 (multi-zone dominance)",
                    rule_applied="Rule C Scenario 3",
                    reinforcers=reinforcers
                )
            
            # Scenario 2: BZ2 intact -> SIDEWAYS by default
            # v3.8.2: Upgrade to DOWNTREND ONLY if BOTH conditions met:
            #   1. Violation Acceptance: CLOSE sustains below BZ1 proximal for N bars
            #   2. Swing Low Breach: SZ departure broke a major swing low
            # Plus: HTF must not veto
            if (dn_violation_accepted and dn_swing_breach
                    and htf_regime != TrendRegime.UP and not htf_bz_below):
                return TrendResult(
                    regime=TrendRegime.DN,
                    quadrant=quadrant,
                    nearest_bz=nearest_bz,
                    nearest_sz=nearest_sz,
                    diagnosis=(
                        "SZ violated BZ1, BZ2 intact — upgraded via "
                        "Violation Acceptance + Swing Low Breach (v3.8.2)"
                    ),
                    rule_applied="Rule C Scenario 2 + Structural Upgrade (v3.8.2)",
                    reinforcers=reinforcers
                )
            
            return TrendResult(
                regime=TrendRegime.SW,
                quadrant=quadrant,
                nearest_bz=nearest_bz,
                nearest_sz=nearest_sz,
                diagnosis="SZ violated BZ1, but BZ2 below remains intact",
                rule_applied="Rule C Scenario 2",
                reinforcers=reinforcers
            )
        
        # SIDEWAYS: Both sides violated or neither
        return TrendResult(
            regime=TrendRegime.SW,
            quadrant=quadrant,
            nearest_bz=nearest_bz,
            nearest_sz=nearest_sz,
            diagnosis="Both BZ and SZ exist, neither has multi-zone dominance",
            rule_applied="Section 5.3 (Sideways)",
            reinforcers=reinforcers
        )


# ==============================================================================
# TRADE TYPE CLASSIFIER (v4.4.1 Section 9)
# ==============================================================================

class TradeTypeClassifier:
    """
    v4.4.1 Section 9: Continuation vs Reversal vs No-Trade Classification
    
    Classification Logic Flow:
    Step 1: Is Eval aligned with trade direction?
    Step 2: Is Analyze aligned with trade direction?
    Step 3: If Eval = SW, determine based on Analyze
    """
    
    def classify_long(self, eval_regime: TrendRegime, analyze_regime: TrendRegime) -> TradeType:
        """Classify trade type for LONG positions."""
        
        # Step 1: Is Eval aligned with long direction (UP)?
        if eval_regime == TrendRegime.UP:
            # Step 2: Is Analyze aligned?
            if analyze_regime == TrendRegime.UP:
                return TradeType.CONTINUATION
            elif analyze_regime == TrendRegime.SW:
                return TradeType.CONT_REDUCED
            else:  # DN
                return TradeType.REVERSAL_ONLY  # DBR required
        
        # Step 3: Eval = SW
        elif eval_regime == TrendRegime.SW:
            if analyze_regime == TrendRegime.UP:
                return TradeType.CONT_REDUCED
            elif analyze_regime == TrendRegime.SW:
                return TradeType.RANGE_EXTREME
            else:  # DN
                return TradeType.NO_TRADE
        
        # Eval = DN (opposes long direction)
        else:  # DN
            if analyze_regime == TrendRegime.UP:
                return TradeType.REVERSAL_ONLY  # DBR required
            elif analyze_regime == TrendRegime.SW:
                return TradeType.NO_TRADE
            else:  # DN
                return TradeType.NO_TRADE
    
    def classify_short(self, eval_regime: TrendRegime, analyze_regime: TrendRegime) -> TradeType:
        """Classify trade type for SHORT positions."""
        
        # Step 1: Is Eval aligned with short direction (DN)?
        if eval_regime == TrendRegime.DN:
            if analyze_regime == TrendRegime.DN:
                return TradeType.CONTINUATION
            elif analyze_regime == TrendRegime.SW:
                return TradeType.CONT_REDUCED
            else:  # UP
                return TradeType.REVERSAL_ONLY  # RBD required
        
        # Step 3: Eval = SW
        elif eval_regime == TrendRegime.SW:
            if analyze_regime == TrendRegime.DN:
                return TradeType.CONT_REDUCED
            elif analyze_regime == TrendRegime.SW:
                return TradeType.RANGE_EXTREME
            else:  # UP
                return TradeType.NO_TRADE
        
        # Eval = UP (opposes short direction)
        else:  # UP
            if analyze_regime == TrendRegime.DN:
                return TradeType.REVERSAL_ONLY  # RBD required
            elif analyze_regime == TrendRegime.SW:
                return TradeType.NO_TRADE
            else:  # UP
                return TradeType.NO_TRADE
    
    def is_dbr_required(self, trade_type: TradeType) -> bool:
        """DBR is required when trade type is REVERSAL_ONLY for longs."""
        return trade_type == TradeType.REVERSAL_ONLY
    
    def is_rbd_required(self, trade_type: TradeType) -> bool:
        """RBD is required when trade type is REVERSAL_ONLY for shorts."""
        return trade_type == TradeType.REVERSAL_ONLY


# ==============================================================================
# DBR/RBD VALIDATOR (v4.4.1 Section 10)
# ==============================================================================

class DBRRBDValidator:
    """
    v4.4.1 Section 10: DBR/RBD Gating Requirements
    
    DBR (Drop-Base-Rally) for longs when trade opposes Eval regime
    RBD (Rally-Base-Drop) for shorts when trade opposes Eval regime
    
    STRICT RULE: Without confirmed DBR/RBD meeting ALL criteria,
    REVERSAL trades are NOT permitted.
    """
    
    def __init__(self, cfg: Config):
        self.cfg = cfg
    
    def validate_dbr(self, cs: CandleSeries, zone: Zone, 
                     htf_bz_present: bool, quadrant: Optional[Quadrant]) -> ReversalPattern:
        """
        v4.4.1 Section 10.2: DBR Validation Criteria
        
        Criterion          | Requirement
        -------------------|----------------------------
        Initial Move       | Clear drop into demand area
        Base Formation     | 2-3+ candles of consolidation/absorption
        Departure          | Impulsive rally away from base
        Structure Shift    | Must break a Lower High or swing point
        HTF Alignment      | HTF BZ must be present below/at pattern
        Quadrant           | Pattern must form in Q1 (discount)
        """
        pattern = ReversalPattern(
            pattern_type=PatternType.DBR,
            initial_move_start_idx=0,
            initial_move_end_idx=0,
            base_start_idx=zone.base_start,
            base_end_idx=zone.base_end,
            departure_idx=zone.departure_idx or zone.base_end + 1,
            zone=zone
        )
        
        failures = []
        
        # Criterion 1: Initial Move (clear drop into demand)
        if zone.base_start > 0:
            drop_range = cs.h[zone.base_start - 1] - cs.l[zone.base_start]
            if drop_range > 0:
                pattern.has_initial_move = True
            else:
                failures.append("No clear drop into demand area")
        else:
            failures.append("Cannot verify initial move (zone at start)")
        
        # Criterion 2: Base Formation (2-3+ candles)
        base_len = zone.base_end - zone.base_start + 1
        if self.cfg.dbr_rbd_min_base_candles <= base_len <= self.cfg.dbr_rbd_max_base_candles:
            pattern.has_base_formation = True
        else:
            failures.append(f"Base length {base_len} not in range [{self.cfg.dbr_rbd_min_base_candles}, {self.cfg.dbr_rbd_max_base_candles}]")
        
        # Criterion 3: Departure (impulsive rally)
        if zone.departure_idx and zone.departure_atr >= self.cfg.departure_atr_score1:
            pattern.has_departure = True
        else:
            failures.append("Departure not impulsive enough")
        
        # Criterion 4: Structure Shift (must break a Lower High)
        if zone.departure_idx and zone.departure_idx < cs.n:
            # Look for lower high before zone
            lh_idx = None
            for i in range(max(0, zone.base_start - 10), zone.base_start):
                if i > 0 and cs.h[i] < cs.h[i-1] and (i + 1 >= cs.n or cs.h[i] < cs.h[i+1]):
                    lh_idx = i
            
            # Check if departure broke the lower high
            if lh_idx and cs.h[zone.departure_idx] > cs.h[lh_idx]:
                pattern.has_structure_shift = True
            else:
                failures.append("No Lower High breach detected")
        else:
            failures.append("Cannot verify structure shift")
        
        # Criterion 5: HTF Alignment (HTF BZ must be present)
        if htf_bz_present:
            pattern.has_htf_alignment = True
        else:
            failures.append("HTF BZ not present")
        
        # Criterion 6: Quadrant (must be Q1)
        if quadrant == Quadrant.Q1:
            pattern.correct_quadrant = True
        else:
            failures.append(f"Quadrant is {quadrant}, must be Q1")
        
        # Overall validation
        pattern.validation_failures = failures
        pattern.is_valid = (
            pattern.has_initial_move and
            pattern.has_base_formation and
            pattern.has_departure and
            pattern.has_structure_shift and
            pattern.has_htf_alignment and
            pattern.correct_quadrant
        )
        
        return pattern
    
    def validate_rbd(self, cs: CandleSeries, zone: Zone,
                     htf_sz_present: bool, quadrant: Optional[Quadrant]) -> ReversalPattern:
        """
        v4.4.1 Section 10.2: RBD Validation Criteria
        
        Mirror of DBR for short positions.
        """
        pattern = ReversalPattern(
            pattern_type=PatternType.RBD,
            initial_move_start_idx=0,
            initial_move_end_idx=0,
            base_start_idx=zone.base_start,
            base_end_idx=zone.base_end,
            departure_idx=zone.departure_idx or zone.base_end + 1,
            zone=zone
        )
        
        failures = []
        
        # Criterion 1: Initial Move (clear rally into supply)
        if zone.base_start > 0:
            rally_range = cs.h[zone.base_start] - cs.l[zone.base_start - 1]
            if rally_range > 0:
                pattern.has_initial_move = True
            else:
                failures.append("No clear rally into supply area")
        else:
            failures.append("Cannot verify initial move (zone at start)")
        
        # Criterion 2: Base Formation
        base_len = zone.base_end - zone.base_start + 1
        if self.cfg.dbr_rbd_min_base_candles <= base_len <= self.cfg.dbr_rbd_max_base_candles:
            pattern.has_base_formation = True
        else:
            failures.append(f"Base length {base_len} not in range")
        
        # Criterion 3: Departure (impulsive drop)
        if zone.departure_idx and zone.departure_atr >= self.cfg.departure_atr_score1:
            pattern.has_departure = True
        else:
            failures.append("Departure not impulsive enough")
        
        # Criterion 4: Structure Shift (must break a Higher Low)
        if zone.departure_idx and zone.departure_idx < cs.n:
            hl_idx = None
            for i in range(max(0, zone.base_start - 10), zone.base_start):
                if i > 0 and cs.l[i] > cs.l[i-1] and (i + 1 >= cs.n or cs.l[i] > cs.l[i+1]):
                    hl_idx = i
            
            if hl_idx and cs.l[zone.departure_idx] < cs.l[hl_idx]:
                pattern.has_structure_shift = True
            else:
                failures.append("No Higher Low breach detected")
        else:
            failures.append("Cannot verify structure shift")
        
        # Criterion 5: HTF Alignment (HTF SZ must be present)
        if htf_sz_present:
            pattern.has_htf_alignment = True
        else:
            failures.append("HTF SZ not present")
        
        # Criterion 6: Quadrant (must be Q3)
        if quadrant == Quadrant.Q3:
            pattern.correct_quadrant = True
        else:
            failures.append(f"Quadrant is {quadrant}, must be Q3")
        
        pattern.validation_failures = failures
        pattern.is_valid = (
            pattern.has_initial_move and
            pattern.has_base_formation and
            pattern.has_departure and
            pattern.has_structure_shift and
            pattern.has_htf_alignment and
            pattern.correct_quadrant
        )
        
        return pattern


# ==============================================================================
# HTF VETO ENGINE (v4.4.1 Section 6.2)
# ==============================================================================

class HTFVetoEngine:
    """
    v4.4.1 Section 6.2: HTF/LTF Veto Rules (Strict)
    
    ABSOLUTE RULE: Higher Timeframe Structure ALWAYS Dominates. No exceptions.
    
    Situation                          | Veto Rule
    -----------------------------------|------------------------------------------
    HTF SZ overhead + LTF uptrend      | Block continuation longs; only DBR permitted
    HTF BZ below + LTF downtrend       | Block continuation shorts; only RBD permitted
    HTF UP + Analyze DN                | CONFLICT: No continuation; DBR required
    HTF DN + Analyze UP                | CONFLICT: No continuation; RBD required
    LTF zone inside opposing HTF zone  | LTF zone is execution-only; does NOT redefine trend
    """
    
    def check_veto(self, eval_regime: TrendRegime, analyze_regime: TrendRegime,
                   htf_sz_overhead: bool, htf_bz_below: bool) -> Tuple[bool, bool, Optional[str]]:
        """
        Check HTF veto conditions.
        
        Returns: (veto_longs, veto_shorts, reason)
        """
        veto_longs = False
        veto_shorts = False
        reason = None
        
        # HTF SZ overhead + LTF uptrend -> Block continuation longs
        if htf_sz_overhead and eval_regime in (TrendRegime.UP, TrendRegime.SW):
            if analyze_regime == TrendRegime.UP:
                veto_longs = True
                reason = "HTF SZ overhead blocks continuation longs; only DBR permitted"
        
        # HTF BZ below + LTF downtrend -> Block continuation shorts
        if htf_bz_below and eval_regime in (TrendRegime.DN, TrendRegime.SW):
            if analyze_regime == TrendRegime.DN:
                veto_shorts = True
                reason = "HTF BZ below blocks continuation shorts; only RBD permitted"
        
        # HTF UP + Analyze DN -> CONFLICT
        if eval_regime == TrendRegime.UP and analyze_regime == TrendRegime.DN:
            veto_shorts = True  # No continuation shorts, only RBD
            reason = "CONFLICT: HTF UP + Analyze DN; RBD required for shorts"
        
        # HTF DN + Analyze UP -> CONFLICT
        if eval_regime == TrendRegime.DN and analyze_regime == TrendRegime.UP:
            veto_longs = True  # No continuation longs, only DBR
            reason = "CONFLICT: HTF DN + Analyze UP; DBR required for longs"
        
        return veto_longs, veto_shorts, reason


# ==============================================================================
# EXECUTION DECISION ENGINE (v4.4.1 Sections 7-8)
# ==============================================================================

class ExecutionDecisionEngine:
    """
    Sections 7 & 8: Execution Decision Trees (9 scenarios each)
    
    Enhanced with TradeType classification and DBR/RBD requirements.
    """
    
    # Section 7: BUY Decision Tree
    # (Eval, Analyze) -> (Bias, Permitted Setup, Allow Long, Trade Type, Hard Conditions)
    BUY_MATRIX = {
        (TrendRegime.UP, TrendRegime.UP): ("Strong Bullish", "Continuation longs", True, TradeType.CONTINUATION, "Q1/Q2; avoid HTF SZ overhead; full size"),
        (TrendRegime.UP, TrendRegime.SW): ("Cautious Bullish", "BZ longs only", True, TradeType.CONT_REDUCED, "Q1 only; zone-in-zone preferred; reduced size"),
        (TrendRegime.UP, TrendRegime.DN): ("Conflicted", "DBR longs only", True, TradeType.REVERSAL_ONLY, "DBR required; price must enter Analyze BZ; Q1; tight risk"),
        (TrendRegime.SW, TrendRegime.UP): ("Emerging Bullish", "BZ longs (reduced)", True, TradeType.CONT_REDUCED, "Q1; fresh BZ; confirmation required"),
        (TrendRegime.SW, TrendRegime.SW): ("Neutral", "Range-extremes", True, TradeType.RANGE_EXTREME, "Q1; clear rejection; no trend assumption"),
        (TrendRegime.SW, TrendRegime.DN): ("Weak Bearish", "Typically no longs", False, TradeType.NO_TRADE, "Only deepest discount BZ with HTF demand; otherwise avoid"),
        (TrendRegime.DN, TrendRegime.UP): ("Conflicted", "DBR longs only", True, TradeType.REVERSAL_ONLY, "DBR + HTF demand required; Q1 only; tight risk"),
        (TrendRegime.DN, TrendRegime.SW): ("Weak Bearish", "Deep discount BZ only", False, TradeType.NO_TRADE, "Only if entering HTF BZ; Q1; reduced size"),
        (TrendRegime.DN, TrendRegime.DN): ("Strong Bearish", "NO LONGS", False, TradeType.NO_TRADE, "Wait for regime change; reassess after confirmed DBR"),
    }
    
    # Section 8: SELL Decision Tree
    SELL_MATRIX = {
        (TrendRegime.DN, TrendRegime.DN): ("Strong Bearish", "Continuation shorts", True, TradeType.CONTINUATION, "Q3/Q2; avoid HTF BZ below; full size"),
        (TrendRegime.DN, TrendRegime.SW): ("Cautious Bearish", "SZ shorts only", True, TradeType.CONT_REDUCED, "Q3 only; zone-in-zone preferred; reduced size"),
        (TrendRegime.DN, TrendRegime.UP): ("Conflicted", "RBD shorts only", True, TradeType.REVERSAL_ONLY, "RBD required; price must enter Analyze SZ; Q3; tight risk"),
        (TrendRegime.SW, TrendRegime.DN): ("Emerging Bearish", "SZ shorts (reduced)", True, TradeType.CONT_REDUCED, "Q3; fresh SZ; confirmation required"),
        (TrendRegime.SW, TrendRegime.SW): ("Neutral", "Range-extremes", True, TradeType.RANGE_EXTREME, "Q3; clear rejection; no trend assumption"),
        (TrendRegime.SW, TrendRegime.UP): ("Weak Bullish", "Typically no shorts", False, TradeType.NO_TRADE, "Only deepest premium SZ with HTF supply; otherwise avoid"),
        (TrendRegime.UP, TrendRegime.DN): ("Conflicted", "RBD shorts only", True, TradeType.REVERSAL_ONLY, "RBD + HTF supply required; Q3 only; tight risk"),
        (TrendRegime.UP, TrendRegime.SW): ("Weak Bullish", "Deep premium SZ only", False, TradeType.NO_TRADE, "Only if entering HTF SZ; Q3; reduced size"),
        (TrendRegime.UP, TrendRegime.UP): ("Strong Bullish", "NO SHORTS", False, TradeType.NO_TRADE, "Wait for regime change; reassess after confirmed RBD"),
    }
    
    def __init__(self):
        self.trade_type_classifier = TradeTypeClassifier()
    
    def get_permissions(self, eval_regime: TrendRegime, 
                        analyze_regime: TrendRegime) -> Dict:
        """
        Get complete execution permissions with trade type classification.
        
        Returns dict with:
        - allow_long, allow_short
        - bias
        - trade_type_long, trade_type_short
        - dbr_required, rbd_required
        - hard_conditions_long, hard_conditions_short
        """
        key = (eval_regime, analyze_regime)
        
        buy_info = self.BUY_MATRIX.get(key)
        sell_info = self.SELL_MATRIX.get(key)
        
        if buy_info is None or sell_info is None:
            return {
                'allow_long': False,
                'allow_short': False,
                'bias': 'Unknown',
                'trade_type_long': TradeType.NO_TRADE,
                'trade_type_short': TradeType.NO_TRADE,
                'dbr_required': False,
                'rbd_required': False,
                'hard_conditions_long': '',
                'hard_conditions_short': ''
            }
        
        bias, long_setup, allow_long, trade_type_long, hard_cond_long = buy_info
        _, short_setup, allow_short, trade_type_short, hard_cond_short = sell_info
        
        return {
            'allow_long': allow_long,
            'allow_short': allow_short,
            'bias': bias,
            'trade_type_long': trade_type_long,
            'trade_type_short': trade_type_short,
            'dbr_required': trade_type_long == TradeType.REVERSAL_ONLY,
            'rbd_required': trade_type_short == TradeType.REVERSAL_ONLY,
            'long_setup': long_setup,
            'short_setup': short_setup,
            'hard_conditions_long': hard_cond_long,
            'hard_conditions_short': hard_cond_short
        }


# ==============================================================================
# ZONE QUALITY SCORER (v4.4.1 Section 11)
# ==============================================================================

class ZoneQualityScorer:
    """
    v4.4.1 Section 11: Zone Quality Scoring
    
    Score each zone 0-2 on each dimension. Prioritize total score + HTF alignment.
    
    Dimension          | Score 0          | Score 1              | Score 2
    -------------------|------------------|----------------------|------------------
    Base Quality       | No clear base    | Acceptable           | Clean; orderly
    Departure Strength | Weak             | Moderate             | Impulsive; full
    Freshness          | 3+ retests       | 1 retest             | Untested (fresh)
    HTF Alignment      | Against regime   | Neutral/unclear      | Aligned with HTF
    Distance Buffer    | < 1 ATR          | 1-2 ATR              | > 2 ATR
    
    Priority: Score >= 8 = High | 5-7 = Medium | < 5 = Low / Avoid
    """
    
    def __init__(self, cfg: Config):
        self.cfg = cfg
    
    def score_base_quality(self, zone: Zone) -> int:
        """Score 0-2 for base quality."""
        if zone.base_len == 0:
            return 0  # No clear base
        elif zone.base_len == 1:
            return 1  # Single candle (acceptable)
        elif 2 <= zone.base_len <= self.cfg.max_base_len:
            return 2  # Clean, orderly base
        else:
            return 0  # Too many candles (messy)
    
    def score_departure_strength(self, zone: Zone) -> int:
        """Score 0-2 for departure strength."""
        if zone.departure_atr >= self.cfg.departure_atr_score2 and zone.body_pct >= self.cfg.departure_body_score2:
            return 2  # Impulsive, full removal
        elif zone.departure_atr >= self.cfg.departure_atr_score1 and zone.body_pct >= self.cfg.departure_body_score1:
            return 1  # Moderate, partial removal
        else:
            return 0  # Weak, no structure removal
    
    def score_freshness(self, zone: Zone) -> int:
        """Score 0-2 for freshness."""
        if zone.retest_count == 0:
            return 2  # Untested (fresh)
        elif zone.retest_count == 1:
            return 1  # One retest
        else:
            return 0  # 2+ retests
    
    def score_htf_alignment(self, zone: Zone, htf_regime: Optional[TrendRegime]) -> int:
        """Score 0-2 for HTF alignment."""
        if htf_regime is None:
            return 1  # Neutral (no HTF data)
        
        if zone.is_buy_zone:
            if htf_regime == TrendRegime.UP:
                return 2  # Aligned
            elif htf_regime == TrendRegime.SW:
                return 1  # Neutral
            else:  # DN
                return 0  # Against
        else:  # Sell zone
            if htf_regime == TrendRegime.DN:
                return 2  # Aligned
            elif htf_regime == TrendRegime.SW:
                return 1  # Neutral
            else:  # UP
                return 0  # Against
    
    def score_distance_buffer(self, zone: Zone, opposing_zone: Optional[Zone], atr_value: float) -> int:
        """Score 0-2 for distance buffer to opposing zone."""
        if opposing_zone is None or atr_value <= 0:
            return 2  # No opposing zone = maximum buffer
        
        distance = abs(opposing_zone.distal - zone.distal)
        atr_distance = distance / atr_value
        
        if atr_distance > self.cfg.distance_buffer_atr_high:
            return 2  # > 2 ATR buffer
        elif atr_distance >= self.cfg.distance_buffer_atr_low:
            return 1  # 1-2 ATR buffer
        else:
            return 0  # < 1 ATR buffer
    
    def calculate_score(self, zone: Zone, htf_regime: Optional[TrendRegime],
                        opposing_zone: Optional[Zone], atr_value: float,
                        ema_20_value: Optional[float] = None) -> int:
        """Calculate total quality score (0-10, +1 for EMA-20 confluence = max 11)."""
        score = 0
        score += self.score_base_quality(zone)
        score += self.score_departure_strength(zone)
        score += self.score_freshness(zone)
        score += self.score_htf_alignment(zone, htf_regime)
        score += self.score_distance_buffer(zone, opposing_zone, atr_value)
        # BUG-12 FIX: EMA-20 confluence (Methodology Sec 8, +1 scoring only, never hard gate)
        score += self.score_ema_confluence(zone, ema_20_value)
        return score
    
    def score_ema_confluence(self, zone: Zone, ema_20: Optional[float]) -> int:
        """
        BUG-12: EMA-20 confluence scoring (Methodology Sec 8).
        
        +1 if EMA-20 is within or near zone boundary (supports trade direction).
        BZ: EMA at or below proximal (price approaching from above into demand)
        SZ: EMA at or above proximal (price approaching from below into supply)
        Buffer: 20% of zone_height from proximal.
        """
        if ema_20 is None or zone.zone_height == 0:
            return 0
        
        buffer = 0.20 * zone.zone_height
        
        if zone.is_buy_zone:
            # BZ confluence: EMA within zone OR just above proximal (within buffer)
            if zone.distal <= ema_20 <= zone.proximal:
                return 1  # EMA inside zone
            if zone.proximal < ema_20 <= zone.proximal + buffer:
                return 1  # EMA just above proximal (near zone)
        else:
            # SZ confluence: EMA within zone OR just below proximal (within buffer)
            if zone.proximal <= ema_20 <= zone.distal:
                return 1  # EMA inside zone
            if zone.proximal - buffer <= ema_20 < zone.proximal:
                return 1  # EMA just below proximal (near zone)
        
        return 0
    
    def classify_priority(self, score: int) -> str:
        """Classify zone priority based on score."""
        if score >= self.cfg.zone_quality_high:
            return "HIGH"
        elif score >= self.cfg.zone_quality_medium:
            return "MEDIUM"
        else:
            return "AVOID"
    
    def score_zone(self, zone: Zone, htf_regime: Optional[TrendRegime],
                   opposing_zone: Optional[Zone], atr_value: float,
                   ema_20_value: Optional[float] = None) -> None:
        """Score zone and update its attributes."""
        zone.raw_score = self.calculate_score(zone, htf_regime, opposing_zone, atr_value, ema_20_value)
        
        # BUG-14 FIX: Compute penetration_penalty from zone.penetration_pct
        if zone.penetration_pct > 0:
            if zone.penetration_pct <= 20:
                zone.penetration_penalty = 0
            elif zone.penetration_pct <= 50:
                zone.penetration_penalty = 1
            elif zone.penetration_pct <= 75:
                zone.penetration_penalty = 2
            else:
                zone.penetration_penalty = 3
        
        # BUG-13 NOTE: approach_penalty requires bar-by-bar approach speed analysis.
        # Proper implementation needs last N candles measuring ATR-per-bar rate into zone.
        # Deferred to v3.9 — requires CandleSeries in scorer (currently not passed).
        # zone.approach_penalty remains 0 for now.
        
        zone.final_score = max(0, zone.raw_score - zone.age_penalty - zone.approach_penalty - zone.penetration_penalty)
        zone.quality_priority = self.classify_priority(zone.final_score)


# ==============================================================================
# SLIDING WINDOW MANAGER (v4.4.1 Section 13.1)
# ==============================================================================

class SlidingWindowManager:
    """
    v4.4.1 Section 13.1: Sliding Window Boundaries
    
    When identifying 'nearest BZ' and 'nearest SZ' for Rule C:
    - Max Lookback Bars: 200 (configurable)
    - Max ATR Distance: 20 ATR (configurable)
    - Window Type: min(bars limit, ATR distance limit)
    """
    
    def __init__(self, cfg: Config):
        self.cfg = cfg
    
    def is_zone_in_window(self, zone: Zone, current_idx: int, cmp: float, atr_value: float) -> bool:
        """
        Check if zone is within sliding window for Rule C.
        
        Window = zones where:
          created_idx >= (current_idx - max_bars) AND
          abs(zone.distal - CMP) <= max_atr * ATR(14)
        """
        # Check bars limit
        bars_since_creation = current_idx - zone.created_idx
        if bars_since_creation > self.cfg.sliding_window_max_bars:
            return False
        
        # Check ATR distance limit
        if atr_value > 0:
            atr_distance = abs(zone.distal - cmp) / atr_value
            if atr_distance > self.cfg.sliding_window_max_atr:
                return False
        
        return True
    
    def filter_zones_in_window(self, zones: List[Zone], current_idx: int, 
                               cmp: float, atr_value: float) -> List[Zone]:
        """Filter zones to only those within sliding window."""
        return [z for z in zones if self.is_zone_in_window(z, current_idx, cmp, atr_value)]


# ==============================================================================
# ZONE AGE MANAGER (v4.4.1 Section 13.2)
# ==============================================================================

class ZoneAgeManager:
    """
    v4.4.1 Section 13.2: Zone Age Classification
    
    Age Classes:
    - FRESH: < 50 bars since creation, no penalty
    - ACTIVE: 50-200 bars + CMP within 5 ATR, -1 penalty
    - STALE: > 200 bars OR CMP > 10 ATR away, -2 penalty
    - REACTIVATED: Was STALE but CMP returned to zone, reset to -1
    """
    
    def __init__(self, cfg: Config):
        self.cfg = cfg
    
    def classify_age(self, zone: Zone, current_idx: int, cmp: float, atr_value: float) -> str:
        """Classify zone age and return age class."""
        bars_since_creation = current_idx - zone.created_idx
        zone.age_bars = bars_since_creation
        
        # Calculate ATR distance
        atr_distance = abs(zone.distal - cmp) / atr_value if atr_value > 0 else 0
        
        # Check FRESH
        if bars_since_creation < self.cfg.zone_age_fresh_bars:
            return "FRESH"
        
        # Check STALE (by bars or ATR distance)
        if bars_since_creation > self.cfg.zone_age_active_bars:
            # Check for reactivation
            if self._is_cmp_in_zone(zone, cmp):
                return "REACTIVATED"
            return "STALE"
        
        if atr_distance > self.cfg.zone_age_stale_atr:
            # Check for reactivation
            if self._is_cmp_in_zone(zone, cmp):
                return "REACTIVATED"
            return "STALE"
        
        # Check ACTIVE (within 5 ATR)
        if atr_distance <= self.cfg.zone_age_active_atr:
            return "ACTIVE"
        
        return "STALE"
    
    def _is_cmp_in_zone(self, zone: Zone, cmp: float) -> bool:
        """Check if CMP is within zone boundaries (for reactivation)."""
        return zone.low_edge <= cmp <= zone.high_edge
    
    def get_age_penalty(self, age_class: str) -> int:
        """Get scoring penalty for age class."""
        penalties = {
            "FRESH": self.cfg.zone_age_fresh_penalty,
            "ACTIVE": self.cfg.zone_age_active_penalty,
            "STALE": self.cfg.zone_age_stale_penalty,
            "REACTIVATED": self.cfg.zone_age_active_penalty  # Reset to ACTIVE penalty
        }
        return penalties.get(age_class, 0)
    
    def update_zone_age(self, zone: Zone, current_idx: int, cmp: float, atr_value: float) -> None:
        """Update zone's age classification and penalty."""
        new_age_class = self.classify_age(zone, current_idx, cmp, atr_value)
        
        # Track reactivation
        if zone.age_class == "STALE" and new_age_class == "REACTIVATED":
            zone.reactivation_count += 1
        
        zone.age_class = new_age_class
        zone.age_penalty = abs(self.get_age_penalty(new_age_class))


# ==============================================================================
# GAP ZONE INTEGRATION (v4.4.1 Section 14)
# ==============================================================================

class GapZoneIntegrator:
    """
    v4.4.1 Section 14: Gap Zone Integration
    
    - GDZ = BZ equivalent for Rule C
    - GSZ = SZ equivalent for Rule C
    - Session acceptance required before Rule C inclusion
    """
    
    def __init__(self, cfg: Config):
        self.cfg = cfg
    
    def is_valid_for_rule_c(self, zone: Zone) -> bool:
        """
        Check if gap zone is valid for Rule C trend calculation.
        
        Gap zones require session_accepted == TRUE before counting.
        """
        if zone.ztype not in (ZoneType.GDZ, ZoneType.GSZ):
            return True  # Regular zones always valid
        
        return zone.session_accepted
    
    def get_equivalent_type(self, zone: Zone) -> str:
        """Get equivalent zone type for Rule C."""
        if zone.ztype == ZoneType.GDZ:
            return "BZ"
        elif zone.ztype == ZoneType.GSZ:
            return "SZ"
        elif zone.ztype == ZoneType.BZ:
            return "BZ"
        else:
            return "SZ"
    
    def score_gap_size(self, gap_atr: float) -> int:
        """
        Score gap size (utility for external callers).
        Gap v2.4 Sec 4 — Dimension 2.
        
        NOTE: Internal pipeline uses GapModule._score_composite() which
        scores all 6 dimensions. This method is retained as a public utility
        for callers that need individual dimension scoring.
        
        Score 0: < 0.5x ATR
        Score 1: 0.5 - 0.75x ATR
        Score 2: > 0.75x ATR
        """
        if gap_atr > self.cfg.gap_score_size_high_atr:
            return 2
        elif gap_atr >= self.cfg.gap_score_size_medium_atr:
            return 1
        else:
            return 0


# ==============================================================================
# WICK VIOLATION HANDLER (v4.4.1 Section 15.2)
# ==============================================================================

class WickViolationHandler:
    """
    v4.4.1 Section 15.2: Wick Violation Handling
    
    Context-dependent treatment:
    - Trend Calculation: CLOSE required, wick = early warning only
    - Zone Status: Wick beyond distal = TESTED state, -1 penalty
    - HTF Veto: Wick = increased caution, NOT full veto
    - Failed Violation: Wick + rejection = +15% reversal probability
    """
    
    def __init__(self, cfg: Config):
        self.cfg = cfg
    
    def detect_wick_violation(self, cs: CandleSeries, zone: Zone) -> bool:
        """Detect if zone has wick violation (secondary violation)."""
        i = cs.n - 1
        if zone.is_buy_zone:
            # Wick below distal but close inside
            if cs.l[i] < zone.distal and cs.c[i] >= zone.distal:
                return True
        else:
            # Wick above distal but close inside
            if cs.h[i] > zone.distal and cs.c[i] <= zone.distal:
                return True
        return False
    
    def detect_failed_violation(self, cs: CandleSeries, zone: Zone) -> bool:
        """
        Detect failed violation (wick beyond distal + rejection back).
        
        Returns True if zone shows wick violation followed by rejection.
        """
        if cs.n < 2:
            return False
        
        i = cs.n - 1
        prev_i = cs.n - 2
        
        if zone.is_buy_zone:
            # Previous bar wicked below, current bar closed above proximal (rejection)
            if cs.l[prev_i] < zone.distal and cs.c[i] > zone.proximal:
                return True
        else:
            # Previous bar wicked above, current bar closed below proximal (rejection)
            if cs.h[prev_i] > zone.distal and cs.c[i] < zone.proximal:
                return True
        
        return False
    
    def update_wick_status(self, cs: CandleSeries, zone: Zone) -> None:
        """Update zone's wick violation status and reversal probability."""
        zone.wick_violation_detected = self.detect_wick_violation(cs, zone)
        
        if self.detect_failed_violation(cs, zone):
            zone.reversal_probability_boost = self.cfg.wick_violation_reversal_probability_boost
        else:
            zone.reversal_probability_boost = 0.0


# ==============================================================================
# THREE-WAY CONFLICT RESOLVER (v4.4.1 Section 15.1)
# ==============================================================================

class ThreeWayConflictResolver:
    """
    v4.4.1 Section 15.1: Three-Way Conflict Resolution
    
    When E, A, X all show different regimes:
    - E dominates when directional (UP or DN)
    - A becomes tiebreaker when E = SW
    - X NEVER overrides E or A for regime determination
    """
    
    def resolve(self, regime_E: TrendRegime, regime_A: TrendRegime, 
                regime_X: TrendRegime) -> Dict:
        """
        Resolve three-way conflict and return resolution.
        
        Returns dict with:
        - primary_regime: The dominant regime
        - trade_bias: Direction bias for trading
        - allow_long, allow_short: Permissions
        - resolution_reason: Explanation
        """
        # Check if all three differ
        regimes = {regime_E, regime_A, regime_X}
        all_different = len(regimes) == 3
        
        if not all_different:
            # Standard two-way resolution (delegate to existing logic)
            return {
                'resolved': False,
                'reason': "Not a three-way conflict"
            }
        
        # E dominates when directional
        if regime_E == TrendRegime.UP:
            return {
                'resolved': True,
                'primary_regime': TrendRegime.UP,
                'trade_bias': 'Bullish (E dominates)',
                'allow_long': True,
                'allow_short': False,
                'trade_type_long': TradeType.CONT_REDUCED,
                'trade_type_short': TradeType.NO_TRADE,
                'resolution_reason': f"E={regime_E} dominates; A={regime_A} reduces confidence; X={regime_X} ignored"
            }
        
        if regime_E == TrendRegime.DN:
            return {
                'resolved': True,
                'primary_regime': TrendRegime.DN,
                'trade_bias': 'Bearish (E dominates)',
                'allow_long': False,
                'allow_short': True,
                'trade_type_long': TradeType.NO_TRADE,
                'trade_type_short': TradeType.CONT_REDUCED,
                'resolution_reason': f"E={regime_E} dominates; A={regime_A} reduces confidence; X={regime_X} ignored"
            }
        
        # E = SW: A becomes tiebreaker
        if regime_E == TrendRegime.SW:
            if regime_A == TrendRegime.UP:
                return {
                    'resolved': True,
                    'primary_regime': TrendRegime.UP,
                    'trade_bias': 'Bullish (A tiebreaker)',
                    'allow_long': True,
                    'allow_short': False,
                    'trade_type_long': TradeType.CONT_REDUCED,
                    'trade_type_short': TradeType.NO_TRADE,
                    'resolution_reason': f"E={regime_E}; A={regime_A} becomes tiebreaker; X={regime_X} ignored"
                }
            else:  # regime_A == DN
                return {
                    'resolved': True,
                    'primary_regime': TrendRegime.DN,
                    'trade_bias': 'Bearish (A tiebreaker)',
                    'allow_long': False,
                    'allow_short': True,
                    'trade_type_long': TradeType.NO_TRADE,
                    'trade_type_short': TradeType.CONT_REDUCED,
                    'resolution_reason': f"E={regime_E}; A={regime_A} becomes tiebreaker; X={regime_X} ignored"
                }
        
        return {
            'resolved': False,
            'reason': "Unexpected regime combination"
        }


# ==============================================================================
# MULTI-TIMEFRAME TREND CALCULATOR (v4.4.1 Section 6)
# ==============================================================================

class MultiTimeframeTrendCalculator:
    """
    Section 6: Multi-Timeframe Hierarchy
    
    Enhanced with:
    - Trade Type classification (v4.4.1 Section 9)
    - DBR/RBD requirements (v4.4.1 Section 10)
    - HTF Veto logic (v4.4.1 Section 6.2)
    """
    
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.trend_engine = TrendEngine(cfg)
        self.execution_engine = ExecutionDecisionEngine()
        self.htf_veto_engine = HTFVetoEngine()
        self.trade_type_classifier = TradeTypeClassifier()
    
    def calculate_full_context(
        self,
        cs_E: CandleSeries, zones_E: List[Zone],
        cs_A: CandleSeries, zones_A: List[Zone],
        cs_X: CandleSeries, zones_X: List[Zone],
        htf_sz_overhead: bool = False,
        htf_bz_below: bool = False
    ) -> TrendContext:
        """
        Calculate complete trend context across all timeframes.
        
        Hierarchy:
        1. E regime calculated first (no HTF reference)
        2. A regime calculated with E as HTF veto
        3. X regime calculated with A as HTF veto
        4. Trade Type classification
        5. HTF Veto check
        6. DBR/RBD requirements determination
        """
        
        # Step 1: Calculate Evaluate TF (primary)
        result_E = self.trend_engine.calculate_trend(
            tf=TF.E, cs=cs_E, zones=zones_E, htf_regime=None
        )
        
        # Step 2: Calculate Analyze TF with E as HTF
        result_A = self.trend_engine.calculate_trend(
            tf=TF.A, cs=cs_A, zones=zones_A, 
            htf_regime=result_E.regime,
            htf_sz_overhead=htf_sz_overhead,
            htf_bz_below=htf_bz_below
        )
        
        # Step 3: Calculate Execute TF with A as HTF
        result_X = self.trend_engine.calculate_trend(
            tf=TF.X, cs=cs_X, zones=zones_X, 
            htf_regime=result_A.regime
        )
        
        # Step 4: Get execution permissions with trade types
        permissions = self.execution_engine.get_permissions(result_E.regime, result_A.regime)
        
        # Step 5: Check HTF veto
        veto_longs, veto_shorts, veto_reason = self.htf_veto_engine.check_veto(
            result_E.regime, result_A.regime, htf_sz_overhead, htf_bz_below
        )
        
        # Apply veto
        allow_long = permissions['allow_long'] and not veto_longs
        allow_short = permissions['allow_short'] and not veto_shorts
        
        return TrendContext(
            regime_E=result_E.regime,
            regime_A=result_A.regime,
            regime_X=result_X.regime,
            quadrant_E=result_E.quadrant,
            quadrant_A=result_A.quadrant,
            quadrant_X=result_X.quadrant,
            allow_long=allow_long,
            allow_short=allow_short,
            bias=permissions['bias'],
            permitted_setup=f"Long: {permissions['long_setup']} | Short: {permissions['short_setup']}",
            trade_type_long=permissions['trade_type_long'],
            trade_type_short=permissions['trade_type_short'],
            dbr_required=permissions['dbr_required'],
            rbd_required=permissions['rbd_required'],
            htf_veto_longs=veto_longs,
            htf_veto_shorts=veto_shorts,
            htf_veto_reason=veto_reason,
            result_E=result_E,
            result_A=result_A,
            result_X=result_X
        )


# ==============================================================================
# ZONE DETECTOR
# ==============================================================================

class ZoneDetector:
    def __init__(self, cfg: Config):
        self.cfg = cfg
    
    def _is_basing(self, cs: CandleSeries, i: int) -> bool:
        bp = body_pct(cs.o[i], cs.h[i], cs.l[i], cs.c[i])
        return bp <= self.cfg.basing_body_pct
    
    def _run_len(self, flags: List[bool], start: int) -> int:
        run = 0
        for i in range(start, len(flags)):
            if flags[i]:
                run += 1
            else:
                break
        return run
    
    def _single_base_ok(self, cs: CandleSeries, base_idx: int) -> bool:
        """Option A/B validation for single-base zones."""
        if base_idx == 0 or base_idx >= cs.n_completed - 1:  # LIVE CANDLE FIX
            return False
        prev_range = cs.h[base_idx - 1] - cs.l[base_idx - 1]
        base_range = cs.h[base_idx] - cs.l[base_idx]
        next_range = cs.h[base_idx + 1] - cs.l[base_idx + 1]
        
        # Option A: Base engulfs prior candle
        if cs.l[base_idx] <= cs.l[base_idx - 1] and cs.h[base_idx] >= cs.h[base_idx - 1]:
            return True
        # Option B: Tight consolidation
        if base_range < 0.5 * prev_range and next_range > prev_range:
            return True
        return False
    
    def _departure_direction(self, cs: CandleSeries, b0: int, b1: int) -> Optional[str]:
        dep_idx = b1 + 1
        if dep_idx >= cs.n_completed:  # LIVE CANDLE FIX: departure must be a completed bar
            return None
        zone_mid = (max(cs.h[b0:b1+1]) + min(cs.l[b0:b1+1])) / 2
        if cs.c[dep_idx] > zone_mid:
            return "UP"
        elif cs.c[dep_idx] < zone_mid:
            return "DN"
        return None
    
    def _boundary_mode(self, tf: TF) -> BoundaryMode:
        return {TF.E: self.cfg.boundary_E, TF.A: self.cfg.boundary_A, TF.X: self.cfg.boundary_X}[tf]
    
    def _boundaries(self, cs: CandleSeries, tf: TF, ztype: ZoneType, b0: int, b1: int) -> Tuple[float, float]:
        mode = self._boundary_mode(tf)
        h_slice = cs.h[b0:b1+1]
        l_slice = cs.l[b0:b1+1]
        o_slice = cs.o[b0:b1+1]
        c_slice = cs.c[b0:b1+1]
        
        if ztype in (ZoneType.BZ, ZoneType.GDZ):
            if mode == BoundaryMode.WICK_TO_WICK:
                distal = min(l_slice)
                proximal = max(h_slice)
            else:
                distal = min(l_slice)
                proximal = max(max(o, c) for o, c in zip(o_slice, c_slice))
        else:
            if mode == BoundaryMode.WICK_TO_WICK:
                distal = max(h_slice)
                proximal = min(l_slice)
            else:
                distal = max(h_slice)
                proximal = min(min(o, c) for o, c in zip(o_slice, c_slice))
        return distal, proximal
    
    def _validate_legout(self, cs: CandleSeries, b0: int, b1: int, direction: str) -> Tuple[bool, int, float]:
        """
        Validate legout candles per v3.4 REVISED rules.
        
        PRIMARY CONDITIONS (must ALL be true):
          P1 - Net displacement matches direction
          P2 - Impulsive departure (legout_range >= base_range)
          P3 - Structure removal (handled separately in qualification)
        
        CANDLE RULES (REVISED):
          C1 - At least ONE candle matching direction required in legout sequence
          C2 - ANY opposite-color candle (including first) valid ONLY IF:
               BUY: LOW > base HIGH AND CLOSE > base HIGH (no re-entry)
               SELL: HIGH < base LOW AND CLOSE < base LOW (no re-entry)
          C3 - If ALL legout candles are opposite color -> INVALID ZONE
        
        Returns:
            (is_valid, valid_legout_count, legout_range)
        """
        dep_start = b1 + 1
        if dep_start >= cs.n_completed:  # LIVE CANDLE FIX: departure must be completed
            return False, 0, 0.0
        
        # Calculate base boundaries and range
        base_high = max(cs.h[b0:b1+1])
        base_low = min(cs.l[b0:b1+1])
        base_range = base_high - base_low
        first_base_open = cs.o[b0]
        
        # Find all potential legout candles (non-basing candles after base)
        # LIVE CANDLE FIX: Only completed bars can be legout candles
        legout_indices = []
        for i in range(dep_start, min(dep_start + 5, cs.n_completed)):  # Max 5 legout candles
            bp = body_pct(cs.o[i], cs.h[i], cs.l[i], cs.c[i])
            if bp > self.cfg.basing_body_pct:  # Not a basing candle
                legout_indices.append(i)
            else:
                break  # Stop at first basing candle
        
        if not legout_indices:
            return False, 0, 0.0
        
        # Calculate legout range (from base end to furthest legout point)
        last_legout_idx = legout_indices[-1]
        last_legout_close = cs.c[last_legout_idx]
        
        if direction == "UP":  # BUY SETUP
            # P1: Net Displacement UP
            if last_legout_close <= first_base_open:
                return False, 0, 0.0  # No net upward displacement
            
            # P2: Impulsive Departure (legout_range >= base_range)
            legout_high = max(cs.h[i] for i in legout_indices)
            legout_range = legout_high - base_low
            if legout_range < base_range:
                return False, 0, 0.0  # Not impulsive enough
            
            # ================================================================
            # P2 EXCEPTION: Single-Base Impulse Validation (v3.5+)
            # Applicable: Cash & Futures ONLY | NOT MCX
            # ================================================================
            base_candle_count = b1 - b0 + 1
            legout_candle_count = len(legout_indices)
            
            if base_candle_count == 1:
                # Calculate individual candle ranges (wick-to-wick)
                first_legout_idx = legout_indices[0]
                first_legout_range = cs.h[first_legout_idx] - cs.l[first_legout_idx]
                
                if legout_candle_count == 1:
                    # CASE 1: base=1, legout=1
                    ratio = first_legout_range / base_range if base_range > 0 else 0
                    if ratio < 2.5:
                        return False, 0, 0.0  # Insufficient impulse for single-candle base
                    if ratio > 3.0:
                        return False, 0, 0.0  # Exponentially explosive - poor retest expectancy
                
                elif legout_candle_count >= 2 and first_legout_range > 3.0 * base_range:
                    # CASE 2: base=1, legout>=2, explosive first candle
                    subsequent_range = sum(
                        cs.h[legout_indices[i]] - cs.l[legout_indices[i]] 
                        for i in range(1, legout_candle_count)
                    )
                    if subsequent_range < 0.5 * first_legout_range:
                        return False, 0, 0.0  # Explosive first with weak follow-through
            
            # CASE 3: base>=2 → Standard P2 already passed above
            # ================================================================
            
            # CANDLE RULES (REVISED with C2e):
            # Validate each candle and track counts
            valid_count = 0
            has_bullish = False
            first_is_bearish = False
            c2e_applied = False
            
            for pos, idx in enumerate(legout_indices):
                candle_bullish = cs.c[idx] > cs.o[idx]
                if candle_bullish:
                    has_bullish = True
                    valid_count += 1
                else:
                    # Bearish candle in BUY legout
                    if pos == 0:
                        first_is_bearish = True
                    
                    # C2: Standard tolerance - LOW > base HIGH AND CLOSE > base HIGH
                    if cs.l[idx] > base_high and cs.c[idx] > base_high:
                        valid_count += 1
                    # C2e: First bearish exception - CLOSE > base HIGH required,
                    #       LOW may re-enter base, IF ≥2 subsequent bullish follow
                    elif pos == 0 and cs.c[idx] > base_high:
                        # Check if ≥2 subsequent bullish candles exist
                        remaining = legout_indices[1:]
                        bullish_after = sum(1 for ri in remaining if cs.c[ri] > cs.o[ri])
                        if bullish_after >= 2:
                            c2e_applied = True
                            valid_count += 1
                        else:
                            break  # Not enough bullish follow-through for exception
                    else:
                        break  # Truncate at this candle
            
            # C3: If ALL legout candles are bearish -> INVALID
            if not has_bullish:
                valid_set = legout_indices[:valid_count]
                has_bullish = any(cs.c[i] > cs.o[i] for i in valid_set)
                if not has_bullish:
                    return False, 0, 0.0  # No demonstrated demand imbalance
            
            # C1: At least one bullish candle required
            if not has_bullish:
                return False, 0, 0.0
            
            return True, valid_count, legout_range
        
        elif direction == "DN":  # SELL SETUP
            # P1: Net Displacement DOWN
            if last_legout_close >= first_base_open:
                return False, 0, 0.0  # No net downward displacement
            
            # P2: Impulsive Departure (legout_range >= base_range)
            legout_low = min(cs.l[i] for i in legout_indices)
            legout_range = base_high - legout_low
            if legout_range < base_range:
                return False, 0, 0.0  # Not impulsive enough
            
            # ================================================================
            # P2 EXCEPTION: Single-Base Impulse Validation (v3.5+)
            # Applicable: Cash & Futures ONLY | NOT MCX
            # ================================================================
            base_candle_count = b1 - b0 + 1
            legout_candle_count = len(legout_indices)
            
            if base_candle_count == 1:
                # Calculate individual candle ranges (wick-to-wick)
                first_legout_idx = legout_indices[0]
                first_legout_range = cs.h[first_legout_idx] - cs.l[first_legout_idx]
                
                if legout_candle_count == 1:
                    # CASE 1: base=1, legout=1
                    ratio = first_legout_range / base_range if base_range > 0 else 0
                    if ratio < 2.5:
                        return False, 0, 0.0  # Insufficient impulse for single-candle base
                    if ratio > 3.0:
                        return False, 0, 0.0  # Exponentially explosive - poor retest expectancy
                
                elif legout_candle_count >= 2 and first_legout_range > 3.0 * base_range:
                    # CASE 2: base=1, legout>=2, explosive first candle
                    subsequent_range = sum(
                        cs.h[legout_indices[i]] - cs.l[legout_indices[i]] 
                        for i in range(1, legout_candle_count)
                    )
                    if subsequent_range < 0.5 * first_legout_range:
                        return False, 0, 0.0  # Explosive first with weak follow-through
            
            # CASE 3: base>=2 → Standard P2 already passed above
            # ================================================================
            
            # CANDLE RULES (REVISED with C2e):
            # Validate each candle and track counts
            valid_count = 0
            has_bearish = False
            first_is_bullish = False
            c2e_applied = False
            
            for pos, idx in enumerate(legout_indices):
                candle_bearish = cs.c[idx] < cs.o[idx]
                if candle_bearish:
                    has_bearish = True
                    valid_count += 1
                else:
                    # Bullish candle in SELL legout
                    if pos == 0:
                        first_is_bullish = True
                    
                    # C2: Standard tolerance - HIGH < base LOW AND CLOSE < base LOW
                    if cs.h[idx] < base_low and cs.c[idx] < base_low:
                        valid_count += 1
                    # C2e: First bullish exception - CLOSE < base LOW required,
                    #       HIGH may re-enter base, IF ≥2 subsequent bearish follow
                    elif pos == 0 and cs.c[idx] < base_low:
                        # Check if ≥2 subsequent bearish candles exist
                        remaining = legout_indices[1:]
                        bearish_after = sum(1 for ri in remaining if cs.c[ri] < cs.o[ri])
                        if bearish_after >= 2:
                            c2e_applied = True
                            valid_count += 1
                        else:
                            break  # Not enough bearish follow-through for exception
                    else:
                        break  # Truncate at this candle
            
            # C3: If ALL legout candles are bullish -> INVALID
            if not has_bearish:
                valid_set = legout_indices[:valid_count]
                has_bearish = any(cs.c[i] < cs.o[i] for i in valid_set)
                if not has_bearish:
                    return False, 0, 0.0  # No demonstrated supply imbalance
            
            # C1: At least one bearish candle required
            if not has_bearish:
                return False, 0, 0.0
            
            return True, valid_count, legout_range
        
        return False, 0, 0.0
    
    def detect(self, symbol: str, tf: TF, cs: CandleSeries) -> List[Zone]:
        """
        Detect zones from OHLC data.
        
        LIVE CANDLE FIX: Zone detection uses cs.n_completed (excludes the
        live/incomplete bar). The live bar's OHLC values are not final —
        it cannot serve as a base candle or a legout candle. Basing flags
        are computed only for completed bars.
        
        The live bar IS still present in cs for: CMP, violation scans,
        retest counts, ATR/EMA, penetration %. Only zone FORMATION
        (base detection + legout validation) is restricted to completed bars.
        """
        out: List[Zone] = []
        n_completed = cs.n_completed  # LIVE CANDLE FIX
        flags = [self._is_basing(cs, i) for i in range(n_completed)]
        atr_vals = atr(cs.h, cs.l, cs.c, self.cfg.atr_period)
        
        i = 0
        while i < n_completed:
            if not flags[i]:
                i += 1
                continue
            run = self._run_len(flags, i)
            b0, b1 = i, i + run - 1
            
            if run == 0:
                i += 1
                continue
            
            if run == 1:
                if not self._single_base_ok(cs, b0):
                    i += 1
                    continue
            elif run > self.cfg.max_base_len:
                i += run
                continue
            
            direction = self._departure_direction(cs, b0, b1)
            if direction is None:
                i += run
                continue
            
            # v3.4 ENHANCED: Validate legout candles with PRIMARY CONDITIONS
            legout_valid, legout_count, legout_range = self._validate_legout(cs, b0, b1, direction)
            if not legout_valid:
                i += run
                continue  # DISCARD pattern - legout validation failed (P1/P2/C1/C2)
            
            ztype = ZoneType.BZ if direction == "UP" else ZoneType.SZ
            distal, proximal = self._boundaries(cs, tf, ztype, b0, b1)
            
            dep_idx = b1 + 1
            av = atr_vals[dep_idx] if dep_idx < len(atr_vals) and atr_vals[dep_idx] else 1.0
            dep_range = (cs.h[dep_idx] - cs.l[dep_idx]) / av if dep_idx < n_completed else 0
            dep_body = body_pct(cs.o[dep_idx], cs.h[dep_idx], cs.l[dep_idx], cs.c[dep_idx]) if dep_idx < n_completed else 0
            
            zone = Zone(
                symbol=symbol, tf=tf, ztype=ztype,
                distal=distal, proximal=proximal,
                created_idx=b1, base_start=b0, base_end=b1, base_len=run,
                departure_idx=dep_idx, departure_atr=dep_range, body_pct=dep_body,
                legout_count=legout_count,  # v3.4: Track valid legout candles
                legout_range=legout_range   # v3.4 ENHANCED: Track legout range
            )
            out.append(zone)
            i += run
        
        return out


# ==============================================================================
# MULTI-ZONE HANDLER
# ==============================================================================

class MultiZoneHandler:
    """Handle consecutive and overlapping zones."""
    
    def __init__(self, cfg: Config):
        self.cfg = cfg
    
    def is_consecutive(self, z1: Zone, z2: Zone, atr_x: float) -> bool:
        """Same direction, gap <= 2 ATR, not overlapping.
        
        v3.8.3 FIX (BUG-26): Corrected gap formula for both BUY and SELL.
        
        BUY zones sorted descending by distal: z1 is UPPER (higher distal),
        z2 is LOWER (lower distal). BZ distal=bottom, proximal=top.
        Gap = z1.distal (upper BZ bottom) - z2.proximal (lower BZ top).
        
        SELL zones sorted ascending by distal: z1 is LOWER (lower distal),
        z2 is UPPER (higher distal). SZ distal=top, proximal=bottom.
        Gap = z2.proximal (upper SZ bottom) - z1.distal (lower SZ top).
        """
        if z1.ztype != z2.ztype:
            return False
        if z1.is_buy_zone:
            # z1 above z2: gap = upper bottom - lower top
            gap = z1.distal - z2.proximal
        else:
            # z1 below z2: gap = upper bottom - lower top
            gap = z2.proximal - z1.distal
        
        if gap < 0:
            return False
        return gap <= self.cfg.consecutive_max_gap_atr * atr_x
    
    def is_overlapping(self, z1: Zone, z2: Zone) -> bool:
        """CORRECTED: Generic interval intersection."""
        if z1.ztype != z2.ztype:
            return False
        return max(z1.low_edge, z2.low_edge) <= min(z1.high_edge, z2.high_edge)
    
    def create_composite(self, z1: Zone, z2: Zone) -> Zone:
        """Create composite zone from overlapping zones.
        
        v3.8.3 FIX (BUG-27): Inherits removes_structure from source zones
        using OR logic — if EITHER source removed structure, the composite
        inherits the flag so G8 doesn't falsely block.
        """
        if z1.is_buy_zone:
            distal = min(z1.distal, z2.distal)
            proximal = max(z1.proximal, z2.proximal)
        else:
            distal = max(z1.distal, z2.distal)
            proximal = min(z1.proximal, z2.proximal)
        
        # BUG-27 FIX: Inherit structure removal from sources (OR logic)
        inherited_removes_structure = z1.removes_structure or z2.removes_structure
        inherited_removes_structure_type = None
        if inherited_removes_structure:
            inherited_removes_structure_type = (
                z1.removes_structure_type if z1.removes_structure
                else z2.removes_structure_type
            )
        
        composite = Zone(
            symbol=z1.symbol, tf=z1.tf, ztype=z1.ztype,
            distal=distal, proximal=proximal,
            created_idx=min(z1.created_idx, z2.created_idx),
            base_start=min(z1.base_start, z2.base_start),
            base_end=max(z1.base_end, z2.base_end),
            base_len=z1.base_len + z2.base_len,
            departure_idx=max(z1.departure_idx or 0, z2.departure_idx or 0),
            departure_atr=max(z1.departure_atr, z2.departure_atr),
            body_pct=max(z1.body_pct, z2.body_pct),
            is_composite=True,
            source_zone_ids=[z1.zone_id, z2.zone_id],
            removes_structure=inherited_removes_structure,
            removes_structure_type=inherited_removes_structure_type,
        )
        return composite
    
    def process_overlaps(self, zones: List[Zone], atr_x: float) -> Tuple[List[Zone], Set[str]]:
        """Process overlapping zones and create composites.
        
        v3.8.3 FIX (BUG-29): Transitive overlap closure.
        BEFORE: Inner loop compared each candidate against the original seed
                only, so chain-overlapping zones (A↔B, B↔C, A≠C) were split
                into partial composites. The third zone was missed.
        AFTER:  Iterative expansion — after each absorption round, re-scan
                remaining zones against ALL current group members until no
                new zone is absorbed (stable closure).
        """
        result = []
        excluded_ids: Set[str] = set()
        processed: Set[str] = set()
        
        sorted_zones = sorted(zones, key=lambda z: (z.ztype.value, z.distal))
        
        for z in sorted_zones:
            if z.zone_id in processed:
                continue
            
            # BUG-29 FIX: Iterative transitive closure
            group = [z]
            changed = True
            while changed:
                changed = False
                for other in sorted_zones:
                    if other.zone_id in processed or any(
                        other.zone_id == g.zone_id for g in group
                    ):
                        continue
                    # Check overlap against ANY member of current group
                    if any(self.is_overlapping(g, other) for g in group):
                        group.append(other)
                        processed.add(other.zone_id)
                        changed = True
            
            if len(group) > 1:
                composite = group[0]
                for o in group[1:]:
                    composite = self.create_composite(composite, o)
                result.append(composite)
                for o in group:
                    excluded_ids.add(o.zone_id)
            else:
                result.append(z)
            
            processed.add(z.zone_id)
        
        return result, excluded_ids
    
    def find_consecutive_stack(self, zones: List[Zone], atr_x: float) -> None:
        """Mark consecutive zones (fallback ladder). Partner IDs set bidirectionally."""
        sorted_bzs = sorted([z for z in zones if z.is_buy_zone], key=lambda z: z.distal, reverse=True)
        sorted_szs = sorted([z for z in zones if z.is_sell_zone], key=lambda z: z.distal)
        
        for sorted_list in [sorted_bzs, sorted_szs]:
            for i in range(len(sorted_list) - 1):
                if self.is_consecutive(sorted_list[i], sorted_list[i+1], atr_x):
                    sorted_list[i].is_part_of_consecutive = True
                    sorted_list[i+1].is_part_of_consecutive = True
                    # Bidirectional: each zone knows its partner
                    if not sorted_list[i].consecutive_partner_id:
                        sorted_list[i].consecutive_partner_id = sorted_list[i+1].zone_id
                    if not sorted_list[i+1].consecutive_partner_id:
                        sorted_list[i+1].consecutive_partner_id = sorted_list[i].zone_id


# ==============================================================================
# ZONE QUALIFIER
# ==============================================================================

class ZoneQualifier:
    def __init__(self, cfg: Config):
        self.cfg = cfg
    
    def classify_violation(self, cs: CandleSeries, zone: Zone) -> ViolationType:
        """
        Check if zone is invalidated (for zone qualification, NOT trend).
        
        v3.8 ZONE VIOLATION (CONSERVATIVE - WICK BASED):
        - BZ VIOLATED when: candle.LOW < zone.distal
        - SZ VIOLATED when: candle.HIGH > zone.distal
        
        This is SEPARATE from trend calculation which uses CLOSE.
        Wick beyond distal = institutional orders exhausted = do not trade zone.
        """
        i = cs.n - 1
        
        if zone.is_buy_zone:
            # BZ: VIOLATED if LOW goes below distal (wick breach)
            if cs.l[i] < zone.distal:
                return ViolationType.TRUE_BREAK
        else:
            # SZ: VIOLATED if HIGH goes above distal (wick breach)
            if cs.h[i] > zone.distal:
                return ViolationType.TRUE_BREAK
        
        return ViolationType.NONE
    
    def classify_trend_violation(self, cs: CandleSeries, zone: Zone) -> ViolationType:
        """
        CLOSE-based violation check (for reference and utility use).
        
        NOTE: The pipeline's TREND CALCULATION uses TrendViolationChecker
        (has_bz_violated_sz / has_sz_violated_bz) which implements this
        same CLOSE-based logic for Rule C dominance checks.
        
        This method is retained as a per-zone utility for callers needing
        single-zone CLOSE-based violation assessment. It is NOT called
        in the main pipeline (which uses TrendViolationChecker for E/A TFs
        and classify_violation() WICK-based for X TF zones).
        
        v3.8 DUAL VIOLATION DESIGN:
        - WICK beyond distal → zone INVALID for trading (classify_violation)
        - CLOSE beyond distal → trend shift confirmed (TrendViolationChecker)
        """
        i = cs.n - 1
        
        if zone.is_buy_zone:
            # BZ: Trend violation requires CLOSE below distal
            if cs.c[i] < zone.distal:
                return ViolationType.TRUE_BREAK
            # Wick below distal but close inside = early warning
            if cs.l[i] < zone.distal and cs.c[i] >= zone.distal:
                return ViolationType.WICK
        else:
            # SZ: Trend violation requires CLOSE above distal
            if cs.c[i] > zone.distal:
                return ViolationType.TRUE_BREAK
            # Wick above distal but close inside = early warning
            if cs.h[i] > zone.distal and cs.c[i] <= zone.distal:
                return ViolationType.WICK
        
        return ViolationType.NONE
    
    def compute_penetration_pct(self, zone: Zone, candle_low: float, candle_high: float) -> float:
        """
        v3.8: Penetration from PROXIMAL toward DISTAL (wick-based for scoring).
        """
        if zone.zone_height == 0:
            return 0.0
        
        if zone.is_buy_zone:
            penetration = max(0, zone.proximal - candle_low)
        else:
            penetration = max(0, candle_high - zone.proximal)
        
        if zone.zone_height == 0:
            return 0.0
        return min(100, (penetration / zone.zone_height) * 100)
    
    def update_violation(self, cs: CandleSeries, zone: Zone) -> None:
        """
        Update zone violation status.
        
        v3.8: Zone invalidation based on WICK beyond distal.
        Scans ALL candles from zone creation+1 to present.
        Once violated, zone remains invalidated permanently.
        """
        if zone.invalidated:
            return  # Already invalidated, no need to re-check
        
        start = zone.created_idx + 1
        end = cs.n
        
        for i in range(start, end):
            if zone.is_buy_zone:
                if cs.l[i] < zone.distal:
                    zone.violation = ViolationType.TRUE_BREAK
                    zone.invalidated = True
                    zone.state = ZoneState.RED
                    zone.block_reason = "INVALIDATED_WICK_BEYOND_DISTAL"
                    return
            else:
                if cs.h[i] > zone.distal:
                    zone.violation = ViolationType.TRUE_BREAK
                    zone.invalidated = True
                    zone.state = ZoneState.RED
                    zone.block_reason = "INVALIDATED_WICK_BEYOND_DISTAL"
                    return
        
        zone.violation = ViolationType.NONE
        
        # Compute penetration % for E/A timeframes (for penalty scoring)
        if zone.tf in [TF.E, TF.A]:
            zone.penetration_pct = self.compute_penetration_pct(
                zone, cs.l[-1], cs.h[-1]
            )
    
    def update_retest(self, cs: CandleSeries, zone: Zone) -> None:
        """
        Count retests: candles after departure that re-enter the zone.
        Scans from departure_idx+1 (or created_idx+1) to present.
        Consecutive touching candles count as ONE retest episode.
        """
        start = (zone.departure_idx + 1) if zone.departure_idx is not None else (zone.created_idx + 1)
        start = max(start, 0)
        
        count = 0
        was_inside = False
        
        for i in range(start, cs.n):
            if zone.is_buy_zone:
                touching = cs.l[i] <= zone.proximal
            else:
                touching = cs.h[i] >= zone.proximal
            
            if touching and not was_inside:
                count += 1  # New retest episode
            was_inside = touching
        
        zone.retest_count = count
    
    def compute_structure_removal(self, cs: CandleSeries, zone: Zone, 
                                  opposing_distal: Optional[float],
                                  opposing_proximal: Optional[float] = None) -> bool:
        """
        Execute TF Zone Qualification: Structure Removal (P3 Legout).
        
        The departure candle (legout) must demonstrate that it REMOVED 
        opposing structure — proving institutional intent, not just a bounce.
        
        Checks (in priority order):
        1. Departure HIGH/LOW breaks opposing zone proximal (weakest boundary)
        2. Departure HIGH/LOW breaks opposing zone distal (full violation)
        3. Departure HIGH/LOW breaks major swing pivot
        4. Departure HIGH/LOW creates new structural extreme
        
        Uses departure HIGH for buy zones (structure above is removed by 
        high, not close). Uses departure LOW for sell zones.
        
        Lookback: swing_lookback (20 candles → 60 candle search window).
        """
        if zone.removes_structure:
            return True
        if zone.departure_idx is None or zone.departure_idx >= cs.n:
            return False
        
        dep_idx = zone.departure_idx
        dep_high = cs.h[dep_idx]
        dep_low = cs.l[dep_idx]
        start = max(zone.created_idx - 1, 0)
        lookback = self.cfg.swing_lookback  # 20, not 5
        
        if zone.is_buy_zone:
            # BUY zone: departure must break structure ABOVE
            # Check 1: Opposing SZ proximal breach
            if opposing_proximal and dep_high > opposing_proximal:
                zone.removes_structure = True
                zone.removes_structure_type = "OPPOSING_ZONE_PROXIMAL"
                return True
            # Check 2: Opposing SZ distal breach (full violation)
            if opposing_distal and dep_high > opposing_distal:
                zone.removes_structure = True
                zone.removes_structure_type = "OPPOSING_ZONE_DISTAL"
                return True
            # Check 3: Major swing high breach
            piv = last_pivot_high_idx(cs.h, start, lookback)
            if piv is not None and dep_high > cs.h[piv]:
                zone.removes_structure = True
                zone.removes_structure_type = "MAJOR_SWING_HIGH"
                return True
            # Check 4: New structural extreme (fallback)
            lookback_start = max(0, start - lookback * 3)
            if start > lookback_start:
                max_h_before = max(cs.h[lookback_start:start + 1])
                if dep_high > max_h_before:
                    zone.removes_structure = True
                    zone.removes_structure_type = "NEW_STRUCTURAL_HIGH"
                    return True
        else:
            # SELL zone: departure must break structure BELOW
            if opposing_proximal and dep_low < opposing_proximal:
                zone.removes_structure = True
                zone.removes_structure_type = "OPPOSING_ZONE_PROXIMAL"
                return True
            if opposing_distal and dep_low < opposing_distal:
                zone.removes_structure = True
                zone.removes_structure_type = "OPPOSING_ZONE_DISTAL"
                return True
            piv = last_pivot_low_idx(cs.l, start, lookback)
            if piv is not None and dep_low < cs.l[piv]:
                zone.removes_structure = True
                zone.removes_structure_type = "MAJOR_SWING_LOW"
                return True
            lookback_start = max(0, start - lookback * 3)
            if start > lookback_start:
                min_l_before = min(cs.l[lookback_start:start + 1])
                if dep_low < min_l_before:
                    zone.removes_structure = True
                    zone.removes_structure_type = "NEW_STRUCTURAL_LOW"
                    return True
        return False


# ==============================================================================
# v3.8: ZONE NESTING CLASSIFICATION
# ==============================================================================

class ZoneNestingTier(Enum):
    """X Zone nesting tiers based on HTF alignment."""
    TIER_1 = "TIER_1"  # X nested in BOTH E and A (HIGHEST probability)
    TIER_2 = "TIER_2"  # X nested in E OR A (HIGH probability)
    TIER_3 = "TIER_3"  # X overlapping with E or A (MODERATE probability)
    TIER_4 = "TIER_4"  # X standalone (LOW probability - AVOID)


class ZoneNestingClassifier:
    """
    v3.8: Classify X zones based on nesting within HTF zones.
    
    Higher tier = Higher probability setup.
    """
    
    def __init__(self, overlap_threshold: float = 0.5):
        self.overlap_threshold = overlap_threshold  # 50% overlap required for nesting
    
    def _zones_overlap(self, z1: Zone, z2: Zone) -> bool:
        """Check if two zones overlap at all."""
        if z1.is_buy_zone != z2.is_buy_zone:
            return False  # Must be same direction
        
        # Get range of each zone
        z1_min = min(z1.proximal, z1.distal)
        z1_max = max(z1.proximal, z1.distal)
        z2_min = min(z2.proximal, z2.distal)
        z2_max = max(z2.proximal, z2.distal)
        
        # Check overlap
        return z1_min <= z2_max and z2_min <= z1_max
    
    def _calculate_overlap_pct(self, x_zone: Zone, htf_zone: Zone) -> float:
        """Calculate what percentage of X zone falls within HTF zone."""
        if x_zone.zone_height == 0:
            return 0.0
        
        x_min = min(x_zone.proximal, x_zone.distal)
        x_max = max(x_zone.proximal, x_zone.distal)
        htf_min = min(htf_zone.proximal, htf_zone.distal)
        htf_max = max(htf_zone.proximal, htf_zone.distal)
        
        # Calculate overlap range
        overlap_min = max(x_min, htf_min)
        overlap_max = min(x_max, htf_max)
        
        if overlap_max <= overlap_min:
            return 0.0
        
        overlap_size = overlap_max - overlap_min
        if x_zone.zone_height == 0:
            return 0.0
        return overlap_size / x_zone.zone_height
    
    def _is_nested(self, x_zone: Zone, htf_zone: Zone) -> bool:
        """Check if X zone is nested within HTF zone (>threshold overlap)."""
        if x_zone.is_buy_zone != htf_zone.is_buy_zone:
            return False
        
        overlap_pct = self._calculate_overlap_pct(x_zone, htf_zone)
        return overlap_pct >= self.overlap_threshold
    
    def classify(self, x_zone: Zone, a_zones: List[Zone], e_zones: List[Zone]) -> ZoneNestingTier:
        """
        Classify X zone based on nesting within HTF zones.
        
        Args:
            x_zone: The Execute TF zone to classify
            a_zones: List of Analyze TF zones
            e_zones: List of Evaluate TF zones
        
        Returns:
            ZoneNestingTier indicating probability level
        """
        tier, _ = self.classify_with_debug(x_zone, a_zones, e_zones)
        return tier
    
    def classify_with_debug(self, x_zone: Zone, a_zones: List[Zone],
                            e_zones: List[Zone]) -> Tuple[ZoneNestingTier, dict]:
        """
        Classify X zone with detailed diagnostic output.
        
        Returns:
            (tier, debug_info) where debug_info contains:
            - e_zones_checked: count of non-invalidated E zones checked
            - a_zones_checked: count of non-invalidated A zones checked
            - e_same_dir: count of same-direction E zones
            - a_same_dir: count of same-direction A zones
            - best_e_overlap: highest overlap % with any E zone (same dir)
            - best_a_overlap: highest overlap % with any A zone (same dir)
            - best_e_overlap_any_dir: highest overlap % ignoring direction
            - best_a_overlap_any_dir: highest overlap % ignoring direction
            - reason: human-readable explanation of tier
        """
        debug = {
            'e_zones_total': len(e_zones),
            'a_zones_total': len(a_zones),
            'e_zones_checked': 0,
            'a_zones_checked': 0,
            'e_same_dir': 0,
            'a_same_dir': 0,
            'best_e_overlap': 0.0,
            'best_a_overlap': 0.0,
            'best_e_overlap_any_dir': 0.0,
            'best_a_overlap_any_dir': 0.0,
            'reason': '',
        }
        
        # Check E zones
        for ez in e_zones:
            if ez.invalidated:
                continue
            debug['e_zones_checked'] += 1
            
            # Overlap ignoring direction (diagnostic only)
            overlap_any = self._calculate_overlap_pct(x_zone, ez)
            debug['best_e_overlap_any_dir'] = max(
                debug['best_e_overlap_any_dir'], overlap_any
            )
            
            # Same-direction check
            if x_zone.is_buy_zone == ez.is_buy_zone:
                debug['e_same_dir'] += 1
                overlap = self._calculate_overlap_pct(x_zone, ez)
                debug['best_e_overlap'] = max(debug['best_e_overlap'], overlap)
        
        # Check A zones
        for az in a_zones:
            if az.invalidated:
                continue
            debug['a_zones_checked'] += 1
            
            # Overlap ignoring direction (diagnostic only)
            overlap_any = self._calculate_overlap_pct(x_zone, az)
            debug['best_a_overlap_any_dir'] = max(
                debug['best_a_overlap_any_dir'], overlap_any
            )
            
            # Same-direction check
            if x_zone.is_buy_zone == az.is_buy_zone:
                debug['a_same_dir'] += 1
                overlap = self._calculate_overlap_pct(x_zone, az)
                debug['best_a_overlap'] = max(debug['best_a_overlap'], overlap)
        
        # Determine nesting
        nested_in_e = debug['best_e_overlap'] >= self.overlap_threshold
        nested_in_a = debug['best_a_overlap'] >= self.overlap_threshold
        
        if nested_in_e and nested_in_a:
            debug['reason'] = (
                f"TIER_1: nested in E ({debug['best_e_overlap']:.0%}) "
                f"and A ({debug['best_a_overlap']:.0%})"
            )
            return ZoneNestingTier.TIER_1, debug
        elif nested_in_e or nested_in_a:
            which = "E" if nested_in_e else "A"
            pct = debug['best_e_overlap'] if nested_in_e else debug['best_a_overlap']
            debug['reason'] = f"TIER_2: nested in {which} ({pct:.0%})"
            return ZoneNestingTier.TIER_2, debug
        
        # Check overlap (not nested but touching) — same direction
        overlaps_e = any(
            self._zones_overlap(x_zone, ez) 
            for ez in e_zones 
            if not ez.invalidated
        )
        overlaps_a = any(
            self._zones_overlap(x_zone, az) 
            for az in a_zones 
            if not az.invalidated
        )
        
        if overlaps_e or overlaps_a:
            debug['reason'] = f"TIER_3: overlaps {'E' if overlaps_e else ''}{'A' if overlaps_a else ''}"
            return ZoneNestingTier.TIER_3, debug
        
        # Build diagnostic reason for TIER_4
        reasons = []
        if debug['e_same_dir'] == 0 and debug['a_same_dir'] == 0:
            reasons.append("no same-direction HTF zones")
        else:
            if debug['best_e_overlap'] > 0:
                reasons.append(f"best E overlap={debug['best_e_overlap']:.0%} (need ≥{self.overlap_threshold:.0%})")
            if debug['best_a_overlap'] > 0:
                reasons.append(f"best A overlap={debug['best_a_overlap']:.0%} (need ≥{self.overlap_threshold:.0%})")
            if debug['best_e_overlap'] == 0 and debug['best_a_overlap'] == 0:
                reasons.append("same-dir zones exist but zero price overlap")
        
        if debug['best_e_overlap_any_dir'] > 0 or debug['best_a_overlap_any_dir'] > 0:
            reasons.append(
                f"cross-dir overlap: E={debug['best_e_overlap_any_dir']:.0%}, "
                f"A={debug['best_a_overlap_any_dir']:.0%}"
            )
        
        debug['reason'] = f"TIER_4: {'; '.join(reasons)}"
        return ZoneNestingTier.TIER_4, debug


# ==============================================================================
# v3.8: HTF OBSTRUCTION CHECKER
# ==============================================================================

class ObstructionChecker:
    """
    v3.8: Check if HTF zones obstruct trade setup.
    
    Unviolated HTF zones act as obstruction:
    - LONG blocked by unviolated SZ above CMP
    - SHORT blocked by unviolated BZ below CMP
    
    Zone is obstruction until WICK violates distal.
    """
    
    def get_obstructions(self, direction: str, cmp: float, 
                         a_zones: List[Zone], e_zones: List[Zone]) -> List[Zone]:
        """
        Get list of obstructing zones for a given direction.
        
        Args:
            direction: "LONG" or "SHORT"
            cmp: Current market price
            a_zones: Analyze TF zones
            e_zones: Evaluate TF zones
        
        Returns:
            List of obstructing zones sorted by distance from CMP
        """
        all_htf_zones = a_zones + e_zones
        obstructions = []
        
        if direction == "LONG":
            # Find unviolated SZ above CMP
            for zone in all_htf_zones:
                if zone.is_sell_zone and not zone.invalidated:
                    if zone.proximal > cmp:  # Zone is above current price
                        obstructions.append(zone)
            # Sort by proximal (nearest first)
            obstructions.sort(key=lambda z: z.proximal)
        
        elif direction == "SHORT":
            # Find unviolated BZ below CMP
            for zone in all_htf_zones:
                if zone.is_buy_zone and not zone.invalidated:
                    if zone.proximal < cmp:  # Zone is below current price
                        obstructions.append(zone)
            # Sort by proximal (nearest first, descending)
            obstructions.sort(key=lambda z: z.proximal, reverse=True)
        
        return obstructions
    
    def get_nearest_obstruction(self, direction: str, cmp: float,
                                 a_zones: List[Zone], e_zones: List[Zone]) -> Optional[Zone]:
        """Get the nearest obstructing zone."""
        obstructions = self.get_obstructions(direction, cmp, a_zones, e_zones)
        return obstructions[0] if obstructions else None
    
    def is_path_clear(self, direction: str, cmp: float, target: float,
                      a_zones: List[Zone], e_zones: List[Zone]) -> Tuple[bool, Optional[Zone]]:
        """
        Check if path to target is clear of obstructions.
        
        Returns:
            (is_clear, blocking_zone) - True if clear, else False with the blocking zone
        """
        obstructions = self.get_obstructions(direction, cmp, a_zones, e_zones)
        
        for zone in obstructions:
            if direction == "LONG":
                # Check if obstruction is between CMP and target
                if cmp < zone.proximal < target:
                    return False, zone
            elif direction == "SHORT":
                # Check if obstruction is between CMP and target
                if target < zone.proximal < cmp:
                    return False, zone
        
        return True, None


# ==============================================================================
# v3.8: ENHANCED ZONE SCORER
# ==============================================================================

class ZoneScorerV38:
    """
    v3.8: Zone scoring with retest and penetration penalties.
    
    BASE_SCORE = 10
    
    Retest penalty: -1 per retest
    Penetration penalty per retest:
      - 0-20%: -0
      - 21-50%: -1
      - 51-75%: -2
      - 76-99%: -3
    """
    
    BASE_SCORE = 10
    
    def __init__(self):
        self.penetration_penalties = [
            (20, 0),   # 0-20%: no additional penalty
            (50, 1),   # 21-50%: -1
            (75, 2),   # 51-75%: -2
            (100, 3),  # 76-99%: -3
        ]
    
    def _get_penetration_penalty(self, penetration_pct: float) -> int:
        """Get penalty based on penetration percentage."""
        for threshold, penalty in self.penetration_penalties:
            if penetration_pct <= threshold:
                return penalty
        return 3  # Max penalty
    
    def calculate_score(self, zone: Zone, retest_penetrations: List[float] = None) -> int:
        """
        Calculate zone score based on retests and penetrations.
        
        Args:
            zone: The zone to score
            retest_penetrations: List of max penetration % for each retest
                                 (if None, uses zone.retest_count with assumed 30% each)
        
        Returns:
            Zone score (can be negative for heavily tested zones)
        """
        score = self.BASE_SCORE
        
        # Retest penalty
        retest_count = zone.retest_count
        score -= retest_count  # -1 per retest
        
        # Penetration penalty
        if retest_penetrations:
            for pct in retest_penetrations:
                score -= self._get_penetration_penalty(pct)
        else:
            # Assume moderate penetration (30%) for each retest if not tracked
            for _ in range(retest_count):
                score -= self._get_penetration_penalty(30)
        
        # BUG-15 FIX: Incorporate zone age penalty (set by ZoneAgeManager)
        score += zone.age_penalty  # age_penalty is negative (-1 ACTIVE, -2 STALE)
        
        return score
    
    def classify_score(self, score: int) -> str:
        """Classify score into probability category."""
        if score >= 8:
            return "EXCELLENT"
        elif score >= 6:
            return "GOOD"
        elif score >= 3:
            return "FAIR"
        elif score >= 1:
            return "WEAK"
        else:
            return "DEPLETED"


# ==============================================================================
# GAP MODULE (Gap v2.4 Compliant)
# ==============================================================================

class GapModule:
    """
    Gap v2.4 COMPLETE Implementation.
    
    D1:  Structure Removal check (NON-NEGOTIABLE per Gap v2.4 Sec 3.1 S1)
    D5:  6-dimension composite scoring (Gap v2.4 Sec 4)
    D8:  Gap fill tracking and degradation (Gap v2.4 Sec 13)
    D9:  Breakaway gap classification (Gap v2.4 Sec 12)
    Existing: OHLC validation, session acceptance, departure quality
    """
    
    def __init__(self, cfg: Config):
        self.cfg = cfg
    
    def _min_gap_atr(self, vol: VolatilityRegime) -> float:
        return {
            VolatilityRegime.LOW: self.cfg.gap_min_atr_low,
            VolatilityRegime.NORMAL: self.cfg.gap_min_atr_norm,
            VolatilityRegime.HIGH: self.cfg.gap_min_atr_high,
        }[vol]
    
    # ------------------------------------------------------------------
    # D1: Structure Removal Check (Gap v2.4 Sec 3.1 S1 — NON-NEGOTIABLE)
    # ------------------------------------------------------------------
    def _check_structure_removal(
        self, cs: CandleSeries, n: int, n1: int,
        is_bullish: bool, opposing_zones: List[Zone]
    ) -> Tuple[bool, Optional[str]]:
        """
        Gap v2.4 Sec 3.1 S1: Gap MUST remove/violate opposing swing
        high/low OR opposing BZ/SZ OR create new structural extreme.
        
        Returns (removed: bool, removal_type: Optional[str])
        """
        dep_high = cs.h[n1]
        dep_low = cs.l[n1]
        lookback = self.cfg.swing_lookback if hasattr(self.cfg, 'swing_lookback') else 20
        
        if is_bullish:
            # GDZ: Must break above opposing SZ or swing high
            # Check opposing SZ zones
            for z in opposing_zones:
                if z.is_sell_zone and not z.invalidated:
                    # Departure candle breaks above SZ proximal
                    if dep_high > z.proximal and z.created_idx < n1:
                        return True, "OPPOSING_SZ_REMOVED"
                    # Departure candle breaks above SZ distal (full violation)
                    if dep_high > z.distal and z.created_idx < n1:
                        return True, "OPPOSING_SZ_VIOLATED"
            # Check swing high breach: is departure high above recent swing high?
            pivot_idx = last_pivot_high_idx(cs.h, n - 1, lookback)
            if pivot_idx is not None and dep_high > cs.h[pivot_idx]:
                return True, "SWING_HIGH_REMOVED"
            # Create new structural extreme: departure makes new high in lookback
            lookback_start = max(0, n - lookback * 3)
            max_h_before = max(cs.h[lookback_start:n]) if n > lookback_start else cs.h[n]
            if dep_high > max_h_before:
                return True, "NEW_STRUCTURAL_HIGH"
        else:
            # GSZ: Must break below opposing BZ or swing low
            for z in opposing_zones:
                if z.is_buy_zone and not z.invalidated:
                    if dep_low < z.proximal and z.created_idx < n1:
                        return True, "OPPOSING_BZ_REMOVED"
                    if dep_low < z.distal and z.created_idx < n1:
                        return True, "OPPOSING_BZ_VIOLATED"
            pivot_idx = last_pivot_low_idx(cs.l, n - 1, lookback)
            if pivot_idx is not None and dep_low < cs.l[pivot_idx]:
                return True, "SWING_LOW_REMOVED"
            lookback_start = max(0, n - lookback * 3)
            min_l_before = min(cs.l[lookback_start:n]) if n > lookback_start else cs.l[n]
            if dep_low < min_l_before:
                return True, "NEW_STRUCTURAL_LOW"
        
        return False, None
    
    # ------------------------------------------------------------------
    # D5: 6-Dimension Composite Scoring (Gap v2.4 Sec 4)
    # ------------------------------------------------------------------
    def _score_composite(
        self, gap_atr: float, dep_rng: float, dep_body: float,
        structure_removed: bool, removal_type: Optional[str],
        cs: CandleSeries, n1: int, is_breakaway: bool
    ) -> int:
        """
        Gap v2.4 Sec 4: Score 0-2 on each of 6 dimensions, max 12.
        
        NOTE: HTF Alignment (dim 5) and Gap Freshness (dim 6) require
        context not available at detection time. These are scored as
        1 (neutral) by default and can be updated post-detection in
        the pipeline when trend context is available.
        """
        score = 0
        
        # Dim 1: Structure Removal (0/1/2)
        if not structure_removed:
            pass  # Score 0
        elif removal_type in ("OPPOSING_SZ_VIOLATED", "OPPOSING_BZ_VIOLATED",
                              "SWING_HIGH_REMOVED", "SWING_LOW_REMOVED",
                              "NEW_STRUCTURAL_HIGH", "NEW_STRUCTURAL_LOW"):
            score += 2  # Major structure removed
        elif removal_type in ("OPPOSING_SZ_REMOVED", "OPPOSING_BZ_REMOVED"):
            score += 1  # Minor structure removed (proximal only)
        
        # Dim 2: Gap Size vs ATR (0/1/2)
        if gap_atr > self.cfg.gap_score_size_high_atr:  # > 0.75x
            score += 2
        elif gap_atr >= self.cfg.gap_score_size_medium_atr:  # 0.5-0.75x
            score += 1
        # else: < 0.5x = 0
        
        # Dim 3: Departure Candle (0/1/2)
        if dep_rng >= 1.5 and dep_body >= 0.70:
            score += 2  # High-quality departure
        elif dep_rng >= 1.2 and dep_body >= 0.60:
            score += 1  # Acceptable departure
        # else: < 1.2x ATR or body < 60% = 0 (already filtered by detect)
        
        # Dim 4: Post-Gap Basing (0/1/2)
        if n1 + 1 < cs.n:
            next_range = abs(cs.h[n1 + 1] - cs.l[n1 + 1])
            dep_range = abs(cs.h[n1] - cs.l[n1])
            if dep_range > 0:
                ratio = next_range / dep_range
                if ratio < 0.4:
                    score += 2  # 2-3+ candles clean base (tight candle after departure)
                elif ratio < 0.7:
                    score += 1  # 1-2 candles pause
                # else: no basing = 0
        
        # Dim 5: HTF Alignment (scored as 1 = neutral at detection time)
        # Updated to 0 or 2 by pipeline when trend context is available
        score += 1  # Default neutral; pipeline adjusts post-detection
        
        # Dim 6: Gap Freshness (scored as 2 = untested at detection time)
        # Degraded by pipeline based on retest_count
        score += 2  # Default fresh; pipeline adjusts post-detection
        
        return score
    
    # ------------------------------------------------------------------
    # D9: Breakaway Gap Detection (Gap v2.4 Sec 12)
    # ------------------------------------------------------------------
    def _check_breakaway(
        self, cs: CandleSeries, n1: int, dep_rng: float,
        dep_body: float, structure_removed: bool, is_bullish: bool
    ) -> bool:
        """
        Gap v2.4 Sec 12: Breakaway gap criteria B1-B5.
        B1: MAJOR structure removal (already checked)
        B2: Impulsive departure >= 1.5x ATR, body >= 70%
        B3: N+2 continuation in gap direction
        B4: HTF alignment (checked post-detection by pipeline)
        B5: First retest clean (checked later)
        
        Returns True if B1+B2+B3 pass (B4, B5 checked later).
        """
        # B1: Major structure removal required
        if not structure_removed:
            return False
        # B2: Impulsive departure
        if dep_rng < self.cfg.gap_breakaway_departure_atr:
            return False
        if dep_body < self.cfg.gap_breakaway_body_pct:
            return False
        # B3: N+2 continuation
        n2 = n1 + 1
        if n2 >= cs.n:
            return False
        if is_bullish:
            if cs.c[n2] <= cs.c[n1]:  # Must continue up
                return False
        else:
            if cs.c[n2] >= cs.c[n1]:  # Must continue down
                return False
        return True
    
    # ------------------------------------------------------------------
    # D8: Gap Fill Tracking (Gap v2.4 Sec 13)
    # ------------------------------------------------------------------
    def compute_gap_fill(self, cs: CandleSeries, zone: Zone) -> float:
        """
        Gap v2.4 Sec 13: Track how much of gap zone has been filled.
        Returns fill percentage (0.0 = unfilled, 1.0 = fully filled).
        
        Fill degrades zone non-linearly:
        - 0% fill = highest probability
        - 50%+ fill = materially weaker
        - 100% fill = gap closed, zone defunct
        """
        if zone.zone_height == 0:
            return 0.0
        max_penetration = 0.0
        for i in range(zone.created_idx + 1, cs.n):
            if zone.is_buy_zone:  # GDZ
                # Fill = price dropping into gap from proximal toward distal
                penetration = max(0, zone.proximal - cs.l[i])
            else:  # GSZ
                # Fill = price rising into gap from proximal toward distal
                penetration = max(0, cs.h[i] - zone.proximal)
            max_penetration = max(max_penetration, penetration)
        if zone.zone_height == 0:
            fill_pct = 0.0
        else:
            fill_pct = min(1.0, max_penetration / zone.zone_height)
        zone.gap_fill_pct = fill_pct
        return fill_pct
    
    # ------------------------------------------------------------------
    # Main detect() — D1/D5/D9 integrated
    # ------------------------------------------------------------------
    def detect(
        self, symbol: str, tf: TF, cs: CandleSeries,
        vol: VolatilityRegime, opposing_zones: Optional[List[Zone]] = None
    ) -> List[Zone]:
        """
        Detect GDZ/GSZ gap zones with full Gap v2.4 compliance.
        
        D1:  Structure removal checked (S1, NON-NEGOTIABLE)
        S2:  OHLC no-overlap (inherent in gap definition)
        S3:  Minimum gap size vs ATR
        S4:  Departure candle range >= 1.2x ATR
        S5:  Departure body >= 60%
        D5:  Composite scoring (6 dimensions)
        D9:  Breakaway classification
        
        Args:
            opposing_zones: BZ/SZ zones from same TF for structure removal check.
                           If None, structure removal check uses swing highs/lows only.
        """
        out: List[Zone] = []
        atr_vals = atr(cs.h, cs.l, cs.c, self.cfg.atr_period)
        min_gap = self._min_gap_atr(vol)
        opp_zones = opposing_zones or []
        
        # LIVE CANDLE FIX: Gap detection restricted to completed bars.
        # n1 (departure candle) must be a completed bar — its OHLC must be final.
        n_completed = cs.n_completed
        for n in range(n_completed - 1):
            av = atr_vals[n]
            if av is None or av <= 0:
                continue
            n1 = n + 1
            
            # === GDZ (Bullish Gap) ===
            if cs.l[n1] > cs.h[n]:
                # S2: OHLC no-overlap (implicit in condition)
                # S3: Min gap size
                gap = (cs.l[n1] - cs.h[n]) / av
                if gap < min_gap:
                    continue
                # S4+S5: Departure quality
                dep_rng = (cs.h[n1] - cs.l[n1]) / av
                dep_body = body_pct(cs.o[n1], cs.h[n1], cs.l[n1], cs.c[n1])
                if dep_rng < self.cfg.gap_departure_range_atr or dep_body < self.cfg.gap_departure_body_pct:
                    continue
                # D1/S1: Structure Removal (NON-NEGOTIABLE)
                struct_removed, removal_type = self._check_structure_removal(
                    cs, n, n1, is_bullish=True, opposing_zones=opp_zones
                )
                if not struct_removed:
                    continue  # MECHANICAL gap — reject per Gap v2.4 Sec 3.1
                # D5: Composite scoring
                composite = self._score_composite(
                    gap, dep_rng, dep_body, struct_removed, removal_type, cs, n1, False
                )
                # D9: Breakaway check
                is_breakaway = self._check_breakaway(
                    cs, n1, dep_rng, dep_body, struct_removed, is_bullish=True
                )
                # v3.8.3 DOC (BUG-28): Gap zone boundary assignment follows
                # standard BZ convention:
                #   distal  = cs.h[n]   = lower edge of gap (farthest from CMP above)
                #   proximal= cs.l[n1]  = upper edge of gap (nearest to CMP above)
                # This is consistent with standard BZ: distal < proximal,
                # distal=bottom, proximal=top. Downstream E/S/T, scoring,
                # and violation logic all depend on this convention.
                zone = Zone(
                    symbol=symbol, tf=tf, ztype=ZoneType.GDZ,
                    distal=cs.h[n], proximal=cs.l[n1],
                    created_idx=n1, base_start=n, base_end=n1, base_len=2,
                    departure_idx=n1, departure_atr=dep_rng, body_pct=dep_body,
                    removes_structure=True, removes_structure_type=removal_type,
                    gap_composite_score=composite,
                    gap_is_structural=(composite >= self.cfg.gap_composite_score_min),
                    gap_is_breakaway=is_breakaway,
                )
                out.append(zone)
            
            # === GSZ (Bearish Gap) ===
            elif cs.h[n1] < cs.l[n]:
                gap = (cs.l[n] - cs.h[n1]) / av
                if gap < min_gap:
                    continue
                dep_rng = (cs.h[n1] - cs.l[n1]) / av
                dep_body = body_pct(cs.o[n1], cs.h[n1], cs.l[n1], cs.c[n1])
                if dep_rng < self.cfg.gap_departure_range_atr or dep_body < self.cfg.gap_departure_body_pct:
                    continue
                # D1/S1: Structure Removal
                struct_removed, removal_type = self._check_structure_removal(
                    cs, n, n1, is_bullish=False, opposing_zones=opp_zones
                )
                if not struct_removed:
                    continue  # MECHANICAL gap — reject
                composite = self._score_composite(
                    gap, dep_rng, dep_body, struct_removed, removal_type, cs, n1, False
                )
                is_breakaway = self._check_breakaway(
                    cs, n1, dep_rng, dep_body, struct_removed, is_bullish=False
                )
                # v3.8.3 DOC (BUG-28): Gap zone boundary assignment follows
                # standard SZ convention:
                #   distal  = cs.l[n]   = upper edge of gap (farthest from CMP below)
                #   proximal= cs.h[n1]  = lower edge of gap (nearest to CMP below)
                # This is consistent with standard SZ: distal > proximal,
                # distal=top, proximal=bottom. Downstream E/S/T, scoring,
                # and violation logic all depend on this convention.
                zone = Zone(
                    symbol=symbol, tf=tf, ztype=ZoneType.GSZ,
                    distal=cs.l[n], proximal=cs.h[n1],
                    created_idx=n1, base_start=n, base_end=n1, base_len=2,
                    departure_idx=n1, departure_atr=dep_rng, body_pct=dep_body,
                    removes_structure=True, removes_structure_type=removal_type,
                    gap_composite_score=composite,
                    gap_is_structural=(composite >= self.cfg.gap_composite_score_min),
                    gap_is_breakaway=is_breakaway,
                )
                out.append(zone)
        
        return out
    
    # ------------------------------------------------------------------
    # D5: Update composite score dimensions 5+6 post-detection
    # ------------------------------------------------------------------
    def update_composite_score_htf_freshness(
        self, zone: Zone, htf_aligned: bool, htf_neutral: bool
    ) -> None:
        """
        Update Gap v2.4 Sec 4 dimensions 5 (HTF Alignment) and 6 (Freshness)
        which require pipeline context not available at detection time.
        
        Called by pipeline after trend context and retest count are computed.
        """
        # Adjust dim 5: remove neutral default (+1), add actual
        zone.gap_composite_score -= 1  # Remove default neutral
        if htf_aligned:
            zone.gap_composite_score += 2
        elif htf_neutral:
            zone.gap_composite_score += 1
        # else: against HTF = 0 (already subtracted the +1)
        
        # Adjust dim 6: remove fresh default (+2), add actual
        zone.gap_composite_score -= 2  # Remove default fresh
        if zone.retest_count == 0:
            zone.gap_composite_score += 2  # Untested
        elif zone.retest_count == 1:
            zone.gap_composite_score += 1  # Tested once
        # else: tested 2+ times = 0
        
        # Re-evaluate structural classification
        zone.gap_is_structural = (
            zone.gap_composite_score >= self.cfg.gap_composite_score_min
            and zone.removes_structure
        )
        # Mark mechanical if structure was somehow removed but score too low
        if not zone.gap_is_structural and zone.ztype in (ZoneType.GDZ, ZoneType.GSZ):
            zone.gap_is_mechanical = True
    
    # ------------------------------------------------------------------
    # Session Acceptance (existing, unchanged)
    # ------------------------------------------------------------------
    def check_session_acceptance(self, cs: CandleSeries, zone: Zone, break_level: float) -> bool:
        """Gap v2.4 Sec 11 compliant session acceptance."""
        if cs.session_id is None:
            zone.session_accepted = True
            return True
        
        idx = zone.created_idx
        bullish = zone.ztype == ZoneType.GDZ
        
        sid = cs.session_id[idx]
        session_end = idx
        while session_end + 1 < cs.n and cs.session_id[session_end + 1] == sid:
            session_end += 1
        
        # Acceptance A: Same-session close
        session_close = cs.c[session_end]
        if bullish and session_close > break_level:
            zone.session_accepted = True
            return True
        if not bullish and session_close < break_level:
            zone.session_accepted = True
            return True
        
        # Acceptance B: Next-session follow-through
        next_session_start = session_end + 1
        if next_session_start >= cs.n:
            return False
        
        followthrough_end = min(next_session_start + self.cfg.gap_session_followthrough_bars, cs.n)
        for i in range(next_session_start, followthrough_end):
            if bullish and cs.c[i] > break_level:
                zone.session_accepted = True
                return True
            if not bullish and cs.c[i] < break_level:
                zone.session_accepted = True
                return True
        
        zone.state = ZoneState.AMBER
        zone.block_reason = "AWAITING_SESSION_ACCEPTANCE"
        return False


# ==============================================================================
# RISK/TARGET CALCULATOR
# ==============================================================================

class RiskTargetCalculator:
    """
    v3.8.2: Entry/SL/Target calculator with topology-aware cascading SL.
    
    BUG-05 FIX: Entry = proximal ± 0.15% buffer
    BUG-06 FIX: SL = reference_distal ± 0.25 × ATR (configurable)
    BUG-07 FIX: Target = 0.75 × opposing.proximal (conservative) | 2.1 × risk (no opposing)
    BUG-22 FIX: Topology-aware cascading SL (E-zone → A-zone → X-zone distal)
    """
    
    def __init__(self, cfg: Config):
        self.cfg = cfg
    
    def _compute_entry(self, zone: Zone) -> float:
        """BUG-05: Entry with ±0.15% buffer from proximal."""
        if zone.is_buy_zone:
            return zone.proximal * (1 + self.cfg.entry_buffer_pct)
        else:
            return zone.proximal * (1 - self.cfg.entry_buffer_pct)
    
    def _compute_stop(self, sl_reference_distal: float, atr_val: float, is_buy: bool) -> float:
        """BUG-06: SL with configurable ATR buffer beyond reference distal."""
        buffer = self.cfg.sl_buffer_atr * atr_val
        if is_buy:
            return sl_reference_distal - buffer
        else:
            return sl_reference_distal + buffer
    
    def _compute_target(self, entry: float, risk: float, opposing: Optional['Zone'],
                        is_buy: bool, htf_opposing_exists: bool = True) -> Tuple[float, str]:
        """
        BUG-07: Conservative target (75% of opposing proximal) or minimum RR floor.
        
        v3.8.3 ENHANCEMENT: HTF-conditional target scaling.
        BEFORE: Uniform 0.75 × distance to opposing proximal regardless of HTF context.
        AFTER:  When HTF (E/A) has opposing supply/demand → keep 0.75 (conservative).
                When HTF has NO opposing zone → target near opposing proximal with
                small buffer (opposing is local X-TF resistance only, price expected
                to push through without HTF overhead).
        
        Returns: (target_price, target_mode)
        """
        if opposing is not None:
            if htf_opposing_exists:
                # STRUCTURAL_CONSERVATIVE: HTF supply/demand confirms resistance
                # Use conservative 75% of distance to opposing proximal
                if is_buy:
                    structural_target = entry + self.cfg.target_conservative_pct * (opposing.proximal - entry)
                else:
                    structural_target = entry - self.cfg.target_conservative_pct * (entry - opposing.proximal)
                return structural_target, "STRUCTURAL_CONSERVATIVE"
            else:
                # STRUCTURAL_AGGRESSIVE: Only X-TF opposing exists, no HTF overhead
                # Target near opposing proximal with small buffer
                buffer = opposing.proximal * self.cfg.target_buffer_pct
                if is_buy:
                    structural_target = opposing.proximal - buffer
                else:
                    structural_target = opposing.proximal + buffer
                return structural_target, "STRUCTURAL_AGGRESSIVE"
        else:
            # MINIMUM_RR target: entry ± default_rr × risk
            if is_buy:
                return entry + self.cfg.default_rr * risk, "MINIMUM_RR"
            else:
                return entry - self.cfg.default_rr * risk, "MINIMUM_RR"
    
    def _get_sl_reference_levels(self, zone: Zone) -> List[float]:
        """
        BUG-22 + SL-CASCADE FIX: Get ALL possible SL reference distals.
        
        FIXED: Previous version gated HTF distal inclusion on nesting_tier
        (TIER_1/TIER_2 only), which is a scoring classification based on
        overlap ≥ 50%. This incorrectly excluded HTF distals for TIER_3/TIER_4
        zones that still had valid enclosing zone references assigned by
        _find_enclosing_zone() (which uses containment, not overlap %).
        
        FIX: Use direct presence checks on enclosing_e_zone / enclosing_a_zone.
        Nesting tier is for probability scoring only, NOT for SL cascade gating.
        
        Caller (calculate()) appends partner_distal and sorts the complete list
        before the RR cascade loop.
        
        Returns: unsorted list of ALL candidate SL reference levels (deduplicated).
        """
        levels = []
        
        # HTF E-zone distal (if enclosing zone exists)
        if zone.enclosing_e_zone is not None:
            levels.append(zone.enclosing_e_zone.distal)
        
        # HTF A-zone distal (if enclosing zone exists)
        if zone.enclosing_a_zone is not None:
            levels.append(zone.enclosing_a_zone.distal)
        
        # CONSECUTIVE STACK: outermost partner → own
        if zone.is_part_of_consecutive and zone.consecutive_partner_id:
            # Partner distal handled by caller (needs zone lookup)
            pass  # Partner distal appended by caller if available
        
        # Always include own distal as final fallback
        levels.append(zone.distal)
        
        # Deduplicate while preserving order
        seen = set()
        unique = []
        for lvl in levels:
            if lvl not in seen:
                seen.add(lvl)
                unique.append(lvl)
        return unique
    
    def calculate(self, zone: Zone, opposing: Optional['Zone'], atr_val: float,
                  partner_distal: Optional[float] = None,
                  htf_opposing_exists: bool = True) -> RiskTarget:
        """
        Full risk/target calculation with topology-aware cascading SL.
        
        Args:
            zone: The execution-TF zone
            opposing: Full opposing zone object (for proximal-based target)
            atr_val: ATR value at execution TF
            partner_distal: Distal of consecutive stack partner (if applicable)
            htf_opposing_exists: Whether E/A timeframes have opposing zones
                                 (controls conservative vs aggressive target)
        """
        is_buy = zone.is_buy_zone
        entry = self._compute_entry(zone)
        
        # Build cascading SL reference levels
        sl_levels = self._get_sl_reference_levels(zone)
        
        # Prepend consecutive partner distal if available
        if partner_distal is not None:
            sl_levels.append(partner_distal)  # Add (not prepend) — sorted below
        
        # Sort: widest SL first → tightest last
        # BUY: lowest distal = widest (most protective) SL → sort ascending
        # SELL: highest distal = widest (most protective) SL → sort descending
        if is_buy:
            sl_levels.sort()  # Ascending: lowest (widest) first
        else:
            sl_levels.sort(reverse=True)  # Descending: highest (widest) first
        
        # Cascade: try widest SL first, fall back if RR < min_rr
        best_result = None
        skipped_degenerate = 0  # Count SL levels skipped for being too tight
        for sl_ref in sl_levels:
            stop = self._compute_stop(sl_ref, atr_val, is_buy)
            risk = abs(entry - stop)
            
            if risk <= 0:
                continue
            
            # MINIMUM RISK FLOOR (v3.8.3_withfix_v1.1):
            # If risk as % of entry is below min_risk_pct, this SL reference
            # is too close to entry. Normal price noise will trigger the stop.
            # Skip to next (tighter) SL level — it will be wider from entry.
            # If ALL levels are degenerate, report as RISK_TOO_SMALL.
            if risk / entry < self.cfg.min_risk_pct:
                skipped_degenerate += 1
                continue
            
            target, target_mode = self._compute_target(entry, risk, opposing, is_buy, htf_opposing_exists)
            reward = abs(target - entry)
            rr = reward / risk
            
            if rr >= self.cfg.min_rr:
                return RiskTarget(
                    entry=entry, stop=stop, target=target,
                    rr=round(rr, 2), valid=True, reason=None,
                    target_mode=target_mode
                )
            else:
                # Track best failing result (for final RED reason)
                if best_result is None or rr > best_result.rr:
                    best_result = RiskTarget(
                        entry=entry, stop=stop, target=target,
                        rr=round(rr, 2), valid=False,
                        reason=f"RR {rr:.2f} < {self.cfg.min_rr} (SL ref: {sl_ref:.2f})",
                        target_mode=target_mode
                    )
        
        # All levels failed — return best (tightest) for diagnostics
        if best_result is not None:
            return best_result
        
        # All SL levels were degenerate (risk < min_risk_pct of entry)
        if skipped_degenerate > 0:
            return RiskTarget(
                entry=entry, stop=sl_levels[-1] if sl_levels else zone.distal,
                target=entry, rr=0.0, valid=False,
                reason=f"RISK_TOO_SMALL (all {skipped_degenerate} SL refs produce risk < {self.cfg.min_risk_pct:.1%} of entry)",
                target_mode="UNKNOWN"
            )
        
        # Degenerate case: no valid SL levels
        return RiskTarget(
            entry=entry, stop=zone.distal, target=entry,
            rr=0.0, valid=False, reason="NO_VALID_SL_REFERENCE",
            target_mode="UNKNOWN"
        )


# ==============================================================================
# HARD GATE CHECKER
# ==============================================================================

class HardGateChecker:
    """
    Hard Gates v3.8.3 (Must ALL pass for GREEN):
    
    ┌──────┬────────────────────────────────────────────────────────────┬────────────┐
    │ Gate │ What It Checks                                            │ TF         │
    ├──────┼────────────────────────────────────────────────────────────┼────────────┤
    │ G11  │ Compound staleness: NOT (age > N bars AND dist > M%)      │ X (Execute)│
    │ G1   │ E regime permits trade direction                          │ E          │
    │ G2   │ Analyze confirms E trend / doesn't conflict with E        │ E + A      │
    │ G3   │ Execution Zone not violated by WICK                       │ X (Execute)│
    │ G4   │ Execution Zone is FRESH (0 retest)                        │ X (Execute)│
    │ G5   │ X zone nesting tier 1,2,3 (NOT standalone T4)             │ E + A + X  │
    │ G6   │ No unviolated opposing HTF zone obstructs path to target  │ E + A      │
    │      │ (OR target adjusted to nearest obstruction with RR met)   │            │
    │ G7   │ Quadrant qualification (CMP within E+A range)             │ E + A      │
    │ G8   │ Structure removal confirmed (P3 Legout)                   │ X (Execute)│
    │ G9   │ RR >= 2.1 (after SL and target adjustments)               │ X (Execute)│
    │ G10  │ Zone quality score >= minimum threshold (Base 10 scoring   │ E + A + X  │
    │      │ with retest + penetration penalties) + base_len check     │            │
    └──────┴────────────────────────────────────────────────────────────┴────────────┘
    
    PROCESSING ORDER: G11 → G1 → G2 → G5 → G6 → G7 → G3 → G4 → G8 → G9 → G10
    
    G11 runs first (cheapest check, eliminates ghost zones before expensive gates).
    HTF gates next (cheapest remaining, filter most), then X-TF gates.
    G9 (RR) runs at Step 19 after weighted scoring and selection.
    
    PHASE 1 (check_gates_pre_rr): G11, G1, G2, G5, G6, G7, G3, G4, G8, G10
    PHASE 2 (check_g9_rr): G9 only — runs at Step 19 on selected candidate
    """
    
    def __init__(self, cfg: Config):
        self.cfg = cfg
    
    def check_gates_pre_rr(self, zone: Zone,
                           trend_context: 'TrendContext',
                           tf: TF,
                           cmp: float,
                           nesting_tier: Optional['ZoneNestingTier'] = None,
                           obstruction_clear: bool = True,
                           obstruction_zone: Optional[Zone] = None,
                           quadrant: Optional[Quadrant] = None,
                           zone_v38_score: Optional[int] = None,
                           cmp_inside_htf_sz: bool = False,
                           cmp_inside_htf_bz: bool = False
                           ) -> Tuple[bool, Optional[str]]:
        """
        Phase 1: Gates G11, G1, G2, G5, G6, G7, G3, G4, G8, G10.
        Processing order: G11→G1→G2→G5→G6→G7→G3→G4→G8→G10.
        G9 (RR) deferred to Phase 2 at Step 19.
        
        Args:
            cmp: Current Market Price — required for G11 compound staleness check.
        """
        regime_E = trend_context.regime_E
        
        # ── G11: Compound Staleness (TF: X) — v3.8.3_withfix_v1.2 ────
        # Reject ghost zones that are BOTH very old AND very far from CMP.
        # Compound AND: both conditions must be true for rejection.
        # This is NOT a proximity filter — zones that are just far (TRENT)
        # or just old pass through. Only zones that are both pass neither.
        if cmp > 0:
            distance_pct = abs(cmp - zone.proximal) / cmp
            if (zone.age_bars > self.cfg.compound_stale_age_bars
                    and distance_pct > self.cfg.compound_stale_distance_pct):
                return False, (
                    f"G11_COMPOUND_STALE "
                    f"(age={zone.age_bars} bars > {self.cfg.compound_stale_age_bars}, "
                    f"dist={distance_pct:.1%} > {self.cfg.compound_stale_distance_pct:.0%})"
                )
        
        # Resolve trade type for this zone's direction
        if zone.is_buy_zone:
            trade_type_dir = trend_context.trade_type_long
        else:
            trade_type_dir = trend_context.trade_type_short
        
        # ── G1: E regime permits trade direction (TF: E) ─────────────
        # E aligned or neutral → pass. E opposes → check G2 for reversal.
        if zone.is_buy_zone:
            e_supports = (regime_E in (TrendRegime.UP, TrendRegime.SW))
        else:
            e_supports = (regime_E in (TrendRegime.DN, TrendRegime.SW))
        
        if not e_supports:
            # E opposes this direction. G2 might save via reversal path.
            if trade_type_dir == TradeType.NO_TRADE:
                return False, "G1_E_REGIME_OPPOSES"
            # else: REVERSAL_ONLY — G1 passes via reversal path (A saves)
        
        # ── G2: Analyze confirms E / doesn't conflict (TF: E+A) ──────
        # If E supports, A must not push combination to NO_TRADE.
        if e_supports and trade_type_dir == TradeType.NO_TRADE:
            return False, "G2_A_CONFLICTS_WITH_E"
        
        # ── G5: Nesting tier 1/2/3, NOT standalone T4 (TF: E+A+X) ───
        if nesting_tier is not None:
            if nesting_tier == ZoneNestingTier.TIER_4:
                return False, "G5_NESTING_TIER_4_STANDALONE"
        
        # ── G6: HTF obstruction OR target adjusted with RR met (TF: E+A) ─
        # Also: CMP inside opposing HTF zone = hard block
        if zone.is_buy_zone and cmp_inside_htf_sz:
            return False, "G6_CMP_INSIDE_HTF_SZ"
        if zone.is_sell_zone and cmp_inside_htf_bz:
            return False, "G6_CMP_INSIDE_HTF_BZ"
        
        if not obstruction_clear and obstruction_zone is not None:
            # Try adjusting target to blocking zone's proximal
            adjusted_target = obstruction_zone.proximal
            entry_approx = zone.entry_price if zone.entry_price else zone.proximal
            stop = zone.stop_price if zone.stop_price else zone.distal
            
            if zone.is_buy_zone:
                risk = abs(entry_approx - stop)
                reward = adjusted_target - entry_approx
            else:
                risk = abs(stop - entry_approx)
                reward = entry_approx - adjusted_target
            
            if risk > 0 and reward > 0:
                adjusted_rr = reward / risk
                if adjusted_rr >= self.cfg.min_rr:
                    # Obstruction absorbed — adjust target and RR on zone
                    zone.target_price = adjusted_target
                    zone.rr_ratio = round(adjusted_rr, 4)
                    zone.target_mode = "OBSTRUCTION_ADJUSTED"
                    # G6 PASSES with adjusted target
                else:
                    return False, (
                        f"G6_HTF_OBSTRUCTION_RR_INSUFFICIENT "
                        f"(adj_RR={adjusted_rr:.2f} < {self.cfg.min_rr}, "
                        f"blocker={obstruction_zone.zone_id})"
                    )
            else:
                return False, (
                    f"G6_HTF_OBSTRUCTION "
                    f"(blocker={obstruction_zone.zone_id}, no valid adjustment)"
                )
        elif not obstruction_clear:
            return False, "G6_HTF_OBSTRUCTION"
        
        # ── G7: Quadrant qualification (CMP within E+A range) (TF: E+A) ─
        if quadrant is not None:
            if trade_type_dir == TradeType.RANGE_EXTREME:
                if zone.is_buy_zone and quadrant != Quadrant.Q1:
                    return False, f"G7_QUADRANT_NOT_Q1_FOR_RANGE_EXTREME ({quadrant})"
                if zone.is_sell_zone and quadrant != Quadrant.Q3:
                    return False, f"G7_QUADRANT_NOT_Q3_FOR_RANGE_EXTREME ({quadrant})"
            elif trade_type_dir == TradeType.REVERSAL_ONLY:
                if zone.is_buy_zone and quadrant != Quadrant.Q1:
                    return False, f"G7_QUADRANT_NOT_Q1_FOR_REVERSAL ({quadrant})"
                if zone.is_sell_zone and quadrant != Quadrant.Q3:
                    return False, f"G7_QUADRANT_NOT_Q3_FOR_REVERSAL ({quadrant})"
            elif trade_type_dir == TradeType.CONT_REDUCED:
                if zone.is_buy_zone and quadrant == Quadrant.Q3:
                    return False, "G7_QUADRANT_Q3_BLOCKS_CONT_REDUCED_LONG"
                if zone.is_sell_zone and quadrant == Quadrant.Q1:
                    return False, "G7_QUADRANT_Q1_BLOCKS_CONT_REDUCED_SHORT"
        
        # ── G3: Execution Zone not violated by WICK (TF: X) ──────────
        if zone.invalidated:
            return False, "G3_ZONE_VIOLATED_BY_WICK"
        
        # ── G4: Execution Zone is FRESH — 0 retest (TF: X) ──────────
        if tf == TF.X and zone.retest_count > self.cfg.max_retest_execute:
            return False, f"G4_NOT_FRESH (retests={zone.retest_count})"
        
        # ── G8: Structure removal confirmed — P3 Legout (TF: X) ─────
        if not zone.removes_structure:
            return False, "G8_STRUCTURE_NOT_REMOVED"
        
        # ── G10: Zone quality score + base_len (TF: E+A+X) ──────────
        # BADZONE check folded in (was engine's old G2)
        if zone.base_len == 0 or zone.base_len > self.cfg.max_base_len:
            return False, f"G10_BADZONE (base_len={zone.base_len})"
        if zone_v38_score is not None:
            if zone_v38_score < self.cfg.min_zone_v38_score:
                return False, f"G10_ZONE_SCORE_LOW ({zone_v38_score} < {self.cfg.min_zone_v38_score})"
        
        return True, None
    
    def check_g9_rr(self, zone: Zone) -> Tuple[bool, Optional[str]]:
        """
        Phase 2: G9 — RR >= 2.1 (after SL and target adjustments).
        Runs ONLY on selected candidate at Step 19.
        If fails, caller cascades to next-ranked zone.
        
        Note: zone.rr_ratio may have been adjusted by G6 (obstruction
        target adjustment). G9 checks the final RR.
        """
        rr = zone.rr_ratio if zone.rr_ratio else 0.0
        if rr < self.cfg.min_rr:
            return False, f"G9_RR_LOW ({rr:.2f} < {self.cfg.min_rr})"
        return True, None


# ==============================================================================
# SETUP READINESS VALIDATOR (v3.8.3_withfix_v1.2 — Scanner Re-Validation)
# ==============================================================================

def validate_setup_readiness(zone: Zone, cmp: float, execution_tf: TF,
                              atr_value: float, current_idx: int,
                              cfg: Config) -> Tuple[bool, Optional[str]]:
    """
    Scanner-callable re-validation utility. Call on EVERY scan cycle to detect
    and purge ghost/stale setups that should no longer be displayed.
    
    This is NOT a replacement for HardGateChecker — it is a lightweight
    pre-filter that catches obvious invalid states before expensive gate checks.
    
    Checks (in order):
      1. Zone-TF match: zone.tf must equal execution_tf
      2. Zone invalidation: zone must not be wick-violated
      3. Compound staleness: age + distance compound gate (same as G11)
      4. Age re-classification: updates zone.age_class with current CMP/ATR
    
    Returns:
        (True, None) if zone is ready for gate checking
        (False, reason) if zone should be purged from active setup list
    
    Usage by scanner:
        for zone in active_zones:
            ready, reason = validate_setup_readiness(
                zone, cmp, TF.X, atr_val, current_bar_idx, cfg
            )
            if not ready:
                purge(zone, reason)
    """
    # 1. Zone-TF match
    if zone.tf != execution_tf:
        return False, (
            f"TF_MISMATCH (zone.tf={zone.tf.value}, "
            f"execution_tf={execution_tf.value})"
        )
    
    # 2. Zone invalidation (wick violation)
    if zone.invalidated:
        return False, "ZONE_INVALIDATED (wick violation)"
    
    # 3. Compound staleness (mirrors G11)
    if cmp > 0:
        # Recompute age_bars relative to current bar
        age_bars = current_idx - zone.created_idx
        zone.age_bars = age_bars  # Update zone's age tracking
        
        distance_pct = abs(cmp - zone.proximal) / cmp
        if (age_bars > cfg.compound_stale_age_bars
                and distance_pct > cfg.compound_stale_distance_pct):
            return False, (
                f"COMPOUND_STALE "
                f"(age={age_bars} bars, dist={distance_pct:.1%})"
            )
    
    # 4. Age re-classification (side-effect: updates zone.age_class)
    if atr_value > 0:
        age_classifier = ZoneAgeManager(cfg)
        age_classifier.update_zone_age(zone, current_idx, cmp, atr_value)
    
    return True, None


# ==============================================================================
# WEIGHTED ZONE SCORER — SETUP SELECTION SCORING (v3.8.2 RESTRUCTURED)
# ==============================================================================

class WeightedZoneScorer:
    """
    Weighted scoring system for setup selection (0-100 scale).
    9 dimensions, configurable weights via Config.ws_* fields.
    
    Objectives (institutional S/D doctrine):
    (A) TRIGGER: Will price reach this zone and execute?
    (B) HOLD: Will the zone hold (not hit SL)?
    (C) REWARD: Is the payoff worth the risk?
    
    Priority order (from user's domain expertise):
    ┌────┬───────────────────────────────┬────────┬────────────────────────────┐
    │ #  │ Factor                        │ Weight │ What it determines         │
    ├────┼───────────────────────────────┼────────┼────────────────────────────┤
    │ 1  │ Trend Direction               │  20%   │ Against E/A trend = fail   │
    │ 2  │ Base Quality + Struct Removal │  18%   │ Zone formation integrity   │
    │ 3  │ Freshness + Penetration       │  16%   │ Unfilled orders remain     │
    │ 4  │ RR Ratio                      │  15%   │ Reward quality             │
    │ 5  │ Departure Strength            │  12%   │ Institutional conviction   │
    │ 6  │ HTF Nesting / Confluence      │  10%   │ Multi-TF order depth       │
    │ 7  │ EMA-20 Confluence             │   4%   │ Lagging indicator support  │
    │ 8  │ Age Penalty                   │   3%   │ Zone staleness             │
    │ 9  │ Proximity to CMP              │   2%   │ Hard filter primary        │
    └────┴───────────────────────────────┴────────┴────────────────────────────┘
    
    Key design principles:
    - Trend is #1: trading against E/A regime has structurally high failure
      rate. No amount of zone quality compensates for wrong direction.
    - Base quality includes structure removal: a BZ that hasn't violated the
      opposing SZ has no institutional confirmation. Critical for S/D.
    - Freshness > departure: untested zone with moderate departure beats
      retested zone with strong departure (orders already filled).
    - RR between freshness (#3) and departure (#5): zone quality determines
      win rate, RR determines payoff. Win rate first, payoff second.
    - Nesting at #6 (not #1): nested zone against trend still loses.
      Nesting adds confluence but regime direction dominates.
    - Proximity at #9 with 2% weight: E/A filtering already selected nearest
      institutional zones. In X, quality > proximity. Hard filter (>5%) does
      the heavy lifting.
    - EMA-20 is lagging, minor signal. Age is lowest — valid old zones still
      have institutional interest.
    
    All weights configurable via Config for backtesting optimization.
    Scoring bands are FIXED (not configurable) — they encode S/D doctrine.
    """
    
    def __init__(self, cfg: Config):
        self.cfg = cfg
    
    # ── Dimension 1: Trend Direction (0-100) ──────────────────────────
    
    def score_trend(self, zone: Zone,
                    trend_context: 'TrendContext') -> float:
        """
        #1 — Is the E+A regime combination supporting this trade?
        
        Uses TradeType from the 18-scenario classification (Trend v4.4.1
        Sec 7-9). TradeType already encodes the E+A combination:
        
        ┌─────────────────┬─────────────────────────────────┬───────┐
        │ TradeType        │ E+A combo (longs example)       │ Score │
        ├─────────────────┼─────────────────────────────────┼───────┤
        │ CONTINUATION     │ E=UP, A=UP                      │  100  │
        │ CONT_REDUCED     │ E=UP+A=SW, or E=SW+A=UP         │   70  │
        │ RANGE_EXTREME    │ E=SW, A=SW                      │   40  │
        │ REVERSAL_ONLY    │ E=UP+A=DN, or E=DN+A=UP (DBR)   │   20  │
        │ NO_TRADE         │ blocked (won't reach scorer)     │    0  │
        └─────────────────┴─────────────────────────────────┴───────┘
        
        CONTINUATION: Both E and A aligned → highest probability.
        CONT_REDUCED: One aligned, one neutral → good but reduced.
        RANGE_EXTREME: Both neutral → only at range boundaries.
        REVERSAL_ONLY: Counter-trend with DBR/RBD pattern required →
          structurally low probability, strict gating compensates.
        NO_TRADE: G5 blocks before scoring → score 0 if reached.
        """
        # Get the trade type for this zone's direction
        if zone.is_buy_zone:
            trade_type = trend_context.trade_type_long
        else:
            trade_type = trend_context.trade_type_short
        
        if trade_type == TradeType.CONTINUATION:
            return 100.0
        elif trade_type == TradeType.CONT_REDUCED:
            return 70.0
        elif trade_type == TradeType.RANGE_EXTREME:
            return 40.0
        elif trade_type == TradeType.REVERSAL_ONLY:
            return 20.0
        else:  # NO_TRADE — should not reach here (G5 blocks)
            return 0.0
    
    # ── Dimension 2: Base Quality + Structure Removal (0-100) ─────────
    
    def score_base_quality(self, zone: Zone) -> float:
        """
        #2 — Zone formation quality + opposing structure violation.
        
        Two sub-components (each 0-50, total 0-100):
        
        A) Base formation (0-50):
           No base (0 candles):     0
           Single candle:          25
           Clean 2-N candle base:  50
           Too many candles:        0  (messy, not institutional)
        
        B) Structure removal (0-50):
           Removed opposing: 50  (departure candle violated opposing zone)
           Not removed:       0  (no institutional confirmation)
        
        A BZ that hasn't violated the opposing SZ has no institutional
        confirmation that orders were placed there.
        """
        # A) Base formation
        if zone.base_len == 0:
            base_score = 0.0
        elif zone.base_len == 1:
            base_score = 25.0
        elif 2 <= zone.base_len <= self.cfg.max_base_len:
            base_score = 50.0
        else:
            base_score = 0.0
        
        # B) Structure removal
        struct_score = 50.0 if zone.removes_structure else 0.0
        
        return base_score + struct_score
    
    # ── Dimension 3: Freshness + Penetration (0-100) ──────────────────
    
    def score_freshness(self, zone: Zone) -> float:
        """
        #3 — Untested zone = unfilled orders. Penetration degrades this.
        
        Freshness base (0-80):
           0 retests (untested):  80  (all orders pending)
           1 retest:             40  (some orders filled)
           2+ retests:            0  (most orders filled)
        
        Penetration penalty (0 to -30):
           0% penetration:        0
           1-20% penetration:    -5   (minor wick, zone held)
           21-50% penetration:  -15   (significant, zone weakened)
           51-75% penetration:  -25   (deep, zone barely held)
           76%+ penetration:    -30   (zone nearly invalidated)
        
        Reactivation bonus:
           REACTIVATED zones:   +20   (survived retest = confirmed)
        
        Final: clamp to 0-100
        """
        # Freshness base
        if zone.retest_count == 0:
            base = 80.0
        elif zone.retest_count == 1:
            base = 40.0
        else:
            base = 0.0
        
        # Penetration penalty
        pen_pct = zone.penetration_pct if zone.penetration_pct else 0
        if pen_pct <= 0:
            pen_penalty = 0.0
        elif pen_pct <= 20:
            pen_penalty = -5.0
        elif pen_pct <= 50:
            pen_penalty = -15.0
        elif pen_pct <= 75:
            pen_penalty = -25.0
        else:
            pen_penalty = -30.0
        
        # Reactivation bonus
        reactivation = 20.0 if (hasattr(zone, 'age_class') and
                                str(zone.age_class) == 'REACTIVATED') else 0.0
        
        return max(0.0, min(100.0, base + pen_penalty + reactivation))
    
    # ── Dimension 4: RR Ratio (0-100) ─────────────────────────────────
    
    def score_rr(self, zone: Zone) -> float:
        """
        #4 — Reward-to-risk quality.
        
        < 2.1:       0   (fails G4 anyway)
        2.1–2.5:  40-60  (acceptable)
        2.5–3.0:  60-80  (good)
        3.0–4.0:  80-100 (very good)
        > 4.0:     100   (excellent)
        
        Linear interpolation within bands.
        """
        rr = zone.rr_ratio if zone.rr_ratio else 0.0
        
        if rr < self.cfg.min_rr:
            return 0.0
        elif rr <= 2.5:
            return 40.0 + (rr - 2.1) / 0.4 * 20.0
        elif rr <= 3.0:
            return 60.0 + (rr - 2.5) / 0.5 * 20.0
        elif rr <= 4.0:
            return 80.0 + (rr - 3.0) / 1.0 * 20.0
        else:
            return 100.0
    
    # ── Dimension 5: Departure Strength (0-100) ───────────────────────
    
    def score_departure(self, zone: Zone) -> float:
        """
        #5 — Impulsive departure = institutional conviction.
        
        Strong (ATR >= 1.5x, body >= 70%):  100
        Moderate (ATR >= 1.0x, body >= 50%):  50
        Weak:                                  0
        """
        if (zone.departure_atr >= self.cfg.departure_atr_score2 and
                zone.body_pct >= self.cfg.departure_body_score2):
            return 100.0
        elif (zone.departure_atr >= self.cfg.departure_atr_score1 and
                zone.body_pct >= self.cfg.departure_body_score1):
            return 50.0
        else:
            return 0.0
    
    # ── Dimension 6: HTF Nesting / Confluence (0-100) ─────────────────
    
    def score_confluence(self, zone: Zone) -> float:
        """
        #6 — Is this X zone nested inside E or A zones?
        
        Nesting = multi-TF institutional order depth at the same level.
        Important, but ranked below trend (#1) because a nested zone
        against the trend still loses.
        
        TIER_1 (nested in E + A):    100
        TIER_2 (nested in E or A):    75
        TIER_3 (standalone, valid):   40
        TIER_4 / None:                 0
        Consecutive bonus:           +15 (partner zone adds depth)
        """
        tier = zone.nesting_tier
        if tier is None:
            base = 40.0
        elif tier == ZoneNestingTier.TIER_1:
            base = 100.0
        elif tier == ZoneNestingTier.TIER_2:
            base = 75.0
        elif tier == ZoneNestingTier.TIER_3:
            base = 40.0
        else:
            base = 0.0
        
        if zone.is_part_of_consecutive:
            base = min(base + 15.0, 100.0)
        
        return base
    
    # ── Dimension 7: EMA-20 Confluence (0-100) ────────────────────────
    
    def score_ema_confluence(self, zone: Zone,
                              ema_20: Optional[float]) -> float:
        """
        #7 — EMA-20 near zone supports trade. Lagging indicator, minor.
        
        EMA inside zone:      100
        EMA near zone (20%):   50
        EMA far from zone:      0
        """
        if ema_20 is None or zone.zone_height == 0:
            return 0.0
        
        buffer = 0.20 * zone.zone_height
        
        if zone.is_buy_zone:
            if zone.distal <= ema_20 <= zone.proximal:
                return 100.0
            if zone.proximal < ema_20 <= zone.proximal + buffer:
                return 50.0
        else:
            if zone.proximal <= ema_20 <= zone.distal:
                return 100.0
            if zone.proximal - buffer <= ema_20 < zone.proximal:
                return 50.0
        
        return 0.0
    
    # ── Dimension 8: Age Penalty (0-100) ──────────────────────────────
    
    def score_age(self, zone: Zone) -> float:
        """
        #8 — Zone staleness. Old but valid zones still have institutional
        interest, so this is the lowest-weighted quality factor.
        
        FRESH:         100
        ACTIVE:         70
        REACTIVATED:    50  (returned to relevance)
        STALE:          20  (old, lower priority)
        """
        age = str(zone.age_class) if hasattr(zone, 'age_class') else 'UNKNOWN'
        
        if 'FRESH' in age:
            return 100.0
        elif 'ACTIVE' in age:
            return 70.0
        elif 'REACTIVATED' in age:
            return 50.0
        elif 'STALE' in age:
            return 20.0
        else:
            return 70.0  # Default to ACTIVE equivalent
    
    # ── Dimension 9: Proximity to CMP (0-100) ─────────────────────────
    
    def score_proximity(self, zone: Zone, cmp: float) -> float:
        """
        #9 — Trigger probability. Lowest scoring weight (2%).
        
        E/A filtering already selects nearest institutional zones to CMP.
        In X-TF, zone quality matters more than proximity.
        Proximity is a scoring signal only (not a hard gate).
        Zones far from CMP score lower but are NOT excluded.
        
        0-1%: 100, 1-2%: 80, 2-3%: 60, 3-4%: 40, 4-5%: 20, >5%: 0
        """
        if cmp <= 0:
            return 0.0
        pct = abs(cmp - zone.proximal) / cmp * 100.0
        
        if pct <= 1.0:
            return 100.0
        elif pct <= 2.0:
            return 100.0 - (pct - 1.0) * 20.0
        elif pct <= 3.0:
            return 80.0 - (pct - 2.0) * 20.0
        elif pct <= 4.0:
            return 60.0 - (pct - 3.0) * 20.0
        elif pct <= 5.0:
            return 40.0 - (pct - 4.0) * 20.0
        else:
            return 0.0
    
    # ── Composite Score ───────────────────────────────────────────────
    
    def compute_weighted_score(self, zone: Zone, cmp: float,
                                trend_context: 'TrendContext',
                                ema_20: Optional[float] = None) -> float:
        """
        Compute final weighted score (0-100).
        
        Score = ws_trend × Trend + ws_base_quality × Base
              + ws_freshness × Freshness + ws_rr × RR
              + ws_departure × Departure + ws_confluence × Confluence
              + ws_ema_confluence × EMA + ws_age × Age
              + ws_proximity × Proximity
        
        All ws_* weights read from Config (configurable for backtesting).
        """
        s_trend = self.score_trend(zone, trend_context)
        s_base = self.score_base_quality(zone)
        s_fresh = self.score_freshness(zone)
        s_rr = self.score_rr(zone)
        s_depart = self.score_departure(zone)
        s_conf = self.score_confluence(zone)
        s_ema = self.score_ema_confluence(zone, ema_20)
        s_age = self.score_age(zone)
        s_prox = self.score_proximity(zone, cmp)
        
        weighted = (
            self.cfg.ws_trend * s_trend +
            self.cfg.ws_base_quality * s_base +
            self.cfg.ws_freshness * s_fresh +
            self.cfg.ws_rr * s_rr +
            self.cfg.ws_departure * s_depart +
            self.cfg.ws_confluence * s_conf +
            self.cfg.ws_ema_confluence * s_ema +
            self.cfg.ws_age * s_age +
            self.cfg.ws_proximity * s_prox
        )
        
        return round(weighted, 2)
    
    def compute_score_breakdown(self, zone: Zone, cmp: float,
                                 trend_context: 'TrendContext',
                                 ema_20: Optional[float] = None) -> dict:
        """Detailed score breakdown for diagnostics and transparency."""
        s_trend = self.score_trend(zone, trend_context)
        s_base = self.score_base_quality(zone)
        s_fresh = self.score_freshness(zone)
        s_rr = self.score_rr(zone)
        s_depart = self.score_departure(zone)
        s_conf = self.score_confluence(zone)
        s_ema = self.score_ema_confluence(zone, ema_20)
        s_age = self.score_age(zone)
        s_prox = self.score_proximity(zone, cmp)
        
        return {
            'trend': round(s_trend, 1),
            'base_quality': round(s_base, 1),
            'freshness': round(s_fresh, 1),
            'rr': round(s_rr, 1),
            'departure': round(s_depart, 1),
            'confluence': round(s_conf, 1),
            'ema_confluence': round(s_ema, 1),
            'age': round(s_age, 1),
            'proximity': round(s_prox, 1),
            'weighted_total': round(
                self.cfg.ws_trend * s_trend +
                self.cfg.ws_base_quality * s_base +
                self.cfg.ws_freshness * s_fresh +
                self.cfg.ws_rr * s_rr +
                self.cfg.ws_departure * s_depart +
                self.cfg.ws_confluence * s_conf +
                self.cfg.ws_ema_confluence * s_ema +
                self.cfg.ws_age * s_age +
                self.cfg.ws_proximity * s_prox, 2
            )
        }


# ==============================================================================
# SETUP EXTRACTOR — PIPELINE STEP 19 (v3.8.2: BUG-21 IMPLEMENTED)
# Architecture: Rank → Weighted Score → G9 (RR) cascade → ONE setup
# ==============================================================================

class SetupExtractor:
    """
    Pipeline Step 19: Select ONE highest-probability setup per direction.
    
    Architecture (v3.8.2 FINAL):
    1. Collect preliminary GREEN zones (passed G1-G8, G10 + DBR/RBD)
    2. Compute weighted score per zone (uses RR from E/S/T already in loop)
    3. Rank by weighted score descending
    4. For highest-scored zone: check G9 (RR >= 2.1)
       - Pass → this is THE setup → done
       - Fail → cascade to next-ranked → repeat
    5. Output: ONE SetupPayload per direction (LONG/SHORT), or None
    
    E/S/T is computed in the qualification loop (lightweight, for RR scoring).
    Only the SELECTED zone's E/S/T becomes the final output.
    G6 may have adjusted the target if obstruction was present.
    Proximity is scored (2% weight) but NOT a hard filter.
    
    REF: Methodology v3.8.2 Sec 9.3 (weighted model replaces tuple key),
         Annexure v1.2 Sec 4-5
    """
    
    def __init__(self, cfg: Config, gate_checker: 'HardGateChecker'):
        self.cfg = cfg
        self.gate_checker = gate_checker
        self.scorer = WeightedZoneScorer(cfg)
    
    def _build_payload(self, zone: Zone, weighted_score: float,
                       score_breakdown: dict, proximity_pct: float,
                       trend_context: 'TrendContext', candidates_count: int,
                       selection_reason: str) -> 'SetupPayload':
        """Package selected zone into SetupPayload."""
        side = "LONG" if zone.is_buy_zone else "SHORT"
        trade_type = (
            trend_context.trade_type_long if zone.is_buy_zone
            else trend_context.trade_type_short
        )
        
        return SetupPayload(
            symbol=zone.symbol,
            zone_id=zone.zone_id,
            zone_type=zone.ztype.value if hasattr(zone.ztype, 'value') else str(zone.ztype),
            timeframe=zone.tf.value if hasattr(zone.tf, 'value') else str(zone.tf),
            side=side,
            entry_price=zone.entry_price if zone.entry_price else zone.proximal,
            stop_price=zone.stop_price if zone.stop_price else zone.distal,
            target_price=zone.target_price if zone.target_price else 0.0,
            rr_ratio=zone.rr_ratio if zone.rr_ratio else 0.0,
            target_mode=zone.target_mode,
            rank_key=(weighted_score,),  # Single weighted score replaces tuple
            zone_score_legacy=zone.final_score if zone.final_score else 0,
            zone_score_v38=zone.zone_v38_score if zone.zone_v38_score else 0,
            nesting_tier=(zone.nesting_tier.name
                          if zone.nesting_tier and hasattr(zone.nesting_tier, 'name')
                          else "NONE"),
            gap_composite_score=(zone.gap_composite_score
                                 if zone.ztype in (ZoneType.GDZ, ZoneType.GSZ)
                                 else None),
            trend_regime=(trend_context.regime_E.value
                          if hasattr(trend_context.regime_E, 'value')
                          else str(trend_context.regime_E)),
            quadrant=(trend_context.quadrant_E.value
                      if trend_context.quadrant_E and hasattr(trend_context.quadrant_E, 'value')
                      else "UNKNOWN"),
            trade_type=(trade_type.value
                        if hasattr(trade_type, 'value')
                        else str(trade_type)),
            bias=trend_context.bias,
            entry_mode="AUTO",
            selection_reason=selection_reason,
            candidates_count=candidates_count,
            proximity_pct=round(proximity_pct, 2),
            dbr_required=trend_context.dbr_required,
            rbd_required=trend_context.rbd_required,
            pattern_validated=zone.pattern_validated
        )
    
    def extract(self, zones_X: List[Zone], trend_context: 'TrendContext',
                cmp: float, atr_X: float,
                ema_20: Optional[float] = None) -> Tuple[Optional['SetupPayload'],
                                                          Optional['SetupPayload'],
                                                          List[dict]]:
        """
        Step 19: Weighted score → rank → G9 cascade → ONE setup per direction.
        
        Returns: (best_long, best_short, cascade_log)
        """
        # 1. FILTER: Preliminary GREEN zones (passed G1-G3, G5-G10 + DBR/RBD)
        green_zones = [z for z in zones_X if z.state == ZoneState.GREEN]
        
        if not green_zones:
            return None, None, []
        
        # 2. SCORE all GREEN zones (proximity is informational, not a filter)
        scored = []
        for z in green_zones:
            prox_pct = abs(cmp - z.proximal) / cmp * 100.0 if cmp > 0 else float('inf')
            # WEIGHTED SCORE (uses RR from E/S/T already computed in loop)
            w_score = self.scorer.compute_weighted_score(z, cmp, trend_context, ema_20)
            breakdown = self.scorer.compute_score_breakdown(z, cmp, trend_context, ema_20)
            scored.append((w_score, z, prox_pct, breakdown))
        
        if not scored:
            return None, None, []
        
        # 3. RANK: descending by weighted score (higher = better)
        scored.sort(key=lambda x: -x[0])
        
        # 4. SEPARATE by direction and CASCADE G9
        long_candidates = [(ws, z, pp, bd) for ws, z, pp, bd in scored if z.is_buy_zone]
        short_candidates = [(ws, z, pp, bd) for ws, z, pp, bd in scored if z.is_sell_zone]
        
        cascade_log = []
        
        def _select_best(candidates: list, direction: str) -> Optional['SetupPayload']:
            """Cascade: check G9 (RR) on highest-scored zone, fall to next if fail."""
            for rank_idx, (w_score, zone, prox_pct, breakdown) in enumerate(candidates):
                # G9: RR >= 2.1 (after SL and target adjustments including G6)
                g9_passed, g9_reason = self.gate_checker.check_g9_rr(zone)
                
                log_entry = {
                    'direction': direction,
                    'rank': rank_idx + 1,
                    'zone_id': zone.zone_id,
                    'weighted_score': w_score,
                    'breakdown': breakdown,
                    'rr': zone.rr_ratio if zone.rr_ratio else 0.0,
                    'g9_passed': g9_passed,
                    'g9_reason': g9_reason or "",
                    'selected': False
                }
                
                rr = zone.rr_ratio if zone.rr_ratio else 0.0
                
                if g9_passed:
                    reason = (
                        f"SELECTED {direction} — Rank #{rank_idx + 1} of "
                        f"{len(candidates)} (W={w_score:.1f}, "
                        f"RR={rr:.2f}, tier={zone.nesting_tier}, "
                        f"prox={prox_pct:.1f}%)"
                    )
                    if rank_idx > 0:
                        reason += f" [cascaded past {rank_idx} G9-failed zone(s)]"
                    
                    log_entry['selected'] = True
                    cascade_log.append(log_entry)
                    
                    return self._build_payload(
                        zone, w_score, breakdown, prox_pct, trend_context,
                        candidates_count=len(candidates),
                        selection_reason=reason
                    )
                else:
                    zone.state = ZoneState.RED
                    zone.block_reason = f"G9_RR_LOW ({rr:.2f}) — cascaded"
                    cascade_log.append(log_entry)
            
            return None
        
        best_long = _select_best(long_candidates, "LONG")
        best_short = _select_best(short_candidates, "SHORT")
        
        return best_long, best_short, cascade_log


# ==============================================================================
# SD ENGINE PIPELINE (v3.3 COMPLETE)
# ==============================================================================

class SDEnginePipeline:
    """
    Complete SD Engine Pipeline v3.8
    
    COMPLETE FEATURES (v3.3 + v4.4.1 + v3.8.2):
    1. Zone Detection (Regular + Gap)
    2. Multi-Zone Handling (Consecutive + Overlapping)
    3. Zone Qualification (Hard Gates + Structure Removal)
    4. Trend Calculation (Rules A-F with HTF Veto)
    5. Trade Type Classification (v4.4.1 Section 9)
    6. DBR/RBD Validation (v4.4.1 Section 10)
    7. Zone Quality Scoring (v4.4.1 Section 11)
    8. Execution Decision Trees (v4.4.1 Sections 7-8)
    
    v3.4 ADDITIONS (from v4.4.1):
    9. Sliding Window Boundaries (v4.4.1 Section 13.1)
    10. Zone Age Classification (v4.4.1 Section 13.2)
    11. Gap Zone Integration (v4.4.1 Section 14) — FULLY WIRED
    12. Three-Way Conflict Resolution (v4.4.1 Section 15.1)
    13. Wick Violation Handling (v4.4.1 Section 15.2)
    
    v3.8 ADDITIONS:
    14. Zone Nesting Tier Classification (G5)
    15. HTF Obstruction Checking (G6 — includes target adjustment path)
    16. CMP-inside-HTF-zone Veto (part of G6)
    17. Quadrant-based Permission Enforcement (G7)
    18. Enhanced Zone Scoring with ZoneScorerV38 (G10)
    19. X-TF Regime Bias Modifier for SW x SW
    20. 10-Gate HardGateChecker: G1→G2→G5→G6→G7→G3→G4→G8→G9→G10
    
    v3.8 (BUG-1 FROM v3.7 RESOLVED):
    21. GapModule.detect() wired into pipeline (GDZ/GSZ now detected)
    22. VolatilityRegime computed per TF via volatility_regime() + ema()
    23. GapModule.check_session_acceptance() enforced post-filter
    24. Non-accepted gap zones get AMBER state, blocked before hard gates
    
    v3.8 (GAP v2.4 CROSS-VERIFICATION FIXES — D1 through D10):
    D1.  Structure Removal (NON-NEGOTIABLE) now enforced in GapModule.detect()
         Mechanical gaps (no structure removed) are REJECTED at detection time.
         Uses opposing BZ/SZ zones + swing high/low pivots.
    D2.  gap_departure_range_atr: 1.0 → 1.2 (Gap v2.4 Sec 3.1 S4)
    D3.  gap_departure_body_pct: 0.50 → 0.60 (Gap v2.4 Sec 3.1 S5)
    D4.  gap_min_atr_norm: 1.0 → 0.5, gap_min_atr_low: 1.5 → 0.75 (aligned to spec)
    D5.  Full 6-dimension composite scoring (Gap v2.4 Sec 4) implemented.
         Dimensions: Structure Removal, Gap Size, Departure, Post-Gap Basing,
         HTF Alignment, Freshness. Score < 7 = blocked. Wired into pipeline.
    D6.  HTF gap hierarchy covered by existing G8 obstruction + G5 trend gate.
    D7.  GDZ/GSZ execution: LTF confirmation is execution-layer concern (Annexure).
    D8.  Gap fill tracking (Gap v2.4 Sec 13): compute_gap_fill() computes
         fill percentage. >50% fill = blocked. Wired into pipeline.
    D9.  Breakaway gap classifier (Gap v2.4 Sec 12): B1-B3 checked at detection,
         B4 (HTF) and B5 (retest) checked post-detection.
    D10. gap_score_size thresholds aligned: 2.0→0.75 (high), 1.0→0.5 (medium).
    """
    
    def __init__(self, cfg: Optional[Config] = None):
        self.cfg = cfg or Config()
        self.zone_detector = ZoneDetector(self.cfg)
        self.gap_module = GapModule(self.cfg)
        self.multi_zone = MultiZoneHandler(self.cfg)
        self.qualifier = ZoneQualifier(self.cfg)
        self.risk_calc = RiskTargetCalculator(self.cfg)
        self.gate_checker = HardGateChecker(self.cfg)
        self.trend_calculator = MultiTimeframeTrendCalculator(self.cfg)
        self.dbr_rbd_validator = DBRRBDValidator(self.cfg)
        self.zone_scorer = ZoneQualityScorer(self.cfg)
        
        # components
        self.sliding_window = SlidingWindowManager(self.cfg)
        self.zone_age_manager = ZoneAgeManager(self.cfg)
        self.gap_integrator = GapZoneIntegrator(self.cfg)
        self.wick_handler = WickViolationHandler(self.cfg)
        self.conflict_resolver = ThreeWayConflictResolver()
        
        # v3.8 components (WIRED INTO PIPELINE)
        self.nesting_classifier = ZoneNestingClassifier()
        self.obstruction_checker = ObstructionChecker()
        self.zone_scorer_v38 = ZoneScorerV38()
        self.setup_extractor = SetupExtractor(self.cfg, self.gate_checker)
    
    def calculate_trend_context(
        self,
        cs_E: CandleSeries, zones_E: List[Zone],
        cs_A: CandleSeries, zones_A: List[Zone],
        cs_X: CandleSeries, zones_X: List[Zone],
        htf_sz_overhead: bool = False,
        htf_bz_below: bool = False
    ) -> TrendContext:
        """Calculate complete trend context with trade type classification."""
        return self.trend_calculator.calculate_full_context(
            cs_E, zones_E, cs_A, zones_A, cs_X, zones_X,
            htf_sz_overhead, htf_bz_below
        )
    
    def _find_enclosing_zone(self, x_zone: Zone, htf_zones: List[Zone]) -> Optional[Zone]:
        """
        BUG-08 FIX: Find the HTF zone that encloses this X-zone.
        
        An HTF zone encloses X-zone if X-zone's proximal-distal range
        falls within the HTF zone's proximal-distal range AND both are
        same direction (both buy or both sell).
        
        Returns the tightest enclosing HTF zone (smallest that still contains X).
        """
        enclosing = None
        for hz in htf_zones:
            if hz.invalidated:
                continue
            # Same direction check: BZ encloses BZ, SZ encloses SZ
            if hz.is_buy_zone != x_zone.is_buy_zone:
                continue
            # Check containment: X-zone range within HTF zone range
            if hz.low_edge <= x_zone.low_edge and hz.high_edge >= x_zone.high_edge:
                if enclosing is None or hz.zone_height < enclosing.zone_height:
                    enclosing = hz  # Pick tightest enclosure
        return enclosing
    
    @staticmethod
    def _reduce_to_nearest(zones: List[Zone], cmp: float) -> List[Zone]:
        """
        Reduce HTF zone list to nearest BZ (below CMP) + nearest SZ (above CMP).
        
        Methodology: "In E and A, ONLY the BZ and SZ CLOSEST to CMP 
        need to be considered."
        
        v3.8.3 FIX (ISSUE-2): Uses z.distal for CMP comparison instead of
        z.proximal. This includes zones where CMP is inside the zone body
        (distal < CMP < proximal), consistent with TrendEngine.find_nearest_bz()
        and find_nearest_sz() which also use z.distal. Without this fix,
        CMP-inside zones were excluded from E/A reduction but still visible
        to the trend engine for Rule C, creating an inconsistency.
        
        Returns: list of max 2 zones (1 nearest BZ + 1 nearest SZ).
        """
        result = []
        
        # Nearest BZ: buy zone with distal below CMP (includes CMP-inside zones)
        valid_bz = [z for z in zones if z.is_buy_zone and not z.invalidated 
                     and z.distal < cmp]
        if valid_bz:
            nearest_bz = max(valid_bz, key=lambda z: z.proximal)
            result.append(nearest_bz)
        
        # Nearest SZ: sell zone with distal above CMP (includes CMP-inside zones)
        valid_sz = [z for z in zones if z.is_sell_zone and not z.invalidated 
                     and z.distal > cmp]
        if valid_sz:
            nearest_sz = min(valid_sz, key=lambda z: z.proximal)
            result.append(nearest_sz)
        
        return result
    
    def validate_reversal_pattern(self, cs: CandleSeries, zone: Zone, 
                                  pattern_type: PatternType, 
                                  htf_zone_present: bool,
                                  quadrant: Optional[Quadrant]) -> ReversalPattern:
        """Validate DBR/RBD pattern for reversal trades."""
        if pattern_type == PatternType.DBR:
            return self.dbr_rbd_validator.validate_dbr(cs, zone, htf_zone_present, quadrant)
        elif pattern_type == PatternType.RBD:
            return self.dbr_rbd_validator.validate_rbd(cs, zone, htf_zone_present, quadrant)
        else:
            return ReversalPattern(
                pattern_type=PatternType.NONE,
                initial_move_start_idx=0,
                initial_move_end_idx=0,
                base_start_idx=0,
                base_end_idx=0,
                departure_idx=0,
                is_valid=False,
                validation_failures=["No pattern type specified"]
            )
    
    def run(
        self,
        symbol: str,
        cs_E: CandleSeries, cs_A: CandleSeries, cs_X: CandleSeries
    ) -> Dict:
        """
        Run complete pipeline v3.8.
        
        Returns comprehensive result with:
        - Zones per timeframe (BZ/SZ + GDZ/GSZ)
        - Trend context with trade types
        - DBR/RBD validation results
        - Zone quality scores (v3.8 enhanced)
        - Execution recommendations
        - v3.4: Zone age classifications
        - v3.4: Wick violation status
        - v3.4: Three-way conflict resolution
        - v3.8: Nesting tiers per X zone
        - v3.8: Obstruction check results
        - v3.8: Quadrant-enforced permissions
        - v3.8: CMP-inside-HTF-zone flags
        - v3.8: X-TF regime bias modifier
        - v3.8 FIX: Gap zone detection (GDZ/GSZ) fully wired
        - v3.8 FIX: VolatilityRegime computed per TF for gap detection
        - v3.8 FIX: Session acceptance enforced for gap zones
        """
        # ============================================================
        # STEP 1: Detect regular zones (BZ/SZ)
        # ============================================================
        zones_E = self.zone_detector.detect(symbol, TF.E, cs_E)
        zones_A = self.zone_detector.detect(symbol, TF.A, cs_A)
        zones_X = self.zone_detector.detect(symbol, TF.X, cs_X)
        
        # ============================================================
        # STEP 2: Calculate ATR for each TF
        # ============================================================
        atr_E = atr(cs_E.h, cs_E.l, cs_E.c, self.cfg.atr_period)
        atr_A = atr(cs_A.h, cs_A.l, cs_A.c, self.cfg.atr_period)
        atr_X = atr(cs_X.h, cs_X.l, cs_X.c, self.cfg.atr_period)
        
        atr_E_val = atr_E[-1] if atr_E[-1] else 1.0
        atr_A_val = atr_A[-1] if atr_A[-1] else 1.0
        atr_X_val = atr_X[-1] if atr_X[-1] else 1.0
        
        # ============================================================
        # STEP 2b: Detect gap zones (GDZ/GSZ) — BUG-1 FIX
        # REF: Gap Zones v2.4 Sec 2.1 (OHLC definition),
        #      Methodology v3.8.2 Sec 11 (Gap Zones),
        #      Trend v4.4.1 Sec 14 (Gap Zone Integration)
        # ============================================================
        
        # Compute VolatilityRegime per TF (v3.1: EMA-20 based)
        # ATR output has None for warmup indices — extract non-None tail for EMA
        def _safe_atr_ema(atr_vals, ema_period):
            """Compute EMA over non-None ATR values, return last value."""
            valid = [v for v in atr_vals if v is not None]
            if len(valid) < ema_period:
                return valid[-1] if valid else 1.0
            ema_vals = ema(valid, ema_period)
            return ema_vals[-1] if ema_vals[-1] is not None else (valid[-1] if valid else 1.0)
        
        atr_E_ema_val = _safe_atr_ema(atr_E, self.cfg.ema_period)
        atr_A_ema_val = _safe_atr_ema(atr_A, self.cfg.ema_period)
        atr_X_ema_val = _safe_atr_ema(atr_X, self.cfg.ema_period)
        
        vol_E = volatility_regime(atr_E_val, atr_E_ema_val, self.cfg)
        vol_A = volatility_regime(atr_A_val, atr_A_ema_val, self.cfg)
        vol_X = volatility_regime(atr_X_val, atr_X_ema_val, self.cfg)
        
        # BUG-12 FIX: Compute EMA-20 of close prices for X-TF (Methodology Sec 8)
        ema_20_X_series = ema(cs_X.c, self.cfg.ema_period)
        ema_20_X_val = ema_20_X_series[-1] if ema_20_X_series and ema_20_X_series[-1] is not None else None
        
        # Detect GDZ/GSZ per TF
        # D1 FIX: Pass opposing BZ/SZ zones for structure removal validation
        # Gap v2.4 Sec 3.1 S1: Structure removal is NON-NEGOTIABLE
        gap_zones_E = self.gap_module.detect(symbol, TF.E, cs_E, vol_E, opposing_zones=zones_E)
        gap_zones_A = self.gap_module.detect(symbol, TF.A, cs_A, vol_A, opposing_zones=zones_A)
        gap_zones_X = self.gap_module.detect(symbol, TF.X, cs_X, vol_X, opposing_zones=zones_X)
        
        # Merge gap zones into main zone lists (GDZ/GSZ participate
        # alongside BZ/SZ — they share the same qualification pipeline)
        zones_E = zones_E + gap_zones_E
        zones_A = zones_A + gap_zones_A
        zones_X = zones_X + gap_zones_X
        
        # ============================================================
        # STEP 3: Apply sliding window filter to ALL zones (BZ/SZ/GDZ/GSZ)
        # REF: Trend v4.4.1 Sec 13.1 (Sliding Window Boundaries)
        # ============================================================
        zones_E_filtered = self.sliding_window.filter_zones_in_window(
            zones_E, cs_E.n - 1, cs_E.cmp, atr_E_val
        )
        zones_A_filtered = self.sliding_window.filter_zones_in_window(
            zones_A, cs_A.n - 1, cs_A.cmp, atr_A_val
        )
        zones_X_filtered = self.sliding_window.filter_zones_in_window(
            zones_X, cs_X.n - 1, cs_X.cmp, atr_X_val
        )
        
        # ============================================================
        # STEP 3a: Reduce E and A to nearest BZ + nearest SZ per TF
        # REF: Methodology — "In E and A, ONLY the BZ and SZ CLOSEST
        #      to CMP need to be considered."
        # E: max 1 nearest BZ (below CMP) + max 1 nearest SZ (above CMP)
        # A: same rule
        # X: no reduction (multiple zones qualify and score)
        # ============================================================
        zones_E_all = zones_E_filtered  # Keep full list for diagnostics
        zones_A_all = zones_A_filtered
        
        zones_E_filtered = self._reduce_to_nearest(zones_E_filtered, cs_E.cmp)
        zones_A_filtered = self._reduce_to_nearest(zones_A_filtered, cs_A.cmp)
        
        # ============================================================
        # STEP 3b: Gap zone session acceptance — BUG-1 FIX (continued)
        # REF: Gap Zones v2.4 Sec 3.1 (Session Acceptance),
        #      Methodology v3.8.2 Sec 11.2 (Session Acceptance)
        # Gap zones must pass session acceptance BEFORE participating
        # in any downstream logic. Non-accepted gaps get AMBER state.
        # ============================================================
        for zone in zones_E_filtered + zones_A_filtered + zones_X_filtered:
            if zone.ztype in (ZoneType.GDZ, ZoneType.GSZ):
                # break_level: proximal for same-session close check
                break_level = zone.proximal
                cs_for_tf = {TF.E: cs_E, TF.A: cs_A, TF.X: cs_X}[zone.tf]
                accepted = self.gap_module.check_session_acceptance(
                    cs_for_tf, zone, break_level
                )
                if not accepted:
                    # Gap zone remains AMBER — will be filtered from
                    # Rule C by gap_integrator.is_valid_for_rule_c()
                    # and blocked from hard gates by session_accepted check
                    zone.state = ZoneState.AMBER
                    zone.block_reason = "AWAITING_SESSION_ACCEPTANCE"
        
        # ============================================================
        # STEP 3c: Update zone ages (ALL zones including GDZ/GSZ)
        # REF: Trend v4.4.1 Sec 13.2 (Zone Age Classification)
        # ============================================================
        for zone in zones_E_filtered:
            self.zone_age_manager.update_zone_age(zone, cs_E.n - 1, cs_E.cmp, atr_E_val)
        for zone in zones_A_filtered:
            self.zone_age_manager.update_zone_age(zone, cs_A.n - 1, cs_A.cmp, atr_A_val)
        for zone in zones_X_filtered:
            self.zone_age_manager.update_zone_age(zone, cs_X.n - 1, cs_X.cmp, atr_X_val)
        
        # ============================================================
        # STEP 3d: Filter gap zones not valid for Rule C
        # REF: Trend v4.4.1 Sec 14 (GDZ/GSZ with session_accepted=False
        #      excluded from Rule C sliding window dominance)
        # ============================================================
        zones_E_rule_c = [z for z in zones_E_filtered if self.gap_integrator.is_valid_for_rule_c(z)]
        zones_A_rule_c = [z for z in zones_A_filtered if self.gap_integrator.is_valid_for_rule_c(z)]
        
        # Detect HTF zone positions for veto
        # BUG-17 FIX: Use E+A zones consistently (was E-only, but cmp_inside used E+A)
        htf_zones_all = zones_E_filtered + zones_A_filtered
        htf_sz_overhead = any(z.is_sell_zone and z.distal > cs_X.cmp for z in htf_zones_all if not z.invalidated)
        htf_bz_below = any(z.is_buy_zone and z.distal < cs_X.cmp for z in htf_zones_all if not z.invalidated)
        
        # v3.8: Detect CMP inside HTF zone conditions
        cmp_inside_htf_sz = any(
            z.is_sell_zone and not z.invalidated and
            min(z.proximal, z.distal) <= cs_X.cmp <= max(z.proximal, z.distal)
            for z in (zones_E_filtered + zones_A_filtered)
        )
        cmp_inside_htf_bz = any(
            z.is_buy_zone and not z.invalidated and
            min(z.proximal, z.distal) <= cs_X.cmp <= max(z.proximal, z.distal)
            for z in (zones_E_filtered + zones_A_filtered)
        )
        
        # Calculate trend context (using Rule C filtered zones)
        trend_context = self.calculate_trend_context(
            cs_E, zones_E_rule_c, cs_A, zones_A_rule_c, cs_X, zones_X_filtered,
            htf_sz_overhead, htf_bz_below
        )
        
        # v3.4: Check for three-way conflict and resolve
        three_way_resolution = self.conflict_resolver.resolve(
            trend_context.regime_E, trend_context.regime_A, trend_context.regime_X
        )
        
        # BUG-16 FIX: Apply three-way resolution to permissions when resolved
        if three_way_resolution.get('resolved', False):
            if not three_way_resolution.get('allow_long', True):
                trend_context.trade_type_long = TradeType.NO_TRADE
            if not three_way_resolution.get('allow_short', True):
                trend_context.trade_type_short = TradeType.NO_TRADE
        
        # v3.8: Apply X-TF regime as bias modifier when E=SW, A=SW
        adjusted_bias = trend_context.bias
        if trend_context.regime_E == TrendRegime.SW and trend_context.regime_A == TrendRegime.SW:
            if trend_context.regime_X == TrendRegime.DN:
                adjusted_bias = "Short-Leaning (X=DN reinforcement)"
            elif trend_context.regime_X == TrendRegime.UP:
                adjusted_bias = "Long-Leaning (X=UP reinforcement)"
            # else X=SW: remains Neutral
        trend_context.bias = adjusted_bias
        
        # Process multi-zone interactions
        zones_X_processed, excluded = self.multi_zone.process_overlaps(zones_X_filtered, atr_X_val)
        self.multi_zone.find_consecutive_stack(zones_X_processed, atr_X_val)
        
        # Qualify zones and calculate scores
        for zone in zones_X_processed:
            self.qualifier.update_violation(cs_X, zone)
            self.qualifier.update_retest(cs_X, zone)
            
            # v3.4: Update wick violation status
            self.wick_handler.update_wick_status(cs_X, zone)
            
            # D8: Gap fill tracking (Gap v2.4 Sec 13)
            # Fill degrades zone non-linearly. Must happen before scoring.
            if zone.ztype in (ZoneType.GDZ, ZoneType.GSZ):
                self.gap_module.compute_gap_fill(cs_X, zone)
            
            # Find opposing zone for structure removal and scoring
            # BUG-18 FIX: Find NEAREST opposing zone to CMP, not first in list
            if zone.is_buy_zone:
                candidates = [z for z in zones_X_processed if z.is_sell_zone and not z.invalidated]
                opposing = min(candidates, key=lambda z: abs(z.proximal - cs_X.cmp), default=None)
            else:
                candidates = [z for z in zones_X_processed if z.is_buy_zone and not z.invalidated]
                opposing = min(candidates, key=lambda z: abs(z.proximal - cs_X.cmp), default=None)
            
            opposing_distal = opposing.distal if opposing else None
            opposing_proximal = opposing.proximal if opposing else None
            self.qualifier.compute_structure_removal(
                cs_X, zone, opposing_distal, opposing_proximal
            )
            
            # Score zone (age penalty already set by zone_age_manager)
            self.zone_scorer.score_zone(zone, trend_context.regime_E, opposing, atr_X_val, ema_20_X_val)
            
            # D5: Update gap composite score dimensions 5+6 (Gap v2.4 Sec 4)
            # Requires trend context (dim 5: HTF alignment) and retest_count (dim 6: freshness)
            if zone.ztype in (ZoneType.GDZ, ZoneType.GSZ):
                htf_aligned = (
                    (zone.is_buy_zone and trend_context.regime_E == TrendRegime.UP) or
                    (zone.is_sell_zone and trend_context.regime_E == TrendRegime.DN)
                )
                htf_neutral = trend_context.regime_E == TrendRegime.SW
                self.gap_module.update_composite_score_htf_freshness(zone, htf_aligned, htf_neutral)
            
            # v3.8: Enhanced zone scoring
            zone_v38_score = self.zone_scorer_v38.calculate_score(zone)
            
            # v3.8: Nesting tier classification (with diagnostics)
            nesting_tier, nesting_debug = self.nesting_classifier.classify_with_debug(
                zone, zones_A_filtered, zones_E_filtered
            )
            zone.nesting_tier = nesting_tier
            zone.nesting_debug = nesting_debug  # Diagnostic dict for tracing
            zone.zone_v38_score = zone_v38_score
            
            # v3.8.1 BUG-08 FIX: Store enclosing HTF zone references for SL cascade
            zone.enclosing_e_zone = self._find_enclosing_zone(zone, zones_E_filtered)
            zone.enclosing_a_zone = self._find_enclosing_zone(zone, zones_A_filtered)
            
            # v3.8.1 BUG-25 FIX: Set zone_in_zone from nesting tier
            zone.zone_in_zone = (
                nesting_tier is not None and 
                nesting_tier in (ZoneNestingTier.TIER_1, ZoneNestingTier.TIER_2)
            )
            
            # v3.8: Obstruction check
            direction = "LONG" if zone.is_buy_zone else "SHORT"
            target_price = opposing.proximal if opposing else (
                cs_X.cmp * 1.05 if zone.is_buy_zone else cs_X.cmp * 0.95
            )
            obstruction_clear, blocking_zone = self.obstruction_checker.is_path_clear(
                direction, cs_X.cmp, target_price,
                zones_A_filtered, zones_E_filtered
            )
            zone.obstruction_clear = obstruction_clear
            zone.blocking_zone = blocking_zone
            
            # ─────────────────────────────────────────────────────────────
            # E/S/T Computation (lightweight — for RR as scoring input)
            # RR is required by the weighted scoring system at Step 19.
            # E/S/T is computed per zone here but ONLY the selected zone's
            # E/S/T becomes the final output. No multiple setups.
            # ─────────────────────────────────────────────────────────────
            partner_distal = None
            if zone.is_part_of_consecutive and zone.consecutive_partner_id:
                partner = next(
                    (z for z in zones_X_processed if z.zone_id == zone.consecutive_partner_id),
                    None
                )
                if partner:
                    partner_distal = partner.distal
            
            # HTF-conditional target: check if E/A have opposing zones
            # BUY zone → opposing = SZ in E or A
            # SELL zone → opposing = BZ in E or A
            if zone.is_buy_zone:
                htf_opposing_exists = any(
                    z.is_sell_zone and not z.invalidated
                    for z in list(zones_E_filtered) + list(zones_A_filtered)
                )
            else:
                htf_opposing_exists = any(
                    z.is_buy_zone and not z.invalidated
                    for z in list(zones_E_filtered) + list(zones_A_filtered)
                )
            
            risk_target = self.risk_calc.calculate(
                zone, opposing, atr_X_val, partner_distal, htf_opposing_exists
            )
            zone.entry_price = risk_target.entry
            zone.target_price = risk_target.target
            zone.stop_price = risk_target.stop
            zone.rr_ratio = risk_target.rr
            zone.target_mode = risk_target.target_mode
            
            # Determine relevant quadrant (use E quadrant for HTF context)
            relevant_quadrant = trend_context.quadrant_E
            
            # Gap zone pre-guards (before hard gates)
            # BUG-1 FIX: Gap zones without session acceptance stay AMBER
            # REF: Methodology v3.8.2 Sec 11.2, Gap Zones v2.4 Sec 3.1
            if zone.ztype in (ZoneType.GDZ, ZoneType.GSZ) and not zone.session_accepted:
                zone.state = ZoneState.AMBER
                zone.block_reason = "AWAITING_SESSION_ACCEPTANCE"
                continue  # Skip hard gates — gap zone not yet accepted
            
            # D5: Gap composite score gate (Gap v2.4 Sec 4 / SC)
            if zone.ztype in (ZoneType.GDZ, ZoneType.GSZ):
                if zone.gap_is_mechanical or not zone.gap_is_structural:
                    zone.state = ZoneState.RED
                    zone.block_reason = f"GAP_COMPOSITE_SCORE_LOW ({zone.gap_composite_score})"
                    continue
                # D8: Block gap zones with >50% fill (Gap v2.4 Sec 13)
                if zone.gap_fill_pct > 0.50:
                    zone.state = ZoneState.RED
                    zone.block_reason = f"GAP_FILL_DEGRADED ({zone.gap_fill_pct:.0%})"
                    continue
            
            # Hard Gates: G11→G1→G2→G5→G6→G7→G3→G4→G8→G10 (G9/RR at Step 19)
            passed, reason = self.gate_checker.check_gates_pre_rr(
                zone, trend_context, TF.X,
                cmp=cs_X.cmp,
                nesting_tier=nesting_tier,
                obstruction_clear=obstruction_clear,
                obstruction_zone=blocking_zone,
                quadrant=relevant_quadrant,
                zone_v38_score=zone_v38_score,
                cmp_inside_htf_sz=cmp_inside_htf_sz,
                cmp_inside_htf_bz=cmp_inside_htf_bz
            )
            
            if passed:
                zone.state = ZoneState.GREEN  # Preliminary GREEN — G9 checked at Step 19
            else:
                zone.state = ZoneState.RED
                zone.block_reason = reason
        
        # ============================================================
        # POST-LOOP: Consecutive structure removal propagation
        # REF: Consecutive zones share institutional intent. If partner
        #      zone's departure removed structure, this zone inherits it.
        #      Must run after main loop so ALL zones have structure
        #      removal computed before propagation.
        #
        # v3.8.3 FIX (ISSUE-1): Two-phase propagation:
        #   Phase 1: Inherit from partner that already has removal
        #   Phase 2: Re-evaluate using combined departure extreme
        #            when NEITHER zone alone achieved removal
        # ============================================================
        g8_blocked = [z for z in zones_X_processed 
                      if z.state == ZoneState.RED 
                      and z.block_reason == "G8_STRUCTURE_NOT_REMOVED"
                      and z.is_part_of_consecutive
                      and z.consecutive_partner_id]
        
        # Phase 1: Inherit from partner with existing structure removal
        still_g8_blocked = []
        for zone in g8_blocked:
            partner = next(
                (z for z in zones_X_processed 
                 if z.zone_id == zone.consecutive_partner_id),
                None
            )
            if partner and partner.removes_structure:
                # Inherit structure removal from consecutive partner
                zone.removes_structure = True
                zone.removes_structure_type = (
                    f"CONSECUTIVE_INHERITED ({partner.zone_id}: "
                    f"{partner.removes_structure_type})"
                )
                
                # Re-run ALL gates for this zone (not just G8)
                nesting_tier = zone.nesting_tier
                zone_v38_score = zone.zone_v38_score
                obstruction_clear = zone.obstruction_clear
                blocking_zone = getattr(zone, 'blocking_zone', None)
                relevant_quadrant = trend_context.quadrant_E
                
                passed, reason = self.gate_checker.check_gates_pre_rr(
                    zone, trend_context, TF.X,
                    cmp=cs_X.cmp,
                    nesting_tier=nesting_tier,
                    obstruction_clear=obstruction_clear,
                    obstruction_zone=blocking_zone,
                    quadrant=relevant_quadrant,
                    zone_v38_score=zone_v38_score,
                    cmp_inside_htf_sz=cmp_inside_htf_sz,
                    cmp_inside_htf_bz=cmp_inside_htf_bz
                )
                
                if passed:
                    zone.state = ZoneState.GREEN
                    zone.block_reason = None
                else:
                    # Still blocked by a different gate
                    zone.block_reason = reason
            else:
                still_g8_blocked.append(zone)
        
        # Phase 2 (ISSUE-1 FIX): Combined departure re-evaluation
        # For G8-blocked consecutive zones where NEITHER partner has
        # structure removal, use the BEST departure extreme across both
        # zones to re-evaluate. Consecutive zones share institutional
        # intent — their combined departure reach may break structure
        # that neither zone's individual departure could reach.
        phase2_processed = set()
        for zone in still_g8_blocked:
            if zone.zone_id in phase2_processed:
                continue
            partner = next(
                (z for z in zones_X_processed 
                 if z.zone_id == zone.consecutive_partner_id),
                None
            )
            if not partner or partner.removes_structure:
                # Partner already handled in Phase 1 or missing
                continue
            if partner.departure_idx is None or zone.departure_idx is None:
                continue
            
            # Determine the combined best departure extreme
            # BUY zones: use MAX departure high across both
            # SELL zones: use MIN departure low across both
            orig_dep_idx = zone.departure_idx
            if zone.is_buy_zone:
                best_dep_high = max(cs_X.h[zone.departure_idx], cs_X.h[partner.departure_idx])
                use_partner = (cs_X.h[partner.departure_idx] > cs_X.h[zone.departure_idx])
            else:
                best_dep_low = min(cs_X.l[zone.departure_idx], cs_X.l[partner.departure_idx])
                use_partner = (cs_X.l[partner.departure_idx] < cs_X.l[zone.departure_idx])
            
            if use_partner:
                # Temporarily use partner's departure for structure check
                zone.departure_idx = partner.departure_idx
                
                # Find opposing zone (same logic as main loop)
                if zone.is_buy_zone:
                    candidates = [z for z in zones_X_processed if z.is_sell_zone and not z.invalidated]
                else:
                    candidates = [z for z in zones_X_processed if z.is_buy_zone and not z.invalidated]
                opposing = min(candidates, key=lambda z: abs(z.proximal - cs_X.cmp), default=None)
                opp_d = opposing.distal if opposing else None
                opp_p = opposing.proximal if opposing else None
                
                # Reset flag for re-evaluation
                zone.removes_structure = False
                zone.removes_structure_type = None
                
                achieved = self.qualifier.compute_structure_removal(
                    cs_X, zone, opp_d, opp_p
                )
                
                if achieved:
                    zone.removes_structure_type = (
                        f"CONSECUTIVE_COMBINED ({partner.zone_id}: "
                        f"{zone.removes_structure_type})"
                    )
                    # Also grant partner the same removal
                    partner.removes_structure = True
                    partner.removes_structure_type = (
                        f"CONSECUTIVE_COMBINED ({zone.zone_id}: "
                        f"{zone.removes_structure_type})"
                    )
                    
                    # Re-run gates for both zones
                    for z in [zone, partner]:
                        if z.state == ZoneState.RED and z.block_reason == "G8_STRUCTURE_NOT_REMOVED":
                            nt = z.nesting_tier
                            zs = z.zone_v38_score
                            oc = z.obstruction_clear
                            bz = getattr(z, 'blocking_zone', None)
                            rq = trend_context.quadrant_E
                            
                            passed, reason = self.gate_checker.check_gates_pre_rr(
                                z, trend_context, TF.X,
                                cmp=cs_X.cmp,
                                nesting_tier=nt,
                                obstruction_clear=oc,
                                obstruction_zone=bz,
                                quadrant=rq,
                                zone_v38_score=zs,
                                cmp_inside_htf_sz=cmp_inside_htf_sz,
                                cmp_inside_htf_bz=cmp_inside_htf_bz
                            )
                            if passed:
                                z.state = ZoneState.GREEN
                                z.block_reason = None
                            else:
                                z.block_reason = reason
                else:
                    # Restore original departure index
                    zone.departure_idx = orig_dep_idx
            
            phase2_processed.add(zone.zone_id)
            phase2_processed.add(partner.zone_id)
        
        # Validate DBR/RBD if required
        dbr_results = []
        rbd_results = []
        
        if trend_context.dbr_required:
            for zone in zones_X_processed:
                if zone.is_buy_zone and zone.state == ZoneState.GREEN:
                    result = self.validate_reversal_pattern(
                        cs_X, zone, PatternType.DBR, htf_bz_below, trend_context.quadrant_X
                    )
                    dbr_results.append(result)
                    zone.associated_pattern = PatternType.DBR
                    zone.pattern_validated = result.is_valid
                    # BUG-02 FIX: Enforce RED when required pattern fails
                    if not result.is_valid:
                        zone.state = ZoneState.RED
                        zone.block_reason = "PATTERN_NOT_VALIDATED (DBR required but failed)"
        
        if trend_context.rbd_required:
            for zone in zones_X_processed:
                if zone.is_sell_zone and zone.state == ZoneState.GREEN:
                    result = self.validate_reversal_pattern(
                        cs_X, zone, PatternType.RBD, htf_sz_overhead, trend_context.quadrant_X
                    )
                    rbd_results.append(result)
                    zone.associated_pattern = PatternType.RBD
                    zone.pattern_validated = result.is_valid
                    # BUG-02 FIX: Enforce RED when required pattern fails
                    if not result.is_valid:
                        zone.state = ZoneState.RED
                        zone.block_reason = "PATTERN_NOT_VALIDATED (RBD required but failed)"
        
        # =====================================================================
        # STEP 19: Setup Selection — 9-Dimension Weighted Score + G9 Cascade
        # E/S/T computed in loop (for RR scoring). Weights from Config.ws_*:
        #   20% trend + 18% base_quality + 16% freshness + 15% RR
        #   + 12% departure + 10% confluence + 4% EMA + 3% age + 2% proximity
        # Hard Gates: G1→G2→G5→G6→G7→G3→G4→G8→G10 (pre-RR, in loop)
        # G9 (RR >= 2.1) checked on top-ranked zone; cascades if fail.
        # G6 may have adjusted target to obstruction boundary.
        # Output: ONE SetupPayload per direction, or None.
        # REF: Methodology v3.8.2 Sec 9.3, Annexure v1.2 Sec 4-5
        # =====================================================================
        cmp = cs_X.c[-1]  # Current Market Price = last close on Execute TF
        best_long, best_short, cascade_log = self.setup_extractor.extract(
            zones_X=zones_X_processed,
            trend_context=trend_context,
            cmp=cmp,
            atr_X=atr_X_val,
            ema_20=ema_20_X_val
        )
        
        return {
            'symbol': symbol,
            'trend_context': trend_context,
            'zones_E': zones_E_filtered,
            'zones_A': zones_A_filtered,
            'zones_X': zones_X_processed,
            'excluded_zone_ids': excluded,
            'dbr_results': dbr_results,
            'rbd_results': rbd_results,
            'atr_E': atr_E_val,
            'atr_A': atr_A_val,
            'atr_X': atr_X_val,
            'htf_sz_overhead': htf_sz_overhead,
            'htf_bz_below': htf_bz_below,
            # v3.4 additions
            'three_way_resolution': three_way_resolution,
            'zones_E_unfiltered_count': len(zones_E),
            'zones_A_unfiltered_count': len(zones_A),
            'zones_X_unfiltered_count': len(zones_X),
            # v3.8 additions
            'cmp_inside_htf_sz': cmp_inside_htf_sz,
            'cmp_inside_htf_bz': cmp_inside_htf_bz,
            'adjusted_bias': adjusted_bias,
            # v3.8 FIX: Gap zone tracking (BUG-1 resolved)
            'gap_zones_E_count': len(gap_zones_E),
            'gap_zones_A_count': len(gap_zones_A),
            'gap_zones_X_count': len(gap_zones_X),
            'vol_regime_E': vol_E,
            'vol_regime_A': vol_A,
            'vol_regime_X': vol_X,
            # v3.8.2 Step 19: Setup Selection + E/S/T + G4 (RESTRUCTURED)
            'best_setup_long': best_long,       # SetupPayload or None
            'best_setup_short': best_short,      # SetupPayload or None
            'setup_cascade_log': cascade_log,    # List[dict] — cascade trace
        }


# ==============================================================================
# MAIN / TEST
# ==============================================================================

if __name__ == "__main__":
    # Test with synthetic data
    print("=" * 80)
    print("SD ENGINE v3.8.2 - PRODUCTION GRADE WITH 10 HARD GATES + STEP 19")
    print("=" * 80)
    
    # Create synthetic OHLC data
    import random
    random.seed(42)
    
    def generate_ohlc(n: int, base: float = 100.0) -> CandleSeries:
        o, h, l, c = [base], [base + 1], [base - 1], [base]
        for i in range(1, n):
            change = random.uniform(-2, 2)
            new_o = c[-1]
            new_c = new_o + change
            new_h = max(new_o, new_c) + random.uniform(0, 1)
            new_l = min(new_o, new_c) - random.uniform(0, 1)
            o.append(new_o)
            h.append(new_h)
            l.append(new_l)
            c.append(new_c)
        return CandleSeries(o=o, h=h, l=l, c=c)
    
    cs_E = generate_ohlc(100, 100)
    cs_A = generate_ohlc(100, 100)
    cs_X = generate_ohlc(100, 100)
    
    # Run pipeline
    pipeline = SDEnginePipeline()
    result = pipeline.run("TEST", cs_E, cs_A, cs_X)
    
    # Print results
    ctx = result['trend_context']
    print(f"\n=== TREND CONTEXT ===")
    print(f"Evaluate:  {ctx.regime_E} (Quadrant: {ctx.quadrant_E})")
    print(f"Analyze:   {ctx.regime_A} (Quadrant: {ctx.quadrant_A})")
    print(f"Execute:   {ctx.regime_X} (Quadrant: {ctx.quadrant_X})")
    print(f"\nBias: {ctx.bias}")
    print(f"Allow Long:  {ctx.allow_long}")
    print(f"Allow Short: {ctx.allow_short}")
    print(f"\n=== TRADE TYPE CLASSIFICATION (v4.4.1 Section 9) ===")
    print(f"Trade Type Long:  {ctx.trade_type_long}")
    print(f"Trade Type Short: {ctx.trade_type_short}")
    print(f"DBR Required: {ctx.dbr_required}")
    print(f"RBD Required: {ctx.rbd_required}")
    print(f"\n=== HTF VETO (v4.4.1 Section 6.2) ===")
    print(f"HTF Veto Longs:  {ctx.htf_veto_longs}")
    print(f"HTF Veto Shorts: {ctx.htf_veto_shorts}")
    print(f"Veto Reason: {ctx.htf_veto_reason}")
    
    print(f"\n=== v3.4: SLIDING WINDOW (v4.4.1 Section 13.1) ===")
    print(f"Zones E (unfiltered → filtered): {result['zones_E_unfiltered_count']} → {len(result['zones_E'])}")
    print(f"Zones A (unfiltered → filtered): {result['zones_A_unfiltered_count']} → {len(result['zones_A'])}")
    print(f"Zones X (unfiltered → filtered): {result['zones_X_unfiltered_count']} → {len(result['zones_X'])}")
    
    print(f"\n=== v3.8 FIX: GAP ZONE INTEGRATION (BUG-1 RESOLVED + D1-D10) ===")
    print(f"Gap zones E: {result['gap_zones_E_count']} (vol regime: {result['vol_regime_E']})")
    print(f"Gap zones A: {result['gap_zones_A_count']} (vol regime: {result['vol_regime_A']})")
    print(f"Gap zones X: {result['gap_zones_X_count']} (vol regime: {result['vol_regime_X']})")
    gap_zones = [z for z in result['zones_X'] if z.ztype in ('GDZ', 'GSZ')]
    amber_gaps = [z for z in gap_zones if z.state == 'AMBER']
    print(f"X gap zones AMBER (awaiting acceptance): {len(amber_gaps)}")
    for gz in gap_zones:
        print(f"  {gz.zone_id}: composite={gz.gap_composite_score}, structural={gz.gap_is_structural}, "
              f"breakaway={gz.gap_is_breakaway}, fill={gz.gap_fill_pct:.0%}, "
              f"struct_type={gz.removes_structure_type}")
    
    print(f"\n=== v3.4: THREE-WAY CONFLICT (v4.4.1 Section 15.1) ===")
    twr = result['three_way_resolution']
    print(f"Resolved: {twr.get('resolved', False)}")
    if twr.get('resolved'):
        print(f"Resolution: {twr.get('resolution_reason', 'N/A')}")
    
    print(f"\n=== ZONES ===")
    print(f"Execute TF zones: {len(result['zones_X'])}")
    for z in result['zones_X']:
        print(f"  {z.zone_id}: State={z.state}, Score={z.final_score}, Priority={z.quality_priority}, Age={z.age_class}, block={z.block_reason}")
        # Nesting diagnostic for TIER_4 zones
        if z.nesting_tier == ZoneNestingTier.TIER_4 and z.nesting_debug:
            nd = z.nesting_debug
            print(f"    NESTING_DEBUG: {nd.get('reason', 'unknown')}")
            print(f"      E zones: {nd.get('e_zones_checked',0)} checked, "
                  f"{nd.get('e_same_dir',0)} same-dir, "
                  f"best_overlap={nd.get('best_e_overlap',0):.0%}, "
                  f"best_any_dir={nd.get('best_e_overlap_any_dir',0):.0%}")
            print(f"      A zones: {nd.get('a_zones_checked',0)} checked, "
                  f"{nd.get('a_same_dir',0)} same-dir, "
                  f"best_overlap={nd.get('best_a_overlap',0):.0%}, "
                  f"best_any_dir={nd.get('best_a_overlap_any_dir',0):.0%}")
    
    if result['dbr_results']:
        print(f"\n=== DBR VALIDATION (v4.4.1 Section 10) ===")
        for dbr in result['dbr_results']:
            print(f"  Valid: {dbr.is_valid}")
            if dbr.validation_failures:
                print(f"  Failures: {dbr.validation_failures}")
    
    if result['rbd_results']:
        print(f"\n=== RBD VALIDATION (v4.4.1 Section 10) ===")
        for rbd in result['rbd_results']:
            print(f"  Valid: {rbd.is_valid}")
            if rbd.validation_failures:
                print(f"  Failures: {rbd.validation_failures}")
    
    print("\n" + "=" * 80)
    print("v3.8.2 Step 19: 9-DIMENSION WEIGHTED SETUP SELECTION + G9 CASCADE")
    print("  Gates: G1→G2→G5→G6→G7→G3→G4→G8→G10 (loop) → G9/RR (Step 19)")
    print("  Weights: 20% trend + 18% base + 16% fresh + 15% RR + 12% depart")
    print("           + 10% confluence + 4% EMA + 3% age + 2% proximity")
    print("=" * 80)
    best_long = result.get('best_setup_long')
    best_short = result.get('best_setup_short')
    cascade_log = result.get('setup_cascade_log', [])
    green_tried = len(set(e['zone_id'] for e in cascade_log))
    print(f"Zones tried (GREEN → scored): {green_tried}")
    print(f"G9 cascade attempts: {len(cascade_log)}")
    for entry in cascade_log:
        status = "✅ SELECTED" if entry['selected'] else f"❌ G9 FAIL ({entry.get('g9_reason', '')})"
        bd = entry.get('breakdown', {})
        print(f"  {entry['direction']} #{entry['rank']}: {entry['zone_id']} "
              f"(W={entry['weighted_score']:.1f}, RR={entry['rr']:.2f}) → {status}")
        if bd:
            print(f"    trend={bd.get('trend',0):.0f} base={bd.get('base_quality',0):.0f} "
                  f"fresh={bd.get('freshness',0):.0f} rr={bd.get('rr',0):.0f} "
                  f"depart={bd.get('departure',0):.0f} conf={bd.get('confluence',0):.0f} "
                  f"ema={bd.get('ema_confluence',0):.0f} age={bd.get('age',0):.0f} "
                  f"prox={bd.get('proximity',0):.0f}")
    if best_long:
        print(f"\n  BEST LONG: {best_long.zone_id}")
        print(f"    Entry={best_long.entry_price:.4f}  SL={best_long.stop_price:.4f}  "
              f"TGT={best_long.target_price:.4f}  RR={best_long.rr_ratio:.2f}")
        print(f"    {best_long.selection_reason}")
    else:
        print("\n  No LONG setup.")
    if best_short:
        print(f"\n  BEST SHORT: {best_short.zone_id}")
        print(f"    Entry={best_short.entry_price:.4f}  SL={best_short.stop_price:.4f}  "
              f"TGT={best_short.target_price:.4f}  RR={best_short.rr_ratio:.2f}")
        print(f"    {best_short.selection_reason}")
    else:
        print("\n  No SHORT setup.")
    
    print("\n" + "=" * 80)
    print("v3.8.2 ENGINE COMPLETE — FINAL ARCHITECTURE")
    print("  Loop: Score + E/S/T (for RR) + Hard Gates G1→G2→G5→G6→G7→G3→G4→G8→G10")
    print("  Step 19: Weighted Score → Rank → G9 (RR) cascade → ONE setup output")
    print("=" * 80)
