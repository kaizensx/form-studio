//! Rust port of form.collide.inside (form/collide.py), written by hand and built and swapped in the same way as the
//! fast-anything ports (scripts/build_native.py; the Python stays as the fallback).
//!
//! Ray parity on the body's closed mesh (body.orig), a majority of three skewed rays, with the Python's float
//! operations in its order (Moller-Trumbore, dot products summed x, y, z left to right). The Python sweeps every
//! triangle once per point and ray in numpy; here each ray's per-triangle terms are made once and the points are
//! split over threads with the GIL released.

use numpy::ndarray::{Array1, ArrayView2};
use numpy::{IntoPyArray, PyArray1, PyArrayMethods, PyReadonlyArray2};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

type V3 = [f64; 3];
const DIRS: [V3; 3] = [[0.5773502, 0.5773503, 0.5773501], [-0.267261, 0.534522, 0.801784], [0.707107, -0.408248, 0.577350]];

#[inline(always)]
fn sub(a: V3, b: V3) -> V3 {
    [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}
#[inline(always)]
fn dot(a: V3, b: V3) -> f64 {
    (a[0] * b[0] + a[1] * b[1]) + a[2] * b[2]
}
#[inline(always)]
fn cross(a: V3, b: V3) -> V3 {
    [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
}
fn row(v: &ArrayView2<f64>, i: usize) -> V3 {
    [v[[i, 0]], v[[i, 1]], v[[i, 2]]]
}

#[pyfunction]
fn inside<'py>(py: Python<'py>, body: &Bound<'py, PyAny>, pts: &Bound<'py, PyAny>) -> PyResult<Bound<'py, PyArray1<bool>>> {
    let orig = body.getattr("orig")?;
    let get = |k: usize| -> PyResult<PyReadonlyArray2<'py, f64>> { Ok(orig.get_item(k)?.extract::<PyReadonlyArray2<'py, f64>>()?) };
    let (a, b, c) = (get(0)?, get(1)?, get(2)?);
    let np = py.import("numpy")?;
    let pts = np.call_method1("asarray", (pts, "float64"))?.call_method1("reshape", (-1i64, 3i64))?;
    let pts = pts.cast_into::<numpy::PyArray2<f64>>().map_err(|_| PyValueError::new_err("pts must be points"))?;
    let pr = pts.readonly();
    let (av, bv, cv, pv) = (a.as_array(), b.as_array(), c.as_array(), pr.as_array());
    let n = av.nrows();
    let m = pv.nrows();
    if bv.nrows() != n || cv.nrows() != n || av.ncols() != 3 || bv.ncols() != 3 || cv.ncols() != 3 {
        return Err(PyValueError::new_err("body.orig must be three (n, 3) arrays"));
    }
    let mut out = vec![false; m];
    if n == 0 || m == 0 {
        return Ok(Array1::from_vec(out).into_pyarray(py));
    }
    let tri: Vec<(V3, V3, V3)> = (0..n).map(|i| (row(&av, i), sub(row(&bv, i), row(&av, i)), sub(row(&cv, i), row(&av, i)))).collect();
    let ps: Vec<V3> = (0..m).map(|i| row(&pv, i)).collect();
    py.detach(|| {
        // per ray, per triangle: h = d x e2, and 1/det where |det| > 1e-14 (else the triangle is skipped)
        let pre: Vec<Vec<(V3, f64, bool)>> = DIRS
            .iter()
            .map(|&d| {
                tri.iter()
                    .map(|&(_, e1, e2)| {
                        let h = cross(d, e2);
                        let det = dot(e1, h);
                        let ok = det.abs() > 1e-14;
                        (h, if ok { 1.0 / det } else { 0.0 }, ok)
                    })
                    .collect()
            })
            .collect();
        let threads = std::thread::available_parallelism().map(|x| x.get()).unwrap_or(1).min(8).min(m);
        let per = m.div_ceil(threads.max(1));
        let (tri, pre, ps) = (&tri, &pre, &ps);
        std::thread::scope(|s| {
            for (k, oc) in out.chunks_mut(per).enumerate() {
                s.spawn(move || {
                    for (o, slot) in oc.iter_mut().enumerate() {
                        let p = ps[k * per + o];
                        let mut votes = 0;
                        for (r, d) in DIRS.iter().enumerate() {
                            let mut hits = 0usize;
                            for (t, &(a, e1, e2)) in tri.iter().enumerate() {
                                let (h, inv, ok) = pre[r][t];
                                if !ok {
                                    continue;
                                }
                                let sv = sub(p, a);
                                let u = dot(sv, h) * inv;
                                if !(u >= 0.0) {
                                    continue;
                                }
                                let qv = cross(sv, e1);
                                let v = dot(qv, *d) * inv;
                                let tt = dot(e2, qv) * inv;
                                if v >= 0.0 && u + v <= 1.0 && tt > 1e-9 {
                                    hits += 1;
                                }
                            }
                            votes += hits % 2;
                        }
                        *slot = votes >= 2;
                    }
                });
            }
        });
    });
    Ok(Array1::from_vec(out).into_pyarray(py))
}

#[pymodule]
fn fa_form_collide_inside(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(inside, m)?)?;
    Ok(())
}
