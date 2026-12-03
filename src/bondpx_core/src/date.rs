/// Proleptic Gregorian date arithmetic using Howard Hinnant's civil-from-days (T-402).
/// Epoch: 1970-01-01 = serial 0.
#[inline]
pub fn is_leap(year: i32) -> bool {
    year % 4 == 0 && (year % 100 != 0 || year % 400 == 0)
}

#[inline]
pub fn days_in_month(year: i32, month: u32) -> u32 {
    match month {
        1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
        4 | 6 | 9 | 11 => 30,
        2 => {
            if is_leap(year) {
                29
            } else {
                28
            }
        }
        _ => 0,
    }
}

#[inline]
pub fn days_from_civil(y: i32, m: u32, d: u32) -> i32 {
    let y = y - if m <= 2 { 1 } else { 0 };
    let era = if y >= 0 { y } else { y - 399 } / 400;
    let yoe = (y - era * 400) as u32;
    let m_adj = if m > 2 { m - 3 } else { m + 9 };
    let doy = (153 * m_adj + 2) / 5 + d - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    era * 146097 + doe as i32 - 719468
}

#[inline]
pub fn civil_from_days(z: i32) -> (i32, u32, u32) {
    let z = z + 719468;
    let era = if z >= 0 { z } else { z - 146096 } / 146097;
    let doe = (z - era * 146097) as u32;
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    let y = yoe as i32 + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let y = y + if m <= 2 { 1 } else { 0 };
    (y, m, d)
}

#[inline]
pub fn weekday_from_serial(serial: i32) -> u8 {
    ((serial + 3).rem_euclid(7)) as u8
}

#[inline]
pub fn is_month_end(serial: i32) -> bool {
    let (y, m, d) = civil_from_days(serial);
    d == days_in_month(y, m)
}

pub fn add_months(serial: i32, months: i32, eom: bool) -> i32 {
    let (y, m, d) = civil_from_days(serial);
    let total_months = y * 12 + (m as i32 - 1) + months;
    let new_year = total_months.div_euclid(12);
    let new_month = (total_months.rem_euclid(12) + 1) as u32;
    let max_day = days_in_month(new_year, new_month);
    let new_day = if eom && d == days_in_month(y, m) {
        max_day
    } else {
        d.min(max_day)
    };
    days_from_civil(new_year, new_month, new_day)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_epoch_and_roundtrip() {
        assert_eq!(days_from_civil(1970, 1, 1), 0);
        assert_eq!(civil_from_days(0), (1970, 1, 1));
        assert_eq!(add_months(days_from_civil(2024, 1, 31), 1, false), days_from_civil(2024, 2, 29));
        assert_eq!(add_months(days_from_civil(2023, 2, 28), 1, true), days_from_civil(2023, 3, 31));
    }
}
