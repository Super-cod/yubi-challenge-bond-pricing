use crate::cashflow::{AccruedInfo, Cashflow};
use crate::codes::{DayCount, ErrorCode, YieldConvention};
use crate::error::CoreError;
use crate::pricer::price_and_derivatives;
use crate::schedule::Period;

fn brent_solve<F: Fn(f64) -> Result<f64, CoreError>>(
    f: F,
    mut a: f64,
    mut b: f64,
    tol: f64,
    max_iter: usize,
) -> Result<f64, CoreError> {
    let mut fa = f(a)?;
    let mut fb = f(b)?;
    if fa == 0.0 {
        return Ok(a);
    }
    if fb == 0.0 {
        return Ok(b);
    }
    if fa * fb > 0.0 {
        return Err(CoreError::new(
            ErrorCode::ESolverNoConvergence,
            "Brent bracket does not straddle zero",
        ));
    }

    let mut c = a;
    let mut fc = fa;
    let mut d = b - a;
    let mut e = d;

    for _ in 0..max_iter {
        if fb * fc > 0.0 {
            c = a;
            fc = fa;
            d = b - a;
            e = d;
        }
        if fc.abs() < fb.abs() {
            a = b;
            b = c;
            c = a;
            fa = fb;
            fb = fc;
            fc = fa;
        }

        let tol1 = 2.0 * f64::EPSILON * b.abs() + 0.5 * tol;
        let xm = 0.5 * (c - b);
        if xm.abs() <= tol1 || fb == 0.0 {
            return Ok(b);
        }

        if e.abs() >= tol1 && fa.abs() > fb.abs() {
            let s = fb / fa;
            // Exact comparison mirrors solver.py (`a == c`) so both backends take identical steps.
            #[allow(clippy::float_cmp)]
            let (mut p, mut q) = if a == c {
                (2.0 * xm * s, 1.0 - s)
            } else {
                let q_ = fa / fc;
                let r_ = fb / fc;
                (
                    s * (2.0 * xm * q_ * (q_ - r_) - (b - a) * (r_ - 1.0)),
                    (q_ - 1.0) * (r_ - 1.0) * (s - 1.0),
                )
            };
            if p > 0.0 {
                q = -q;
            }
            p = p.abs();
            let min1 = 3.0 * xm * q - (tol1 * q).abs();
            let min2 = (e * q).abs();
            if 2.0 * p < min1.min(min2) {
                e = d;
                d = p / q;
            } else {
                d = xm;
                e = d;
            }
        } else {
            d = xm;
            e = d;
        }

        a = b;
        fa = fb;
        b += if d.abs() > tol1 {
            d
        } else {
            tol1.copysign(xm)
        };
        fb = f(b)?;
    }
    Err(CoreError::new(
        ErrorCode::ESolverNoConvergence,
        "Brent solver exceeded maximum iterations",
    ))
}

/// Solve YTM from target dirty price using Newton-Raphson with Brent fallback (T-408).
#[allow(clippy::too_many_arguments)]
pub fn solve_yield_from_dirty_price(
    freq: i32,
    dc: DayCount,
    yield_conv: YieldConvention,
    yield_freq: i32,
    last_period_simple: bool,
    coupon_rate: f64,
    accrued: &AccruedInfo,
    periods: &[Period],
    cashflows: &[Cashflow],
    target_dirty_price: f64,
    tol: f64,
) -> Result<f64, CoreError> {
    if target_dirty_price <= 0.0 {
        return Err(CoreError::new(
            ErrorCode::ESolverNoConvergence,
            "Target dirty price must be > 0",
        ));
    }

    let f = yield_freq as f64;
    let lo = (-0.99 * f + 1e-6).max(-0.5);
    let hi = 5.0; // 500%: SYSTEM_ARCHITECTURE §3.8 bracket

    let mut y = if coupon_rate > 0.0 { coupon_rate } else { 0.07 };
    for _ in 0..50 {
        if y <= -f {
            break;
        }
        let res = price_and_derivatives(
            freq,
            dc,
            yield_conv,
            yield_freq,
            last_period_simple,
            accrued,
            periods,
            cashflows,
            y,
        )?;
        let diff = res.dirty_price - target_dirty_price;
        if diff.abs() <= tol {
            return Ok(y);
        }
        if res.dp_dy.abs() < 1e-18 {
            break;
        }
        let y_next = y - diff / res.dp_dy;
        if !y_next.is_finite() || y_next < lo || y_next > hi {
            break;
        }
        if (y_next - y).abs() <= tol {
            return Ok(y_next);
        }
        y = y_next;
    }

    brent_solve(
        |rate| {
            let r = price_and_derivatives(
                freq,
                dc,
                yield_conv,
                yield_freq,
                last_period_simple,
                accrued,
                periods,
                cashflows,
                rate,
            )?;
            Ok(r.dirty_price - target_dirty_price)
        },
        lo,
        hi,
        tol,
        100,
    )
}
