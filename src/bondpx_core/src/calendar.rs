use crate::codes::{BDC, ErrorCode};
use crate::date::{civil_from_days, weekday_from_serial};
use crate::error::CoreError;

const MAX_STEPS: i32 = 366;

/// Holiday calendar and business-day conventions (T-403).
pub struct CalendarView<'a> {
    pub weekend_mask: u8,
    pub valid_until: Option<i32>,
    pub holidays: &'a [i32],
}

impl<'a> CalendarView<'a> {
    #[inline]
    pub fn is_beyond_horizon(&self, serial: i32) -> bool {
        matches!(self.valid_until, Some(vu) if serial > vu)
    }

    #[inline]
    pub fn is_business_day(&self, serial: i32) -> bool {
        let wd = weekday_from_serial(serial);
        if (self.weekend_mask & (1u8 << wd)) != 0 {
            return false;
        }
        if self.is_beyond_horizon(serial) {
            return true;
        }
        self.holidays.binary_search(&serial).is_err()
    }

    pub fn add_business_days(&self, serial: i32, n: i32) -> Result<i32, CoreError> {
        if n == 0 {
            return Ok(serial);
        }
        let step = if n > 0 { 1 } else { -1 };
        let mut remaining = n.abs();
        let mut cur = serial;
        while remaining > 0 {
            let mut streak = 0;
            loop {
                cur += step;
                if self.is_business_day(cur) {
                    break;
                }
                streak += 1;
                if streak > MAX_STEPS {
                    return Err(CoreError::new(
                        ErrorCode::EConvention,
                        "Calendar has > 366 consecutive non-business days",
                    ));
                }
            }
            remaining -= 1;
        }
        Ok(cur)
    }

    fn step_to_bday(&self, serial: i32, step: i32) -> Result<i32, CoreError> {
        let mut cur = serial;
        for _ in 0..=MAX_STEPS {
            if self.is_business_day(cur) {
                return Ok(cur);
            }
            cur += step;
        }
        Err(CoreError::new(
            ErrorCode::EConvention,
            "Exceeded 366 days searching for business day",
        ))
    }

    pub fn adjust(&self, serial: i32, bdc: BDC) -> Result<i32, CoreError> {
        if bdc == BDC::Unadjusted || self.is_business_day(serial) {
            return Ok(serial);
        }
        match bdc {
            BDC::Unadjusted => Ok(serial),
            BDC::Following => self.step_to_bday(serial, 1),
            BDC::Preceding => self.step_to_bday(serial, -1),
            BDC::ModifiedFollowing => {
                let (_, orig_m, _) = civil_from_days(serial);
                let fwd = self.step_to_bday(serial, 1)?;
                let (_, fwd_m, _) = civil_from_days(fwd);
                if fwd_m != orig_m {
                    self.step_to_bday(serial, -1)
                } else {
                    Ok(fwd)
                }
            }
            BDC::ModifiedPreceding => {
                let (_, orig_m, _) = civil_from_days(serial);
                let bwd = self.step_to_bday(serial, -1)?;
                let (_, bwd_m, _) = civil_from_days(bwd);
                if bwd_m != orig_m {
                    self.step_to_bday(serial, 1)
                } else {
                    Ok(bwd)
                }
            }
        }
    }
}
