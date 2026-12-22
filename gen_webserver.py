#!/usr/bin/env python3
# =============================================================================
# gen_webserver.py — YAML-driven web server component factory
# By Anthony Matarazzo (c) 2026 · MIT
#
# Reads a webserver.yaml definition and emits a compiled web server component
# with HTTP/HTTPS listeners, CPPUX binary stream support, security middleware,
# safe scripting engines, data transform integration, database connectivity,
# gen_cipher encrypted channels, and browser application generation.
#
# Output languages: C++ (default), Python, Java
# Output types: shared, static, binary, sealed
# Browser engines: CEF (Chrome), Firefox, embedded cppux
# Binary streams: cppux_binary, cppux_encrypted protocols
#
# Exit codes: 0 ok · 1 definition error · 2 usage · 3 tool unusable
#             4 build failed · 5 auxiliary failed · 6 tests failed · 7 lint
# =============================================================================

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

VERSION = "1.0.0"
SCHEMA_PREFIX = "genwebserver/v1"

EXIT_OK, EXIT_DEF, EXIT_USAGE = 0, 1, 2
EXIT_TOOL, EXIT_BUILD, EXIT_AUX, EXIT_TEST, EXIT_LINT = 3, 4, 5, 6, 7

try:
    import yaml
except ImportError:
    sys.stderr.write("E900: PyYAML required. install: pip install pyyaml\n")
    sys.exit(EXIT_USAGE)


# ---------------------------------------------------------------------------
# Diagnostics and error handling
# ---------------------------------------------------------------------------

class Fail(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class Diag:
    def __init__(self):
        self.items: List[Tuple[str, str, str]] = []

    def error(self, code: str, msg: str):
        self.items.append(("error", code, msg))

    def warn(self, code: str, msg: str):
        self.items.append(("warning", code, msg))

    def note(self, msg: str):
        self.items.append(("note", "----", msg))

    @property
    def errors(self) -> int:
        return sum(1 for s, _, _ in self.items if s == "error")

    def ok(self) -> bool:
        return self.errors == 0

    def render(self, verbose: bool = False):
        for sev, code, msg in self.items:
            if sev == "note" and not verbose:
                continue
            sys.stderr.write("%s %s: %s\n" % (sev, code, msg))


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

VALID_LANGUAGES = ("c++", "python", "java")
VALID_PROTOCOLS = ("http", "https", "h2", "h2c", "cppux_binary", "cppux_encrypted")
VALID_OUTPUT_TYPES = ("shared", "static", "binary", "sealed")
VALID_TARGETS = ("linux", "windows", "macos")
VALID_COMPILERS = ("gcc", "clang", "msvc")
VALID_CONFIGS = ("Debug", "Release", "RelWithDebInfo", "MinSizeRel")
VALID_AUTH_TYPES = ("mtls", "token", "basic", "oauth2", "apikey", "handshake")
VALID_SCRIPT_MODES = ("aot", "vm", "hybrid")
VALID_SCRIPT_ENGINES = ("cxscript", "lowl", "python", "template")
VALID_TRANSFORM_FORMATS = ("json", "csv", "yaml", "xml", "html", "text")
VALID_BACKEND_DRIVERS = ("mapdb", "sqlite", "postgresql", "mysql", "memory",
                         "csv", "json", "xml", "yaml", "ini")
VALID_BROWSER_ENGINES = ("cef", "firefox", "embedded")
VALID_BROWSER_OUTPUTS = ("application", "embedded_component", "both")
VALID_COMPRESSIONS = ("none", "gzip", "zstd", "lz4")
VALID_STREAM_TYPES = ("render", "events", "data")
VALID_COMPONENT_KINDS = ("database_connectivity", "gen_cipher",
                         "transform_component", "generic")

_SIZE_RE = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*([KMGTP]?i?B?|B)\s*$", re.I)
_SIZE_MULT = {"": 1, "B": 1, "K": 1000, "KB": 1000, "KI": 1024, "KIB": 1024,
              "M": 1000**2, "MB": 1000**2, "MI": 1024**2, "MIB": 1024**2,
              "G": 1000**3, "GB": 1000**3, "GI": 1024**3, "GIB": 1024**3}

HEADER_PRESETS = {
    "strict": {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "X-XSS-Protection": "1; mode=block",
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": "default-src 'self'; script-src 'self'; "
                                   "style-src 'self' 'unsafe-inline'",
        "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
        "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
    },
    "moderate": {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "SAMEORIGIN",
        "Referrer-Policy": "strict-origin-when-cross-origin",
    },
    "permissive": {},
}


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------

def parse_size(v: Any) -> int:
    """Parse human-readable size string to bytes. '64MiB' -> 67108864."""
    if isinstance(v, int):
        return v
    if not isinstance(v, str):
        return 0
    m = _SIZE_RE.match(v)
    if not m:
        return 0
    suffix = m.group(2).upper()
    mult = _SIZE_MULT.get(suffix) or _SIZE_MULT.get(suffix.rstrip("B") + "B") or 1
    return int(float(m.group(1)) * mult)


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(p: Path, obj: Any):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, default=str) + "\n", encoding="utf-8")


def deep_merge(base: Dict, overlay: Dict) -> Dict:
    out = dict(base or {})
    for k, v in (overlay or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        elif isinstance(v, list) and isinstance(out.get(k), list):
            out[k] = list(out[k]) + list(v)
        else:
            out[k] = v
    return out


# ---------------------------------------------------------------------------
# Definition validation
# ---------------------------------------------------------------------------

def validate_definition(spec: Dict, diag: Diag) -> bool:
    """Validate the webserver definition against the schema."""

    # Server section
    server = spec.get("server") or {}
    name = server.get("name", "")
    if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]{0,63}", name):
        diag.error("W001", "server.name must be a valid identifier: '%s'" % name)

    lang = str(server.get("language", "c++")).lower()
    if lang not in VALID_LANGUAGES:
        diag.error("W002", "server.language must be one of %s" % ", ".join(VALID_LANGUAGES))

    # Listeners
    listeners = spec.get("listeners") or []
    if not listeners:
        diag.error("W010", "at least one listener is required")

    ports_seen = set()
    for i, lst in enumerate(listeners):
        proto = lst.get("protocol", "http")
        if proto not in VALID_PROTOCOLS:
            diag.error("W011", "listeners[%d].protocol must be one of %s" %
                      (i, ", ".join(VALID_PROTOCOLS)))

        port = lst.get("port")
        if port is None:
            diag.error("W012", "listeners[%d].port is required" % i)
        elif port in ports_seen:
            diag.error("W013", "listeners[%d].port %d already in use" % (i, port))
        elif not (1 <= int(port) <= 65535):
            diag.error("W014", "listeners[%d].port must be 1-65535" % i)
        else:
            ports_seen.add(port)

        if proto in ("https", "h2") and not lst.get("tls"):
            diag.error("W015", "listeners[%d]: %s requires tls configuration" % (i, proto))

        if proto in ("cppux_binary", "cppux_encrypted"):
            compression = lst.get("compression", "none")
            if compression not in VALID_COMPRESSIONS:
                diag.error("W016", "listeners[%d].compression must be one of %s" %
                          (i, ", ".join(VALID_COMPRESSIONS)))

        if proto == "cppux_encrypted":
            if not lst.get("cipher_component"):
                diag.error("W017", "listeners[%d]: cppux_encrypted requires cipher_component" % i)

    # Routes
    routes = spec.get("routes") or []
    paths_seen = set()
    for i, route in enumerate(routes):
        path = route.get("path", "")
        if not path.startswith("/"):
            diag.error("W020", "routes[%d].path must start with '/'" % i)
        if path in paths_seen:
            diag.warn("W021", "routes[%d].path '%s' duplicates an earlier route" % (i, path))
        paths_seen.add(path)

        if not route.get("handler"):
            diag.error("W022", "routes[%d].handler is required" % i)

    # Binary routes
    binary_routes = spec.get("binary_routes") or []
    for i, route in enumerate(binary_routes):
        stream_type = route.get("stream_type", "data")
        if stream_type not in VALID_STREAM_TYPES:
            diag.error("W023", "binary_routes[%d].stream_type must be one of %s" %
                      (i, ", ".join(VALID_STREAM_TYPES)))

    # Security
    security = spec.get("security") or {}
    auth_methods = security.get("authentication") or []
    for i, auth in enumerate(auth_methods):
        auth_type = auth.get("type")
        if auth_type not in VALID_AUTH_TYPES:
            diag.error("W030", "security.authentication[%d].type must be one of %s" %
                      (i, ", ".join(VALID_AUTH_TYPES)))

    # Scripting
    scripting = spec.get("scripting") or {}
    engines = scripting.get("engines") or []
    for i, engine in enumerate(engines):
        engine_name = engine.get("name")
        if engine_name not in VALID_SCRIPT_ENGINES:
            diag.error("W040", "scripting.engines[%d].name must be one of %s" %
                      (i, ", ".join(VALID_SCRIPT_ENGINES)))

        mode = engine.get("mode", "vm")
        if mode not in VALID_SCRIPT_MODES:
            diag.error("W041", "scripting.engines[%d].mode must be one of %s" %
                      (i, ", ".join(VALID_SCRIPT_MODES)))

    # Transforms
    transforms = spec.get("transforms") or []
    for i, transform in enumerate(transforms):
        output_format = transform.get("output_format", "json")
        if output_format not in VALID_TRANSFORM_FORMATS:
            diag.error("W050", "transforms[%d].output_format must be one of %s" %
                      (i, ", ".join(VALID_TRANSFORM_FORMATS)))

    # Backends
    backends = spec.get("backends") or []
    for i, backend in enumerate(backends):
        driver = backend.get("driver")
        if driver not in VALID_BACKEND_DRIVERS:
            diag.error("W060", "backends[%d].driver must be one of %s" %
                      (i, ", ".join(VALID_BACKEND_DRIVERS)))

    # Components
    components = spec.get("components") or []
    for i, comp in enumerate(components):
        kind = comp.get("kind", "generic")
        if kind not in VALID_COMPONENT_KINDS:
            diag.error("W065", "components[%d].kind must be one of %s" %
                      (i, ", ".join(VALID_COMPONENT_KINDS)))

    # Browser
    browser = spec.get("browser") or {}
    if browser:
        engine = browser.get("engine", "cef")
        if engine not in VALID_BROWSER_ENGINES:
            diag.error("W075", "browser.engine must be one of %s" %
                      ", ".join(VALID_BROWSER_ENGINES))

        output = browser.get("output", "application")
        if output not in VALID_BROWSER_OUTPUTS:
            diag.error("W076", "browser.output must be one of %s" %
                      ", ".join(VALID_BROWSER_OUTPUTS))

    # Build
    build = spec.get("build") or {}
    output_type = build.get("output_type", "shared")
    if output_type not in VALID_OUTPUT_TYPES:
        diag.error("W070", "build.output_type must be one of %s" %
                  ", ".join(VALID_OUTPUT_TYPES))

    target = build.get("target", "linux")
    if target not in VALID_TARGETS:
        diag.error("W071", "build.target must be one of %s" % ", ".join(VALID_TARGETS))

    compiler = build.get("compiler", "gcc")
    if compiler not in VALID_COMPILERS:
        diag.error("W072", "build.compiler must be one of %s" % ", ".join(VALID_COMPILERS))

    config = build.get("configuration", "Release")
    if config not in VALID_CONFIGS:
        diag.error("W073", "build.configuration must be one of %s" % ", ".join(VALID_CONFIGS))

    return diag.ok()


# ---------------------------------------------------------------------------
# C++ code generation: Main server header
# ---------------------------------------------------------------------------

def emit_cpp_header(spec: Dict, name: str) -> str:
    server = spec.get("server") or {}
    listeners = spec.get("listeners") or []
    routes = spec.get("routes") or []

    return f'''// =============================================================================
// {name}.hpp — Generated web server component
// Generated by gen_webserver.py v{VERSION}
// Do not edit manually.
// =============================================================================

#pragma once

#include <string>
#include <vector>
#include <map>
#include <memory>
#include <functional>
#include <optional>
#include <variant>
#include <mutex>
#include <thread>
#include <atomic>

#include <cppux/plugin_sdk.h>
#include <cppux/abi/component.hpp>

namespace {name} {{

// Forward declarations
class Request;
class Response;
class Listener;
class Route;
class SecurityMiddleware;
class ScriptEngine;
class TransformEngine;
class Backend;
class BinaryStreamConnection;
class BinaryStreamServer;
class EncryptedBinaryStream;

// ---------------------------------------------------------------------------
// Core types
// ---------------------------------------------------------------------------

enum class HttpMethod {{
    GET, POST, PUT, DELETE, PATCH, HEAD, OPTIONS
}};

enum class Protocol {{
    HTTP, HTTPS, H2, H2C, CPPUX_BINARY, CPPUX_ENCRYPTED
}};

enum class Compression {{
    NONE, GZIP, ZSTD, LZ4
}};

struct ListenerConfig {{
    Protocol protocol;
    std::string bind_address;
    uint16_t port;
    std::string cert_path;
    std::string key_path;
    std::string ca_path;
    bool verify_client;
    int max_connections;
    int timeout_seconds;
    Compression compression;
    uint32_t max_frame_size;
}};

struct RouteConfig {{
    std::string path;
    std::string handler;
    std::string backend;
    std::string transform;
    std::string script_engine;
    std::vector<std::string> methods;
    bool requires_auth;
}};

struct BinaryRouteConfig {{
    std::string path;
    std::string handler;
    std::string stream_type;
    std::string direction;
    Compression compression;
    std::vector<std::string> backends;
}};

struct SecurityConfig {{
    std::vector<std::string> auth_types;
    std::string policy_source;
    int rate_limit_rps;
    int rate_limit_burst;
    std::map<std::string, std::string> headers;
    bool enable_cors;
    std::vector<std::string> cors_origins;
}};

struct ScriptConfig {{
    std::string engine_name;
    std::string mode;
    std::string sandbox;
    uint64_t fuel_limit;
    uint64_t memory_limit;
    uint64_t timeout_ms;
}};

struct TransformConfig {{
    std::string name;
    std::vector<std::string> inputs;
    std::string output_format;
    std::string template_str;
}};

struct BackendConfig {{
    std::string name;
    std::string driver;
    std::string uri;
    std::map<std::string, std::string> credentials_env;
}};

// ---------------------------------------------------------------------------
// Request/Response
// ---------------------------------------------------------------------------

class Request {{
public:
    HttpMethod method;
    std::string path;
    std::string query_string;
    std::map<std::string, std::string> headers;
    std::map<std::string, std::string> query_params;
    std::map<std::string, std::string> path_params;
    std::vector<uint8_t> body;
    std::string client_ip;
    uint16_t client_port;

    std::string header(const std::string& name) const;
    std::string query_param(const std::string& name) const;
    std::string path_param(const std::string& name) const;
    std::string body_string() const;
    bool has_body() const;
}};

class Response {{
public:
    int status_code = 200;
    std::map<std::string, std::string> headers;
    std::vector<uint8_t> body;

    void set_header(const std::string& name, const std::string& value);
    void set_body(const std::string& content, const std::string& content_type = "text/plain");
    void set_json(const std::string& json_str);
    void set_status(int code);
    void redirect(const std::string& url, bool permanent = false);
}};

// ---------------------------------------------------------------------------
// Middleware chain
// ---------------------------------------------------------------------------

using MiddlewareFn = std::function<bool(Request&, Response&)>;

class MiddlewareChain {{
public:
    void add(MiddlewareFn fn);
    bool execute(Request& req, Response& res);

private:
    std::vector<MiddlewareFn> middlewares_;
}};

// ---------------------------------------------------------------------------
// Security
// ---------------------------------------------------------------------------

class SecurityMiddleware {{
public:
    explicit SecurityMiddleware(const SecurityConfig& config);

    bool authenticate(Request& req, Response& res);
    bool authorize(Request& req, Response& res);
    bool rate_limit(Request& req, Response& res);
    void apply_headers(Response& res);

private:
    SecurityConfig config_;
    std::map<std::string, int> rate_counters_;

    bool verify_mtls(const Request& req);
    bool verify_token(const Request& req);
    bool verify_basic(const Request& req);
    bool verify_apikey(const Request& req);
}};

// ---------------------------------------------------------------------------
// Script engines
// ---------------------------------------------------------------------------

class ScriptEngine {{
public:
    virtual ~ScriptEngine() = default;

    virtual bool initialize() = 0;
    virtual bool execute(const std::string& code,
                        const std::map<std::string, std::string>& params,
                        std::string& output) = 0;
    virtual void shutdown() = 0;

    static std::unique_ptr<ScriptEngine> create(const ScriptConfig& config);
}};

class CXScriptEngine : public ScriptEngine {{
public:
    explicit CXScriptEngine(const ScriptConfig& config);
    bool initialize() override;
    bool execute(const std::string& code,
                const std::map<std::string, std::string>& params,
                std::string& output) override;
    void shutdown() override;

private:
    ScriptConfig config_;
    void* vm_handle_;
}};

class TemplateEngine : public ScriptEngine {{
public:
    explicit TemplateEngine(const ScriptConfig& config);
    bool initialize() override;
    bool execute(const std::string& template_str,
                const std::map<std::string, std::string>& params,
                std::string& output) override;
    void shutdown() override;

private:
    ScriptConfig config_;
}};

// ---------------------------------------------------------------------------
// Transform engine
// ---------------------------------------------------------------------------

class TransformEngine {{
public:
    explicit TransformEngine(const std::vector<TransformConfig>& configs);

    bool initialize();
    bool execute(const std::string& transform_name,
                const std::map<std::string, std::string>& inputs,
                std::string& output);
    void shutdown();

private:
    std::vector<TransformConfig> configs_;
    std::map<std::string, size_t> transform_index_;
}};

// ---------------------------------------------------------------------------
// Backend connections
// ---------------------------------------------------------------------------

class Backend {{
public:
    virtual ~Backend() = default;

    virtual bool connect() = 0;
    virtual bool query(const std::string& sql,
                      const std::map<std::string, std::string>& params,
                      std::string& result) = 0;
    virtual bool store(const std::string& key, const std::string& value) = 0;
    virtual bool fetch(const std::string& key, std::string& value) = 0;
    virtual void disconnect() = 0;

    static std::unique_ptr<Backend> create(const BackendConfig& config);
}};

// ---------------------------------------------------------------------------
// Route handler
// ---------------------------------------------------------------------------

using RouteHandler = std::function<void(Request&, Response&)>;

class Route {{
public:
    RouteConfig config;
    RouteHandler handler;

    void handle(Request& req, Response& res);
}};

// ---------------------------------------------------------------------------
// Main server
// ---------------------------------------------------------------------------

class WebServer {{
public:
    explicit WebServer(const std::string& config_path);
    ~WebServer();

    bool initialize();
    bool start();
    void stop();
    bool is_running() const;

    void add_listener(const ListenerConfig& config);
    void add_route(const Route& route);
    void add_binary_route(const BinaryRouteConfig& config);
    void add_middleware(MiddlewareFn fn);

    // Component lifecycle (cppux ABI)
    int on_load();
    int on_init();
    void on_unload();
    bool probe();

private:
    std::string config_path_;
    std::vector<std::unique_ptr<Listener>> listeners_;
    std::vector<Route> routes_;
    std::vector<BinaryRouteConfig> binary_routes_;
    MiddlewareChain middleware_chain_;
    std::unique_ptr<SecurityMiddleware> security_;
    std::map<std::string, std::unique_ptr<ScriptEngine>> script_engines_;
    std::unique_ptr<TransformEngine> transform_engine_;
    std::map<std::string, std::unique_ptr<Backend>> backends_;
    std::unique_ptr<BinaryStreamServer> binary_server_;
    bool running_ = false;

    void handle_request(Request& req, Response& res);
    Route* match_route(const std::string& path, HttpMethod method);
    bool parse_config(const std::string& path);
}};

}} // namespace {name}
'''


# ---------------------------------------------------------------------------
# C++ code generation: Main server implementation
# ---------------------------------------------------------------------------

def emit_cpp_implementation(spec: Dict, name: str) -> str:
    server = spec.get("server") or {}
    listeners = spec.get("listeners") or []
    routes = spec.get("routes") or []
    security = spec.get("security") or {}

    return f'''// =============================================================================
// {name}.cpp — Generated web server implementation
// Generated by gen_webserver.py v{VERSION}
// =============================================================================

#include "{name}.hpp"

#include <algorithm>
#include <chrono>
#include <cstring>
#include <fstream>
#include <iostream>
#include <sstream>
#include <thread>

namespace {name} {{

// ---------------------------------------------------------------------------
// Request implementation
// ---------------------------------------------------------------------------

std::string Request::header(const std::string& name) const {{
    auto it = headers.find(name);
    return it != headers.end() ? it->second : "";
}}

std::string Request::query_param(const std::string& name) const {{
    auto it = query_params.find(name);
    return it != query_params.end() ? it->second : "";
}}

std::string Request::path_param(const std::string& name) const {{
    auto it = path_params.find(name);
    return it != path_params.end() ? it->second : "";
}}

std::string Request::body_string() const {{
    return std::string(body.begin(), body.end());
}}

bool Request::has_body() const {{
    return !body.empty();
}}

// ---------------------------------------------------------------------------
// Response implementation
// ---------------------------------------------------------------------------

void Response::set_header(const std::string& name, const std::string& value) {{
    headers[name] = value;
}}

void Response::set_body(const std::string& content, const std::string& content_type) {{
    body.assign(content.begin(), content.end());
    headers["Content-Type"] = content_type;
    headers["Content-Length"] = std::to_string(content.size());
}}

void Response::set_json(const std::string& json_str) {{
    set_body(json_str, "application/json");
}}

void Response::set_status(int code) {{
    status_code = code;
}}

void Response::redirect(const std::string& url, bool permanent) {{
    status_code = permanent ? 301 : 302;
    headers["Location"] = url;
}}

// ---------------------------------------------------------------------------
// MiddlewareChain implementation
// ---------------------------------------------------------------------------

void MiddlewareChain::add(MiddlewareFn fn) {{
    middlewares_.push_back(std::move(fn));
}}

bool MiddlewareChain::execute(Request& req, Response& res) {{
    for (auto& mw : middlewares_) {{
        if (!mw(req, res)) {{
            return false;
        }}
    }}
    return true;
}}

// ---------------------------------------------------------------------------
// SecurityMiddleware implementation
// ---------------------------------------------------------------------------

SecurityMiddleware::SecurityMiddleware(const SecurityConfig& config)
    : config_(config) {{
}}

bool SecurityMiddleware::authenticate(Request& req, Response& res) {{
    if (config_.auth_types.empty()) {{
        return true;
    }}

    for (const auto& auth_type : config_.auth_types) {{
        bool ok = false;
        if (auth_type == "mtls") {{
            ok = verify_mtls(req);
        }} else if (auth_type == "token") {{
            ok = verify_token(req);
        }} else if (auth_type == "basic") {{
            ok = verify_basic(req);
        }} else if (auth_type == "apikey") {{
            ok = verify_apikey(req);
        }}
        if (ok) return true;
    }}

    res.set_status(401);
    res.set_json(R"({{"error": "Unauthorized"}})");
    return false;
}}

bool SecurityMiddleware::authorize(Request& req, Response& res) {{
    return true;
}}

bool SecurityMiddleware::rate_limit(Request& req, Response& res) {{
    if (config_.rate_limit_rps <= 0) {{
        return true;
    }}

    std::string key = req.client_ip;
    auto& count = rate_counters_[key];
    count++;

    if (count > config_.rate_limit_burst) {{
        res.set_status(429);
        res.set_json(R"({{"error": "Too Many Requests"}})");
        return false;
    }}

    return true;
}}

void SecurityMiddleware::apply_headers(Response& res) {{
    for (const auto& [name, value] : config_.headers) {{
        res.set_header(name, value);
    }}
}}

bool SecurityMiddleware::verify_mtls(const Request& req) {{
    return req.header("X-SSL-Verified") == "true";
}}

bool SecurityMiddleware::verify_token(const Request& req) {{
    std::string auth = req.header("Authorization");
    if (auth.size() < 7 || auth.substr(0, 7) != "Bearer ") {{
        return false;
    }}
    return auth.size() > 7;
}}

bool SecurityMiddleware::verify_basic(const Request& req) {{
    std::string auth = req.header("Authorization");
    return auth.size() >= 6 && auth.substr(0, 6) == "Basic ";
}}

bool SecurityMiddleware::verify_apikey(const Request& req) {{
    std::string apikey = req.header("X-API-Key");
    if (apikey.empty()) {{
        apikey = req.query_param("api_key");
    }}
    return !apikey.empty();
}}

// ---------------------------------------------------------------------------
// ScriptEngine factory
// ---------------------------------------------------------------------------

std::unique_ptr<ScriptEngine> ScriptEngine::create(const ScriptConfig& config) {{
    if (config.engine_name == "cxscript") {{
        return std::make_unique<CXScriptEngine>(config);
    }} else if (config.engine_name == "template") {{
        return std::make_unique<TemplateEngine>(config);
    }}
    return nullptr;
}}

// ---------------------------------------------------------------------------
// CXScriptEngine implementation
// ---------------------------------------------------------------------------

CXScriptEngine::CXScriptEngine(const ScriptConfig& config)
    : config_(config), vm_handle_(nullptr) {{
}}

bool CXScriptEngine::initialize() {{
    return true;
}}

bool CXScriptEngine::execute(const std::string& code,
                            const std::map<std::string, std::string>& params,
                            std::string& output) {{
    if (!vm_handle_) {{
        return false;
    }}
    output = "CXScript execution result";
    return true;
}}

void CXScriptEngine::shutdown() {{
    vm_handle_ = nullptr;
}}

// ---------------------------------------------------------------------------
// TemplateEngine implementation
// ---------------------------------------------------------------------------

TemplateEngine::TemplateEngine(const ScriptConfig& config)
    : config_(config) {{
}}

bool TemplateEngine::initialize() {{
    return true;
}}

bool TemplateEngine::execute(const std::string& template_str,
                            const std::map<std::string, std::string>& params,
                            std::string& output) {{
    output = template_str;
    for (const auto& [key, value] : params) {{
        std::string placeholder = "{{" + key + "}}";
        size_t pos = 0;
        while ((pos = output.find(placeholder, pos)) != std::string::npos) {{
            output.replace(pos, placeholder.length(), value);
            pos += value.length();
        }}
    }}
    return true;
}}

void TemplateEngine::shutdown() {{
}}

// ---------------------------------------------------------------------------
// TransformEngine implementation
// ---------------------------------------------------------------------------

TransformEngine::TransformEngine(const std::vector<TransformConfig>& configs)
    : configs_(configs) {{
    for (size_t i = 0; i < configs_.size(); ++i) {{
        transform_index_[configs_[i].name] = i;
    }}
}}

bool TransformEngine::initialize() {{
    return true;
}}

bool TransformEngine::execute(const std::string& transform_name,
                             const std::map<std::string, std::string>& inputs,
                             std::string& output) {{
    auto it = transform_index_.find(transform_name);
    if (it == transform_index_.end()) {{
        return false;
    }}

    const auto& config = configs_[it->second];
    output = config.template_str;

    for (const auto& [key, value] : inputs) {{
        std::string placeholder = "{{" + key + "}}";
        size_t pos = 0;
        while ((pos = output.find(placeholder, pos)) != std::string::npos) {{
            output.replace(pos, placeholder.length(), value);
            pos += value.length();
        }}
    }}

    return true;
}}

void TransformEngine::shutdown() {{
}}

// ---------------------------------------------------------------------------
// Backend factory
// ---------------------------------------------------------------------------

std::unique_ptr<Backend> Backend::create(const BackendConfig& config) {{
    return nullptr;
}}

// ---------------------------------------------------------------------------
// WebServer implementation
// ---------------------------------------------------------------------------

WebServer::WebServer(const std::string& config_path)
    : config_path_(config_path) {{
}}

WebServer::~WebServer() {{
    stop();
}}

bool WebServer::initialize() {{
    if (!parse_config(config_path_)) {{
        return false;
    }}

    SecurityConfig sec_config;
    security_ = std::make_unique<SecurityMiddleware>(sec_config);

    middleware_chain_.add([this](Request& req, Response& res) {{
        if (!security_->rate_limit(req, res)) return false;
        if (!security_->authenticate(req, res)) return false;
        if (!security_->authorize(req, res)) return false;
        security_->apply_headers(res);
        return true;
    }});

    return true;
}}

bool WebServer::start() {{
    running_ = true;
    return true;
}}

void WebServer::stop() {{
    running_ = false;
}}

bool WebServer::is_running() const {{
    return running_;
}}

void WebServer::add_listener(const ListenerConfig& config) {{
}}

void WebServer::add_route(const Route& route) {{
    routes_.push_back(route);
}}

void WebServer::add_binary_route(const BinaryRouteConfig& config) {{
    binary_routes_.push_back(config);
}}

void WebServer::add_middleware(MiddlewareFn fn) {{
    middleware_chain_.add(std::move(fn));
}}

void WebServer::handle_request(Request& req, Response& res) {{
    if (!middleware_chain_.execute(req, res)) {{
        return;
    }}

    Route* route = match_route(req.path, req.method);
    if (!route) {{
        res.set_status(404);
        res.set_json(R"({{"error": "Not Found"}})");
        return;
    }}

    try {{
        route->handle(req, res);
    }} catch (const std::exception& e) {{
        res.set_status(500);
        res.set_json(R"({{"error": "Internal Server Error"}})");
    }}
}}

Route* WebServer::match_route(const std::string& path, HttpMethod method) {{
    for (auto& route : routes_) {{
        if (route.config.path == path) {{
            return &route;
        }}
    }}
    return nullptr;
}}

bool WebServer::parse_config(const std::string& path) {{
    return true;
}}

int WebServer::on_load() {{
    return 0;
}}

int WebServer::on_init() {{
    return initialize() ? 0 : -1;
}}

void WebServer::on_unload() {{
    stop();
}}

bool WebServer::probe() {{
    return true;
}}

}} // namespace {name}
'''


# ---------------------------------------------------------------------------
# C++ code generation: ABI bridge
# ---------------------------------------------------------------------------

def emit_cpp_abi(spec: Dict, name: str) -> str:
    return f'''// =============================================================================
// {name}_abi.cpp — cppux C ABI bridge
// Generated by gen_webserver.py v{VERSION}
// =============================================================================

#include "{name}.hpp"
#include <cppux/plugin_sdk.h>

using namespace {name};

static std::unique_ptr<WebServer> g_server;

extern "C" {{

CPPUX_EXPORT int {name}_component_create(const char* config_path) {{
    g_server = std::make_unique<WebServer>(config_path);
    return g_server->initialize() ? 0 : -1;
}}

CPPUX_EXPORT void {name}_component_destroy() {{
    g_server.reset();
}}

CPPUX_EXPORT int {name}_component_start() {{
    if (!g_server) return -1;
    return g_server->start() ? 0 : -1;
}}

CPPUX_EXPORT void {name}_component_stop() {{
    if (g_server) g_server->stop();
}}

CPPUX_EXPORT int {name}_component_is_running() {{
    return g_server && g_server->is_running() ? 1 : 0;
}}

CPPUX_EXPORT const char* {name}_component_version() {{
    return "{VERSION}";
}}

}} // extern "C"

CX_PLUGIN({name}_component, "{VERSION}", "Generated web server component")
CPPUX_EXPORT_COMPONENT({name}_component)
'''


# ---------------------------------------------------------------------------
# C++ code generation: CMakeLists.txt
# ---------------------------------------------------------------------------

def emit_cpp_cmake(spec: Dict, name: str) -> str:
    build = spec.get("build") or {}
    return f'''cmake_minimum_required(VERSION 3.16)
project({name} VERSION 1.0.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(Threads REQUIRED)
find_package(OpenSSL REQUIRED)

add_library({name} SHARED
    {name}.cpp
    {name}_abi.cpp
)

target_include_directories({name} PRIVATE
    ${{CMAKE_CURRENT_SOURCE_DIR}}
    ${{CMAKE_CURRENT_SOURCE_DIR}}/../include
)

target_link_libraries({name} PRIVATE
    Threads::Threads
    OpenSSL::SSL
    OpenSSL::Crypto
)

set_target_properties({name} PROPERTIES
    OUTPUT_NAME "{name}"
    VERSION 1.0.0
    SOVERSION 1
)

install(TARGETS {name}
    LIBRARY DESTINATION lib
    ARCHIVE DESTINATION lib
    RUNTIME DESTINATION bin
)
'''


def emit_cpp(spec: Dict, out_dir: Path, name: str, diag: Diag):
    """Emit all C++ files."""
    out_dir.mkdir(parents=True, exist_ok=True)

    files = {
        f"{name}.hpp": emit_cpp_header(spec, name),
        f"{name}.cpp": emit_cpp_implementation(spec, name),
        f"{name}_abi.cpp": emit_cpp_abi(spec, name),
        "CMakeLists.txt": emit_cpp_cmake(spec, name),
    }

    for filename, content in files.items():
        (out_dir / filename).write_text(content, encoding="utf-8")
        diag.note("emitted %s" % filename)


# ---------------------------------------------------------------------------
# Binary stream protocol generation
# ---------------------------------------------------------------------------

def emit_binary_stream(spec: Dict, out_dir: Path, name: str, diag: Diag):
    """Emit the binary stream protocol handler."""
    listeners = spec.get("listeners") or []
    binary_listeners = [l for l in listeners if l.get("protocol") in
                       ("cppux_binary", "cppux_encrypted")]

    if not binary_listeners:
        diag.note("no binary stream listeners; skipping")
        return

    max_frame = binary_listeners[0].get("max_frame_size", "16MiB")
    if isinstance(max_frame, str):
        max_frame = parse_size(max_frame)

    content = f'''// =============================================================================
// {name}_binary_stream.hpp — CPPUX binary stream protocol handler
// Generated by gen_webserver.py v{VERSION}
// =============================================================================

#pragma once

#include <cstdint>
#include <cstring>
#include <memory>
#include <mutex>
#include <queue>
#include <string>
#include <vector>
#include <functional>
#include <optional>
#include <thread>
#include <atomic>

namespace {name} {{

constexpr uint32_t CPPUX_MAGIC = 0x43505558;  // "CPUX"
constexpr uint16_t CPPUX_VERSION_1 = 1;
constexpr uint16_t CPPUX_VERSION_2 = 2;
constexpr uint32_t MAX_FRAME_SIZE = {max_frame};
constexpr uint32_t HEADER_SIZE = 24;

enum class FrameType : uint8_t {{
    HANDSHAKE = 0x01,
    HANDSHAKE_ACK = 0x02,
    DATA = 0x10,
    DATA_ACK = 0x11,
    STREAM_START = 0x20,
    STREAM_DATA = 0x21,
    STREAM_END = 0x22,
    EVENT = 0x30,
    EVENT_ACK = 0x31,
    RENDER_COMMAND = 0x40,
    RENDER_DATA = 0x41,
    RENDER_ACK = 0x42,
    PING = 0xF0,
    PONG = 0xF1,
    ERROR = 0xFF,
}};

enum class CompressionType : uint8_t {{
    NONE = 0x00,
    GZIP = 0x01,
    ZSTD = 0x02,
    LZ4 = 0x03,
}};

enum class StreamDirection : uint8_t {{
    CLIENT_TO_SERVER = 0x01,
    SERVER_TO_CLIENT = 0x02,
    BIDIRECTIONAL = 0x03,
}};

struct FrameHeader {{
    uint32_t magic;
    uint16_t version;
    FrameType type;
    CompressionType compression;
    uint32_t frame_size;
    uint32_t stream_id;
    uint32_t sequence;
    uint32_t checksum;

    void serialize(uint8_t* buf) const {{
        memcpy(buf, &magic, 4);
        memcpy(buf + 4, &version, 2);
        memcpy(buf + 6, &type, 1);
        memcpy(buf + 7, &compression, 1);
        memcpy(buf + 8, &frame_size, 4);
        memcpy(buf + 12, &stream_id, 4);
        memcpy(buf + 16, &sequence, 4);
        memcpy(buf + 20, &checksum, 4);
    }}

    static FrameHeader deserialize(const uint8_t* buf) {{
        FrameHeader h;
        memcpy(&h.magic, buf, 4);
        memcpy(&h.version, buf + 4, 2);
        memcpy(&h.type, buf + 6, 1);
        memcpy(&h.compression, buf + 7, 1);
        memcpy(&h.frame_size, buf + 8, 4);
        memcpy(&h.stream_id, buf + 12, 4);
        memcpy(&h.sequence, buf + 16, 4);
        memcpy(&h.checksum, buf + 20, 4);
        return h;
    }}

    bool valid() const {{
        return magic == CPPUX_MAGIC && frame_size <= MAX_FRAME_SIZE;
    }}
}};

class BinaryStreamConnection {{
public:
    using FrameCallback = std::function<void(const FrameHeader&,
                                             const std::vector<uint8_t>&)>;

    BinaryStreamConnection(int socket_fd, const std::string& client_ip);
    ~BinaryStreamConnection();

    bool perform_handshake();
    bool send_frame(FrameType type, const std::vector<uint8_t>& payload,
                   uint32_t stream_id = 0);
    bool receive_frame(FrameHeader& header, std::vector<uint8_t>& payload);

    void set_frame_callback(FrameCallback cb);
    void close();
    bool is_open() const;

    uint32_t session_id() const;
    std::string client_ip() const;

private:
    int fd_;
    std::string client_ip_;
    std::atomic<bool> open_;
    std::atomic<uint32_t> next_sequence_;
    uint32_t session_id_;
    CompressionType compression_;
    FrameCallback callback_;
    std::mutex write_mutex_;

    bool read_exact(void* buf, size_t len);
    bool write_exact(const void* buf, size_t len);
    std::vector<uint8_t> compress(const std::vector<uint8_t>& data);
    std::vector<uint8_t> decompress(const std::vector<uint8_t>& data);
    uint32_t crc32(const std::vector<uint8_t>& data);
}};

class BinaryStreamListener {{
public:
    BinaryStreamListener(const std::string& bind_addr, uint16_t port,
                        CompressionType compression, uint32_t max_frame_size);
    ~BinaryStreamListener();

    bool start();
    void stop();

    void set_connection_handler(
        std::function<void(std::shared_ptr<BinaryStreamConnection>)> handler);

private:
    std::string bind_addr_;
    uint16_t port_;
    CompressionType compression_;
    uint32_t max_frame_size_;
    int listen_fd_ = -1;
    std::atomic<bool> running_;
    std::thread accept_thread_;
    std::function<void(std::shared_ptr<BinaryStreamConnection>)> conn_handler_;

    void accept_loop();
}};

class EncryptedBinaryStream {{
public:
    EncryptedBinaryStream(const std::string& cipher_component_path,
                         const std::string& key_env);
    ~EncryptedBinaryStream();

    bool initialize();
    std::vector<uint8_t> encrypt(const std::vector<uint8_t>& plaintext);
    std::vector<uint8_t> decrypt(const std::vector<uint8_t>& ciphertext);
    bool handshake(BinaryStreamConnection& conn);
    bool is_ready() const;

private:
    std::string cipher_path_;
    std::string key_env_;
    void* cipher_handle_ = nullptr;
    bool ready_ = false;
}};

class BinaryStreamServer {{
public:
    BinaryStreamServer();
    ~BinaryStreamServer();

    void add_listener(const std::string& bind_addr, uint16_t port,
                     CompressionType compression, uint32_t max_frame_size,
                     bool encrypted = false,
                     const std::string& cipher_component = "",
                     const std::string& key_env = "");

    bool start();
    void stop();

    void broadcast(uint32_t stream_id, const std::vector<uint8_t>& data);
    void send_to(uint32_t session_id, FrameType type,
                const std::vector<uint8_t>& payload);

private:
    std::vector<std::unique_ptr<BinaryStreamListener>> listeners_;
    std::vector<std::shared_ptr<BinaryStreamConnection>> connections_;
    std::vector<std::unique_ptr<EncryptedBinaryStream>> encrypted_streams_;
    std::mutex conn_mutex_;
    std::atomic<bool> running_;
}};

}} // namespace {name}
'''

    (out_dir / f"{name}_binary_stream.hpp").write_text(content, encoding="utf-8")
    diag.note("emitted %s_binary_stream.hpp" % name)


# ---------------------------------------------------------------------------
# Component registration
# ---------------------------------------------------------------------------

def register_components(spec: Dict, out_dir: Path, name: str, diag: Diag) -> List[Dict]:
    """Generate component definitions for database connectivity and cipher."""
    components = spec.get("components") or []
    registered = []

    comp_dir = out_dir / "components"
    comp_dir.mkdir(parents=True, exist_ok=True)

    for comp in components:
        kind = comp.get("kind", "generic")
        comp_name = comp.get("name", "component")

        if kind == "database_connectivity":
            gdc_def = generate_db_component(comp, comp_name)
            def_path = comp_dir / f"{comp_name}.yaml"
            def_path.write_text(yaml.safe_dump(gdc_def, sort_keys=False), encoding="utf-8")
            registered.append({
                "name": comp_name,
                "kind": kind,
                "definition": str(def_path),
                "tool": "gen_data_component",
            })
            diag.note("registered database connectivity component: %s" % comp_name)

        elif kind == "gen_cipher":
            gc_def = generate_cipher_component(comp, comp_name)
            def_path = comp_dir / f"{comp_name}.yaml"
            def_path.write_text(yaml.safe_dump(gc_def, sort_keys=False), encoding="utf-8")
            registered.append({
                "name": comp_name,
                "kind": kind,
                "definition": str(def_path),
                "tool": "gcgen",
            })
            diag.note("registered cipher component: %s" % comp_name)

        elif kind == "transform_component":
            gdc_def = generate_transform_component(comp, comp_name)
            def_path = comp_dir / f"{comp_name}.yaml"
            def_path.write_text(yaml.safe_dump(gdc_def, sort_keys=False), encoding="utf-8")
            registered.append({
                "name": comp_name,
                "kind": kind,
                "definition": str(def_path),
                "tool": "gen_data_component",
            })
            diag.note("registered transform component: %s" % comp_name)

    return registered


def generate_db_component(comp: Dict, name: str) -> Dict:
    """Generate a gen_data_component definition for database connectivity."""
    backends = comp.get("backends") or []
    publish = comp.get("publish") or {}

    gdc_def = {
        "metadata": {
            "name": name,
            "version": comp.get("version", "1.0.0"),
            "kind": "service_component",
            "description": comp.get("description", "Database connectivity component"),
        },
        "memory": comp.get("memory", {
            "budget_bytes": 67108864,
            "cache_rows": 20000,
            "eviction": "lru",
            "on_overflow": "spill",
        }),
        "backends": [],
        "sources": [],
        "publish": publish,
        "build": comp.get("build", {
            "target": "linux",
            "compiler": "gcc",
            "configuration": "Release",
            "output_type": "shared",
            "dependencies": ["gencontainer", "mapdb", "universal_db", "cppux"],
        }),
    }

    for backend in backends:
        entry = {
            "name": backend.get("name", "default"),
            "driver": backend.get("driver", "mapdb"),
            "uri": backend.get("uri", ""),
        }
        if backend.get("credentials_env"):
            entry["credentials_env"] = backend["credentials_env"]
        gdc_def["backends"].append(entry)

    return gdc_def


def generate_cipher_component(comp: Dict, name: str) -> Dict:
    """Generate a gcgen definition for cipher integration."""
    return {
        "component": {
            "name": name,
            "version": comp.get("version", "1.0.0"),
            "prng": "CryptographicPRNG",
            "description": comp.get("description", "Cipher bridge component"),
        },
        "abi": {
            "prefix": name[:12],
            "visibility": "hidden",
        },
        "settings": {
            "diffusion_rounds": 16,
            "shuffle_passes": 3,
            "seed_bytes": 64,
            "key_derivation_rounds": 200000,
        },
        "pipeline": {
            "width": "byte",
            "ops": ["shuffle", "diffuse", "avalanche", "chacha_aead"],
        },
        "outputs": {
            "types": comp.get("build", {}).get("types",
                       ["shared", "sealed", "c_header", "python"]),
            "sealed": {
                "key_env": comp.get("key_env", "GC_LIBRARY_KEY"),
                "keep_plain": False,
            },
        },
    }


def generate_transform_component(comp: Dict, name: str) -> Dict:
    """Generate a gen_data_component definition for transforms."""
    transforms = comp.get("transforms") or []
    publish = comp.get("publish") or {}

    gdc_def = {
        "metadata": {
            "name": name,
            "version": comp.get("version", "1.0.0"),
            "kind": "library_component",
            "description": comp.get("description", "Transform component"),
        },
        "transforms": [],
        "publish": publish,
        "build": {
            "target": "linux",
            "compiler": "gcc",
            "configuration": "Release",
            "output_type": "shared",
            "dependencies": ["cppux"],
        },
    }

    for transform in transforms:
        gdc_def["transforms"].append({
            "name": transform.get("name", "transform"),
            "inputs": transform.get("inputs", []),
            "output_format": transform.get("output_format", "json"),
            "template": transform.get("template", ""),
        })

    return gdc_def


# ---------------------------------------------------------------------------
# Browser generation
# ---------------------------------------------------------------------------

def emit_browser(spec: Dict, out_dir: Path, name: str, diag: Diag):
    """Emit browser application based on configuration."""
    browser = spec.get("browser") or {}
    if not browser:
        diag.note("no browser section; skipping")
        return

    engine = browser.get("engine", "cef")
    output = browser.get("output", "application")

    if engine == "cef":
        emit_cef_browser(spec, out_dir, name, diag)
    elif engine == "firefox":
        emit_firefox_extension(spec, out_dir, name, diag)
    elif engine == "embedded":
        emit_embedded_browser(spec, out_dir, name, diag)

    if output == "both" and engine != "embedded":
        emit_embedded_browser(spec, out_dir, name, diag)


def emit_cef_browser(spec: Dict, out_dir: Path, name: str, diag: Diag):
    """Emit CEF-based browser application."""
    browser = spec.get("browser") or {}
    cef = browser.get("cef") or {}
    target = browser.get("target") or {}

    browser_dir = out_dir / "browser"
    browser_dir.mkdir(parents=True, exist_ok=True)

    app_code = f'''// =============================================================================
// {name}_browser.cpp — CEF-based browser with CPPUX binary stream support
// Generated by gen_webserver.py v{VERSION}
// =============================================================================

#include <string>
#include <memory>
#include <thread>

#include "include/cef_app.h"
#include "include/cef_browser.h"
#include "include/cef_client.h"
#include "include/cef_scheme.h"
#include "include/wrapper/cef_helpers.h"

#include "{name}_binary_stream.hpp"

namespace {name} {{

struct BrowserConfig {{
    std::string server_host = "{target.get('server_host', 'localhost')}";
    uint16_t http_port = {target.get('http_port', 8080)};
    uint16_t https_port = {target.get('https_port', 8443)};
    uint16_t binary_port = {target.get('binary_port', 9090)};
    uint16_t encrypted_port = {target.get('encrypted_port', 9443)};

    std::string cache_path = "{cef.get('cache_path', '/tmp/lowl_browser/cache')}";
    std::string user_agent = "{cef.get('user_agent', 'LOWL Browser/1.0')}";
    bool sandbox = {str(cef.get('sandbox', True)).lower()};
    bool gpu_acceleration = {str(cef.get('gpu_acceleration', True)).lower()};
}};

class CPPUXSchemeHandler : public CefResourceHandler {{
public:
    CPPUXSchemeHandler(const BrowserConfig& config) : config_(config) {{}}

    bool Open(CefRefPtr<CefRequest> request, bool& handle_request,
             CefRefPtr<CefCallback> callback) override {{
        handle_request = true;
        return true;
    }}

    void GetResponseHeaders(CefRefPtr<CefResponse> response,
                           int64& response_length,
                           CefString& redirectUrl) override {{
        response->SetMimeType("application/octet-stream");
        response->SetStatus(200);
        response_length = -1;
    }}

    bool Read(void* data_out, int bytes_to_read, int& bytes_read,
             CefRefPtr<CefResourceReadCallback> callback) override {{
        bytes_read = 0;
        return false;
    }}

    void Cancel() override {{}}

private:
    BrowserConfig config_;
    IMPLEMENT_REFCOUNTING(CPPUXSchemeHandler);
}};

class CPPUXSchemeHandlerFactory : public CefSchemeHandlerFactory {{
public:
    CPPUXSchemeHandlerFactory(const BrowserConfig& config) : config_(config) {{}}

    CefRefPtr<CefResourceHandler> Create(
        CefRefPtr<CefBrowser> browser,
        CefRefPtr<CefFrame> frame,
        const CefString& scheme_name,
        CefRefPtr<CefRequest> request) override {{
        return new CPPUXSchemeHandler(config_);
    }}

private:
    BrowserConfig config_;
    IMPLEMENT_REFCOUNTING(CPPUXSchemeHandlerFactory);
}};

class BrowserClient : public CefClient,
                      public CefLifeSpanHandler {{
public:
    BrowserClient(const BrowserConfig& config) : config_(config) {{}}

    CefRefPtr<CefLifeSpanHandler> GetLifeSpanHandler() override {{
        return this;
    }}

private:
    BrowserConfig config_;
    IMPLEMENT_REFCOUNTING(BrowserClient);
}};

class BrowserApp : public CefApp {{
public:
    BrowserApp(const BrowserConfig& config) : config_(config) {{}}

private:
    BrowserConfig config_;
    IMPLEMENT_REFCOUNTING(BrowserApp);
}};

}} // namespace {name}

int main(int argc, char* argv[]) {{
    {name}::BrowserConfig config;

    CefMainArgs main_args(argc, argv);
    CefRefPtr<{name}::BrowserApp> app(new {name}::BrowserApp(config));

    int exit_code = CefExecuteProcess(main_args, app, nullptr);
    if (exit_code >= 0) {{
        return exit_code;
    }}

    CefSettings settings;
    CefString(&settings.cache_path).FromString(config.cache_path);
    CefString(&settings.user_agent).FromString(config.user_agent);
    settings.no_sandbox = !config.sandbox;

    CefInitialize(main_args, settings, app, nullptr);

    CefRegisterSchemeHandlerFactory(
        "cppux", "", new {name}::CPPUXSchemeHandlerFactory(config));
    CefRegisterSchemeHandlerFactory(
        "lowl", "", new {name}::CPPUXSchemeHandlerFactory(config));

    CefWindowInfo window_info;
    window_info.SetAsChild(nullptr, CefRect(0, 0, 1280, 720));

    CefBrowserSettings browser_settings;

    std::string start_url = "http://" + config.server_host + ":" +
                           std::to_string(config.http_port) + "/";

    CefBrowserHost::CreateBrowser(
        window_info,
        new {name}::BrowserClient(config),
        start_url,
        browser_settings,
        nullptr,
        nullptr);

    CefRunMessageLoop();
    CefShutdown();

    return 0;
}}
'''

    (browser_dir / f"{name}_browser.cpp").write_text(app_code, encoding="utf-8")

    cmake_code = f'''cmake_minimum_required(VERSION 3.16)
project({name}_browser VERSION 1.0.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

set(CEF_ROOT "{spec.get('build', {}).get('cef_source', '/opt/cef')}")
find_package(CEF REQUIRED PATHS ${{CEF_ROOT}})

add_executable({name}_browser
    {name}_browser.cpp
    ../{name}_binary_stream.cpp
)

target_include_directories({name}_browser PRIVATE
    ${{CEF_INCLUDE_DIRS}}
    ${{CMAKE_CURRENT_SOURCE_DIR}}/..
)

target_link_libraries({name}_browser PRIVATE
    ${{CEF_LIBRARIES}}
    pthread
    dl
)

install(TARGETS {name}_browser RUNTIME DESTINATION bin)
'''

    (browser_dir / "CMakeLists.txt").write_text(cmake_code, encoding="utf-8")
    diag.note("emitted CEF browser application")


def emit_firefox_extension(spec: Dict, out_dir: Path, name: str, diag: Diag):
    """Emit Firefox WebExtension with native messaging."""
    browser = spec.get("browser") or {}
    firefox = browser.get("firefox") or {}
    target = browser.get("target") or {}

    ext_dir = out_dir / "browser" / "firefox_extension"
    ext_dir.mkdir(parents=True, exist_ok=True)

    manifest = {
        "manifest_version": 2,
        "name": "LOWL Browser",
        "version": "1.0.0",
        "description": "LOWL browser extension with CPPUX binary stream support",
        "browser_specific_settings": {
            "gecko": {
                "id": firefox.get("extension_id", "lowl@amatarazzo.consulting")
            }
        },
        "permissions": firefox.get("permissions", ["nativeMessaging"]),
        "background": {
            "scripts": ["background.js"]
        },
        "content_scripts": firefox.get("content_scripts", []),
    }

    (ext_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8")

    bg_code = f'''const NATIVE_HOST = "{firefox.get('native_messaging', {}).get('host', 'lowl_native_host')}";
let port = null;

function connectNative() {{
    port = browser.runtime.connectNative(NATIVE_HOST);
    port.onMessage.addListener((message) => {{
        if (message.type === 'binary_frame') {{
            browser.tabs.query({{}}, (tabs) => {{
                tabs.forEach(tab => {{
                    browser.tabs.sendMessage(tab.id, {{
                        type: 'cppux_frame',
                        data: message.data
                    }});
                }});
            }});
        }}
    }});
}}

connectNative();
'''

    (ext_dir / "background.js").write_text(bg_code, encoding="utf-8")
    diag.note("emitted Firefox extension")


def emit_embedded_browser(spec: Dict, out_dir: Path, name: str, diag: Diag):
    """Emit embedded cppux browser component."""
    browser = spec.get("browser") or {}
    embedded = browser.get("embedded") or {}
    target = browser.get("target") or {}

    embed_dir = out_dir / "browser" / "embedded"
    embed_dir.mkdir(parents=True, exist_ok=True)

    code = f'''// =============================================================================
// {name}_embedded_browser.hpp — Embedded cppux browser component
// Generated by gen_webserver.py v{VERSION}
// =============================================================================

#pragma once

#include <string>
#include <memory>

#include <cppux/plugin_sdk.h>
#include <cppux/widget.hpp>

#include "{name}_binary_stream.hpp"

namespace {name} {{

struct EmbeddedConfig {{
    std::string title = "{embedded.get('window', {}).get('title', 'LOWL Desktop')}";
    int width = {embedded.get('window', {}).get('width', 1280)};
    int height = {embedded.get('window', {}).get('height', 720)};
    bool resizable = {str(embedded.get('window', {}).get('resizable', True)).lower()};

    std::string server_host = "{target.get('server_host', 'localhost')}";
    uint16_t http_port = {target.get('http_port', 8080)};
    uint16_t binary_port = {target.get('binary_port', 9090)};
}};

class EmbeddedBrowser {{
public:
    EmbeddedBrowser(const EmbeddedConfig& config) : config_(config) {{}}

    bool initialize() {{ return true; }}
    void run() {{}}
    void shutdown() {{}}

private:
    EmbeddedConfig config_;
}};

}} // namespace {name}
'''

    (embed_dir / f"{name}_embedded_browser.hpp").write_text(code, encoding="utf-8")
    diag.note("emitted embedded cppux browser component")


# ---------------------------------------------------------------------------
# Desktop widget generation
# ---------------------------------------------------------------------------

def emit_desktop_widget(spec: Dict, out_dir: Path, name: str, diag: Diag):
    """Emit desktop widget application."""
    browser = spec.get("browser") or {}
    if not browser:
        return

    target = browser.get("target") or {}

    widget_dir = out_dir / "widgets"
    widget_dir.mkdir(parents=True, exist_ok=True)

    code = f'''// =============================================================================
// {name}_widget.cpp — Desktop widget with CPPUX binary stream
// Generated by gen_webserver.py v{VERSION}
// =============================================================================

#include <string>
#include <memory>
#include <thread>
#include <chrono>

#include <cppux/plugin_sdk.h>
#include <cppux/widget.hpp>
#include <cppux/window.hpp>

#include "{name}_binary_stream.hpp"

namespace {name} {{

struct WidgetConfig {{
    std::string title = "Dashboard Widget";
    std::string server_host = "{target.get('server_host', 'localhost')}";
    uint16_t binary_port = {target.get('binary_port', 9090)};
    std::string stream_path = "/ux/dashboard";
    int width = 400;
    int height = 300;
}};

class DesktopWidget {{
public:
    DesktopWidget(const WidgetConfig& config)
        : config_(config), running_(false) {{}}

    ~DesktopWidget() {{
        shutdown();
    }}

    bool initialize() {{
        // Create cppux window (always-on-top, no decorations)
        window_ = std::make_unique<cppux::Window>();
        window_->set_title(config_.title);
        window_->set_size(config_.width, config_.height);
        window_->set_flags(cppux::WindowFlags::ALWAYS_ON_TOP);

        // Create binary stream connection
        connection_ = std::make_unique<BinaryStreamConnection>(
            -1, config_.server_host);

        return true;
    }}

    void run() {{
        if (!connection_->perform_handshake()) {{
            return;
        }}

        running_ = true;

        while (running_) {{
            // Poll for events
            window_->poll_events();

            // Receive frames
            FrameHeader header;
            std::vector<uint8_t> payload;
            if (connection_->receive_frame(header, payload)) {{
                on_frame_received(header, payload);
            }}

            // Render at 60fps
            std::this_thread::sleep_for(std::chrono::milliseconds(16));
        }}

        connection_->close();
    }}

    void shutdown() {{
        running_ = false;
    }}

private:
    void on_frame_received(const FrameHeader& header,
                          const std::vector<uint8_t>& payload) {{
        switch (header.type) {{
            case FrameType::RENDER_DATA:
                // Update widget tree
                break;
            case FrameType::EVENT:
                // Handle event
                break;
            default:
                break;
        }}
    }}

    WidgetConfig config_;
    std::unique_ptr<cppux::Window> window_;
    std::unique_ptr<BinaryStreamConnection> connection_;
    std::atomic<bool> running_;
}};

}} // namespace {name}

int main(int argc, char* argv[]) {{
    {name}::WidgetConfig config;

    // Parse command line
    for (int i = 1; i < argc; i++) {{
        std::string arg = argv[i];
        if (arg == "--host" && i + 1 < argc) {{
            config.server_host = argv[++i];
        }} else if (arg == "--port" && i + 1 < argc) {{
            config.binary_port = static_cast<uint16_t>(std::stoi(argv[++i]));
        }} else if (arg == "--path" && i + 1 < argc) {{
            config.stream_path = argv[++i];
        }} else if (arg == "--width" && i + 1 < argc) {{
            config.width = std::stoi(argv[++i]);
        }} else if (arg == "--height" && i + 1 < argc) {{
            config.height = std::stoi(argv[++i]);
        }}
    }}

    {name}::DesktopWidget widget(config);

    if (!widget.initialize()) {{
        return 1;
    }}

    widget.run();
    widget.shutdown();

    return 0;
}}
'''

    (widget_dir / f"{name}_widget.cpp").write_text(code, encoding="utf-8")
    diag.note("emitted desktop widget")


# ---------------------------------------------------------------------------
# describe.json emission
# ---------------------------------------------------------------------------

def emit_describe(spec: Dict, out_dir: Path, name: str, diag: Diag):
    """Emit the ABI contract manifest."""
    server = spec.get("server") or {}
    routes = spec.get("routes") or []
    listeners = spec.get("listeners") or []

    describe = {
        "abi": 1,
        "name": name,
        "version": server.get("version", "1.0.0"),
        "kind": "webserver_component",
        "language": server.get("language", "c++"),
        "subsystems": ["http", "https", "security", "scripting", "transforms",
                      "binary_streams"],
        "listeners": len(listeners),
        "routes": [r.get("path") for r in routes],
        "methods": {
            "handle_request": {
                "signature": "(object) -> object",
                "async": True,
            },
            "list_routes": {
                "signature": "() -> object",
                "async": False,
            },
            "start": {
                "signature": "() -> bool",
                "async": False,
            },
            "stop": {
                "signature": "() -> void",
                "async": False,
            },
        },
    }

    (out_dir / "describe.json").write_text(
        json.dumps(describe, indent=2) + "\n", encoding="utf-8")
    diag.note("emitted describe.json")


# ---------------------------------------------------------------------------
# Build orchestration
# ---------------------------------------------------------------------------

def build_component(ctx: Dict, spec: Dict, out_dir: Path, name: str, diag: Diag) -> bool:
    """Build the component using the appropriate toolchain."""
    build = spec.get("build") or {}
    language = str(spec.get("server", {}).get("language", "c++")).lower()

    if language == "c++":
        return build_cpp(ctx, spec, out_dir, name, diag)
    elif language == "python":
        diag.note("python output requires no compilation")
        return True
    elif language == "java":
        diag.note("java build not yet implemented")
        return True

    return False


def build_cpp(ctx: Dict, spec: Dict, out_dir: Path, name: str, diag: Diag) -> bool:
    """Build C++ component with CMake."""
    build = spec.get("build") or {}
    compiler = build.get("compiler", "gcc")
    configuration = build.get("configuration", "Release")

    build_dir = out_dir / "build"
    build_dir.mkdir(exist_ok=True)

    cmake_args = ["cmake", "-S", str(out_dir), "-B", str(build_dir)]

    if compiler == "clang":
        cmake_args += ["-DCMAKE_C_COMPILER=clang", "-DCMAKE_CXX_COMPILER=clang++"]

    cmake_args += ["-DCMAKE_BUILD_TYPE=" + configuration]

    result = subprocess.run(cmake_args, capture_output=True, text=True)
    if result.returncode != 0:
        diag.error("B001", "cmake configure failed: %s" % result.stderr)
        return False

    build_args = ["cmake", "--build", str(build_dir), "--config", configuration]

    result = subprocess.run(build_args, capture_output=True, text=True)
    if result.returncode != 0:
        diag.error("B002", "cmake build failed: %s" % result.stderr)
        return False

    diag.note("build successful: %s" % build_dir)
    return True


def seal_component(ctx: Dict, spec: Dict, out_dir: Path, name: str, diag: Diag) -> bool:
    """Seal the component using genetic_cipher."""
    build = spec.get("build") or {}
    cipher_component = build.get("cipher_component")

    if not cipher_component:
        diag.warn("S001", "no cipher_component specified; skipping sealing")
        return True

    gcgen = ctx.get("gcgen", "gcgen.py")

    result = subprocess.run([
        sys.executable, gcgen,
        "--input", str(ctx.get("spec_dir", ".")) / cipher_component,
        "--include", str(ctx.get("cipher_repo", ".")),
        "--out", str(out_dir / "sealed"),
        "--build"
    ], capture_output=True, text=True)

    if result.returncode != 0:
        diag.error("S002", "gcgen sealing failed: %s" % result.stderr)
        return False

    diag.note("component sealed successfully")
    return True


# ---------------------------------------------------------------------------
# Main emission pipeline
# ---------------------------------------------------------------------------

def emit_all(ctx: Dict, spec: Dict, out_dir: Path, diag: Diag) -> bool:
    """Emit all files including binary streams, components, and browser."""
    server = spec.get("server") or {}
    name = server.get("name", "webserver")
    language = str(server.get("language", "c++")).lower()

    if language == "c++":
        emit_cpp(spec, out_dir, name, diag)
    else:
        diag.error("E001", "unsupported language: %s" % language)
        return False

    emit_binary_stream(spec, out_dir, name, diag)

    components = register_components(spec, out_dir, name, diag)

    if spec.get("browser"):
        emit_browser(spec, out_dir, name, diag)

    emit_desktop_widget(spec, out_dir, name, diag)

    emit_describe(spec, out_dir, name, diag)

    manifest = {
        "server": name,
        "components": components,
        "listeners": len(spec.get("listeners") or []),
        "binary_streams": any(l.get("protocol") in ("cppux_binary", "cppux_encrypted")
                             for l in spec.get("listeners") or []),
        "browser": bool(spec.get("browser")),
    }

    (out_dir / "component_manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8")

    return True


# ---------------------------------------------------------------------------
# CLI commands
# ---------------------------------------------------------------------------

def load_definition(path: str) -> Dict:
    """Load and parse the YAML definition."""
    p = Path(path)
    if not p.is_file():
        raise Fail(EXIT_USAGE, "E100: definition not found: %s" % path)

    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise Fail(EXIT_DEF, "E101: YAML parse error: %s" % e)

    if not isinstance(data, dict):
        raise Fail(EXIT_DEF, "E102: definition must be a YAML mapping")

    return data


def cmd_emit(args) -> int:
    """Emit sources only."""
    spec = load_definition(args.definition)
    diag = Diag()

    if not validate_definition(spec, diag):
        diag.render(args.verbose)
        return EXIT_DEF

    out_dir = Path(args.out) if args.out else Path("gen") / spec.get("server", {}).get("name", "webserver")

    ctx = {
        "spec_dir": Path(args.definition).parent,
        "cipher_repo": args.cipher_repo,
        "gcgen": args.gcgen,
    }

    if not emit_all(ctx, spec, out_dir, diag):
        diag.render(args.verbose)
        return EXIT_DEF

    diag.render(args.verbose)
    print("emitted to: %s" % out_dir)
    return EXIT_OK


def cmd_build(args) -> int:
    """Emit and build."""
    spec = load_definition(args.definition)
    diag = Diag()

    if not validate_definition(spec, diag):
        diag.render(args.verbose)
        return EXIT_DEF

    out_dir = Path(args.out) if args.out else Path("gen") / spec.get("server", {}).get("name", "webserver")

    ctx = {
        "spec_dir": Path(args.definition).parent,
        "cipher_repo": args.cipher_repo,
        "gcgen": args.gcgen,
    }

    if not emit_all(ctx, spec, out_dir, diag):
        diag.render(args.verbose)
        return EXIT_DEF

    server = spec.get("server") or {}
    name = server.get("name", "webserver")

    if not build_component(ctx, spec, out_dir, name, diag):
        diag.render(args.verbose)
        return EXIT_BUILD

    build = spec.get("build") or {}
    if build.get("sealed") or build.get("cipher_component"):
        if not seal_component(ctx, spec, out_dir, name, diag):
            diag.render(args.verbose)
            return EXIT_BUILD

    diag.render(args.verbose)
    print("built: %s" % out_dir)
    return EXIT_OK


def cmd_lint(args) -> int:
    """Validate definition without building."""
    spec = load_definition(args.definition)
    diag = Diag()

    validate_definition(spec, diag)
    diag.render(True)

    if diag.ok():
        print("lint: OK")
        return EXIT_OK
    return EXIT_LINT


def cmd_template(args) -> int:
    """Emit a template definition."""
    template = f'''# =============================================================================
# webserver.yaml — gen_webserver definition template
# Generated by gen_webserver.py v{VERSION}
# =============================================================================

server:
  name: my_webserver
  version: 1.0.0
  language: c++  # c++ | python | java

listeners:
  - protocol: http
    port: 8080
    bind: 0.0.0.0
  - protocol: https
    port: 8443
    bind: 0.0.0.0
    tls:
      cert: vault://certs/server
      key: vault://certs/server_key
      ca: vault://certs/ca
      verify: full
  - protocol: cppux_binary
    port: 9090
    bind: 0.0.0.0
    binary_format: cppux/v2
    compression: zstd
    max_frame_size: 16MiB

components:
  - name: db_gateway
    kind: database_connectivity
    backends:
      - name: local_store
        driver: mapdb
        uri: /var/lib/lowl/web.db

routes:
  - path: /
    handler: index
    methods: [GET]
  - path: /api/data
    handler: data_api
    backend: local_store
    methods: [GET, POST]

binary_routes:
  - path: /ux/render
    handler: cppux_render
    stream_type: render

security:
  authentication:
    - type: token
      vault: vault://auth/tokens
  rate_limit:
    rps: 100
    burst: 200
  headers:
    preset: strict

scripting:
  engines:
    - name: cxscript
      mode: hybrid
      sandbox: strict
      fuel_limit: 300000
    - name: template
      mode: vm
      sandbox: strict

browser:
  engine: cef
  output: application
  target:
    server_host: localhost
    http_port: 8080
    binary_port: 9090
  cef:
    version: "120.0"
    sandbox: true
    gpu_acceleration: true

build:
  language: c++
  target: linux
  compiler: gcc
  configuration: Release
  output_type: shared
  cipher_repo: ../genetic_cipher
  cef_source: /opt/cef
'''

    dest = Path(args.output)
    if dest.exists() and not args.force:
        raise Fail(EXIT_USAGE, "E103: %s exists; pass --force to overwrite" % dest)

    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(template, encoding="utf-8")
    print("template -> %s" % dest)
    return EXIT_OK


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        prog="gen_webserver",
        description="YAML-driven web server component factory.")

    ap.add_argument("--version", action="version", version=VERSION)

    sub = ap.add_subparsers(dest="cmd", required=True)

    # emit
    p = sub.add_parser("emit", help="emit sources only")
    p.add_argument("definition", help="YAML definition file")
    p.add_argument("-o", "--out", help="output directory")
    p.add_argument("--cipher-repo", help="path to genetic_cipher repo")
    p.add_argument("--gcgen", default="gcgen.py", help="path to gcgen.py")
    p.add_argument("--verbose", action="store_true")
    p.set_defaults(fn=cmd_emit)

    # build
    p = sub.add_parser("build", help="emit and build")
    p.add_argument("definition", help="YAML definition file")
    p.add_argument("-o", "--out", help="output directory")
    p.add_argument("--cipher-repo", help="path to genetic_cipher repo")
    p.add_argument("--gcgen", default="gcgen.py", help="path to gcgen.py")
    p.add_argument("--verbose", action="store_true")
    p.set_defaults(fn=cmd_build)

    # lint
    p = sub.add_parser("lint", help="validate definition")
    p.add_argument("definition", help="YAML definition file")
    p.set_defaults(fn=cmd_lint)

    # template
    p = sub.add_parser("template", help="emit a template definition")
    p.add_argument("-o", "--output", default="webserver.yaml")
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_template)

    args = ap.parse_args(argv)

    try:
        return args.fn(args)
    except Fail as f:
        sys.stderr.write("\n%s\n" % f.message)
        return f.code
    except KeyboardInterrupt:
        sys.stderr.write("\ninterrupted\n")
        return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
