use crate::calendar::CalendarView;
use crate::codes::{DayCount, ErrorCode};
use crate::daycount::year_fraction;
use crate::error::CoreError;
use crate::schedule::Period;

#[derive(Debug, Clone, Copy)]
pub struct Cashflow {
    pub acc_start: i32,
    pub acc_end: i32,
    pub pay_date: i32,
    pub year_fraction: f64,
    pub coupon_rate: f64,
    pub notional_outstanding: f64,
    pub coupon_amount: f64,
    pub principal_amount: f64,
    pub total_amount: f64,
}

#[derive(Debug, Clone, Copy)]
pub struct AccruedInfo {
    pub settlement_date: i32,
    pub outstanding_notional: f64,
    pub accrued_per_100: f64,
    pub is_ex_coupon: bool,
    pub current_period_idx: usize,
    pub prev_coupon_date: i32, // -1 if none
    pub next_coupon_date: i32, // -1 if none
}

fn coupon_rate_at(base_rate: f64, step_dates: &[i32], step_rates: &[f64], acc_start: i32) -> f64 {
    let mut rate = base_rate;
    for (&sd, &sr) in step_dates.iter().zip(step_rates.iter()) {
        if sd <= acc_start {
            rate = sr;
        } else {
            break;
        }
    }
    rate
}

pub fn outstanding_notional_at(
    face: f64,
    amort_dates: &[i32],
    amort_amounts: &[f64],
    as_of: i32,
) -> f64 {
    let mut amortized = 0.0;
    for (&ad, &aa) in amort_dates.iter().zip(amort_amounts.iter()) {
        if ad <= as_of {
            amortized += aa;
        }
    }
    (face - amortized).max(0.0)
}

/// Build cashflows and compute accrued interest (T-406).
#[allow(clippy::too_many_arguments)]
pub fn build_cashflows(
    face: f64,
    base_coupon: f64,
    freq: i32,
    dc: DayCount,
    step_dates: &[i32],
    step_rates: &[f64],
    amort_dates: &[i32],
    amort_amounts: &[f64],
    periods: &[Period],
) -> Result<Vec<Cashflow>, CoreError> {
    let n = periods.len();
    let mut out = Vec::with_capacity(n);
    for (idx, p) in periods.iter().enumerate() {
        let is_last = idx == n - 1;
        let notional = outstanding_notional_at(face, amort_dates, amort_amounts, p.acc_start);
        let cpn_rate = if freq == 0 {
            0.0
        } else {
            coupon_rate_at(base_coupon, step_dates, step_rates, p.acc_start)
        };
        let (yf, cpn_amt) = if freq == 0 {
            (0.0, 0.0)
        } else {
            let y = year_fraction(
                p.acc_start,
                p.acc_end,
                dc,
                Some(p.ref_start),
                Some(p.ref_end),
                Some(freq),
                is_last,
            )?;
            (y, notional * cpn_rate * y)
        };
        let prin_amt = if !amort_dates.is_empty() {
            let mut s = 0.0;
            for (&ad, &aa) in amort_dates.iter().zip(amort_amounts.iter()) {
                if ad > p.acc_start && ad <= p.acc_end {
                    s += aa;
                }
            }
            s
        } else if is_last {
            face
        } else {
            0.0
        };
        out.push(Cashflow {
            acc_start: p.acc_start,
            acc_end: p.acc_end,
            pay_date: p.pay_date,
            year_fraction: yf,
            coupon_rate: cpn_rate,
            notional_outstanding: notional,
            coupon_amount: cpn_amt,
            principal_amount: prin_amt,
            total_amount: cpn_amt + prin_amt,
        });
    }
    Ok(out)
}

#[allow(clippy::too_many_arguments)]
pub fn compute_accrued(
    issue: i32,
    maturity: i32,
    freq: i32,
    dc: DayCount,
    record_days: i32,
    settlement_date: i32,
    cal: &CalendarView<'_>,
    periods: &[Period],
    cashflows: &[Cashflow],
) -> Result<AccruedInfo, CoreError> {
    if settlement_date >= maturity {
        return Err(CoreError::new(
            ErrorCode::ESettledAfterMaturity,
            "Settlement date is on or after maturity",
        ));
    }
    if settlement_date < issue {
        return Err(CoreError::new(
            ErrorCode::EValidation,
            "Settlement date is before issue date (pre-issue settlement unsupported)",
        ));
    }
    if periods.is_empty() || cashflows.len() != periods.len() {
        return Err(CoreError::new(ErrorCode::ESchedule, "Empty or inconsistent schedule"));
    }

    let mut cur_idx = periods.len() - 1;
    for (idx, p) in periods.iter().enumerate() {
        if p.acc_start <= settlement_date && settlement_date < p.acc_end {
            cur_idx = idx;
            break;
        }
    }
    let p = periods[cur_idx];
    let cf = cashflows[cur_idx];
    // Outstanding notional = the notional the current period accrues on: amortisation is paid
    // with the coupon at period end, so it stays outstanding until then (mirrors accrued.py).
    let out_notional = cf.notional_outstanding;
    if out_notional <= 0.0 {
        return Err(CoreError::new(
            ErrorCode::ESettledAfterMaturity,
            "Outstanding notional is 0 at settlement",
        ));
    }
    let prev_cpn = if cur_idx > 0 { p.acc_start } else { -1 };
    let next_cpn = p.pay_date;

    if freq == 0 {
        return Ok(AccruedInfo {
            settlement_date,
            outstanding_notional: out_notional,
            accrued_per_100: 0.0,
            is_ex_coupon: false,
            current_period_idx: cur_idx,
            prev_coupon_date: prev_cpn,
            next_coupon_date: next_cpn,
        });
    }

    let mut ex_coupon = false;
    if record_days > 0 {
        let ex_date = cal.add_business_days(p.pay_date, -record_days)?;
        if settlement_date >= ex_date {
            ex_coupon = true;
        }
    }

    let accrued_amt = if ex_coupon {
        let yf_rem = year_fraction(
            settlement_date,
            p.acc_end,
            dc,
            Some(p.ref_start),
            Some(p.ref_end),
            Some(freq),
            cur_idx == periods.len() - 1,
        )?;
        -out_notional * cf.coupon_rate * yf_rem
    } else {
        let yf_acc = year_fraction(
            p.acc_start,
            settlement_date,
            dc,
            Some(p.ref_start),
            Some(p.ref_end),
            Some(freq),
            false,
        )?;
        out_notional * cf.coupon_rate * yf_acc
    };

    Ok(AccruedInfo {
        settlement_date,
        outstanding_notional: out_notional,
        accrued_per_100: accrued_amt * (100.0 / out_notional),
        is_ex_coupon: ex_coupon,
        current_period_idx: cur_idx,
        prev_coupon_date: prev_cpn,
        next_coupon_date: next_cpn,
    })
}
