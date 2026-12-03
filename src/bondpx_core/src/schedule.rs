use crate::calendar::CalendarView;
use crate::codes::{BDC, ErrorCode, StubType};
use crate::date::add_months;
use crate::error::CoreError;

const MAX_PERIODS: usize = 1200;

type RawPeriod = (i32, i32, i32, i32, bool);

#[derive(Debug, Clone, Copy)]
pub struct Period {
    pub acc_start: i32,
    pub acc_end: i32,
    pub pay_date: i32,
    pub ref_start: i32,
    pub ref_end: i32,
    pub is_stub: bool,
}

fn generate_backward(
    issue: i32,
    maturity: i32,
    months: i32,
    eom: bool,
    long_first: bool,
    first_cpn: Option<i32>,
    penult_cpn: Option<i32>,
) -> Result<Vec<RawPeriod>, CoreError> {
    let mut dates: Vec<i32> = if let Some(pc) = penult_cpn {
        vec![maturity, pc]
    } else {
        vec![maturity]
    };
    let anchor = penult_cpn.unwrap_or(maturity);
    let limit = first_cpn.unwrap_or(issue);
    let mut k = 1;
    loop {
        let prev = add_months(anchor, -k * months, eom);
        if prev < limit {
            break;
        }
        dates.push(prev);
        if prev == limit {
            break;
        }
        k += 1;
        if dates.len() > MAX_PERIODS {
            return Err(CoreError::new(
                ErrorCode::ESchedule,
                "Schedule exceeded 1200 periods",
            ));
        }
    }
    if let Some(fc) = first_cpn {
        if fc < *dates.last().unwrap() {
            dates.push(fc);
        }
    }
    dates.reverse();

    let mut periods = Vec::with_capacity(dates.len());
    let first_b = dates[0];
    if first_b == issue {
        for i in 0..(dates.len() - 1) {
            let s = dates[i];
            let e = dates[i + 1];
            let is_last_stub = i == dates.len() - 2 && penult_cpn.is_some();
            periods.push((s, e, s, e, is_last_stub));
        }
        return Ok(periods);
    }

    if long_first && dates.len() >= 2 {
        let second_b = dates[1];
        let ref_s = add_months(second_b, -months, eom);
        periods.push((issue, second_b, ref_s, second_b, true));
        for i in 1..(dates.len() - 1) {
            let s = dates[i];
            let e = dates[i + 1];
            periods.push((s, e, s, e, false));
        }
    } else {
        let ref_s = add_months(first_b, -months, eom);
        periods.push((issue, first_b, ref_s, first_b, true));
        for i in 0..(dates.len() - 1) {
            let s = dates[i];
            let e = dates[i + 1];
            periods.push((s, e, s, e, false));
        }
    }
    Ok(periods)
}

fn generate_forward(
    issue: i32,
    maturity: i32,
    months: i32,
    eom: bool,
    long_last: bool,
    first_cpn: Option<i32>,
) -> Result<Vec<RawPeriod>, CoreError> {
    let mut dates: Vec<i32> = if let Some(fc) = first_cpn {
        vec![issue, fc]
    } else {
        vec![issue]
    };
    let anchor = first_cpn.unwrap_or(issue);
    let mut k = 1;
    loop {
        let nxt = add_months(anchor, k * months, eom);
        if nxt >= maturity {
            break;
        }
        dates.push(nxt);
        k += 1;
        if dates.len() > MAX_PERIODS {
            return Err(CoreError::new(
                ErrorCode::ESchedule,
                "Schedule exceeded 1200 periods",
            ));
        }
    }

    let last_b = *dates.last().unwrap();
    if last_b == maturity {
        return Ok((0..(dates.len() - 1))
            .map(|i| (dates[i], dates[i + 1], dates[i], dates[i + 1], false))
            .collect());
    }

    let mut periods = Vec::with_capacity(dates.len());
    if long_last && dates.len() >= 2 {
        for i in 0..(dates.len() - 2) {
            let s = dates[i];
            let e = dates[i + 1];
            periods.push((s, e, s, e, false));
        }
        let prev_b = dates[dates.len() - 2];
        let ref_e = add_months(prev_b, months, eom);
        periods.push((prev_b, maturity, prev_b, ref_e, true));
    } else {
        for i in 0..(dates.len() - 1) {
            let s = dates[i];
            let e = dates[i + 1];
            let is_first_stub = i == 0 && first_cpn.is_some();
            periods.push((s, e, s, e, is_first_stub));
        }
        let ref_e = add_months(last_b, months, eom);
        periods.push((last_b, maturity, last_b, ref_e, true));
    }
    Ok(periods)
}

/// Generate coupon accrual and payment periods (T-405).
#[allow(clippy::too_many_arguments)]
pub fn generate_schedule(
    issue: i32,
    maturity: i32,
    first_cpn: Option<i32>,
    penult_cpn: Option<i32>,
    freq: i32,
    stub: StubType,
    eom: bool,
    bdc: BDC,
    maturity_bdc: BDC,
    cal: &CalendarView<'_>,
) -> Result<Vec<Period>, CoreError> {
    if freq == 0 {
        let pay = cal.adjust(maturity, maturity_bdc)?;
        return Ok(vec![Period {
            acc_start: issue,
            acc_end: maturity,
            pay_date: pay,
            ref_start: issue,
            ref_end: maturity,
            is_stub: false,
        }]);
    }
    let months = 12 / freq;
    let raw = match stub {
        StubType::ShortFirst | StubType::LongFirst => generate_backward(
            issue,
            maturity,
            months,
            eom,
            stub == StubType::LongFirst,
            first_cpn,
            penult_cpn,
        )?,
        StubType::ShortLast | StubType::LongLast => generate_forward(
            issue,
            maturity,
            months,
            eom,
            stub == StubType::LongLast,
            first_cpn,
        )?,
    };

    if raw.len() > MAX_PERIODS {
        return Err(CoreError::new(
            ErrorCode::ESchedule,
            "Schedule exceeded 1200 periods",
        ));
    }

    let n = raw.len();
    let mut out = Vec::with_capacity(n);
    for (idx, (acc_start, acc_end, ref_start, ref_end, is_stub)) in raw.into_iter().enumerate() {
        let pay_bdc = if idx == n - 1 { maturity_bdc } else { bdc };
        let pay_date = cal.adjust(acc_end, pay_bdc)?;
        out.push(Period {
            acc_start,
            acc_end,
            pay_date,
            ref_start,
            ref_end,
            is_stub,
        });
    }
    Ok(out)
}
