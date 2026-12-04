//! Rust port of form.collide.nearest_within (form/collide.py), written by hand and built and swapped in the same way
//! as the fast-anything ports (scripts/build_native.py; the Python stays as the fallback).
//!
//! For each point of P: min(distance to the nearest point of Q, far). Q's k-d tree is built once and kept (a joint
//! sweep asks about the same still part a thousand times): the last few trees are cached by Q's contents, compared
//! in full, so a different Q never reuses a tree. The distance is (dx*dx + dy*dy) + dz*dz under the square root,
//! as the Python measures it again, and the points are split over threads with the GIL released.

use numpy::ndarray::Array1;
use numpy::{IntoPyArray, PyArray1, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use std::sync::{Arc, Mutex};

/// An implicit k-d tree: the points reordered so the median of each range splits it, with each range's bounding box
/// kept at its median's position (the lower bound that prunes the search).
struct Tree {
    q: Vec<f64>,         // the points of Q as given (for the cache's comparison)
    p: Vec<[f64; 3]>,    // reordered
    lo: Vec<[f64; 3]>,   // box of the range whose median is at that position
    hi: Vec<[f64; 3]>,
}

#[inline(always)]
fn box_d2(x: [f64; 3], lo: [f64; 3], hi: [f64; 3]) -> f64 {
    let mut s = 0.0;
    for k in 0..3 {
        let g = if x[k] < lo[k] { lo[k] - x[k] } else if x[k] > hi[k] { x[k] - hi[k] } else { 0.0 };
        s += g * g;
    }
    s
}

impl Tree {
    fn build(q: &[f64]) -> Tree {
        let n = q.len() / 3;
        let mut p: Vec<[f64; 3]> = (0..n).map(|i| [q[3 * i], q[3 * i + 1], q[3 * i + 2]]).collect();
        let mut lo = vec![[0.0; 3]; n];
        let mut hi = vec![[0.0; 3]; n];
        let mut stack = vec![(0usize, n)];
        while let Some((a, b)) = stack.pop() {
            if a >= b {
                continue;
            }
            let (mut mn, mut mx) = ([f64::INFINITY; 3], [f64::NEG_INFINITY; 3]);
            for v in &p[a..b] {
                for k in 0..3 {
                    if v[k] < mn[k] {
                        mn[k] = v[k];
                    }
                    if v[k] > mx[k] {
                        mx[k] = v[k];
                    }
                }
            }
            let ax = (0..3)
                .max_by(|&i, &j| (mx[i] - mn[i]).partial_cmp(&(mx[j] - mn[j])).unwrap_or(std::cmp::Ordering::Equal))
                .unwrap_or(0);
            let mid = a + (b - a) / 2;
            if b - a > 1 {
                p[a..b].select_nth_unstable_by(mid - a, |u, v| u[ax].partial_cmp(&v[ax]).unwrap_or(std::cmp::Ordering::Equal));
            }
            lo[mid] = mn;
            hi[mid] = mx;
            stack.push((a, mid));
            stack.push((mid + 1, b));
        }
        Tree { q: q.to_vec(), p, lo, hi }
    }

    /// Squared distance (summed as the Python sums it) to the nearest point within sqrt(bound2), or None.
    fn nearest(&self, x: [f64; 3], bound2: f64) -> Option<f64> {
        let mut best = bound2;
        let mut found = false;
        let n = self.p.len();
        let mut stack: Vec<(usize, usize, f64)> = Vec::with_capacity(64);
        let m0 = n / 2;
        stack.push((0, n, box_d2(x, self.lo[m0], self.hi[m0])));
        while let Some((a, b, g2)) = stack.pop() {
            if g2 > best {
                continue;
            }
            let mid = a + (b - a) / 2;
            let v = self.p[mid];
            let (d0, d1, d2) = (x[0] - v[0], x[1] - v[1], x[2] - v[2]);
            let d = (d0 * d0 + d1 * d1) + d2 * d2;
            if d <= best {
                best = d;
                found = true;
            }
            let mut kids = [(a, mid, f64::INFINITY), (mid + 1, b, f64::INFINITY)];
            for kid in kids.iter_mut() {
                if kid.0 < kid.1 {
                    let m = kid.0 + (kid.1 - kid.0) / 2;
                    kid.2 = box_d2(x, self.lo[m], self.hi[m]);
                }
            }
            if kids[0].2 < kids[1].2 {
                kids.swap(0, 1);
            }
            for kid in kids {
                if kid.0 < kid.1 && kid.2 <= best {
                    stack.push(kid);                 // the nearer one last: searched first
                }
            }
        }
        if found { Some(best) } else { None }
    }
}

static CACHE: Mutex<Vec<Arc<Tree>>> = Mutex::new(Vec::new());
const KEEP: usize = 48;

fn tree_for(q: &[f64]) -> Arc<Tree> {
    {
        let mut c = CACHE.lock().unwrap_or_else(|e| e.into_inner());
        if let Some(k) = c.iter().position(|t| t.q.len() == q.len() && t.q.as_slice() == q) {
            let t = c.remove(k);
            c.push(t.clone());
            return t;
        }
    }
    let t = Arc::new(Tree::build(q));
    let mut c = CACHE.lock().unwrap_or_else(|e| e.into_inner());
    c.push(t.clone());
    if c.len() > KEEP {
        c.remove(0);
    }
    t
}

#[pyfunction]
#[pyo3(signature = (P, Q, far, tree=None))]
#[allow(non_snake_case, unused_variables)]
fn nearest_within<'py>(
    py: Python<'py>,
    P: PyReadonlyArray2<'py, f64>,
    Q: PyReadonlyArray2<'py, f64>,
    far: f64,
    tree: Option<Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyArray1<f64>>> {
    let (pv, qv) = (P.as_array(), Q.as_array());
    if pv.ncols() != 3 || qv.ncols() != 3 {
        return Err(PyValueError::new_err("P and Q must be (n, 3) float64 arrays"));
    }
    let n = pv.nrows();
    let mut out = vec![far; n];
    if n == 0 || qv.nrows() == 0 {
        return Ok(Array1::from_vec(out).into_pyarray(py));
    }
    let (qown, pown): (Vec<f64>, Vec<f64>);           // a copy only for a strided array
    let qs: &[f64] = if Q.is_c_contiguous() { Q.as_slice()? } else { qown = qv.iter().copied().collect(); &qown };
    let ps: &[f64] = if P.is_c_contiguous() { P.as_slice()? } else { pown = pv.iter().copied().collect(); &pown };
    py.detach(|| {
        let t = tree_for(qs);
        let r = far * (1.0 + 1e-12) + 1e-12;
        let bound2 = r * r * (1.0 + 1e-12);
        let threads = if n < 4096 { 1 } else { std::thread::available_parallelism().map(|x| x.get()).unwrap_or(1).min(8) };
        let per = n.div_ceil(threads);
        let t = &t;
        std::thread::scope(|s| {
            for (k, oc) in out.chunks_mut(per).enumerate() {
                let mut work = move || {
                    for (o, slot) in oc.iter_mut().enumerate() {
                        let i = k * per + o;
                        if let Some(d2) = t.nearest([ps[3 * i], ps[3 * i + 1], ps[3 * i + 2]], bound2) {
                            let d = d2.sqrt();
                            *slot = if d < far { d } else { far };   // np.minimum(d, far)
                        }
                    }
                };
                if threads == 1 {
                    work();
                } else {
                    s.spawn(work);
                }
            }
        });
    });
    Ok(Array1::from_vec(out).into_pyarray(py))
}

#[pymodule]
fn fa_form_collide_nearest_within(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(nearest_within, m)?)?;
    Ok(())
}
