//! Rust port of form.collide.near_pairs (form/collide.py), written by hand and built and swapped in the same way as
//! the fast-anything ports (scripts/build_native.py; the Python stays as the fallback).
//!
//! The Python takes every centroid pair within `reach` from a k-d tree (6.9 million for a gear carrier against its
//! housing, of which 300,000 survive), then filters them with numpy. Here B's centroids go on a grid whose cells are
//! `reach` wide, each A centroid looks at the 27 cells around it, and each pair is measured and filtered at once,
//! A's rows split over threads with the GIL released. The tests and float operations are the Python's (the centroid
//! distance summed x, y, z left to right; np.minimum / np.maximum's choice between equal values), and the pairs are
//! sorted by (lb, i, j) as np.lexsort sorts them, so both return the same arrays.

use numpy::ndarray::{Array1, ArrayView1, ArrayView2};
use numpy::{IntoPyArray, PyArray1, PyReadonlyArray1, PyReadonlyArray2};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

#[inline(always)]
fn npmin(a: f64, b: f64) -> f64 {
    if a <= b || a.is_nan() { a } else { b }
}
#[inline(always)]
fn npmax(a: f64, b: f64) -> f64 {
    if a >= b || a.is_nan() { a } else { b }
}

struct Inputs<'a> {
    ca: ArrayView2<'a, f64>,
    ta: ArrayView2<'a, f64>,
    tb: ArrayView2<'a, f64>,
    tc: ArrayView2<'a, f64>,
    ra: ArrayView1<'a, f64>,
    bc: ArrayView2<'a, f64>,
    br: ArrayView1<'a, f64>,
    blo: ArrayView2<'a, f64>,
    bhi: ArrayView2<'a, f64>,
    cut: f64,
}

struct Grid {
    lo: [f64; 3],
    h: f64,
    keys: Vec<u64>,   // sorted cell keys, one per B centroid
    ids: Vec<i64>,    // B index for each entry of keys
}

const BITS: u64 = 21;
const MASK: i64 = (1 << BITS) - 1;

#[inline(always)]
fn pack(x: i64, y: i64, z: i64) -> u64 {
    ((x as u64) << (2 * BITS)) | ((y as u64) << BITS) | (z as u64)
}

impl Grid {
    fn cell(&self, p: [f64; 3]) -> [i64; 3] {
        let mut c = [0i64; 3];
        for k in 0..3 {
            c[k] = ((p[k] - self.lo[k]) / self.h).floor() as i64;
        }
        c
    }

    fn new(bc: &ArrayView2<f64>, h: f64) -> Grid {
        let n = bc.nrows();
        let mut lo = [f64::INFINITY; 3];
        let mut hi = [f64::NEG_INFINITY; 3];
        for j in 0..n {
            for k in 0..3 {
                lo[k] = lo[k].min(bc[[j, k]]);
                hi[k] = hi[k].max(bc[[j, k]]);
            }
        }
        // at most a million cells along an axis, so every cell index fits its 21 bits
        let extent = (0..3).map(|k| hi[k] - lo[k]).fold(0.0f64, |a, x| if x > a { x } else { a });
        let h = if extent / h > 1.0e6 { extent / 1.0e6 } else { h };
        let mut g = Grid { lo, h, keys: Vec::new(), ids: Vec::new() };
        let mut ent: Vec<(u64, i64)> = (0..n)
            .map(|j| {
                let c = g.cell([bc[[j, 0]], bc[[j, 1]], bc[[j, 2]]]);
                (pack(c[0] & MASK, c[1] & MASK, c[2] & MASK), j as i64)
            })
            .collect();
        ent.sort_unstable();
        g.keys = ent.iter().map(|e| e.0).collect();
        g.ids = ent.iter().map(|e| e.1).collect();
        g
    }

    fn range(&self, key: u64) -> (usize, usize) {
        let a = self.keys.partition_point(|&k| k < key);
        let b = self.keys.partition_point(|&k| k <= key);
        (a, b)
    }
}

impl Inputs<'_> {
    fn rows(&self, g: &Grid, from: usize, to: usize, out: &mut Vec<(f64, i64, i64)>) {
        let span = (MASK as f64) - 2.0;
        for i in from..to {
            let p = [self.ca[[i, 0]], self.ca[[i, 1]], self.ca[[i, 2]]];
            let c = g.cell(p);
            if c.iter().any(|&x| x < -1 || (x as f64) > span) {
                continue;                              // farther than reach from every B centroid
            }
            let mut alo = [0.0; 3];
            let mut ahi = [0.0; 3];
            for k in 0..3 {
                let (a, b, cc) = (self.ta[[i, k]], self.tb[[i, k]], self.tc[[i, k]]);
                alo[k] = npmin(npmin(a, b), cc);
                ahi[k] = npmax(npmax(a, b), cc);
            }
            let ri = self.ra[i];
            for dx in -1..=1i64 {
                for dy in -1..=1i64 {
                    for dz in -1..=1i64 {
                        let (x, y, z) = (c[0] + dx, c[1] + dy, c[2] + dz);
                        if x < 0 || y < 0 || z < 0 || x > MASK || y > MASK || z > MASK {
                            continue;
                        }
                        let (s, e) = g.range(pack(x, y, z));
                        for &j in &g.ids[s..e] {
                            let ju = j as usize;
                            let d0 = p[0] - self.bc[[ju, 0]];
                            let d1 = p[1] - self.bc[[ju, 1]];
                            let d2 = p[2] - self.bc[[ju, 2]];
                            let mut lb = ((d0 * d0 + d1 * d1) + d2 * d2).sqrt() - ri - self.br[ju];
                            if !(lb <= self.cut) {
                                continue;
                            }
                            let mut gg = [0.0; 3];
                            for k in 0..3 {
                                let v = npmax(0.0, npmax(self.blo[[ju, k]] - ahi[k], alo[k] - self.bhi[[ju, k]]));
                                gg[k] = v * v;
                            }
                            lb = npmax(lb, ((gg[0] + gg[1]) + gg[2]).sqrt());
                            if lb <= self.cut {
                                out.push((lb, i as i64, j));
                            }
                        }
                    }
                }
            }
        }
    }
}

fn need2(name: &str, a: &PyReadonlyArray2<'_, f64>, rows: Option<usize>) -> PyResult<usize> {
    let v = a.as_array();
    if v.ncols() != 3 || rows.is_some_and(|r| r != v.nrows()) {
        return Err(PyValueError::new_err(format!("{name} must be an (n, 3) float64 array of the right length")));
    }
    Ok(v.nrows())
}

#[pyfunction]
#[pyo3(signature = (CA, ta, tb, tc, rA, BC, Br, Btlo, Bthi, cut, reach, tree=None))]
#[allow(non_snake_case, clippy::too_many_arguments, clippy::type_complexity, unused_variables)]
fn near_pairs<'py>(
    py: Python<'py>,
    CA: PyReadonlyArray2<'py, f64>,
    ta: PyReadonlyArray2<'py, f64>,
    tb: PyReadonlyArray2<'py, f64>,
    tc: PyReadonlyArray2<'py, f64>,
    rA: PyReadonlyArray1<'py, f64>,
    BC: PyReadonlyArray2<'py, f64>,
    Br: PyReadonlyArray1<'py, f64>,
    Btlo: PyReadonlyArray2<'py, f64>,
    Bthi: PyReadonlyArray2<'py, f64>,
    cut: f64,
    reach: f64,
    tree: Option<Bound<'py, PyAny>>,
) -> PyResult<(Bound<'py, PyArray1<i64>>, Bound<'py, PyArray1<i64>>, Bound<'py, PyArray1<f64>>)> {
    let na = need2("CA", &CA, None)?;
    for (n, a) in [("ta", &ta), ("tb", &tb), ("tc", &tc)] {
        need2(n, a, Some(na))?;
    }
    let nb = need2("BC", &BC, None)?;
    need2("Btlo", &Btlo, Some(nb))?;
    need2("Bthi", &Bthi, Some(nb))?;
    if rA.as_array().len() != na || Br.as_array().len() != nb {
        return Err(PyValueError::new_err("rA and Br must have one radius per triangle"));
    }
    let inp = Inputs {
        ca: CA.as_array(),
        ta: ta.as_array(),
        tb: tb.as_array(),
        tc: tc.as_array(),
        ra: rA.as_array(),
        bc: BC.as_array(),
        br: Br.as_array(),
        blo: Btlo.as_array(),
        bhi: Bthi.as_array(),
        cut,
    };
    let mut found: Vec<(f64, i64, i64)> = Vec::new();
    if na > 0 && nb > 0 && cut.is_finite() && reach.is_finite() {
        // any cell at least `reach` wide: every pair within reach is in neighbouring cells
        let h = (reach * (1.0 + 1e-9) + 1e-9).max(1e-6);
        let inp = &inp;
        py.detach(|| {
            let g = Grid::new(&inp.bc, h);
            let g = &g;
            let threads = if na < 2048 { 1 } else { std::thread::available_parallelism().map(|x| x.get()).unwrap_or(1).min(8) };
            let per = na.div_ceil(threads);
            let mut parts: Vec<Vec<(f64, i64, i64)>> = (0..threads).map(|_| Vec::new()).collect();
            std::thread::scope(|s| {
                for (k, part) in parts.iter_mut().enumerate() {
                    let (from, to) = ((k * per).min(na), ((k + 1) * per).min(na));
                    if threads == 1 {
                        inp.rows(g, from, to, part);
                    } else {
                        s.spawn(move || inp.rows(g, from, to, part));
                    }
                }
            });
            found = parts.concat();
            found.sort_unstable_by(|x, y| {
                x.0.partial_cmp(&y.0).unwrap_or(std::cmp::Ordering::Equal).then(x.1.cmp(&y.1)).then(x.2.cmp(&y.2))
            });
        });
    }
    let n = found.len();
    let (mut si, mut jj, mut lb) = (Vec::with_capacity(n), Vec::with_capacity(n), Vec::with_capacity(n));
    for (l, i, j) in found {
        lb.push(l);
        si.push(i);
        jj.push(j);
    }
    Ok((Array1::from_vec(si).into_pyarray(py), Array1::from_vec(jj).into_pyarray(py), Array1::from_vec(lb).into_pyarray(py)))
}

#[pymodule]
fn fa_form_collide_near_pairs(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(near_pairs, m)?)?;
    Ok(())
}
