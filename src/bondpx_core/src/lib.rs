pub mod batch;
pub mod calendar;
pub mod cashflow;
#[allow(dead_code)]
pub mod codes;
pub mod date;
pub mod daycount;
pub mod error;
pub mod ffi;
pub mod pricer;
pub mod risk;
pub mod schedule;
pub mod solver;

use pyo3::prelude::*;

/// Return the Rust core crate version.
#[pyfunction]
fn version() -> &'static str {
    env!("CARGO_PKG_VERSION")
}

/// Native Rust acceleration module for `bondpx`.
#[pymodule]
fn _core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(version, m)?)?;
    m.add_function(wrap_pyfunction!(ffi::price_batch, m)?)?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_version_non_empty() {
        assert_eq!(version(), "0.1.0");
    }
}
