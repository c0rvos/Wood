//! Batch scoring over the normalized words already stored in SQLite FTS.
use std::collections::{HashMap, HashSet};
use std::ffi::{CStr, c_char};
use std::panic::catch_unwind;

type Term<'a> = (&'a str, &'a str);

fn features(text: &str) -> HashMap<Term<'_>, f64> {
    let mut counts = HashMap::new();
    let mut prev = None;
    for word in text.split_ascii_whitespace() {
        *counts.entry((word, "")).or_default() += 1.0;
        if let Some(first) = prev {
            *counts.entry((first, word)).or_default() += 1.0;
        }
        prev = Some(word);
    }
    counts
}

fn scores(query: &str, corpus: &str, candidates: &str, generic: &str) -> Vec<f64> {
    let mut df = HashMap::new();
    let mut size = 1;
    for text in corpus.lines() {
        size += 1;
        for word in text.split_ascii_whitespace() {
            let (last, freq) = df.entry(word).or_insert((0, 0));
            if *last != size {
                *last = size;
                *freq += 1;
            }
        }
    }
    let generic: HashSet<_> = generic.split_ascii_whitespace().collect();
    let weight = |&(first, second): &Term| {
        let count = df.get(first).map_or(0, |v| v.1);
        let idf = (size as f64 / (count + 1) as f64).ln() + 1.0;
        idf * if second.is_empty() { 1.0 } else { 1.25 }
            * if generic.contains(first) { 0.3 } else { 1.0 }
    };
    let q = features(query);
    let norm = q
        .iter()
        .map(|(k, n)| (weight(k) * n).powi(2))
        .sum::<f64>()
        .sqrt();
    let total: f64 = q.keys().filter(|k| k.1.is_empty()).map(weight).sum();
    candidates
        .lines()
        .map(|line| {
            let (mut covered, mut dot, mut square) = (0.0, 0.0, 0.0);
            for (term, n) in features(line) {
                let w = weight(&term);
                square += (w * n).powi(2);
                if let Some(m) = q.get(&term) {
                    dot += m * n * w * w;
                    if term.1.is_empty() {
                        covered += w;
                    }
                }
            }
            if total == 0.0 || covered / total < 0.45 || square == 0.0 {
                return 0.0;
            }
            let similarity = dot / (square.sqrt() * norm);
            if similarity >= 0.24 { similarity } else { 0.0 }
        })
        .collect()
}

/// # Safety
/// Inputs are live NUL-terminated UTF-8 buffers. `out` holds `count` writable doubles.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn wood_rank_v1(
    query: *const c_char,
    corpus: *const c_char,
    candidates: *const c_char,
    generic: *const c_char,
    out: *mut f64,
    count: usize,
) -> bool {
    if count > 64 || out.is_null() {
        return false;
    }
    catch_unwind(|| {
        let mut texts = [""; 4];
        for (target, ptr) in texts.iter_mut().zip([query, corpus, candidates, generic]) {
            if ptr.is_null() {
                return false;
            }
            let Ok(text) = unsafe { CStr::from_ptr(ptr) }.to_str() else {
                return false;
            };
            *target = text;
        }
        let result = scores(texts[0], texts[1], texts[2], texts[3]);
        if result.len() != count {
            return false;
        }
        unsafe {
            std::ptr::copy_nonoverlapping(result.as_ptr(), out, count);
        }
        true
    })
    .unwrap_or(false)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn repeated_words_and_unicode() {
        let examples = "café café garden\nplant garden\nunrelated";
        let result = scores("café café garden", examples, examples, "plant");
        assert!((result[0] - 1.0).abs() < 1e-12);
        assert_eq!(result[1..], [0.0, 0.0]);
    }
}
