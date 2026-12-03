// GENERATED - do not edit. Run `uv run python scripts/gen_codes.py` to regenerate.

#[repr(i32)]
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum DayCount {
    Thirty360Us = 0,
    ThirtyE360 = 1,
    ThirtyE360Isda = 2,
    Act360 = 3,
    Act365f = 4,
    ActActIsda = 5,
    ActActIcma = 6,
    Act365In = 7,
}

impl DayCount {
    pub fn from_i32(v: i32) -> Option<Self> {
        match v {
            0 => Some(Self::Thirty360Us),
            1 => Some(Self::ThirtyE360),
            2 => Some(Self::ThirtyE360Isda),
            3 => Some(Self::Act360),
            4 => Some(Self::Act365f),
            5 => Some(Self::ActActIsda),
            6 => Some(Self::ActActIcma),
            7 => Some(Self::Act365In),
            _ => None,
        }
    }
}

#[repr(i32)]
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum BDC {
    Unadjusted = 0,
    Following = 1,
    ModifiedFollowing = 2,
    Preceding = 3,
    ModifiedPreceding = 4,
}

impl BDC {
    pub fn from_i32(v: i32) -> Option<Self> {
        match v {
            0 => Some(Self::Unadjusted),
            1 => Some(Self::Following),
            2 => Some(Self::ModifiedFollowing),
            3 => Some(Self::Preceding),
            4 => Some(Self::ModifiedPreceding),
            _ => None,
        }
    }
}

#[repr(i32)]
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum StubType {
    ShortFirst = 0,
    LongFirst = 1,
    ShortLast = 2,
    LongLast = 3,
}

impl StubType {
    pub fn from_i32(v: i32) -> Option<Self> {
        match v {
            0 => Some(Self::ShortFirst),
            1 => Some(Self::LongFirst),
            2 => Some(Self::ShortLast),
            3 => Some(Self::LongLast),
            _ => None,
        }
    }
}

#[repr(i32)]
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum YieldConvention {
    Street = 0,
    YfCompound = 1,
}

impl YieldConvention {
    pub fn from_i32(v: i32) -> Option<Self> {
        match v {
            0 => Some(Self::Street),
            1 => Some(Self::YfCompound),
            _ => None,
        }
    }
}

#[repr(i32)]
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum QuoteKind {
    CleanPrice = 0,
    DirtyPrice = 1,
    Yield = 2,
    ZSpread = 3,
}

impl QuoteKind {
    pub fn from_i32(v: i32) -> Option<Self> {
        match v {
            0 => Some(Self::CleanPrice),
            1 => Some(Self::DirtyPrice),
            2 => Some(Self::Yield),
            3 => Some(Self::ZSpread),
            _ => None,
        }
    }
}

#[repr(i32)]
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ResultStatus {
    Ok = 0,
    Error = 1,
}

impl ResultStatus {
    pub fn from_i32(v: i32) -> Option<Self> {
        match v {
            0 => Some(Self::Ok),
            1 => Some(Self::Error),
            _ => None,
        }
    }
}

#[repr(i32)]
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ErrorCode {
    ENone = 0,
    EValidation = 1,
    EConvention = 2,
    ESchedule = 3,
    ESolverNoConvergence = 4,
    EMarketMissingQuote = 5,
    EMarketCurve = 6,
    ESettledAfterMaturity = 7,
    ETimeout = 8,
    EInternal = 9,
}

impl ErrorCode {
    pub fn from_i32(v: i32) -> Option<Self> {
        match v {
            0 => Some(Self::ENone),
            1 => Some(Self::EValidation),
            2 => Some(Self::EConvention),
            3 => Some(Self::ESchedule),
            4 => Some(Self::ESolverNoConvergence),
            5 => Some(Self::EMarketMissingQuote),
            6 => Some(Self::EMarketCurve),
            7 => Some(Self::ESettledAfterMaturity),
            8 => Some(Self::ETimeout),
            9 => Some(Self::EInternal),
            _ => None,
        }
    }
}

#[repr(i32)]
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum WarningBit {
    WCalendarHorizon = 0,
    WNoParCurve = 1,
    WUnknownQuoteBond = 2,
    WBackendFallback = 3,
}

impl WarningBit {
    pub fn from_i32(v: i32) -> Option<Self> {
        match v {
            0 => Some(Self::WCalendarHorizon),
            1 => Some(Self::WNoParCurve),
            2 => Some(Self::WUnknownQuoteBond),
            3 => Some(Self::WBackendFallback),
            _ => None,
        }
    }
}
