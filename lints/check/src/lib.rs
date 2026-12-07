//! Deliberate lint violations proving `lints/lints.toml` and `lints/clippy.toml` fire
//! on current stable Rust Edition 2024.
//!
//! Each `expect:` marker names a lint and marks the line it must fire on.
//! `scripts/check-lints.sh` fails if any marked lint stays silent or if any unmarked
//! warning appears. Allowed idioms (such as test `unwrap`/`expect`/`panic` and
//! `module_name_repetitions`) appear without markers to prove they stay quiet.

use std::rc::Rc;
use std::sync::Mutex;
use std::time::Duration;

// ---------------------------------------------------------------- [lints.rust]

pub struct Silent; // expect: missing_debug_implementations

mod internal {
    pub fn unused_export() {} // expect: unreachable_pub
}

pub fn touch_internal() {
    internal::unused_export();
}

/// # Safety
///
/// `slot` must be valid for reads.
#[must_use]
pub unsafe fn read_slot(slot: *const u32) -> u32 {
    *slot // expect: unsafe_op_in_unsafe_fn
}

#[must_use]
pub fn trivial_cast(value: u32) -> u32 {
    // expect: trivial_numeric_casts
    // expect: clippy::unnecessary_cast
    value as u32
}

pub fn unit_binding() {
    // expect: unit_bindings
    // expect: clippy::let_unit_value
    let _unit = touch_internal();
}

// expect: elided_lifetimes_in_paths
pub fn write_hidden(f: &mut std::fmt::Formatter) -> std::fmt::Result {
    f.write_str("hidden")
}

// --------------------------------------------------------- zero-panic & debug

#[must_use]
pub fn unwrap_value(value: Option<i32>) -> i32 {
    value.unwrap() // expect: clippy::unwrap_used
}

#[must_use]
pub fn expect_value(value: Option<i32>) -> i32 {
    value.expect("value must exist") // expect: clippy::expect_used
}

pub fn panic_now() {
    panic!("boom"); // expect: clippy::panic
}

pub fn unfinished() {
    todo!() // expect: clippy::todo
}

pub fn unimplemented_branch() {
    unimplemented!() // expect: clippy::unimplemented
}

#[must_use]
pub fn traced(n: u32) -> u32 {
    dbg!(n) // expect: clippy::dbg_macro
}

pub fn abort_process() -> ! {
    std::process::exit(1) // expect: clippy::exit
}

pub fn shout() {
    println!("hello"); // expect: clippy::print_stdout
}

pub fn complain() {
    eprintln!("oops"); // expect: clippy::print_stderr
}

// --------------------------------------------------------------- suppressions

#[must_use]
// expect: clippy::allow_attributes
// expect: clippy::allow_attributes_without_reason
#[allow(clippy::needless_pass_by_value)]
pub fn takes_owned(text: String) -> usize {
    text.len()
}

// --------------------------------------------------- async & disallowed APIs

pub async fn hold_lock_across_await(lock: &Mutex<u32>) -> u32 {
    // expect: clippy::await_holding_lock
    let guard = lock
        .lock()
        .unwrap_or_else(std::sync::PoisonError::into_inner);
    let value = *guard;
    std::future::ready(()).await;
    value
}

pub fn blocking_sleep() {
    std::thread::sleep(Duration::from_millis(1)); // expect: clippy::disallowed_methods
}

pub fn blocking_file_type(_file: &std::fs::File) {} // expect: clippy::disallowed_types

// --------------------------------------------------------------------- unsafe

#[must_use]
pub fn read_local() -> u32 {
    let value = 1_u32;
    let slot = std::ptr::addr_of!(value);
    unsafe { *slot } // expect: clippy::undocumented_unsafe_blocks
}

/// # Safety
///
/// `a` and `b` must be valid for reads.
#[must_use]
pub unsafe fn read_two(a: *const u32, b: *const u32) -> u32 {
    // SAFETY: caller guarantees both pointers are valid for reads.
    // expect: clippy::multiple_unsafe_ops_per_block
    unsafe { *a + *b }
}

// -------------------------------------------------- honest types & ownership

#[must_use]
// expect: clippy::fn_params_excessive_bools
pub fn render(verbose: bool) -> &'static str {
    if verbose { "long" } else { "short" }
}

#[derive(Debug)]
// expect: clippy::struct_excessive_bools
pub struct Flags {
    pub a: bool,
    pub b: bool,
    pub c: bool,
    pub d: bool,
}

#[must_use]
pub fn clone_local() -> String {
    let text = String::from("label");
    text.clone() // expect: clippy::redundant_clone
}

#[derive(Debug)]
pub struct SharedText {
    text: Rc<String>, // expect: clippy::rc_buffer
}

impl SharedText {
    #[must_use]
    pub fn from_text(text: String) -> Self {
        Self {
            text: Rc::new(text),
        }
    }

    #[must_use]
    pub fn as_str(&self) -> &str {
        &self.text
    }
}

#[must_use]
pub fn join_label(prefix: String) -> String {
    prefix + "-suffix" // expect: clippy::string_add
}

#[must_use]
pub fn slice_utf8(text: &str) -> &str {
    &text[..1] // expect: clippy::string_slice
}

#[must_use]
pub fn convert_str(text: &str) -> String {
    text.to_string() // expect: clippy::str_to_string
}

pub fn forget_box(value: Box<u32>) {
    std::mem::forget(value); // expect: clippy::mem_forget
}

pub fn atomic_mutex() {
    let _flag = Mutex::new(false); // expect: clippy::mutex_atomic
}

// --------------------------------------------------- quiet allowed patterns

/// Module name repetition is explicitly allowed in `lints/lints.toml`.
pub mod health {
    #[derive(Debug)]
    pub struct HealthCheck;
}

/// Tests may use `unwrap`, `expect`, and `panic!` via `lints/clippy.toml`.
#[cfg(test)]
mod tests {
    #[test]
    fn assertions_may_unwrap() {
        let value = std::hint::black_box(Some(42_u32));
        assert_eq!(value.unwrap(), 42);
        assert_eq!(value.expect("present"), 42);
        if value.is_none() {
            let reason = "unreachable";
            panic!("{reason}");
        }
    }
}
