//! Rust port of form.recon.distance.nearest_in_boxes (form/recon/distance.py), written by hand and built and swapped
//! in the same way as the fast-anything ports (scripts/build_native.py; the Python stays as the fallback).
//!
//! The Python walks every point down the box tree together and then measures every triangle whose boxes are all
//! closer than the point's bound R. Here each point walks the tree on its own, closest box first, and the bound
//! shrinks to the closest triangle found so far, so far fewer triangles are measured. The answer is the same: the
//! closest triangle closer than R (a triangle is only skipped when its box, a lower bound of its distance, is no
//! closer than one already found; ties within `tie` go to the lowest id, as form.recon.distance.pick). Triangle distances use the same float operations as closest_on_triangles and
//! np.linalg.norm. Points are split over threads with the GIL released.

use numpy::ndarray::{Array1, Array2};
use numpy::{IntoPyArray, PyArray1, PyArray2, PyReadonlyArray1, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

#[inline(always)]
fn sub(a: [f64; 3], b: [f64; 3]) -> [f64; 3] {
    [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}

#[inline(always)]
fn dot(a: [f64; 3], b: [f64; 3]) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

#[inline(always)]
fn along(base: [f64; 3], t: f64, dir: [f64; 3]) -> [f64; 3] {
    [base[0] + t * dir[0], base[1] + t * dir[1], base[2] + t * dir[2]]
}

#[inline(always)]
fn finite(v: f64) -> f64 {
    if v.is_nan() {
        0.0
    } else if v == f64::INFINITY {
        f64::MAX
    } else if v == f64::NEG_INFINITY {
        f64::MIN
    } else {
        v
    }
}

/// Closest point on triangle abc to p: form.recon.distance.closest_on_triangles for one row.
#[inline(always)]
fn closest(p: [f64; 3], a: [f64; 3], b: [f64; 3], c: [f64; 3]) -> [f64; 3] {
    let ab = sub(b, a);
    let ac = sub(c, a);
    let ap = sub(p, a);
    let (d1, d2) = (dot(ab, ap), dot(ac, ap));
    let bp = sub(p, b);
    let (d3, d4) = (dot(ab, bp), dot(ac, bp));
    let cp = sub(p, c);
    let (d5, d6) = (dot(ab, cp), dot(ac, cp));
    let va = d3 * d6 - d5 * d4;
    let vb = d5 * d2 - d1 * d6;
    let vc = d1 * d4 - d3 * d2;
    if d1 <= 0.0 && d2 <= 0.0 {
        return a;
    }
    if d3 >= 0.0 && d4 <= d3 {
        return b;
    }
    if vc <= 0.0 && d1 >= 0.0 && d3 <= 0.0 {
        let v = d1 / (d1 - d3);
        return along(a, v, ab);
    }
    if d6 >= 0.0 && d5 <= d6 {
        return c;
    }
    if vb <= 0.0 && d2 >= 0.0 && d6 <= 0.0 {
        let w = d2 / (d2 - d6);
        return along(a, w, ac);
    }
    if va <= 0.0 && (d4 - d3) >= 0.0 && (d5 - d6) >= 0.0 {
        let w2 = (d4 - d3) / ((d4 - d3) + (d5 - d6));
        return along(b, w2, sub(c, b));
    }
    let den = 1.0 / (va + vb + vc);
    let (vv, ww) = (vb * den, vc * den);
    let r = [a[0] + vv * ab[0] + ww * ac[0], a[1] + vv * ab[1] + ww * ac[1], a[2] + vv * ab[2] + ww * ac[2]];
    [finite(r[0]), finite(r[1]), finite(r[2])]
}

/// Squared distance from p to the box (lo, hi) stored as 6 numbers, as the numpy: max(lo - p, p - hi, 0), dotted.
#[inline(always)]
fn box_d2(b: &[f64], p: [f64; 3]) -> f64 {
    let mut s = 0.0;
    for k in 0..3 {
        let d = (b[k] - p[k]).max(p[k] - b[3 + k]).max(0.0);
        s += d * d;
    }
    s
}

struct Tree<'a> {
    flat: &'a [f64],
    starts: &'a [i64],
    order: &'a [i64],
    prim6: &'a [f64],
    a: &'a [f64],
    b: &'a [f64],
    c: &'a [f64],
    leaf: usize,
    tid: &'a [i64],
    tie: f64,
}

#[inline(always)]
fn row3(v: &[f64], i: usize) -> [f64; 3] {
    [v[3 * i], v[3 * i + 1], v[3 * i + 2]]
}

impl Tree<'_> {
    /// (distance, closest point, triangle) of the closest triangle closer than r, or (inf, 0, -1); of the triangles
    /// within `tie` of the closest, the one of the lowest tid (then the smallest distance, then the lowest index),
    /// as form.recon.distance.pick chooses.
    fn nearest(
        &self,
        p: [f64; 3],
        r: f64,
        stack: &mut Vec<(usize, usize, f64)>,
        seen: &mut Vec<(f64, i64, usize, [f64; 3])>,
    ) -> (f64, [f64; 3], i64) {
        let nlev = self.starts.len() - 1;
        let m = self.order.len();
        let r2 = r * r;
        let mut bound2 = r2; // every triangle that can still be chosen has its boxes closer than this
        let mut dmin = f64::INFINITY;
        stack.clear();
        seen.clear();
        let root = &self.flat[0..6];
        let d2 = box_d2(root, p);
        if nlev == 0 || !(d2 < bound2) {
            return (f64::INFINITY, [0.0; 3], -1);
        }
        stack.push((0, 0, d2));
        while let Some((k, i, lb2)) = stack.pop() {
            if !(lb2 < bound2) {
                continue;
            }
            if k == nlev - 1 {
                for j in self.leaf * i..(self.leaf * (i + 1)).min(m) {
                    let t = self.order[j] as usize;
                    if !(box_d2(&self.prim6[6 * t..6 * t + 6], p) < bound2) {
                        continue;
                    }
                    let q = closest(p, row3(self.a, t), row3(self.b, t), row3(self.c, t));
                    let e = sub(q, p);
                    let d = (e[0] * e[0] + e[1] * e[1] + e[2] * e[2]).sqrt();
                    if !(d * d < r2 && d.is_finite()) || d > dmin + self.tie {
                        continue;
                    }
                    seen.push((d, self.tid[t], t, q));
                    if d < dmin {
                        dmin = d;
                        let w = dmin + self.tie;
                        bound2 = bound2.min(w * w);
                    }
                }
                continue;
            }
            let count = (self.starts[k + 2] - self.starts[k + 1]) as usize;
            let base = self.starts[k + 1] as usize;
            let (c0, c1) = (2 * i, 2 * i + 1);
            let d0 = box_d2(&self.flat[6 * (base + c0)..6 * (base + c0) + 6], p);
            if c1 < count {
                let d1 = box_d2(&self.flat[6 * (base + c1)..6 * (base + c1) + 6], p);
                // the closer child is taken first (pushed last)
                let (near, far) = if d1 < d0 { ((c1, d1), (c0, d0)) } else { ((c0, d0), (c1, d1)) };
                if far.1 < bound2 {
                    stack.push((k + 1, far.0, far.1));
                }
                if near.1 < bound2 {
                    stack.push((k + 1, near.0, near.1));
                }
            } else if d0 < bound2 {
                stack.push((k + 1, c0, d0));
            }
        }
        let mut best: Option<&(f64, i64, usize, [f64; 3])> = None;
        for s in seen.iter().filter(|s| s.0 <= dmin + self.tie) {
            let better = match best {
                None => true,
                Some(b) => (s.1, s.0, s.2) < (b.1, b.0, b.2),
            };
            if better {
                best = Some(s);
            }
        }
        match best {
            Some(&(d, _, t, q)) => (d, q, t as i64),
            None => (f64::INFINITY, [0.0; 3], -1),
        }
    }
}

fn check2(name: &str, a: &PyReadonlyArray2<'_, f64>, cols: usize) -> PyResult<()> {
    if a.as_array().ncols() != cols || !a.is_c_contiguous() {
        return Err(PyValueError::new_err(format!("{name} must be a C-contiguous (n, {cols}) float64 array")));
    }
    Ok(())
}

#[pyfunction]
#[pyo3(signature = (P, R, flat, starts, order, prim6, A, B, C, leaf, tid, tie))]
#[allow(non_snake_case, clippy::too_many_arguments, clippy::type_complexity)]
fn nearest_in_boxes<'py>(
    py: Python<'py>,
    P: PyReadonlyArray2<'py, f64>,
    R: PyReadonlyArray1<'py, f64>,
    flat: PyReadonlyArray2<'py, f64>,
    starts: PyReadonlyArray1<'py, i64>,
    order: PyReadonlyArray1<'py, i64>,
    prim6: PyReadonlyArray2<'py, f64>,
    A: PyReadonlyArray2<'py, f64>,
    B: PyReadonlyArray2<'py, f64>,
    C: PyReadonlyArray2<'py, f64>,
    leaf: usize,
    tid: PyReadonlyArray1<'py, i64>,
    tie: f64,
) -> PyResult<(Bound<'py, PyArray1<f64>>, Bound<'py, PyArray2<f64>>, Bound<'py, PyArray1<i64>>)> {
    check2("P", &P, 3)?;
    check2("flat", &flat, 6)?;
    check2("prim6", &prim6, 6)?;
    check2("A", &A, 3)?;
    check2("B", &B, 3)?;
    check2("C", &C, 3)?;
    let n = P.as_array().nrows();
    let (ps, rs) = (P.as_slice()?, R.as_slice()?);
    if rs.len() != n {
        return Err(PyValueError::new_err("R must have one bound per point"));
    }
    let tree = Tree {
        flat: flat.as_slice()?,
        starts: starts.as_slice()?,
        order: order.as_slice()?,
        prim6: prim6.as_slice()?,
        a: A.as_slice()?,
        b: B.as_slice()?,
        c: C.as_slice()?,
        leaf: leaf.max(1),
        tid: tid.as_slice()?,
        tie: if tie.is_finite() && tie > 0.0 { tie } else { 0.0 },
    };
    let m = tree.order.len();
    if tree.prim6.len() < 6 * m || tree.a.len() < 3 * m || tree.b.len() < 3 * m || tree.c.len() < 3 * m {
        return Err(PyValueError::new_err("order names more triangles than A, B, C and prim6 hold"));
    }
    if tree.tid.len() < tree.a.len() / 3 {
        return Err(PyValueError::new_err("tid must give an id to every triangle"));
    }
    if tree.order.iter().any(|&t| t < 0 || (t as usize) >= tree.a.len() / 3) {
        return Err(PyValueError::new_err("order holds a triangle index out of range"));
    }
    let rows = tree.starts.last().copied().unwrap_or(0);
    if tree.starts.first().copied().unwrap_or(0) != 0 || rows < 0 || (rows as usize) * 6 != tree.flat.len() {
        return Err(PyValueError::new_err("starts does not match flat"));
    }
    let mut d = vec![f64::INFINITY; n];
    let mut q = vec![0.0f64; 3 * n];
    let mut t = vec![-1i64; n];
    py.detach(|| {
        let threads = std::thread::available_parallelism().map(|x| x.get()).unwrap_or(1).min(16);
        let per = n.div_ceil(threads.max(1)).max(256);
        std::thread::scope(|s| {
            for ((dc, qc), (tc, start)) in d
                .chunks_mut(per)
                .zip(q.chunks_mut(3 * per))
                .zip(t.chunks_mut(per).zip((0..n).step_by(per)))
            {
                let tree = &tree;
                s.spawn(move || {
                    let mut stack = Vec::with_capacity(64);
                    let mut seen = Vec::with_capacity(16);
                    for (o, i) in (start..(start + dc.len())).enumerate() {
                        let (di, qi, ti) = tree.nearest(row3(ps, i), rs[i], &mut stack, &mut seen);
                        dc[o] = di;
                        qc[3 * o..3 * o + 3].copy_from_slice(&qi);
                        tc[o] = ti;
                    }
                });
            }
        });
    });
    Ok((
        Array1::from_vec(d).into_pyarray(py),
        Array2::from_shape_vec((n, 3), q).expect("shape").into_pyarray(py),
        Array1::from_vec(t).into_pyarray(py),
    ))
}

#[pymodule]
fn fa_form_recon_distance_nearest_in_boxes(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(nearest_in_boxes, m)?)?;
    Ok(())
}
