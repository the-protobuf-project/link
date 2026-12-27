//! Target c under api=service: NAME.service.h and NAME.service.c, the service object of generator.md 12.7. The text is C written
//! as templates in the files c_service_*.rs; this file has the plan (the members of the role) and the placeholders.
//!
//! The files do not replace NAME.link.h and NAME.link.c of the flat layer: api=service still writes those byte for byte as before,
//! so the service files have names of their own. The service header declares the same names as the flat header (macros of ids and
//! sizes, the codecs struct, the call context), so one program includes one of the two (the service header says so with #error).

use super::c_header::{macro_prefix, msg_name};
use super::{Ctx, size_msgs, words};
use crate::model::members::{Member, Op, members};
use crate::model::{Item, MessageRef, Shape};
use crate::names::{c_type, upper};

/// The part of the file name between the stem and the extension: NAME.service.h, NAME.service.c.
pub const SERVICE_SUFFIX: &str = "service";

/// One member of the role with the item it belongs to.
pub struct M {
    /// The operation of this side on the method (generator.md 12.4).
    pub m: Member,
    /// The method of the model.
    pub i: Item,
    pre: String,
    cp: String,
}

/// What a service writes for one role.
pub struct Plan {
    /// The C prefix of the service (thermo_link).
    pub cp: String,
    /// The macro prefix (THERMO_LINK).
    pub pre: String,
    /// The members of the role, in the order of the items.
    pub ms: Vec<M>,
}

/// The scratch buffer of a function: C11 has no zero-length array, so a payload of size 0 gets one byte.
fn scratch(pre: &str, m: &MessageRef) -> String {
    if m.max_size == 0 {
        return "    uint8_t scratch[1];                          /* the size is 0: C has no zero-length array */".into();
    }
    format!("    uint8_t scratch[{pre}_{}_MAX_SIZE];", upper(&msg_name(m)))
}

impl M {
    /// True for a member whose method streams.
    pub fn stream(&self) -> bool {
        self.m.shape.streams()
    }
    /// True when the request is a stream of items (client and bidi streams).
    pub fn req_items(&self) -> bool {
        matches!(self.m.shape, Shape::ClientStream | Shape::BidiStream)
    }
    /// True when the reply is a stream of items (server and bidi streams).
    pub fn rep_items(&self) -> bool {
        matches!(self.m.shape, Shape::ServerStream | Shape::BidiStream)
    }
    /// The doc comment of a function of this member: what it is, then the sentence of the proto.
    pub fn doc(&self, what: &str) -> String {
        let i = &self.i;
        let head = format!("{} {} ({}, channel {}): {what}", i.label(), i.proto_name, words(&i.direction), i.channel);
        if i.doc.is_empty() { format!("/** {head} */\n") } else { format!("/** {head}\n * {} */\n", i.doc) }
    }
    /// Fills the placeholders of a template: @P@ prefix, @U@ macro prefix, @n@ and @N@ the method name, @REQ@ and @REP@ the C types,
    /// @rq@ and @rp@ the codec fields, @ID@, @CH@, @DL@ the id, channel and deadline macro, @SRQ@ and @SRP@ the scratch buffers.
    pub fn t(&self, tpl: &str) -> String {
        let i = &self.i;
        let flags = if i.delivery == "acknowledged" { "TPP_LINK_PUB_ACK" } else { "0u" };
        let pairs = [
            ("@P@", self.cp.clone()),
            ("@U@", self.pre.clone()),
            ("@n@", i.name.clone()),
            ("@N@", upper(&i.name)),
            ("@REQ@", c_type(&i.input.full_name)),
            ("@REP@", c_type(&i.output.full_name)),
            ("@rq@", msg_name(&i.input)),
            ("@rp@", msg_name(&i.output)),
            ("@ID@", format!("{}_ID_{}", self.pre, upper(&i.name))),
            ("@CH@", i.channel.to_string()),
            ("@DL@", format!("{}_{}_DEFAULT_DEADLINE_MS", self.pre, upper(&i.name))),
            ("@FLAGS@", flags.into()),
            ("@SRQ@", scratch(&self.pre, &i.input)),
            ("@SRP@", scratch(&self.pre, &i.output)),
        ];
        pairs.iter().fold(tpl.to_string(), |s, (k, v)| s.replace(k, v))
    }
}

impl Plan {
    /// The plan of a service for the role of the run.
    pub fn new(ctx: &Ctx) -> Plan {
        let (cp, pre) = (ctx.svc.c_prefix.clone(), macro_prefix(ctx));
        let ms = members(ctx.svc, ctx.opts.role)
            .members
            .into_iter()
            .map(|m| {
                let i = ctx.svc.items.iter().find(|i| i.id == m.id).expect("a member has its item").clone();
                M { m, i, pre: pre.clone(), cp: cp.clone() }
            })
            .collect();
        Plan { cp, pre, ms }
    }
    /// The members with the operation op.
    pub fn of(&self, op: Op) -> impl Iterator<Item = &M> {
        self.ms.iter().filter(move |m| m.m.op == op)
    }
    /// True when some member satisfies f.
    pub fn any(&self, f: impl Fn(&M) -> bool) -> bool {
        self.ms.iter().any(f)
    }
    /// True when the service has slots: an issued call, a served stream, or a kept reply of a served call, needs one.
    pub fn slots(&self) -> bool {
        self.any(|m| matches!(m.m.op, Op::Call | Op::Serve))
    }
    /// True when it serves a call: a reply that the core refuses is kept in a slot and sent later (events, owns and poll follow).
    pub fn keeps(&self) -> bool {
        self.any(|m| m.m.op == Op::Serve)
    }
    /// The largest encoded reply of a served method with one reply (unary, request stream): the storage of a kept reply, in bytes.
    pub fn reply_max(&self) -> u64 {
        self.of(Op::Serve).filter(|m| !m.rep_items()).map(|m| m.i.output.max_size).max().unwrap_or(0)
    }
    /// True when a sender can be refused for lack of room and told to go on (the ready step, generator.md 12.7): the send of a served reply stream, the put and end of a caller.
    pub fn readies(&self) -> bool {
        self.any(|m| (m.m.op == Op::Serve && m.rep_items()) || (m.m.op == Op::Call && m.req_items()))
    }
    /// True when the CAN_SEND flag is needed: an END step, a kept reply or a sender that was refused waits for it.
    pub fn wakes(&self) -> bool {
        self.serves_end() || self.keeps() || self.readies()
    }
    /// True when it serves a stream: slots keyed by the callee side, events and the hub's owns.
    pub fn serves_stream(&self) -> bool {
        self.any(|m| m.m.op == Op::Serve && m.stream())
    }
    /// True when it serves a method with a request stream: the END step, which can be retried.
    pub fn serves_end(&self) -> bool {
        self.any(|m| m.m.op == Op::Serve && m.req_items())
    }
    /// True when the poll has work: some member streams, or a reply can be kept.
    pub fn polls(&self) -> bool {
        self.any(M::stream) || self.keeps()
    }
    /// The payload messages that have a size and a codec: every request, and every reply that is not a topic's.
    pub fn msgs<'a>(ctx: &'a Ctx) -> Vec<&'a MessageRef> {
        size_msgs(ctx.svc)
    }
}

/// The sorted, distinct payload headers of some messages.
pub fn headers_of(ctx: &Ctx, msgs: &[&MessageRef]) -> Vec<String> {
    let mut h: Vec<String> = msgs.iter().map(|m| super::payload_header(ctx.opts, &m.file)).collect();
    h.sort();
    h.dedup();
    h
}

/// The two files of the service: NAME.service.h and NAME.service.c.
pub fn files(ctx: &Ctx) -> Vec<(String, String)> {
    let plan = Plan::new(ctx);
    vec![
        (format!("{}.{SERVICE_SUFFIX}.h", ctx.stem), super::c_service_head::header(ctx, &plan)),
        (format!("{}.{SERVICE_SUFFIX}.c", ctx.stem), super::c_service_source::source(ctx, &plan)),
    ]
}
