//! The members of a service for each role (model::members) and the values of the whole link (model::table): what the
//! emitters of the service API read. A snapshot of the starter keeps the list reviewable; LINK_UPDATE=1 rewrites it.

mod support;

use link_gen::generate::model;
use link_gen::model::members::{Op, members};
use link_gen::opts::Role;
use std::{env, fs, path::PathBuf};
use support::request_of;

fn snapshot_path() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/snapshots/members_starter.txt")
}

fn starter(role: &str) -> link_gen::model::Model {
    model(&request_of("starter", &["acme/thermo/v1/thermo.proto"], &format!("target=c,config={{dir}}/link.yaml,role={role}"))).unwrap()
}

#[test]
fn the_members_of_the_starter_for_each_role_match_the_snapshot() {
    let mut text = String::new();
    for (name, role) in [("device", Role::Device), ("host", Role::Host), ("both", Role::Both)] {
        text += &members(&starter(name).services[0], role).text();
    }
    if env::var("LINK_UPDATE").is_ok() {
        fs::create_dir_all(snapshot_path().parent().unwrap()).unwrap();
        fs::write(snapshot_path(), &text).unwrap();
    }
    assert_eq!(text, fs::read_to_string(snapshot_path()).unwrap(), "tests/snapshots/members_starter.txt differs");
}

#[test]
fn a_side_has_the_operations_of_12_4_and_the_handlers_it_needs() {
    let m = starter("both");
    let s = &m.services[0];
    let both = members(s, Role::Both);
    assert_eq!(both.members.len(), 2 * s.items.len(), "with role both an item has two members");
    assert_eq!((both.handlers_needed, both.stream_window_needed), (3, 1));
    let dev = members(s, Role::Device);
    let ops: Vec<(String, Op)> = dev.members.iter().map(|m| (m.proto_name.clone(), m.op)).collect();
    assert_eq!(
        ops,
        [("PublishReading".into(), Op::Publish), ("ConfigureReporting".into(), Op::Serve), ("ReplayReadings".into(), Op::Serve)]
    );
    assert_eq!(dev.handlers_needed, 2, "the device serves the call and the stream and publishes the topic");
    let host = members(s, Role::Host);
    assert_eq!(host.handlers_needed, 1, "the host subscribes the topic");
    assert_eq!(host.members.iter().map(|m| m.port()).collect::<Vec<_>>(), ["TopicSubscriber", "UnaryCaller", "ServerStreamCaller"]);
    assert_eq!(dev.members.iter().map(|m| m.port()).collect::<Vec<_>>(), ["TopicPublisher", "UnaryCallee", "ServerStreamCallee"]);
}

#[test]
fn a_topic_has_no_deadline_and_a_reply_of_size_0() {
    let m = starter("both");
    let topic = members(&m.services[0], Role::Device).members.into_iter().find(|m| m.op == Op::Publish).unwrap();
    assert_eq!((topic.deadline_ms, topic.reply_size, topic.request_size), (None, 0, 30));
    assert_eq!(topic.reply, "acme.thermo.v1.PublishReadingResponse");
    let stream = members(&m.services[0], Role::Host).members.into_iter().find(|m| m.kind == "server_stream").unwrap();
    assert_eq!((stream.id, stream.channel, stream.deadline_ms, stream.request_size, stream.reply_size), (34, 3, Some(10000), 2, 30));
}

#[test]
fn the_table_sums_the_handlers_of_the_services_and_the_retired_ids() {
    let protos = ["acme/thermo/v1/thermo.proto", "acme/thermo/v1/device.proto"];
    for (role, want) in [("both", 4), ("device", 3), ("host", 1)] {
        let m = model(&request_of("two_services_one_package", &protos, &format!("target=c,config={{dir}}/link.yaml,role={role}"))).unwrap();
        let t = &m.table;
        assert_eq!(t.handlers_needed, want, "role {role}");
        assert_eq!((t.name.as_str(), t.count, t.stream_window_needed, t.channels_needed, t.retired.len()), ("link", 4, 1, 5, 0));
    }
}
