use crate::codes::{DayCount, ErrorCode};
use crate::date::{add_months, civil_from_days, days_from_civil, days_in_month, is_leap};
use crate::error::CoreError;

fn thirty_360_days(d1: i32, d2: i32, dc: DayCount, is_maturity: bool) -> i32 {
    let (y1, m1, mut day1) = civil_from_days(d1);
    let (y2, m2, mut day2) = civil_from_days(d2);

    match dc {
        DayCount::Thirty360Us => {
            if day1 == 31 {
                day1 = 30;
            }
            if day2 == 31 && day1 >= 30 {
                day2 = 30;
            }
        }
        DayCount::ThirtyE360 => {
            if day1 == 31 {
                day1 = 30;
            }
            if day2 == 31 {
                day2 = 30;
            }
        }
        DayCount::ThirtyE360Isda => {
            if day1 == days_in_month(y1, m1) {
                day1 = 30;
            }
            if day2 == days_in_month(y2, m2) && !(is_maturity && m2 == 2) {
                day2 = 30;
            }
        }
        _ => {}
    }

    360 * (y2 - y1) + 30 * (m2 as i32 - m1 as i32) + (day2 as i32 - day1 as i32)
}

fn contains_feb29(d1: i32, d2: i32) -> bool {
    let (y1, _, _) = civil_from_days(d1);
    let (y2, _, _) = civil_from_days(d2);
    for yr in y1..=y2 {
        if is_leap(yr) {
            let feb29 = days_from_civil(yr, 2, 29);
            if d1 < feb29 && feb29 <= d2 {
                return true;
            }
        }
    }
    false
}

fn act_act_isda(d1: i32, d2: i32) -> f64 {
    let (y1, _, _) = civil_from_days(d1);
    let (y2, _, _) = civil_from_days(d2);
    let mut total = 0.0;
    for yr in y1..=y2 {
        let seg_start = d1.max(days_from_civil(yr, 1, 1));
        let seg_end = d2.min(days_from_civil(yr + 1, 1, 1));
        let days = seg_end - seg_start;
        if days > 0 {
            let denom = if is_leap(yr) { 366.0 } else { 365.0 };
            total += (days as f64) / denom;
        }
    }
    total
}

fn act_act_icma(
    d1: i32,
    d2: i32,
    ref_start: Option<i32>,
    ref_end: Option<i32>,
    freq: Option<i32>,
) -> Result<f64, CoreError> {
    let (rs, re, f) = match (ref_start, ref_end, freq) {
        (Some(rs), Some(re), Some(f)) if f > 0 => (rs, re, f),
        _ => {
            return Err(CoreError::new(
                ErrorCode::EConvention,
                "ACT_ACT_ICMA requires ref_start, ref_end, and freq > 0",
            ))
        }
    };
    let ref_len = re - rs;
    if ref_len <= 0 {
        return Err(CoreError::new(
            ErrorCode::EConvention,
            "ACT_ACT_ICMA requires ref_end > ref_start",
        ));
    }
    if d1 >= rs && d2 <= re {
        return Ok(((d2 - d1) as f64) / ((f as f64) * (ref_len as f64)));
    }
    let months = 12 / f;
    let mut total = 0.0;
    if d1 < rs {
        let mut cur_end = re;
        while cur_end > d1 {
            let cur_start = add_months(cur_end, -months, false);
            let ov_start = d1.max(cur_start);
            let ov_end = d2.min(cur_end);
            if ov_end > ov_start {
                let sub_len = cur_end - cur_start;
                total += ((ov_end - ov_start) as f64) / ((f as f64) * (sub_len as f64));
            }
            cur_end = cur_start;
        }
    } else {
        let mut cur_start = rs;
        while cur_start < d2 {
            let cur_end = add_months(cur_start, months, false);
            let ov_start = d1.max(cur_start);
            let ov_end = d2.min(cur_end);
            if ov_end > ov_start {
                let sub_len = cur_end - cur_start;
                total += ((ov_end - ov_start) as f64) / ((f as f64) * (sub_len as f64));
            }
            cur_start = cur_end;
        }
    }
    Ok(total)
}

/// Year fraction between serial dates `d1` and `d2` (T-404).
pub fn year_fraction(
    d1: i32,
    d2: i32,
    dc: DayCount,
    ref_start: Option<i32>,
    ref_end: Option<i32>,
    freq: Option<i32>,
    is_maturity: bool,
) -> Result<f64, CoreError> {
    if d2 < d1 {
        return Err(CoreError::new(ErrorCode::EConvention, "d2 must be >= d1"));
    }
    if d1 == d2 {
        return Ok(0.0);
    }
    match dc {
        DayCount::Thirty360Us | DayCount::ThirtyE360 | DayCount::ThirtyE360Isda => {
            Ok((thirty_360_days(d1, d2, dc, is_maturity) as f64) / 360.0)
        }
        DayCount::Act360 => Ok(((d2 - d1) as f64) / 360.0),
        DayCount::Act365f => Ok(((d2 - d1) as f64) / 365.0),
        DayCount::ActActIsda => Ok(act_act_isda(d1, d2)),
        DayCount::ActActIcma => act_act_icma(d1, d2, ref_start, ref_end, freq),
        DayCount::Act365In => {
            let denom = if contains_feb29(d1, d2) { 366.0 } else { 365.0 };
            Ok(((d2 - d1) as f64) / denom)
        }
    }
}
