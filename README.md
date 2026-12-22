# gen_webserver

<p align="center">
  <img src="https://img.shields.io/badge/version-1.0.0-blue" alt="Version">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="License">
  <img src="https://img.shields.io/badge/python-3.9+-yellow" alt="Python">
  <img src="https://img.shields.io/badge/platform-linux%20%7C%20windows%20%7C%20macos-lightgrey" alt="Platform">
  <img src="https://img.shields.io/badge/build-passing-brightgreen" alt="Build">
  <img src="https://img.shields.io/badge/docs-genwebserver%2Fv1-orange" alt="Schema">
</p>

<p align="center">
  <img src="assets/gen_webserver_logo.png" alt="gen_webserver" width="200">
</p>

<h1 align="center">gen_webserver</h1>

<p align="center">
  <strong>YAML-driven web server component factory</strong><br>
  One definition → compiled web server with HTTP/HTTPS, CPPUX binary streams,<br>
  security middleware, safe scripting, database connectivity, and browser generation.
</p>

<p align="center">
  <a href="#quick-start">Quick Start</a> •
  <a href="#examples">Examples</a> •
  <a href="#yaml-reference">Reference</a> •
  <a href="#cli">CLI</a> •
  <a href="#architecture">Architecture</a>
</p>


## What It Does

**gen_webserver** reads a single YAML definition and manufactures a complete, compiled web server component. Unlike traditional web frameworks where you write server code by hand, gen_webserver *generates* the server from a declarative specification.

```
webserver.yaml ──▶ gen_webserver.py ──▶ C++ source ──▶ compiled .so/.dll/.dylib
                                         ├── HTTP/HTTPS listeners
                                         ├── CPPUX binary streams
                                         ├── Security middleware
                                         ├── Script engines
                                         ├── Database connectors
                                         └── Browser applications
```

### Key Capabilities

| Capability | Description |
|-----------|-------------|
| **HTTP/HTTPS** | Standard web server with TLS, mTLS, rate limiting |
| **CPPUX Binary Streams** | Native binary protocol on dedicated ports for real-time UX rendering |
| **Encrypted Channels** | gen_cipher sealed streams with mutual handshake |
| **Database Connectivity** | Auto-generated components for MapDB, SQLite, PostgreSQL, MySQL |
| **Safe Scripting** | Sandboxed CXScript, LOWL, and template engines with fuel limits |
| **Browser Generation** | CEF (Chrome), Firefox extension, or embedded cppux browser |
| **Desktop Widgets** | Always-on-top widgets fed by binary streams |
| **Sealed Components** | genetic_cipher sealed output with hash-pinned loaders |

### Why Not Just Use a Framework?

Traditional frameworks (Express, Flask, Spring) require you to write server logic. gen_webserver generates the *entire server* from a specification:

- **No boilerplate** — routes, security, transforms are declared, not coded
- **Binary streams** — native cppux protocol without WebSocket overhead
- **Integrated security** — mTLS, tokens, rate limiting declared in YAML
- **Component output** — produces a cppux plugin loadable by any cppux runtime
- **Browser output** — generates a browser application that consumes your binary streams

---

## Installation

```bash
# Clone the repository
git clone https://github.com/amatarazzoconsulting/gen_webserver.git
cd gen_webserver

# Install Python dependency
pip install pyyaml

# Verify installation
python gen_webserver.py --version
# gen_webserver 1.0.0

# Generate a template to get started
python gen_webserver.py template -o my_server.yaml
```

### Requirements

- Python 3.9+
- PyYAML (`pip install pyyaml`)
- C++20 compiler (gcc 10+, clang 12+, MSVC 19.29+)
- CMake 3.16+
- OpenSSL 3.0+

### Optional Dependencies

| Dependency | Required For |
|-----------|-------------|
| [genetic_cipher](https://github.com/amatarazzoconsulting/genetic_cipher) | Encrypted streams, sealed output |
| [gen_data_component](https://github.com/amatarazzoconsulting/gen_data_component) | Database connectivity components |
| [cppux](https://github.com/amatarazzoconsulting/cppux) | Binary stream rendering, embedded browser |
| CEF 120+ | CEF browser generation |

---

## Quick Start

### 1. Generate a Template

```bash
python gen_webserver.py template -o my_server.yaml
```

### 2. Validate the Definition

```bash
python gen_webserver.py lint my_server.yaml
# lint: OK
```

### 3. Emit Source Files

```bash
python gen_webserver.py emit my_server.yaml -o gen/
# emitted gen/my_server.hpp
# emitted gen/my_server.cpp
# emitted gen/my_server_abi.cpp
# emitted gen/CMakeLists.txt
# emitted gen/describe.json
```

### 4. Build

```bash
python gen_webserver.py build my_server.yaml -o gen/
# build successful: gen/build
```

### 5. Run the Generated Server

```bash
cd gen/build
./libmy_server.so  # or load via cppux runtime
```

---

## Examples

### Example 1: Minimal HTTP Server

The simplest possible web server — one HTTP listener, one route.

```yaml
server:
  name: hello_server
  version: 1.0.0
  language: c++

listeners:
  - protocol: http
    port: 8080
    bind: 0.0.0.0

routes:
  - path: /
    handler: index
    methods: [GET]
  - path: /api/health
    handler: health_check
    methods: [GET]

build:
  language: c++
  target: linux
  compiler: gcc
  configuration: Release
  output_type: shared
```

```bash
python gen_webserver.py build hello.yaml -o gen/
```

### Example 2: HTTPS Server with SQLite Database

A secure server with database-backed API endpoints.

```yaml
server:
  name: user_api
  version: 1.0.0
  language: c++

listeners:
  - protocol: https
    port: 8443
    bind: 0.0.0.0
    tls:
      cert: vault://certs/server
      key: vault://certs/server_key
      ca: vault://certs/ca
      verify: full

routes:
  - path: /api/users
    handler: list_users
    backend: users_db
    methods: [GET]
  - path: /api/users/{id}
    handler: get_user
    backend: users_db
    methods: [GET]
  - path: /api/users
    handler: create_user
    backend: users_db
    methods: [POST]

backends:
  - name: users_db
    driver: sqlite
    uri: /var/lib/user_api/users.db

components:
  - name: users_service
    kind: database_connectivity
    backends:
      - name: users_db
        driver: sqlite
        uri: /var/lib/user_api/users.db
    publish:
      abi:
        methods:
          - { name: query, signature: "(string, object) -> object", async: true }
          - { name: execute, signature: "(string, object) -> bool", async: false }

security:
  authentication:
    - type: token
      vault: vault://auth/api_tokens
  rate_limit:
    rps: 100
    burst: 200
  headers:
    preset: strict

build:
  language: c++
  target: linux
  compiler: gcc
  configuration: Release
  output_type: shared
```

### Example 3: Binary Stream Server with Dashboard Widget

A server that streams real-time dashboards to a desktop widget over the CPPUX binary protocol.

```yaml
server:
  name: dashboard_server
  version: 1.0.0
  language: c++

listeners:
  - protocol: http
    port: 8080
    bind: 127.0.0.1
  - protocol: cppux_binary
    port: 9090
    bind: 127.0.0.1
    binary_format: cppux/v2
    compression: zstd
    max_frame_size: 16MiB

routes:
  - path: /api/metrics
    handler: get_metrics
    backend: metrics_db
    methods: [GET]

binary_routes:
  - path: /ux/dashboard
    handler: dashboard_stream
    stream_type: render
    direction: server_to_client
    backends: [metrics_db]
  - path: /ux/events
    handler: event_stream
    stream_type: events
    direction: bidirectional

components:
  - name: metrics_store
    kind: database_connectivity
    backends:
      - name: metrics_db
        driver: mapdb
        uri: /var/lib/dashboard/metrics.db
        memory: { budget_bytes: 128MiB }

backends:
  - name: metrics_db
    driver: mapdb
    uri: /var/lib/dashboard/metrics.db

browser:
  engine: embedded
  output: application
  target:
    server_host: localhost
    http_port: 8080
    binary_port: 9090
  embedded:
    cppux_source: ../cppux-native
    window:
      title: "Metrics Dashboard"
      width: 800
      height: 600
      resizable: true
    panels:
      - { id: dashboard, type: cppux_stream, port: 9090, path: /ux/dashboard }

build:
  language: c++
  target: linux
  compiler: gcc
  configuration: Release
  output_type: binary
```

### Example 4: Encrypted Server with CEF Browser

A production server with encrypted binary streams, multiple databases, and a full browser application.

```yaml
server:
  name: secure_platform
  version: 2.0.0
  language: c++
  description: |
    Production platform with encrypted channels, analytics database,
    and CEF browser for data visualization.

listeners:
  - protocol: https
    port: 443
    bind: 0.0.0.0
    tls:
      cert: vault://certs/platform
      key: vault://certs/platform_key
      ca: vault://certs/ca
      verify: optional
    max_connections: 2000
    timeout: 60

  - protocol: cppux_encrypted
    port: 9443
    bind: 0.0.0.0
    cipher_component: ciphers/platform_stream.yaml
    binary_format: cppux/v2
    compression: zstd
    max_frame_size: 64MiB
    key_env: GC_PLATFORM_KEY
    handshake:
      mode: mutual
      rounds: 5
      timeout: 15s

routes:
  - path: /
    handler: index
    methods: [GET]
  - path: /api/v1/analytics
    handler: analytics_api
    backend: analytics_db
    methods: [GET, POST]
    requires_auth: true
  - path: /api/v1/users
    handler: users_api
    backend: users_db
    methods: [GET, POST, PUT, DELETE]
    requires_auth: true

binary_routes:
  - path: /ux/dashboard
    handler: dashboard_stream
    stream_type: render
    direction: server_to_client
    backends: [analytics_db]
  - path: /ux/reports
    handler: report_stream
    stream_type: data
    direction: server_to_client
    backends: [analytics_db]

components:
  - name: analytics_service
    kind: database_connectivity
    backends:
      - name: analytics_db
        driver: postgresql
        uri: host=analytics.internal;db=metrics
        credentials_env:
          PG_USER: vault://db/analytics_user
          PG_PASS: vault://db/analytics_pass

  - name: users_service
    kind: database_connectivity
    backends:
      - name: users_db
        driver: postgresql
        uri: host=users.internal;db=users
        credentials_env:
          PG_USER: vault://db/users_user
          PG_PASS: vault://db/users_pass

  - name: stream_cipher
    kind: gen_cipher
    cipher_definition: ciphers/platform_stream.yaml
    sealed: true
    key_env: GC_PLATFORM_KEY

security:
  authentication:
    - type: mtls
      listeners: [https, cppux_encrypted]
    - type: token
      vault: vault://auth/platform_tokens
      listeners: [https]
    - type: handshake
      listeners: [cppux_encrypted]
      rounds: 5
  rate_limit:
    rps: 500
    burst: 1000
  headers:
    preset: strict
  binary_stream:
    max_connections: 200
    frame_timeout: 60s
    require_handshake: true

scripting:
  engines:
    - name: cxscript
      mode: hybrid
      sandbox: strict
      fuel_limit: 1000000
      memory_limit: 256MiB
    - name: template
      mode: vm
      sandbox: strict

transforms:
  - name: analytics_response
    inputs: [data, period]
    output_format: json
    template: |
      {
        "period": "{{period}}",
        "data": {{data}},
        "generated_at": "{{timestamp}}"
      }

backends:
  - name: analytics_db
    driver: postgresql
    uri: host=analytics.internal;db=metrics
  - name: users_db
    driver: postgresql
    uri: host=users.internal;db=users

browser:
  engine: cef
  output: both
  target:
    server_host: platform.internal
    https_port: 443
    binary_port: 9443
  cef:
    version: "120.0"
    sandbox: true
    gpu_acceleration: true
    devtools: false
    cache_path: /opt/platform/browser/cache
    user_agent: "Platform Browser/2.0"
    custom_schemes:
      - { scheme: cppux, handler: cppux_binary_handler }
      - { scheme: platform, handler: platform_content_handler }
  embedded:
    cppux_source: ../cppux-native
    window:
      title: "Platform Dashboard"
      width: 1920
      height: 1080
      resizable: true
    panels:
      - { id: dashboard, type: cppux_stream, port: 9443, path: /ux/dashboard }
      - { id: reports, type: cppux_stream, port: 9443, path: /ux/reports }
  binary_rendering:
    protocol: cppux/v2
    decoder: builtin
    frame_buffer_size: 256MiB
    render_thread_count: 8
  packaging:
    icon: assets/platform_icon.png
    app_id: com.amatarazzo.platform
    category: Network
    desktop_file: true

build:
  language: c++
  target: linux
  compiler: gcc
  configuration: Release
  output_type: sealed
  cipher_repo: ../genetic_cipher
  cppux_source: ../cppux-native
  cef_source: /opt/cef
  sealed: true
  cipher_component: ciphers/platform_seal.yaml
  component_order:
    - stream_cipher
    - analytics_service
    - users_service
    - secure_platform
```

### Example 5: Firefox Extension with MySQL Backend

A web dashboard delivered as a Firefox extension with native messaging.

```yaml
server:
  name: metrics_dashboard
  version: 1.0.0
  language: c++

listeners:
  - protocol: https
    port: 8443
    bind: 0.0.0.0
    tls:
      cert: vault://certs/dashboard
      key: vault://certs/dashboard_key
  - protocol: cppux_binary
    port: 9090
    bind: 127.0.0.1

routes:
  - path: /api/metrics
    handler: get_metrics
    backend: metrics_db
    methods: [GET]
  - path: /api/reports
    handler: generate_report
    backend: metrics_db
    transform: report_json
    methods: [POST]

binary_routes:
  - path: /ux/live_metrics
    handler: live_metrics_stream
    stream_type: events
    direction: server_to_client
    backends: [metrics_db]

components:
  - name: metrics_store
    kind: database_connectivity
    backends:
      - name: metrics_db
        driver: mysql
        uri: host=mysql.internal;db=metrics
        credentials_env:
          MYSQL_USER: vault://db/metrics_user
          MYSQL_PASS: vault://db/metrics_pass

backends:
  - name: metrics_db
    driver: mysql
    uri: host=mysql.internal;db=metrics
    credentials_env:
      MYSQL_USER: vault://db/metrics_user
      MYSQL_PASS: vault://db/metrics_pass

transforms:
  - name: report_json
    inputs: [metrics, period, filters]
    output_format: json
    template: |
      {
        "period": "{{period}}",
        "filters": {{filters}},
        "metrics": {{metrics}}
      }

browser:
  engine: firefox
  output: application
  target:
    server_host: dashboard.internal
    https_port: 8443
    binary_port: 9090
  firefox:
    extension_id: metrics-dashboard@amatarazzo.consulting
    native_messaging:
      host: metrics_native_host
      path: /opt/metrics/bin/native_messaging
    permissions:
      - nativeMessaging
      - webRequest
      - tabs
      - storage
    content_scripts:
      - matches: ["https://dashboard.internal/*"]
        js: ["content.js"]
        run_at: document_idle

security:
  authentication:
    - type: token
      vault: vault://auth/dashboard_tokens
      listeners: [https]
  rate_limit:
    rps: 100
    burst: 200

build:
  language: c++
  target: linux
  compiler: gcc
  configuration: Release
  output_type: shared
```

---

## YAML Reference

### `server` — Identity and Language

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `name` | string | *required* | Component identifier. Must match `[a-zA-Z_][a-zA-Z0-9_]{0,63}` |
| `version` | string | `"1.0.0"` | Semantic version |
| `language` | string | `"c++"` | Output language: `c++`, `python`, `java` |
| `description` | string | — | Free text description |

### `listeners` — Network Endpoints

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `protocol` | string | *required* | `http`, `https`, `h2`, `h2c`, `cppux_binary`, `cppux_encrypted` |
| `port` | int | *required* | TCP port (1-65535) |
| `bind` | string | `"0.0.0.0"` | Bind address |
| `max_connections` | int | `1000` | Maximum concurrent connections |
| `timeout` | int | `30` | Connection timeout (seconds) |

#### TLS Options (for `https`, `h2`)

| Option | Type | Description |
|--------|------|-------------|
| `tls.cert` | string | Server certificate path (vault:// reference) |
| `tls.key` | string | Private key path (vault:// reference) |
| `tls.ca` | string | CA certificate for client verification |
| `tls.verify` | string | `none`, `optional`, `full` |

#### Binary Stream Options (for `cppux_binary`, `cppux_encrypted`)

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `binary_format` | string | `"cppux/v2"` | Protocol version |
| `compression` | string | `"none"` | `none`, `gzip`, `zstd`, `lz4` |
| `max_frame_size` | size | `"16MiB"` | Maximum frame payload |
| `keepalive` | duration | `"30s"` | Keepalive interval |
| `cipher_component` | string | — | Path to gcgen cipher definition |
| `key_env` | string | `"GC_STREAM_KEY"` | Environment variable for key |
| `handshake.mode` | string | `"none"` | `none`, `server`, `mutual` |
| `handshake.rounds` | int | `3` | Handshake rounds |
| `handshake.timeout` | duration | `"10s"` | Handshake timeout |

### `routes` — HTTP Route Handlers

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `path` | string | *required* | URL path (must start with `/`) |
| `handler` | string | *required* | Handler function name |
| `backend` | string | — | Backend name from `backends:` |
| `transform` | string | — | Transform name from `transforms:` |
| `script_engine` | string | — | Script engine from `scripting:` |
| `methods` | list | `[GET]` | HTTP methods |
| `requires_auth` | bool | `false` | Require authentication |
| `static_root` | string | — | Filesystem root for static files |

### `binary_routes` — Binary Stream Routes

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `path` | string | *required* | Stream path identifier |
| `handler` | string | *required* | Handler function name |
| `stream_type` | string | *required* | `render`, `events`, `data` |
| `direction` | string | `"bidirectional"` | `client_to_server`, `server_to_client`, `bidirectional` |
| `compression` | string | — | Override listener compression |
| `backends` | list | — | Backend names this route may access |

### `components` — Auto-Registered Components

| Option | Type | Description |
|--------|------|-------------|
| `name` | string | Component identifier |
| `kind` | string | `database_connectivity`, `gen_cipher`, `transform_component`, `generic` |
| `description` | string | Free text description |

For `database_connectivity`: `backends`, `publish`, `build`
For `gen_cipher`: `cipher_definition`, `sealed`, `key_env`, `terminals`
For `transform_component`: `transforms`, `publish`

### `security` — Authentication and Authorization

| Option | Type | Description |
|--------|------|-------------|
| `authentication[].type` | string | `mtls`, `token`, `basic`, `oauth2`, `apikey`, `handshake` |
| `authentication[].listeners` | list | Which listeners this applies to |
| `authentication[].vault` | string | Vault reference for tokens |
| `authorization.policy` | string | Policy source |
| `rate_limit.rps` | int | Requests per second (0 = disabled) |
| `rate_limit.burst` | int | Burst allowance |
| `headers.preset` | string | `strict`, `moderate`, `permissive` |
| `headers.custom` | map | Additional headers |
| `binary_stream.max_connections` | int | Max binary stream connections |
| `binary_stream.frame_timeout` | duration | Frame timeout |
| `binary_stream.require_handshake` | bool | Require handshake |

### `scripting` — Script Engines

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `engines[].name` | string | *required* | `cxscript`, `lowl`, `python`, `template` |
| `engines[].mode` | string | `"vm"` | `aot`, `vm`, `hybrid` |
| `engines[].sandbox` | string | `"strict"` | `strict`, `moderate`, `none` |
| `engines[].fuel_limit` | int | `300000` | Max execution steps |
| `engines[].memory_limit` | size | `"64MiB"` | Max memory |
| `engines[].timeout_ms` | int | `5000` | Execution timeout |
| `registry` | string | — | Script registry source |

### `transforms` — Data Transformation

| Option | Type | Description |
|--------|------|-------------|
| `name` | string | Transform identifier |
| `inputs` | list | Input names |
| `output_format` | string | `json`, `csv`, `yaml`, `xml`, `html`, `text` |
| `template` | string | Template with `{{placeholder}}` syntax |

### `backends` — Database Connections

| Option | Type | Description |
|--------|------|-------------|
| `name` | string | Backend identifier |
| `driver` | string | `mapdb`, `sqlite`, `postgresql`, `mysql`, `memory`, `csv`, `json`, `xml`, `yaml`, `ini` |
| `uri` | string | Connection string or file path |
| `credentials_env` | map | Environment variable names to vault references |
| `memory` | map | Memory governor configuration |
| `eviction` | string | `none`, `lru`, `fifo` (for memory driver) |
| `max_entries` | int | Max cache entries (for memory driver) |

### `browser` — Browser Application Generation

| Option | Type | Description |
|--------|------|-------------|
| `engine` | string | `cef`, `firefox`, `embedded` |
| `output` | string | `application`, `embedded_component`, `both` |
| `target.server_host` | string | Server hostname |
| `target.http_port` | int | HTTP port |
| `target.https_port` | int | HTTPS port |
| `target.binary_port` | int | Binary stream port |
| `target.encrypted_port` | int | Encrypted stream port |

#### CEF Options

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `cef.version` | string | `"120.0"` | CEF version |
| `cef.sandbox` | bool | `true` | Enable sandbox |
| `cef.gpu_acceleration` | bool | `true` | Enable GPU |
| `cef.devtools` | bool | `false` | Enable DevTools |
| `cef.cache_path` | string | — | Cache directory |
| `cef.user_agent` | string | — | Custom user agent |
| `cef.custom_schemes` | list | — | Custom URL schemes |

#### Firefox Options

| Option | Type | Description |
|--------|------|-------------|
| `firefox.extension_id` | string | Extension ID |
| `firefox.native_messaging.host` | string | Native messaging host name |
| `firefox.native_messaging.path` | string | Native messaging binary path |
| `firefox.permissions` | list | Extension permissions |
| `firefox.content_scripts` | list | Content script definitions |

#### Embedded Options

| Option | Type | Description |
|--------|------|-------------|
| `embedded.cppux_source` | string | Path to cppux source |
| `embedded.window.title` | string | Window title |
| `embedded.window.width` | int | Window width |
| `embedded.window.height` | int | Window height |
| `embedded.window.resizable` | bool | Resizable |
| `embedded.panels` | list | UI panel definitions |

#### Binary Rendering

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `binary_rendering.protocol` | string | `"cppux/v2"` | Binary protocol version |
| `binary_rendering.decoder` | string | `"builtin"` | `builtin`, `external` |
| `binary_rendering.frame_buffer_size` | size | `"64MiB"` | Frame buffer size |
| `binary_rendering.render_thread_count` | int | `4` | Render threads |

### `build` — Compilation Settings

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `language` | string | `"c++"` | `c++`, `python`, `java` |
| `target` | string | `"linux"` | `linux`, `windows`, `macos` |
| `compiler` | string | `"gcc"` | `gcc`, `clang`, `msvc` |
| `configuration` | string | `"Release"` | `Debug`, `Release`, `RelWithDebInfo`, `MinSizeRel` |
| `output_type` | string | `"shared"` | `shared`, `static`, `binary`, `sealed` |
| `cipher_repo` | string | — | Path to genetic_cipher |
| `cppux_source` | string | — | Path to cppux |
| `cef_source` | string | — | Path to CEF |
| `sealed` | bool | `false` | Seal the output |
| `cipher_component` | string | — | Cipher definition for sealing |
| `component_order` | list | — | Build order for components |

---

## CLI Reference

```bash
gen_webserver.py <command> [options]
```

### Commands

| Command | Description |
|---------|-------------|
| `emit` | Generate source files only |
| `build` | Generate and compile |
| `lint` | Validate definition without building |
| `template` | Emit a starter definition |

### Common Options

| Option | Description |
|--------|-------------|
| `-o, --out` | Output directory |
| `--cipher-repo` | Path to genetic_cipher repository |
| `--gcgen` | Path to gcgen.py |
| `--verbose` | Show detailed output |
| `--force` | Overwrite existing files |

### Examples

```bash
# Validate
python gen_webserver.py lint webserver.yaml

# Emit sources
python gen_webserver.py emit webserver.yaml -o gen/

# Build
python gen_webserver.py build webserver.yaml -o gen/ --cipher-repo ../genetic_cipher

# Generate template
python gen_webserver.py template -o my_server.yaml
```

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                        gen_webserver.py                              │
│  1. Load YAML    2. Validate    3. Generate Code    4. Build        │
└────────────────────────────┬────────────────────────────────────────┘
                             │
              ┌──────────────┼──────────────┐
              ▼              ▼              ▼
        ┌──────────┐  ┌──────────┐  ┌──────────────┐
        │ C++ Code │  │ Browser  │  │ Components   │
        │ Generation│  │ Generation│  │ Registration │
        └────┬─────┘  └────┬─────┘  └──────┬───────┘
             │             │               │
             ▼             ▼               ▼
        ┌──────────┐  ┌──────────┐  ┌──────────────┐
        │ .hpp     │  │ CEF App  │  │ gen_data_    │
        │ .cpp     │  │ Firefox  │  │ component    │
        │ _abi.cpp │  │ Embedded │  │ definitions  │
        │ CMake    │  │ Widget   │  │              │
        └──────────┘  └──────────┘  └──────────────┘
```

### Generated Output Structure

```
gen/
├── <name>.hpp                    # Main header
├── <name>.cpp                    # Implementation
├── <name>_abi.cpp                # cppux ABI bridge
├── <name>_binary_stream.hpp      # Binary stream protocol
├── CMakeLists.txt                # Build configuration
├── describe.json                 # ABI manifest
├── component_manifest.json       # Component inventory
├── components/                   # Auto-generated component definitions
│   ├── db_gateway.yaml
│   └── cipher_bridge.yaml
├── browser/                      # Browser applications
│   ├── <name>_browser.cpp        # CEF browser
│   ├── firefox_extension/        # Firefox extension
│   └── embedded/                 # Embedded cppux browser
├── widgets/                      # Desktop widgets
│   └── <name>_widget.cpp
└── build/                        # Compiled output
    └── lib<name>.so
```

---

## Binary Stream Protocol

The CPPUX binary protocol uses 24-byte frame headers:

```
Offset  Size  Field
0       4     Magic (0x43505558 = "CPUX")
4       2     Version
6       1     Frame Type
7       1     Compression
8       4     Payload Size
12      4     Stream ID
16      4     Sequence Number
20      4     CRC32 Checksum
24      ...   Payload
```

### Frame Types

| Type | Code | Direction | Purpose |
|------|------|-----------|---------|
| HANDSHAKE | 0x01 | Client → Server | Initiate connection |
| HANDSHAKE_ACK | 0x02 | Server → Client | Confirm connection |
| WIDGET_TREE | 0x10 | Server → Client | Full widget hierarchy |
| WIDGET_UPDATE | 0x11 | Server → Client | Partial update |
| EVENT | 0x20 | Client → Server | User input |
| RENDER_DATA | 0x41 | Server → Client | Render content |
| PING | 0xF0 | Bidirectional | Keepalive |
| PONG | 0xF1 | Bidirectional | Keepalive response |

---

## Integration

### With gen_data_component

Components with `kind: database_connectivity` generate definitions for [gen_data_component](https://github.com/amatarazzoconsulting/gen_data_component):

```bash
python gen_data_component.py components/db_gateway.yaml --build
```

### With genetic_cipher

Components with `kind: gen_cipher` generate definitions for [genetic_cipher](https://github.com/amatarazzoconsulting/genetic_cipher):

```bash
python tools/gcgen.py --input components/cipher_bridge.yaml \
    --include ../genetic_cipher --build
```

### With gen_kernel

Reference the web server in your gen_kernel system definition:

```yaml
services:
  gen_webserver:
    definition: webserver.yaml
    listeners: [{ protocol: http, port: 8080 }]
  enabled: [gen_webserver]
```

### With cppux

The generated component is a cppux plugin loadable by any cppux runtime:

```cpp
#include <cppux/plugin_sdk.h>

// Load the generated web server component
auto component = cppux::load_component("libmy_webserver.so");
component.call("my_webserver_component_create", "config.yaml");
component.call("my_webserver_component_start");
```

---

## Error Codes

| Code | Meaning |
|------|---------|
| W001 | Invalid server.name |
| W002 | Invalid server.language |
| W010 | No listeners defined |
| W011-W017 | Listener configuration errors |
| W020-W023 | Route configuration errors |
| W030 | Invalid authentication type |
| W040-W041 | Script engine errors |
| W050 | Invalid transform format |
| W060 | Invalid backend driver |
| W065 | Invalid component kind |
| W070-W076 | Build/browser configuration errors |
| B001-B002 | Build failures |
| S001-S002 | Sealing failures |

---

## Contributing

Pull requests welcome. Please run the validation before submitting:

```bash
python gen_webserver.py lint examples/*.yaml
```

---

## License

MIT — see [LICENSE](LICENSE)

---

## Related Projects

| Project | Description |
|---------|-------------|
| [gen_data_component](https://github.com/amatarazzoconsulting/gen_data_component) | YAML → C++ data components |
| [genetic_cipher](https://github.com/amatarazzoconsulting/genetic_cipher) | Genetic cipher component factory |
| [gen_kernel](https://github.com/amatarazzoconsulting/gen_kernel) | YAML-driven OS build factory |
| [cppux](https://github.com/amatarazzoconsulting/cppux) | Cross-platform C++ GUI runtime |

---

<p align="center">
  <sub>Part of the GenContainer family · (c) 2026 Anthony Matarazzo</sub>
</p>
```

This README provides:

1. **Badges** — Version, license, Python version, platform support, build status, schema version
2. **Brief description** — What the tool does and why you'd use it
3. **Five examples** — From minimal HTTP server to full production deployment with encrypted streams and CEF browser
4. **Complete YAML reference** — Every section and option documented in tables
5. **CLI reference** — All commands and options
6. **Architecture diagram** — How the tool works
7. **Binary protocol spec** — Frame format and types
8. **Integration guide** — How it connects to other tools in your ecosystem
9. **Error codes** — Complete reference
