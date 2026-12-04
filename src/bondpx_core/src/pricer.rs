use crate::cashflow::{AccruedInfo, Cashflow};
use crate::codes::{DayCount, ErrorCode, YieldConvention};
use crate::date::add_months;
use crate::daycount::year_fraction;
use crate::error::CoreError;
use crate::schedule::Period;

#[derive(Debug, Clone, Copy)]
pub struct PriceWithDerivatives {
    pub dirty_price: f64,
    pub clean_price: f64,
    pub dp_dy: f64,
    pub d2p_dy2: f64,
    pub macaulay_duration: f64,
}

fn discount_exponents(
    freq: i32,
    dc: DayCount,
    yield_conv: YieldConvention,
    yield_freq: i32,
    accrued: &AccruedInfo,
    periods: &[Period],
    cashflows: &[Cashflow],
) -> Result<Vec<(f64, f64)>, CoreError> {
    let settle = accrued.settlement_date;
    let scale = 100.0 / accrued.outstanding_notional;
    let f = yield_freq as f64;
    let cur_idx = accrued.current_period_idx;
    let mut items = Vec::with_capacity(cashflows.len() - cur_idx);

    if yield_conv == YieldConvention::YfCompound || freq == 0 {
        for idx in cur_idx..cashflows.len() {
            let cf = cashflows[idx];
            let p = periods[idx];
            let amt = if idx == cur_idx && accrued.is_ex_coupon {
                cf.principal_amount
            } else {
                cf.total_amount
            };
            if cf.pay_date <= settle || amt == 0.0 {
                continue;
            }
            // A zero has no coupon periods: its schedule "reference period" is its whole life,
            // which ACT/ACT ICMA would count as one year. Use notional annual reference
            // periods ending at maturity instead (mirrors pricer.py).
            let (ref_start, ref_end, yf_freq) = if freq == 0 {
                (add_months(p.acc_end, -12, false), p.acc_end, 1)
            } else {
                (p.ref_start, p.ref_end, freq)
            };
            let t_years = year_fraction(
                settle,
                p.acc_end,
                dc,
                Some(ref_start),
                Some(ref_end),
                Some(yf_freq),
                idx == cashflows.len() - 1,
            )?;
            items.push((amt * scale, f * t_years));
        }
        return Ok(items);
    }

    // STREET: exponents counted in regular reference periods (mirrors pricer.py).
    let step_ratio = f / (freq as f64);
    let n = cashflows.len();
    let mut e = 0.0;
    for idx in cur_idx..n {
        let p = periods[idx];
        // Full coupon period = exactly 1; a stub counts relative to the reference period.
        e += if p.is_stub {
            periods_in_reference_units(freq, dc, &p, p.acc_start, p.acc_end, idx == n - 1)?
        } else {
            1.0
        };
        if idx == cur_idx && settle > p.acc_start {
            // Remaining = period - accrued (SIFMA DSC = E - A); see pricer.py.
            e -= periods_in_reference_units(freq, dc, &p, p.acc_start, settle, false)?;
        }
        let cf = cashflows[idx];
        let amt = if idx == cur_idx && accrued.is_ex_coupon {
            cf.principal_amount
        } else {
            cf.total_amount
        };
        if cf.pay_date <= settle || amt == 0.0 {
            continue;
        }
        items.push((amt * scale, e * step_ratio));
    }
    Ok(items)
}

/// Length of `[start, end]` in units of the period's regular reference period.
fn periods_in_reference_units(
    freq: i32,
    dc: DayCount,
    p: &Period,
    start: i32,
    end: i32,
    is_maturity: bool,
) -> Result<f64, CoreError> {
    // 30/360 family: reference period is 360/f days by definition (SIFMA E); see pricer.py.
    let yf_ref = match dc {
        DayCount::Thirty360Us | DayCount::ThirtyE360 | DayCount::ThirtyE360Isda => {
            1.0 / f64::from(freq)
        }
        _ => year_fraction(
            p.ref_start,
            p.ref_end,
            dc,
            Some(p.ref_start),
            Some(p.ref_end),
            Some(freq),
            false,
        )?,
    };
    if yf_ref <= 0.0 {
        return Ok(0.0);
    }
    let yf_part = year_fraction(
        start,
        end,
        dc,
        Some(p.ref_start),
        Some(p.ref_end),
        Some(freq),
        is_maturity,
    )?;
    Ok(yf_part / yf_ref)
}

/// Compute dirty/clean price, analytic derivatives, and Macaulay duration (T-407).
#[allow(clippy::too_many_arguments)]
pub fn price_and_derivatives(
    freq: i32,
    dc: DayCount,
    yield_conv: YieldConvention,
    yield_freq: i32,
    last_period_simple: bool,
    accrued: &AccruedInfo,
    periods: &[Period],
    cashflows: &[Cashflow],
    ytm: f64,
) -> Result<PriceWithDerivatives, CoreError> {
    let f = yield_freq as f64;
    let base = 1.0 + ytm / f;
    if base <= 0.0 {
        return Err(CoreError::new(
            ErrorCode::EValidation,
            "Yield gives non-positive compounding base",
        ));
    }

    let items = discount_exponents(freq, dc, yield_conv, yield_freq, accrued, periods, cashflows)?;
    if last_period_simple && items.len() == 1 {
        let (amt, m) = items[0];
        let t_years = m / f;
        let denom = 1.0 + ytm * t_years;
        if denom <= 0.0 {
            return Err(CoreError::new(
                ErrorCode::EValidation,
                "Yield gives non-positive simple discount denominator",
            ));
        }
        let dirty = amt / denom;
        let dp = -amt * t_years / (denom * denom);
        let d2p = 2.0 * amt * t_years * t_years / (denom * denom * denom);
        return Ok(PriceWithDerivatives {
            dirty_price: dirty,
            clean_price: dirty - accrued.accrued_per_100,
            dp_dy: dp,
            d2p_dy2: d2p,
            macaulay_duration: t_years,
        });
    }

    let mut dirty = 0.0;
    let mut dp = 0.0;
    let mut d2p = 0.0;
    let mut weighted_t = 0.0;
    let inv_base = 1.0 / base;
    let inv_f = 1.0 / f;
    let inv_f2 = inv_f * inv_f;

    for (amt, m) in items {
        let df = base.powf(-m);
        let pv = amt * df;
        dirty += pv;
        let t_yr = m * inv_f;
        weighted_t += t_yr * pv;
        dp += -pv * (m * inv_f) * inv_base;
        d2p += pv * (m * (m + 1.0) * inv_f2) * (inv_base * inv_base);
    }

    let mac = if dirty > 0.0 { weighted_t / dirty } else { 0.0 };
    Ok(PriceWithDerivatives {
        dirty_price: dirty,
        clean_price: dirty - accrued.accrued_per_100,
        dp_dy: dp,
        d2p_dy2: d2p,
        macaulay_duration: mac,
    })
}
