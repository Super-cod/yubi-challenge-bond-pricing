use numpy::{PyArray1, PyReadonlyArray1};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyDict;

use crate::batch::{price_batch_parallel, BatchInput};

fn check_len(name: &str, actual: usize, expected: usize) -> PyResult<()> {
    if actual != expected {
        return Err(PyValueError::new_err(format!(
            "Array '{name}' has length {actual}, expected {expected}"
        )));
    }
    Ok(())
}

fn check_csr(name: &str, offsets: &[i32], expected_rows: usize, data_len: usize) -> PyResult<()> {
    if offsets.len() != expected_rows + 1 {
        return Err(PyValueError::new_err(format!(
            "CSR offsets '{name}' has length {}, expected {}",
            offsets.len(),
            expected_rows + 1
        )));
    }
    if offsets[0] != 0 {
        return Err(PyValueError::new_err(format!(
            "CSR offsets '{name}' must start at 0, got {}",
            offsets[0]
        )));
    }
    for w in offsets.windows(2) {
        if w[1] < w[0] || w[1] < 0 {
            return Err(PyValueError::new_err(format!(
                "CSR offsets '{name}' must be non-decreasing and non-negative"
            )));
        }
    }
    let last = *offsets.last().unwrap_or(&0) as usize;
    if last != data_len {
        return Err(PyValueError::new_err(format!(
            "CSR offsets '{name}' ends at {last}, but data length is {data_len}"
        )));
    }
    Ok(())
}

/// Columnar batch pricing FFI entry point (T-412).
/// Validates all arrays and CSR offsets before releasing the GIL.
#[pyfunction]
pub fn price_batch<'py>(py: Python<'py>, cols: &Bound<'py, PyDict>) -> PyResult<Py<PyDict>> {
    macro_rules! get_arr {
        ($key:literal, $ty:ty) => {{
            let obj = cols
                .get_item($key)?
                .ok_or_else(|| PyValueError::new_err(concat!("Missing array '", $key, "'")))?;
            obj.extract::<PyReadonlyArray1<'py, $ty>>()?
        }};
    }

    let issue_a = get_arr!("issue", i32);
    let maturity_a = get_arr!("maturity", i32);
    let first_cpn_a = get_arr!("first_cpn", i32);
    let penult_cpn_a = get_arr!("penult_cpn", i32);
    let settle_a = get_arr!("settle", i32);
    let face_a = get_arr!("face", f64);
    let coupon_rate_a = get_arr!("coupon_rate", f64);
    let freq_a = get_arr!("freq", i32);
    let day_count_a = get_arr!("day_count", i32);
    let bdc_a = get_arr!("bdc", i32);
    let maturity_bdc_a = get_arr!("maturity_bdc", i32);
    let stub_a = get_arr!("stub", i32);
    let yield_conv_a = get_arr!("yield_conv", i32);
    let yield_freq_a = get_arr!("yield_freq", i32);
    let record_days_a = get_arr!("record_days", i32);
    let eom_a = get_arr!("eom", u8);
    let lps_a = get_arr!("last_period_simple", u8);
    let cal_idx_a = get_arr!("calendar_idx", i32);
    let cal_wmask_a = get_arr!("calendars_weekend_mask", u8);
    let cal_vu_a = get_arr!("calendars_valid_until", i32);
    let cal_off_a = get_arr!("calendars_offsets", i32);
    let cal_dates_a = get_arr!("calendars_dates", i32);
    let st_off_a = get_arr!("steps_offsets", i32);
    let st_dates_a = get_arr!("steps_dates", i32);
    let st_rates_a = get_arr!("steps_rates", f64);
    let am_off_a = get_arr!("amort_offsets", i32);
    let am_dates_a = get_arr!("amort_dates", i32);
    let am_amts_a = get_arr!("amort_amounts", f64);
    let q_kind_a = get_arr!("quote_kind", i32);
    let q_val_a = get_arr!("quote_value", f64);

    let issue = issue_a.as_slice().map_err(|_| PyValueError::new_err("'issue' not contiguous"))?;
    let n = issue.len();
    let maturity = maturity_a.as_slice().map_err(|_| PyValueError::new_err("'maturity' not contiguous"))?;
    let first_cpn = first_cpn_a.as_slice().map_err(|_| PyValueError::new_err("'first_cpn' not contiguous"))?;
    let penult_cpn = penult_cpn_a.as_slice().map_err(|_| PyValueError::new_err("'penult_cpn' not contiguous"))?;
    let settle = settle_a.as_slice().map_err(|_| PyValueError::new_err("'settle' not contiguous"))?;
    let face = face_a.as_slice().map_err(|_| PyValueError::new_err("'face' not contiguous"))?;
    let coupon_rate = coupon_rate_a.as_slice().map_err(|_| PyValueError::new_err("'coupon_rate' not contiguous"))?;
    let freq = freq_a.as_slice().map_err(|_| PyValueError::new_err("'freq' not contiguous"))?;
    let day_count = day_count_a.as_slice().map_err(|_| PyValueError::new_err("'day_count' not contiguous"))?;
    let bdc = bdc_a.as_slice().map_err(|_| PyValueError::new_err("'bdc' not contiguous"))?;
    let maturity_bdc = maturity_bdc_a.as_slice().map_err(|_| PyValueError::new_err("'maturity_bdc' not contiguous"))?;
    let stub = stub_a.as_slice().map_err(|_| PyValueError::new_err("'stub' not contiguous"))?;
    let yield_conv = yield_conv_a.as_slice().map_err(|_| PyValueError::new_err("'yield_conv' not contiguous"))?;
    let yield_freq = yield_freq_a.as_slice().map_err(|_| PyValueError::new_err("'yield_freq' not contiguous"))?;
    let record_days = record_days_a.as_slice().map_err(|_| PyValueError::new_err("'record_days' not contiguous"))?;
    let eom = eom_a.as_slice().map_err(|_| PyValueError::new_err("'eom' not contiguous"))?;
    let last_period_simple = lps_a.as_slice().map_err(|_| PyValueError::new_err("'last_period_simple' not contiguous"))?;
    let calendar_idx = cal_idx_a.as_slice().map_err(|_| PyValueError::new_err("'calendar_idx' not contiguous"))?;
    let cal_weekend_mask = cal_wmask_a.as_slice().map_err(|_| PyValueError::new_err("'calendars_weekend_mask' not contiguous"))?;
    let cal_valid_until = cal_vu_a.as_slice().map_err(|_| PyValueError::new_err("'calendars_valid_until' not contiguous"))?;
    let cal_offsets = cal_off_a.as_slice().map_err(|_| PyValueError::new_err("'calendars_offsets' not contiguous"))?;
    let cal_dates = cal_dates_a.as_slice().map_err(|_| PyValueError::new_err("'calendars_dates' not contiguous"))?;
    let steps_offsets = st_off_a.as_slice().map_err(|_| PyValueError::new_err("'steps_offsets' not contiguous"))?;
    let steps_dates = st_dates_a.as_slice().map_err(|_| PyValueError::new_err("'steps_dates' not contiguous"))?;
    let steps_rates = st_rates_a.as_slice().map_err(|_| PyValueError::new_err("'steps_rates' not contiguous"))?;
    let amort_offsets = am_off_a.as_slice().map_err(|_| PyValueError::new_err("'amort_offsets' not contiguous"))?;
    let amort_dates = am_dates_a.as_slice().map_err(|_| PyValueError::new_err("'amort_dates' not contiguous"))?;
    let amort_amounts = am_amts_a.as_slice().map_err(|_| PyValueError::new_err("'amort_amounts' not contiguous"))?;
    let quote_kind = q_kind_a.as_slice().map_err(|_| PyValueError::new_err("'quote_kind' not contiguous"))?;
    let quote_value = q_val_a.as_slice().map_err(|_| PyValueError::new_err("'quote_value' not contiguous"))?;

    check_len("maturity", maturity.len(), n)?;
    check_len("first_cpn", first_cpn.len(), n)?;
    check_len("penult_cpn", penult_cpn.len(), n)?;
    check_len("settle", settle.len(), n)?;
    check_len("face", face.len(), n)?;
    check_len("coupon_rate", coupon_rate.len(), n)?;
    check_len("freq", freq.len(), n)?;
    check_len("day_count", day_count.len(), n)?;
    check_len("bdc", bdc.len(), n)?;
    check_len("maturity_bdc", maturity_bdc.len(), n)?;
    check_len("stub", stub.len(), n)?;
    check_len("yield_conv", yield_conv.len(), n)?;
    check_len("yield_freq", yield_freq.len(), n)?;
    check_len("record_days", record_days.len(), n)?;
    check_len("eom", eom.len(), n)?;
    check_len("last_period_simple", last_period_simple.len(), n)?;
    check_len("calendar_idx", calendar_idx.len(), n)?;
    check_len("quote_kind", quote_kind.len(), n)?;
    check_len("quote_value", quote_value.len(), n)?;

    let k = cal_weekend_mask.len();
    check_len("calendars_valid_until", cal_valid_until.len(), k)?;
    check_csr("calendars_offsets", cal_offsets, k, cal_dates.len())?;
    check_csr("steps_offsets", steps_offsets, n, steps_dates.len())?;
    check_len("steps_rates", steps_rates.len(), steps_dates.len())?;
    check_csr("amort_offsets", amort_offsets, n, amort_dates.len())?;
    check_len("amort_amounts", amort_amounts.len(), amort_dates.len())?;

    for (i, &cidx) in calendar_idx.iter().enumerate() {
        if cidx < 0 || (cidx as usize) >= k {
            return Err(PyValueError::new_err(format!(
                "calendar_idx[{i}]={cidx} out of bounds 0..{k}"
            )));
        }
    }

    let inp = BatchInput {
        issue,
        maturity,
        first_cpn,
        penult_cpn,
        settle,
        face,
        coupon_rate,
        freq,
        day_count,
        bdc,
        maturity_bdc,
        stub,
        yield_conv,
        yield_freq,
        record_days,
        eom,
        last_period_simple,
        calendar_idx,
        cal_weekend_mask,
        cal_valid_until,
        cal_offsets,
        cal_dates,
        steps_offsets,
        steps_dates,
        steps_rates,
        amort_offsets,
        amort_dates,
        amort_amounts,
        quote_kind,
        quote_value,
    };

    let rows = py.allow_threads(|| price_batch_parallel(&inp));

    let out = PyDict::new(py);
    out.set_item("status", PyArray1::from_iter(py, rows.iter().map(|r| r.status)))?;
    out.set_item("error_code", PyArray1::from_iter(py, rows.iter().map(|r| r.error_code)))?;
    out.set_item("warnings_mask", PyArray1::from_iter(py, rows.iter().map(|r| r.warnings_mask)))?;
    out.set_item("settlement_date", PyArray1::from_iter(py, rows.iter().map(|r| r.settlement_date)))?;
    out.set_item("outstanding_notional", PyArray1::from_iter(py, rows.iter().map(|r| r.outstanding_notional)))?;
    out.set_item("clean_price", PyArray1::from_iter(py, rows.iter().map(|r| r.clean_price)))?;
    out.set_item("dirty_price", PyArray1::from_iter(py, rows.iter().map(|r| r.dirty_price)))?;
    out.set_item("accrued_interest", PyArray1::from_iter(py, rows.iter().map(|r| r.accrued_interest)))?;
    out.set_item("ytm", PyArray1::from_iter(py, rows.iter().map(|r| r.ytm)))?;
    out.set_item("macaulay_duration", PyArray1::from_iter(py, rows.iter().map(|r| r.macaulay_duration)))?;
    out.set_item("modified_duration", PyArray1::from_iter(py, rows.iter().map(|r| r.modified_duration)))?;
    out.set_item("convexity", PyArray1::from_iter(py, rows.iter().map(|r| r.convexity)))?;
    out.set_item("dv01", PyArray1::from_iter(py, rows.iter().map(|r| r.dv01)))?;
    out.set_item("yield_elasticity", PyArray1::from_iter(py, rows.iter().map(|r| r.yield_elasticity)))?;
    out.set_item("next_coupon_date", PyArray1::from_iter(py, rows.iter().map(|r| r.next_coupon_date)))?;
    out.set_item("prev_coupon_date", PyArray1::from_iter(py, rows.iter().map(|r| r.prev_coupon_date)))?;
    let msgs: Vec<&str> = rows.iter().map(|r| r.error_message.as_str()).collect();
    out.set_item("error_message", msgs)?;
    Ok(out.unbind())
}
