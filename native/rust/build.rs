fn main() {
    // Tema escuro "fluent-dark" para as barras de rolagem; o resto do visual
    // (cores, ícones, botões) é desenhado no app.slint, igual ao Python/Flet.
    let config = slint_build::CompilerConfiguration::new().with_style("fluent-dark".into());
    slint_build::compile_with_config("ui/app.slint", config).expect("compilar a interface");
}
