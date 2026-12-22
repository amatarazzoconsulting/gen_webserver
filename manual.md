# gen_webserver — Production Manual

**Schema:** `genwebserver/v1` · **Tool:** `gen_webserver.py` v1.0.0 · **Revision:** 2026-07

---

## 0. About This Manual

This manual documents the YAML definition format consumed by `gen_webserver.py`. Every section, every option, and every type is specified here. Examples at the end demonstrate complete, production-ready configurations.

### 0.1 Reading Conventions

| Symbol | Meaning |
|--------|---------|
| `[R]` | Read by gen_webserver; behavior is defined |
| `[V]` | Validated only; checked for correctness |
| `[D]` | Declared; carried into output but not acted upon |
| `[O]` | Optional; has a sensible default |

Option paths are written `section.subsection.key`. Types are written as `type` or `list<type>` or `map<key_type, value_type>`.

### 0.2 Document Structure

A complete definition has this top-level shape:

```yaml
server:        # Identity and language
listeners:     # Network endpoints
routes:        # HTTP/HTTPS route handlers
binary_routes: # CPPUX binary stream routes
components:    # Auto-registered components
security:      # Authentication, authorization, headers
scripting:     # Script engines
transforms:    # Data transformation pipelines
backends:      # Database connections
browser:       # Browser application generation
build:         # Compilation settings
```

Only `server` and `listeners` are required. All other sections are optional.

---

## 1. `server` — Identity and Language

```yaml
server:
  name: my_webserver
  version: 1.0.0
  language: c++
  description: |
    Free text description embedded in describe.json.
```

**`name`** `[R]` — Component identifier. Must match `[a-zA-Z_][a-zA-Z0-9_]{0,63}`. Becomes the namespace, file prefix, and library name. Example: `lowl_webserver` produces `lowl_webserver.hpp`, `liblowl_webserver.so`, etc.

**`version`** `[R]` — Semantic version string. Recorded in `describe.json` and exported via the ABI.

**`language`** `[R]` — Output language. One of `c++`, `python`, `java`. Default: `c++`.

**`description`** `[O]` — Free text. Embedded as a comment in generated code and in `describe.json`.

---

## 2. `listeners` — Network Endpoints

```yaml
listeners:
  - protocol: http
    port: 8080
    bind: 0.0.0.0
  - protocol: https
    port: 8443
    tls:
      cert: vault://certs/server
      key: vault://certs/server_key
  - protocol: cppux_binary
    port: 9090
    compression: zstd
  - protocol: cppux_encrypted
    port: 9443
    cipher_component: ciphers/stream.yaml
```

Each listener is a map with these keys:

**`protocol`** `[R]` — One of `http`, `https`, `h2`, `h2c`, `cppux_binary`, `cppux_encrypted`.

**`port`** `[R]` — TCP port number, 1–65535. Must be unique across all listeners.

**`bind`** `[O]` — Bind address. Default: `0.0.0.0`. Use `127.0.0.1` for localhost-only.

**`max_connections`** `[O]` — Maximum concurrent connections. Default: `1000`.

**`timeout`** `[O]` — Connection timeout in seconds. Default: `30`.

### TLS Configuration (required for `https`, `h2`)

```yaml
tls:
  cert: vault://certs/server
  key: vault://certs/server_key
  ca: vault://certs/ca
  verify: full
```

**`cert`** `[R]` — Path to server certificate. Must be a `vault://`, `sealed:`, or `env:` reference.

**`key`** `[R]` — Path to private key. Same reference rules.

**`ca`** `[O]` — Path to CA certificate for client verification.

**`verify`** `[O]` — Client verification mode. One of `none`, `optional`, `full`. Default: `none`.

### Binary Stream Configuration (for `cppux_binary`, `cppux_encrypted`)

**`binary_format`** `[O]` — Protocol version. One of `cppux/v1`, `cppux/v2`. Default: `cppux/v2`.

**`compression`** `[O]` — One of `none`, `gzip`, `zstd`, `lz4`. Default: `none`.

**`max_frame_size`** `[O]` — Maximum frame payload size. Accepts human-readable sizes (`16MiB`, `1GB`). Default: `16MiB`.

**`keepalive`** `[O]` — Keepalive interval. Default: `30s`.

**`cipher_component`** `[R for cppux_encrypted]` — Path to gcgen cipher definition for encrypted channels.

**`key_env`** `[O]` — Environment variable name holding the decryption key. Default: `GC_STREAM_KEY`.

**`handshake`** `[O]` — Handshake configuration:

```yaml
handshake:
  mode: mutual
  rounds: 3
  timeout: 10s
```

---

## 3. `routes` — HTTP/HTTPS Route Handlers

```yaml
routes:
  - path: /api/data
    handler: data_api
    backend: local_store
    transform: json_bundle
    methods: [GET, POST]
    requires_auth: true
```

**`path`** `[R]` — URL path. Must start with `/`. Supports path parameters: `/api/{id}/data`.

**`handler`** `[R]` — Handler function name. Becomes a generated function in the output code.

**`backend`** `[O]` — Name of a backend from the `backends:` section to query.

**`transform`** `[O]` — Name of a transform from the `transforms:` section to apply.

**`script_engine`** `[O]` — Name of a script engine from `scripting:` to execute.

**`methods`** `[O]` — List of HTTP methods. Default: `[GET]`.

**`requires_auth`** `[O]` — Whether authentication is required. Default: `false`.

**`static_root`** `[O]` — For static file serving, the filesystem root.

---

## 4. `binary_routes` — CPPUX Binary Stream Routes

```yaml
binary_routes:
  - path: /ux/render
    handler: cppux_render
    stream_type: render
    direction: bidirectional
    compression: zstd
    backends: [local_store]
```

**`path`** `[R]` — Stream path identifier.

**`handler`** `[R]` — Handler function name.

**`stream_type`** `[R]` — One of `render`, `events`, `data`.

**`direction`** `[O]` — One of `client_to_server`, `server_to_client`, `bidirectional`. Default: `bidirectional`.

**`compression`** `[O]` — Override listener compression for this route.

**`backends`** `[O]` — List of backend names this route may access.

---

## 5. `components` — Auto-Registered Components

Components are auto-generated definitions for `gen_data_component.py` or `gcgen.py`.

```yaml
components:
  - name: db_gateway
    kind: database_connectivity
    description: Unified database access layer
    backends:
      - name: local_store
        driver: mapdb
        uri: /var/lib/lowl/web.db
        memory: { budget_bytes: 64MiB }
      - name: analytics
        driver: postgresql
        uri: host=db.internal;db=analytics
        credentials_env:
          DB_USER: vault://db/user
          DB_PASS: vault://db/pass
    publish:
      abi:
        methods:
          - { name: query, signature: "(string, object) -> object", async: true }
    build:
      output_type: shared
      dependencies: [gencontainer, mapdb, universal_db, cppux]

  - name: cipher_bridge
    kind: gen_cipher
    cipher_definition: ciphers/channel.yaml
    sealed: true
    key_env: GC_BRIDGE_KEY
    terminals:
      - { name: encrypt, direction: encrypt }
      - { name: decrypt, direction: decrypt }

  - name: request_transformer
    kind: transform_component
    transforms:
      - name: parse_request
        inputs: [raw_body, headers]
        output_format: json
        template: '{ "body": {{raw_body}}, "headers": {{headers}} }'
```

**`name`** `[R]` — Component identifier.

**`kind`** `[R]` — One of `database_connectivity`, `gen_cipher`, `transform_component`, `generic`.

**`description`** `[O]` — Free text description.

### For `database_connectivity`:

**`backends`** `[R]` — List of backend definitions (same schema as top-level `backends:`).

**`publish`** `[O]` — ABI methods to expose.

**`build`** `[O]` — Build configuration overrides.

### For `gen_cipher`:

**`cipher_definition`** `[R]` — Path to gcgen YAML definition.

**`sealed`** `[O]` — Whether to seal the output. Default: `false`.

**`key_env`** `[O]` — Environment variable for the sealing key.

**`terminals`** `[O]` — List of cipher terminals.

### For `transform_component`:

**`transforms`** `[R]` — List of transform definitions.

---

## 6. `security` — Authentication, Authorization, Headers

```yaml
security:
  authentication:
    - type: mtls
      listeners: [https, cppux_encrypted]
    - type: token
      vault: vault://auth/tokens
      listeners: [http, https]
    - type: handshake
      listeners: [cppux_binary]
      rounds: 3
  authorization:
    policy: gen_container://security/policy
  rate_limit:
    rps: 100
    burst: 200
  headers:
    preset: strict
    custom:
      X-Custom-Header: "value"
  binary_stream:
    max_connections: 100
    frame_timeout: 30s
    require_handshake: true
```

### Authentication Methods

**`type`** `[R]` — One of `mtls`, `token`, `basic`, `oauth2`, `apikey`, `handshake`.

**`listeners`** `[O]` — Which listeners this method applies to. Default: all.

**`vault`** `[O for token]` — Vault reference for stored tokens.

**`rounds`** `[O for handshake]` — Number of handshake rounds. Default: `3`.

### Rate Limiting

**`rps`** `[O]` — Requests per second limit. `0` disables. Default: `0`.

**`burst`** `[O]` — Burst allowance. Default: `200`.

### Headers

**`preset`** `[O]` — One of `strict`, `moderate`, `permissive`. Applies standard security headers.

**`custom`** `[O]` — Additional headers as key-value pairs.

### Binary Stream Security

**`max_connections`** `[O]` — Maximum concurrent binary stream connections.

**`frame_timeout`** `[O]` — Timeout for frame reception.

**`require_handshake`** `[O]` — Whether handshake is mandatory. Default: `true`.

---

## 7. `scripting` — Script Engines

```yaml
scripting:
  engines:
    - name: cxscript
      compiler: gen_desktop
      mode: hybrid
      sandbox: strict
      fuel_limit: 300000
      memory_limit: 64MiB
      timeout_ms: 5000
    - name: lowl
      interpreter: lowl_vm
      mode: vm
      sandbox: strict
      fuel_limit: 500000
    - name: template
      mode: vm
      sandbox: strict
  registry: gen_container://system/script_registry
```

**`name`** `[R]` — Engine identifier. One of `cxscript`, `lowl`, `python`, `template`.

**`mode`** `[R]` — One of `aot`, `vm`, `hybrid`.

**`sandbox`** `[O]` — One of `strict`, `moderate`, `none`. Default: `strict`.

**`fuel_limit`** `[O]` — Maximum execution steps. Default: `300000`.

**`memory_limit`** `[O]` — Maximum memory allocation. Default: `64MiB`.

**`timeout_ms`** `[O]` — Execution timeout in milliseconds. Default: `5000`.

**`registry`** `[O]` — Script registry source.

---

## 8. `transforms` — Data Transformation Pipelines

```yaml
transforms:
  - name: json_bundle
    inputs: [query_params, body, headers]
    output_format: json
    template: |
      {
        "query": {{query_params}},
        "body": {{body}},
        "headers": {{headers}}
      }
  - name: csv_export
    inputs: [rows]
    output_format: csv
    template: |
      id,name,value
      {{#rows}}
      {{id}},{{name}},{{value}}
      {{/rows}}
```

**`name`** `[R]` — Transform identifier.

**`inputs`** `[R]` — List of input names available to the template.

**`output_format`** `[R]` — One of `json`, `csv`, `yaml`, `xml`, `html`, `text`.

**`template`** `[R]` — Template string with `{{placeholder}}` syntax.

---

## 9. `backends` — Database Connections

```yaml
backends:
  - name: local_store
    driver: mapdb
    uri: /var/lib/lowl/web.db
    memory: { budget_bytes: 64MiB }
  - name: postgres_main
    driver: postgresql
    uri: host=db.internal;db=app
    credentials_env:
      DB_USER: vault://db/user
      DB_PASS: vault://db/pass
  - name: cache
    driver: memory
    eviction: lru
    max_entries: 100000
```

**`name`** `[R]` — Backend identifier.

**`driver`** `[R]` — One of `mapdb`, `sqlite`, `postgresql`, `mysql`, `memory`, `csv`, `json`, `xml`, `yaml`, `ini`.

**`uri`** `[R]` — Connection string or file path.

**`credentials_env`** `[O]` — Map of environment variable names to vault references.

**`memory`** `[O]` — Memory governor configuration.

**`eviction`** `[O for memory]` — One of `none`, `lru`, `fifo`. Default: `lru`.

**`max_entries`** `[O for memory]` — Maximum cache entries.

---

## 10. `browser` — Browser Application Generation

```yaml
browser:
  engine: cef
  output: application
  target:
    server_host: localhost
    http_port: 8080
    https_port: 8443
    binary_port: 9090
    encrypted_port: 9443
  cef:
    version: "120.0"
    sandbox: true
    gpu_acceleration: true
    devtools: false
    cache_path: /tmp/lowl_browser/cache
    user_agent: "LOWL Browser/1.0"
    custom_schemes:
      - { scheme: cppux, handler: cppux_binary_handler }
      - { scheme: lowl, handler: lowl_content_handler }
  firefox:
    extension_id: lowl@amatarazzo.consulting
    native_messaging:
      host: lowl_native_host
      path: /opt/lowl/bin/lowl_native_messaging
    permissions: [nativeMessaging, webRequest, tabs]
  embedded:
    cppux_source: ../cppux-native
    window:
      title: "LOWL Desktop"
      width: 1280
      height: 720
      resizable: true
    panels:
      - { id: web, type: browser, url: "http://localhost:8080" }
      - { id: ux, type: cppux_stream, port: 9090 }
  binary_rendering:
    protocol: cppux/v2
    decoder: builtin
    frame_buffer_size: 64MiB
    render_thread_count: 4
  packaging:
    icon: assets/icon.png
    app_id: com.amatarazzo.lowl
    category: Network
    desktop_file: true
```

**`engine`** `[R]` — One of `cef`, `firefox`, `embedded`.

**`output`** `[R]` — One of `application`, `embedded_component`, `both`.

**`target`** `[R]` — Server connection targets.

### CEF-Specific Options

**`version`** `[O]` — CEF version string.

**`sandbox`** `[O]` — Enable CEF sandbox. Default: `true`.

**`gpu_acceleration`** `[O]` — Enable GPU acceleration. Default: `true`.

**`devtools`** `[O]` — Enable DevTools. Default: `false`.

**`cache_path`** `[O]` — Browser cache directory.

**`user_agent`** `[O]` — Custom user agent string.

**`custom_schemes`** `[O]` — List of custom URL schemes.

### Firefox-Specific Options

**`extension_id`** `[O]` — Firefox extension ID.

**`native_messaging`** `[O]` — Native messaging host configuration.

**`permissions`** `[O]` — List of extension permissions.

### Embedded-Specific Options

**`cppux_source`** `[O]` — Path to cppux source.

**`window`** `[O]` — Window configuration.

**`panels`** `[O]` — List of UI panels.

### Binary Rendering

**`protocol`** `[O]` — Binary protocol version. Default: `cppux/v2`.

**`decoder`** `[O]` — One of `builtin`, `external`. Default: `builtin`.

**`frame_buffer_size`** `[O]` — Frame buffer size. Default: `64MiB`.

**`render_thread_count`** `[O]` — Number of render threads. Default: `4`.

---

## 11. `build` — Compilation Settings

```yaml
build:
  language: c++
  target: linux
  compiler: gcc
  configuration: Release
  output_type: shared
  cipher_repo: ../genetic_cipher
  cppux_source: ../cppux-native
  cef_source: /opt/cef
  sealed: true
  cipher_component: ciphers/webserver.yaml
  component_order:
    - cipher_bridge
    - db_gateway
    - webserver
```

**`language`** `[R]` — One of `c++`, `python`, `java`.

**`target`** `[R]` — One of `linux`, `windows`, `macos`.

**`compiler`** `[R]` — One of `gcc`, `clang`, `msvc`.

**`configuration`** `[O]` — One of `Debug`, `Release`, `RelWithDebInfo`, `MinSizeRel`. Default: `Release`.

**`output_type`** `[R]` — One of `shared`, `static`, `binary`, `sealed`.

**`cipher_repo`** `[O]` — Path to genetic_cipher repository.

**`cppux_source`** `[O]` — Path to cppux source.

**`cef_source`** `[O]` — Path to CEF distribution.

**`sealed`** `[O]` — Whether to seal the final component. Default: `false`.

**`cipher_component`** `[O]` — Path to cipher definition for sealing.

**`component_order`** `[O]` — Build order for components.

---

## 12. Examples

### Example 1: Basic Web Server with SQLite Database

```yaml
server:
  name: simple_api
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
    uri: /var/lib/simple_api/users.db

security:
  rate_limit:
    rps: 50
    burst: 100
  headers:
    preset: moderate

build:
  language: c++
  target: linux
  compiler: gcc
  configuration: Release
  output_type: shared
```

### Example 2: Encrypted Web Server with PostgreSQL and Binary Streams

```yaml
server:
  name: secure_gateway
  version: 2.0.0
  language: c++

listeners:
  - protocol: https
    port: 8443
    bind: 0.0.0.0
    tls:
      cert: vault://certs/gateway
      key: vault://certs/gateway_key
      ca: vault://certs/ca
      verify: full
    max_connections: 500

  - protocol: cppux_encrypted
    port: 9443
    bind: 0.0.0.0
    cipher_component: ciphers/gateway_stream.yaml
    binary_format: cppux/v2
    compression: zstd
    max_frame_size: 32MiB
    key_env: GC_GATEWAY_KEY
    handshake:
      mode: mutual
      rounds: 3
      timeout: 10s

routes:
  - path: /api/data
    handler: data_api
    backend: analytics_db
    transform: json_response
    methods: [GET, POST]
    requires_auth: true
  - path: /api/query
    handler: query_api
    backend: analytics_db
    methods: [POST]
    requires_auth: true

binary_routes:
  - path: /ux/dashboard
    handler: dashboard_stream
    stream_type: render
    direction: server_to_client
    backends: [analytics_db]
  - path: /ux/events
    handler: event_stream
    stream_type: events
    direction: bidirectional

components:
  - name: analytics_bridge
    kind: database_connectivity
    backends:
      - name: analytics_db
        driver: postgresql
        uri: host=analytics.internal;db=metrics
        credentials_env:
          PG_USER: vault://db/analytics_user
          PG_PASS: vault://db/analytics_pass
    publish:
      abi:
        methods:
          - { name: query, signature: "(string, object) -> object", async: true }
          - { name: execute, signature: "(string, object) -> bool", async: false }

  - name: stream_cipher
    kind: gen_cipher
    cipher_definition: ciphers/gateway_stream.yaml
    sealed: true
    key_env: GC_GATEWAY_KEY

security:
  authentication:
    - type: mtls
      listeners: [https, cppux_encrypted]
    - type: token
      vault: vault://auth/api_tokens
      listeners: [https]
  rate_limit:
    rps: 200
    burst: 400
  headers:
    preset: strict
  binary_stream:
    max_connections: 50
    frame_timeout: 30s
    require_handshake: true

transforms:
  - name: json_response
    inputs: [data, status]
    output_format: json
    template: |
      {
        "status": {{status}},
        "data": {{data}}
      }

scripting:
  engines:
    - name: cxscript
      mode: hybrid
      sandbox: strict
      fuel_limit: 500000

build:
  language: c++
  target: linux
  compiler: gcc
  configuration: Release
  output_type: sealed
  cipher_repo: ../genetic_cipher
  sealed: true
  cipher_component: ciphers/gateway_seal.yaml
```

### Example 3: CEF Browser with Database Query Port

```yaml
server:
  name: data_browser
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

routes:
  - path: /
    handler: index
    methods: [GET]
  - path: /api/db/query
    handler: db_query
    backend: main_db
    methods: [POST]
  - path: /api/db/tables
    handler: list_tables
    backend: main_db
    methods: [GET]
  - path: /api/files/read
    handler: read_file
    methods: [GET]

binary_routes:
  - path: /ux/query_results
    handler: query_results_stream
    stream_type: data
    direction: server_to_client
    backends: [main_db]
  - path: /ux/file_preview
    handler: file_preview_stream
    stream_type: render
    direction: server_to_client

components:
  - name: db_access
    kind: database_connectivity
    backends:
      - name: main_db
        driver: sqlite
        uri: /var/lib/data_browser/main.db
        memory: { budget_bytes: 128MiB }
    publish:
      abi:
        methods:
          - { name: query, signature: "(string) -> object", async: true }
          - { name: tables, signature: "() -> object", async: false }

backends:
  - name: main_db
    driver: sqlite
    uri: /var/lib/data_browser/main.db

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
    devtools: true
    cache_path: /tmp/data_browser/cache
    user_agent: "Data Browser/1.0"
    custom_schemes:
      - { scheme: cppux, handler: cppux_binary_handler }
      - { scheme: db, handler: db_query_handler }
      - { scheme: file, handler: file_reader_handler }
  binary_rendering:
    protocol: cppux/v2
    decoder: builtin
    frame_buffer_size: 128MiB
    render_thread_count: 2
  packaging:
    icon: assets/db_icon.png
    app_id: com.amatarazzo.databrowser
    category: Database
    desktop_file: true

build:
  language: c++
  target: linux
  compiler: gcc
  configuration: Release
  output_type: binary
  cef_source: /opt/cef
```

### Example 4: Embedded Browser with File Reading and MapDB

```yaml
server:
  name: file_explorer
  version: 1.0.0
  language: c++

listeners:
  - protocol: http
    port: 8081
    bind: 127.0.0.1
  - protocol: cppux_binary
    port: 9091
    bind: 127.0.0.1
    compression: lz4

routes:
  - path: /
    handler: explorer_ui
    methods: [GET]
  - path: /api/files/list
    handler: list_files
    methods: [GET]
  - path: /api/files/read
    handler: read_file
    methods: [GET]
  - path: /api/files/search
    handler: search_files
    backend: file_index
    methods: [GET]

binary_routes:
  - path: /ux/file_content
    handler: file_content_stream
    stream_type: data
    direction: server_to_client
  - path: /ux/preview
    handler: preview_stream
    stream_type: render
    direction: server_to_client

components:
  - name: file_index
    kind: database_connectivity
    backends:
      - name: file_index
        driver: mapdb
        uri: /var/lib/file_explorer/index.db
        memory: { budget_bytes: 256MiB }
    publish:
      abi:
        methods:
          - { name: search, signature: "(string) -> object", async: true }
          - { name: index, signature: "(string) -> bool", async: false }

backends:
  - name: file_index
    driver: mapdb
    uri: /var/lib/file_explorer/index.db

browser:
  engine: embedded
  output: application
  target:
    server_host: localhost
    http_port: 8081
    binary_port: 9091
  embedded:
    cppux_source: ../cppux-native
    window:
      title: "LOWL File Explorer"
      width: 1400
      height: 900
      resizable: true
      decorations: true
    panels:
      - { id: file_list, type: cppux_stream, port: 9091, path: /ux/file_content }
      - { id: preview, type: cppux_stream, port: 9091, path: /ux/preview }
      - { id: search, type: browser, url: "http://localhost:8081/" }
  binary_rendering:
    protocol: cppux/v2
    decoder: builtin
    frame_buffer_size: 64MiB

build:
  language: c++
  target: linux
  compiler: gcc
  configuration: Release
  output_type: binary
```

### Example 5: Firefox Extension with Native Messaging and MySQL

```yaml
server:
  name: web_dashboard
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
        "metrics": {{metrics}},
        "generated_at": "{{timestamp}}"
      }

browser:
  engine: firefox
  output: application
  target:
    server_host: dashboard.internal
    https_port: 8443
    binary_port: 9090
  firefox:
    extension_id: web-dashboard@amatarazzo.consulting
    native_messaging:
      host: web_dashboard_native
      path: /opt/lowl/bin/web_dashboard_native_messaging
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

### Example 6: Production Full-Stack Deployment

```yaml
server:
  name: lowl_production
  version: 3.0.0
  language: c++
  description: |
    Full production deployment with encrypted channels, multiple databases,
    binary streams, and CEF browser output.

listeners:
  - protocol: https
    port: 443
    bind: 0.0.0.0
    tls:
      cert: vault://certs/production
      key: vault://certs/production_key
      ca: vault://certs/ca
      verify: optional
    max_connections: 2000
    timeout: 60

  - protocol: cppux_encrypted
    port: 9443
    bind: 0.0.0.0
    cipher_component: ciphers/production_stream.yaml
    binary_format: cppux/v2
    compression: zstd
    max_frame_size: 64MiB
    key_env: GC_PRODUCTION_KEY
    handshake:
      mode: mutual
      rounds: 5
      timeout: 15s

routes:
  - path: /
    handler: index
    methods: [GET]
  - path: /api/v1/users
    handler: users_api
    backend: users_db
    transform: user_json
    methods: [GET, POST, PUT, DELETE]
    requires_auth: true
  - path: /api/v1/analytics
    handler: analytics_api
    backend: analytics_db
    methods: [GET, POST]
    requires_auth: true
  - path: /api/v1/files
    handler: files_api
    backend: file_store
    methods: [GET, POST]
    requires_auth: true
  - path: /static
    handler: static_files
    static_root: /var/www/lowl
    methods: [GET]

binary_routes:
  - path: /ux/dashboard
    handler: dashboard_stream
    stream_type: render
    direction: server_to_client
    backends: [analytics_db]
  - path: /ux/notifications
    handler: notification_stream
    stream_type: events
    direction: server_to_client
  - path: /ux/file_transfer
    handler: file_transfer_stream
    stream_type: data
    direction: bidirectional
    backends: [file_store]

components:
  - name: users_service
    kind: database_connectivity
    backends:
      - name: users_db
        driver: postgresql
        uri: host=pg.internal;db=users
        credentials_env:
          PG_USER: vault://db/users_user
          PG_PASS: vault://db/users_pass
    publish:
      abi:
        methods:
          - { name: get_user, signature: "(string) -> object", async: true }
          - { name: list_users, signature: "(object) -> object", async: true }
          - { name: create_user, signature: "(object) -> bool", async: false }

  - name: analytics_service
    kind: database_connectivity
    backends:
      - name: analytics_db
        driver: postgresql
        uri: host=analytics.internal;db=metrics
        credentials_env:
          PG_USER: vault://db/analytics_user
          PG_PASS: vault://db/analytics_pass

  - name: file_service
    kind: database_connectivity
    backends:
      - name: file_store
        driver: mapdb
        uri: /var/lib/lowl/files.db
        memory: { budget_bytes: 512MiB }

  - name: production_cipher
    kind: gen_cipher
    cipher_definition: ciphers/production_stream.yaml
    sealed: true
    key_env: GC_PRODUCTION_KEY

security:
  authentication:
    - type: mtls
      listeners: [https, cppux_encrypted]
    - type: token
      vault: vault://auth/production_tokens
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
  registry: gen_container://system/script_registry

transforms:
  - name: user_json
    inputs: [user_data]
    output_format: json
    template: |
      {
        "id": {{user_data.id}},
        "name": "{{user_data.name}}",
        "email": "{{user_data.email}}"
      }

backends:
  - name: users_db
    driver: postgresql
    uri: host=pg.internal;db=users
  - name: analytics_db
    driver: postgresql
    uri: host=analytics.internal;db=metrics
  - name: file_store
    driver: mapdb
    uri: /var/lib/lowl/files.db

browser:
  engine: cef
  output: both
  target:
    server_host: production.internal
    https_port: 443
    binary_port: 9443
  cef:
    version: "120.0"
    sandbox: true
    gpu_acceleration: true
    devtools: false
    cache_path: /opt/lowl/browser/cache
    user_agent: "LOWL Production/3.0"
    custom_schemes:
      - { scheme: cppux, handler: cppux_binary_handler }
      - { scheme: lowl, handler: lowl_content_handler }
  embedded:
    cppux_source: ../cppux-native
    window:
      title: "LOWL Production"
      width: 1920
      height: 1080
      resizable: true
    panels:
      - { id: dashboard, type: cppux_stream, port: 9443, path: /ux/dashboard }
      - { id: notifications, type: cppux_stream, port: 9443, path: /ux/notifications }
  binary_rendering:
    protocol: cppux/v2
    decoder: builtin
    frame_buffer_size: 256MiB
    render_thread_count: 8
  packaging:
    icon: assets/production_icon.png
    app_id: com.amatarazzo.lowl.production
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
  cipher_component: ciphers/production_seal.yaml
  component_order:
    - production_cipher
    - users_service
    - analytics_service
    - file_service
    - lowl_production
```

---

## 13. CLI Reference

```bash
# Validate a definition
gen_webserver.py lint webserver.yaml

# Emit sources only
gen_webserver.py emit webserver.yaml -o gen/

# Emit and build
gen_webserver.py build webserver.yaml -o gen/ --cipher-repo ../genetic_cipher

# Generate a template
gen_webserver.py template -o webserver.yaml
```

| Command | Description |
|---------|-------------|
| `lint` | Validate definition without building |
| `emit` | Generate source files only |
| `build` | Generate and compile |
| `template` | Emit a starter definition |

| Flag | Description |
|------|-------------|
| `-o, --out` | Output directory |
| `--cipher-repo` | Path to genetic_cipher repository |
| `--gcgen` | Path to gcgen.py |
| `--verbose` | Show detailed output |
| `--force` | Overwrite existing files |

---

## 14. Exit Codes

| Code | Meaning |
|------|---------|
| 0 | Success |
| 1 | Definition error |
| 2 | Usage error |
| 3 | Tool unusable |
| 4 | Build failed |
| 5 | Auxiliary build failed |
| 6 | Tests failed |
| 7 | Lint errors |

---

## 15. Error Code Reference

| Code | Meaning |
|------|---------|
| W001 | Invalid server.name |
| W002 | Invalid server.language |
| W010 | No listeners defined |
| W011 | Invalid listener protocol |
| W012 | Missing listener port |
| W013 | Duplicate listener port |
| W014 | Invalid port range |
| W015 | HTTPS without TLS |
| W016 | Invalid compression |
| W017 | Encrypted stream without cipher |
| W020 | Route path must start with / |
| W021 | Duplicate route path |
| W022 | Missing route handler |
| W023 | Invalid stream type |
| W030 | Invalid auth type |
| W040 | Invalid script engine |
| W041 | Invalid script mode |
| W050 | Invalid transform format |
| W060 | Invalid backend driver |
| W065 | Invalid component kind |
| W070 | Invalid output type |
| W071 | Invalid build target |
| W072 | Invalid compiler |
| W073 | Invalid configuration |
| W075 | Invalid browser engine |
| W076 | Invalid browser output |

---

## 16. Integration with Other Tools

### gen_data_component.py

Components with `kind: database_connectivity` or `kind: transform_component` generate definitions compatible with `gen_data_component.py`. Build them with:

```bash
python gen_data_component.py components/db_gateway.yaml --build
```

### gcgen.py

Components with `kind: gen_cipher` generate definitions compatible with `gcgen.py`. Build them with:

```bash
python tools/gcgen.py --input components/cipher_bridge.yaml \
    --include ../genetic_cipher --build
```

### gen_kernel.py

Reference the web server in your system definition:

```yaml
services:
  gen_webserver:
    definition: webserver.yaml
    listeners: [{ protocol: http, port: 8080 }]
  enabled: [gen_webserver]
```

---

## End of Manual
