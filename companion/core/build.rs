fn main() {
    // include_dir! embarque ces fichiers sans signaler leurs modifications à Cargo sur Rust stable.
    println!("cargo:rerun-if-changed=../../addon/WoWForeverGuilde");
}
