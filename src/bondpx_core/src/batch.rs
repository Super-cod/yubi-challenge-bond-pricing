use std::panic::{catch_unwind, AssertUnwindSafe};

use rayon::prelude::*;

use crate::calendar::CalendarView;
use crate::codes::{BDC, DayCount, ErrorCode, QuoteKind, ResultStatus, StubType, WarningBit, YieldConvention};
use crate::error::CoreError;
use crate::pricer::price_and_derivatives;
use crate::risk::compute_risk_metrics;
use crate::schedule::generate_schedule;
use crate::cashflow::{build_cashflows, compute_accrued};
use crate::solver::solve_yield_from_dirty_price;

pub struct BatchInput<'a> {
    pub issue: &'a [i32],
    pub maturity: &'a [i32],
    pub first_cpn: &'a [i32],
    pub penult_cpn: &'a [i32],
    pub settle: &'a [i32],
    pub face: &'a [f64],
    pub coupon_rate: &'a [f64],
    pub freq: &'a [i32],
    pub day_count: &'a [i32],
    pub bdc: &'a [i32],
    pub maturity_bdc: &'a [i32],
    pub stub: &'a [i32],
    pub yield_conv: &'a [i32],
    pub yield_freq: &'a [i32],
    pub record_days: &'a [i32],
    pub eom: &'a [u8],
    pub last_period_simple: &'a [u8],
    pub calendar_idx: &'a [i32],
    pub cal_weekend_mask: &'a [u8],
    pub cal_valid_until: &'a [i32],
    pub cal_offsets: &'a [i32],
    pub cal_dates: &'a [i32],
    pub steps_offsets: &'a [i32],
    pub steps_dates: &'a [i32],
    pub steps_rates: &'a [f64],
    pub amort_offsets: &'a [i32],
    pub amort_dates: &'a [i32],
    pub amort_amounts: &'a [f64],
    pub quote_kind: &'a [i32],
    pub quote_value: &'a [f64],
}

#[derive(Debug, Clone)]
pub struct BondRowOut {
    pub status: i32,
    pub error_code: i32,
    pub error_message: String,
    pub warnings_mask: u32,
    pub settlement_date: i32,
    pub outstanding_notional: f64,
    pub clean_price: f64,
    pub dirty_price: f64,
    pub accrued_interest: f64,
    pub ytm: f64,
    pub macaulay_duration: f64,
    pub modified_duration: f64,
    pub convexity: f64,
    pub dv01: f64,
    pub yield_elasticity: f64,
    pub next_coupon_date: i32,
    pub prev_coupon_date: i32,
}

impl BondRowOut {
    fn error(code: ErrorCode, msg: String) -> Self {
        Self {
            status: ResultStatus::Error as i32,
            error_code: code as i32,
            error_message: msg,
            warnings_mask: 0,
            settlement_date: -1,
            outstanding_notional: f64::NAN,
            clean_price: f64::NAN,
            dirty_price: f64::NAN,
            accrued_interest: f64::NAN,
            ytm: f64::NAN,
            macaulay_duration: f64::NAN,
            modified_duration: f64::NAN,
            convexity: f64::NAN,
            dv01: f64::NAN,
            yield_elasticity: f64::NAN,
            next_coupon_date: -1,
            prev_coupon_date: -1,
        }
    }
}

fn price_one(inp: &BatchInput<'_>, i: usize) -> Result<BondRowOut, CoreError> {
    let dc = DayCount::from_i32(inp.day_count[i])
        .ok_or_else(|| CoreError::new(ErrorCode::EValidation, "Invalid day_count code"))?;
    let bdc = BDC::from_i32(inp.bdc[i])
        .ok_or_else(|| CoreError::new(ErrorCode::EValidation, "Invalid bdc code"))?;
    let mat_bdc = BDC::from_i32(inp.maturity_bdc[i])
        .ok_or_else(|| CoreError::new(ErrorCode::EValidation, "Invalid maturity_bdc code"))?;
    let stub = StubType::from_i32(inp.stub[i])
        .ok_or_else(|| CoreError::new(ErrorCode::EValidation, "Invalid stub code"))?;
    let yield_conv = YieldConvention::from_i32(inp.yield_conv[i])
        .ok_or_else(|| CoreError::new(ErrorCode::EValidation, "Invalid yield_conv code"))?;
    let q_kind = QuoteKind::from_i32(inp.quote_kind[i])
        .ok_or_else(|| CoreError::new(ErrorCode::EMarketMissingQuote, "Missing or invalid quote"))?;

    let cidx = inp.calendar_idx[i] as usize;
    let c0 = inp.cal_offsets[cidx] as usize;
    let c1 = inp.cal_offsets[cidx + 1] as usize;
    let vu = inp.cal_valid_until[cidx];
    let cal = CalendarView {
        weekend_mask: inp.cal_weekend_mask[cidx],
        valid_until: if vu >= 0 { Some(vu) } else { None },
        holidays: &inp.cal_dates[c0..c1],
    };

    let first_cpn = if inp.first_cpn[i] >= 0 { Some(inp.first_cpn[i]) } else { None };
    let penult_cpn = if inp.penult_cpn[i] >= 0 { Some(inp.penult_cpn[i]) } else { None };
    let freq = inp.freq[i];
    let periods = generate_schedule(
        inp.issue[i],
        inp.maturity[i],
        first_cpn,
        penult_cpn,
        freq,
        stub,
        inp.eom[i] != 0,
        bdc,
        mat_bdc,
        &cal,
    )?;

    let s0 = inp.steps_offsets[i] as usize;
    let s1 = inp.steps_offsets[i + 1] as usize;
    let a0 = inp.amort_offsets[i] as usize;
    let a1 = inp.amort_offsets[i + 1] as usize;
    let cfs = build_cashflows(
        inp.face[i],
        inp.coupon_rate[i],
        freq,
        dc,
        &inp.steps_dates[s0..s1],
        &inp.steps_rates[s0..s1],
        &inp.amort_dates[a0..a1],
        &inp.amort_amounts[a0..a1],
        &periods,
    )?;

    let settle = inp.settle[i];
    let acc = compute_accrued(
        inp.issue[i],
        inp.maturity[i],
        inp.face[i],
        freq,
        dc,
        inp.record_days[i],
        settle,
        &inp.amort_dates[a0..a1],
        &inp.amort_amounts[a0..a1],
        &cal,
        &periods,
        &cfs,
    )?;

    let mut warnings_mask = 0u32;
    if cal.is_beyond_horizon(inp.maturity[i]) {
        warnings_mask |= 1u32 << (WarningBit::WCalendarHorizon as u32);
    }

    let y_freq = inp.yield_freq[i];
    let lps = inp.last_period_simple[i] != 0;
    let q_val = inp.quote_value[i];
    let (clean, dirty, ytm) = match q_kind {
        QuoteKind::Yield => {
            let p = price_and_derivatives(freq, dc, yield_conv, y_freq, lps, &acc, &periods, &cfs, q_val)?;
            (p.clean_price, p.dirty_price, q_val)
        }
        QuoteKind::CleanPrice => {
            let d = q_val + acc.accrued_per_100;
            let y = solve_yield_from_dirty_price(
                freq, dc, yield_conv, y_freq, lps, inp.coupon_rate[i], &acc, &periods, &cfs, d, 1e-12,
            )?;
            (q_val, d, y)
        }
        QuoteKind::DirtyPrice => {
            let c = q_val - acc.accrued_per_100;
            let y = solve_yield_from_dirty_price(
                freq, dc, yield_conv, y_freq, lps, inp.coupon_rate[i], &acc, &periods, &cfs, q_val, 1e-12,
            )?;
            (c, q_val, y)
        }
        QuoteKind::ZSpread => {
            // Curve pricing is not implemented in the Rust core; the Python facade routes
            // Z_SPREAD rows to the Python curve engine. Never price them off a made-up curve.
            return Err(CoreError::new(
                ErrorCode::EMarketCurve,
                "Z_SPREAD quotes require the curve engine (not available in the Rust core)",
            ));
        }
    };

    let pd = price_and_derivatives(freq, dc, yield_conv, y_freq, lps, &acc, &periods, &cfs, ytm)?;
    let risk = compute_risk_metrics(&pd, ytm, acc.outstanding_notional);

    Ok(BondRowOut {
        status: ResultStatus::Ok as i32,
        error_code: ErrorCode::ENone as i32,
        error_message: String::new(),
        warnings_mask,
        settlement_date: acc.settlement_date,
        outstanding_notional: acc.outstanding_notional,
        clean_price: clean,
        dirty_price: dirty,
        accrued_interest: acc.accrued_per_100,
        ytm,
        macaulay_duration: risk.macaulay_duration,
        modified_duration: risk.modified_duration,
        convexity: risk.convexity,
        dv01: risk.dv01,
        yield_elasticity: risk.yield_elasticity,
        next_coupon_date: acc.next_coupon_date,
        prev_coupon_date: acc.prev_coupon_date,
    })
}

/// Price a batch of bonds in parallel using Rayon, preserving input order (T-411).
pub fn price_batch_parallel(inp: &BatchInput<'_>) -> Vec<BondRowOut> {
    let n = inp.issue.len();
    (0..n)
        .into_par_iter()
        .map(|i| {
            match catch_unwind(AssertUnwindSafe(|| price_one(inp, i))) {
                Ok(Ok(row)) => row,
                Ok(Err(e)) => BondRowOut::error(e.code, e.message),
                Err(_) => BondRowOut::error(ErrorCode::EInternal, "Rust core panic".to_string()),
            }
        })
        .collect()
}
