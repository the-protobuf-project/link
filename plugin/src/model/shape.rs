//! The shape of a method (generator.md 12.3).

/// The shape of a method: how many messages travel each way (generator.md 12.3). The two flags of the method decide it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Shape {
    /// One request, one reply (a call), or one message and no reply (a topic).
    Unary,
    /// The caller streams items, one reply.
    ClientStream,
    /// One request, a stream of reply items.
    ServerStream,
    /// Items both ways.
    BidiStream,
}

impl Shape {
    /// The shape of a method from its client_streaming and server_streaming flags.
    pub fn of(client: bool, server: bool) -> Shape {
        match (client, server) {
            (false, false) => Shape::Unary,
            (true, false) => Shape::ClientStream,
            (false, true) => Shape::ServerStream,
            (true, true) => Shape::BidiStream,
        }
    }
    /// The word of the shape: unary, client_stream, server_stream or bidi_stream. For a stream it is also the kind word of the
    /// lock entry and of the contract.
    pub fn word(self) -> &'static str {
        match self {
            Shape::Unary => "unary",
            Shape::ClientStream => "client_stream",
            Shape::ServerStream => "server_stream",
            Shape::BidiStream => "bidi_stream",
        }
    }
    /// True for the three stream shapes.
    pub fn streams(self) -> bool {
        self != Shape::Unary
    }
}
