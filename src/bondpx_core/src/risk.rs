use crate::pricer::PriceWithDerivatives;

#[derive(Debug, Clone, Copy)]
pub struct RiskMetrics {
    pub macaulay_duration: f64,
    pub modified_duration: f64,
    pub convexity: f64,
    pub dv01: f64,
    pub yield_elasticity: f64,
}

/// Compute analytic risk measures from `PriceWithDerivatives` (T-409).
pub fn compute_risk_metrics(
    res: &PriceWithDerivatives,
    ytm: f64,
    outstanding_notional: f64,
) -> RiskMetrics {
    // Modified duration = -(dP/dy)/P. Valid for every discounting branch (periodic, YF-compound,
    // simple last period); `Mac / (1 + y/f)` is only correct for periodic compounding.
    let mac = res.macaulay_duration;
    let (mod_dur, conv) = if res.dirty_price > 0.0 {
        (-res.dp_dy / res.dirty_price, res.d2p_dy2 / res.dirty_price)
    } else {
        (0.0, 0.0)
    };
    let dv01 = -res.dp_dy * 0.0001 * (outstanding_notional / 100.0);
    let elasticity = -mod_dur * ytm;
    RiskMetrics {
        macaulay_duration: mac,
        modified_duration: mod_dur,
        convexity: conv,
        dv01,
        yield_elasticity: elasticity,
    }
}
