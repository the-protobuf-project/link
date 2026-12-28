//! The parameters and link.yaml keys of the swift target: target=swift is service-only, and services[].swift_name is an upper camel case
//! identifier that is not a Swift keyword.

use link_gen::{config, opts};

fn rule(name: &str) -> Result<Option<String>, String> {
    let text = format!("version: v1\nservices:\n  - match: a.b.S\n    swift_name: {name}\n");
    config::parse(&text).map(|c| c.services[0].swift_name.clone())
}

#[test]
fn the_swift_target_is_known_and_has_only_the_service_api() {
    assert_eq!(opts::parse("target=swift").unwrap().targets, ["swift"]);
    assert_eq!(opts::parse("target=swift,api=service").unwrap().targets, ["swift"]);
    let e = opts::parse("target=swift,api=flat").unwrap_err();
    assert_eq!(e, "target swift has only the service API (generator.md 12.17): drop api=flat");
}

#[test]
fn swift_name_is_an_upper_camel_case_identifier() {
    assert_eq!(rule("Pump").unwrap().as_deref(), Some("Pump"));
    assert_eq!(rule("Pump2").unwrap().as_deref(), Some("Pump2"));
    for bad in ["pump", "Pump_Two", "a.B", "Self", "Type", "Protocol", "Any"] {
        let e = rule(bad).unwrap_err();
        assert!(e.starts_with("link.yaml line 4: services[].swift_name must be an upper camel case identifier"), "{bad}: {e}");
        assert!(e.ends_with(&format!("found \"{bad}\"")), "{bad}: {e}");
    }
}

#[test]
fn a_service_without_swift_name_has_none() {
    let c = config::parse("version: v1\nservices:\n  - match: a.b.S\n").unwrap();
    assert_eq!(c.services[0].swift_name, None);
}
