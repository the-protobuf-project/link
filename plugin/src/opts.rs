//! The plugin parameters (generator.md 2.3).

/// How link.lock is used.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum LockMode {
    /// Compute the lock and emit it.
    Update,
    /// Compare with the committed lock; a difference is an error.
    Check,
}

/// Which side of the link the code is for.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Role {
    /// Only the device parts.
    Device,
    /// Only the host parts.
    Host,
    /// Both.
    Both,
}

/// Which API a run writes (generator.md 2.3).
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Api {
    /// The flat output of section 7: constants, wrappers and dispatch for each service, each file with its own copy of the numbers.
    Flat,
    /// The service API of section 12: the same, and a table unit written once for the run (12.13.2).
    Service,
}

/// The default of the parameter api: the service API. api=flat is the lower layer, still available (generator.md 2.3). One constant.
pub const DEFAULT_API: Api = Api::Service;

/// The parsed parameters.
#[derive(Clone, Debug)]
pub struct Opts {
    /// Targets: c, cpp, contract, kotlin, go, rust, swift, nanopb.
    pub targets: Vec<String>,
    /// Path of link.yaml.
    pub config: Option<String>,
    /// Path of link.lock.
    pub lock: Option<String>,
    /// Update or check.
    pub lock_mode: LockMode,
    /// The role.
    pub role: Role,
    /// Flat or service API.
    pub api: Api,
    /// proto=header pairs for the payload types.
    pub c_include: Vec<(String, String)>,
    /// Where the kiln facts come from: a path of a facts file, or "context" for the Context attached to the request.
    pub facts: Option<String>,
}

/// Parses "key=value,key=value"; a token without = continues the previous target list ("target=c,cpp").
pub fn parse(s: &str) -> Result<Opts, String> {
    let mut o = Opts {
        targets: vec![],
        config: None,
        lock: None,
        lock_mode: LockMode::Update,
        role: Role::Both,
        api: DEFAULT_API,
        c_include: vec![],
        facts: None,
    };
    let mut last_target = false;
    for tok in s.split(',').map(str::trim).filter(|t| !t.is_empty()) {
        let (k, v) = match tok.split_once('=') {
            Some(kv) => kv,
            None if last_target => ("target", tok),
            None => return Err(format!("parameter \"{tok}\" has no value")),
        };
        last_target = k == "target";
        match k {
            "target" => o.targets.extend(v.split(['+', ';']).map(str::to_string)),
            "config" => o.config = Some(v.to_string()),
            "lock" => o.lock = Some(v.to_string()),
            "facts" => o.facts = Some(v.to_string()),
            "lock_mode" => {
                o.lock_mode = match v {
                    "update" => LockMode::Update,
                    "check" => LockMode::Check,
                    _ => return Err(format!("lock_mode must be update or check, found \"{v}\"")),
                }
            }
            "api" => {
                o.api = match v {
                    "flat" => Api::Flat,
                    "service" => Api::Service,
                    _ => return Err(format!("api must be flat or service, found \"{v}\"")),
                }
            }
            "role" => {
                o.role = match v {
                    "device" => Role::Device,
                    "host" => Role::Host,
                    "both" => Role::Both,
                    _ => return Err(format!("role must be device, host or both, found \"{v}\"")),
                }
            }
            "c_include" => {
                let (p, h) = v.split_once('=').ok_or("c_include must be proto=header")?;
                o.c_include.push((p.to_string(), h.to_string()));
            }
            _ => return Err(format!("unknown parameter \"{k}\"")),
        }
    }
    if o.targets.is_empty() {
        return Err("parameter target is required (c, cpp, contract, kotlin, go, rust, swift, nanopb)".into());
    }
    if let Some(t) = o.targets.iter().find(|t| !["c", "cpp", "contract", "kotlin", "go", "rust", "swift", "nanopb"].contains(&t.as_str())) {
        return Err(format!("unknown target \"{t}\" (c, cpp, contract, kotlin, go, rust, swift, nanopb)"));
    }
    if o.api == Api::Flat && o.targets.iter().any(|t| t == "go") {
        return Err("target go has only the service API (generator.md 12.15): drop api=flat".into());
    }
    if o.api == Api::Flat && o.targets.iter().any(|t| t == "rust") {
        return Err("target rust has only the service API (generator.md 12.16): drop api=flat".into());
    }
    if o.api == Api::Flat && o.targets.iter().any(|t| t == "swift") {
        return Err("target swift has only the service API (generator.md 12.17): drop api=flat".into());
    }
    if o.lock.is_none() {
        o.lock = o.config.as_ref().map(|c| match c.rfind('/') {
            Some(i) => format!("{}/link.lock", &c[..i]),
            None => "link.lock".into(),
        });
    }
    Ok(o)
}
