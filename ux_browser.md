# Native Binary Browser & Desktop Widget Design

## The Core Insight

Building a browser is difficult because browsers solve a problem you don't have. Browsers parse HTML, build a DOM, run JavaScript, layout CSS, and composite layers. You don't need any of that.

What you need is a **cppux stream renderer** — a native application that:
1. Connects to a binary stream port
2. Receives widget tree definitions as binary frames
3. Renders them directly using the cppux engine
4. Sends user events back over the same stream

This is 100x simpler than a browser and 10x more capable for your use case.

---

## 1. Architecture Options

### Option A: Full Browser (CEF/Firefox) — **Not Recommended**

```
[HTML/CSS/JS] → [Parser] → [DOM] → [Layout] → [Paint] → [Composite]
                    ↓
              [JavaScript VM]
                    ↓
              [cppux bridge via JS API]
```

**Problems:**
- 200MB+ dependency (CEF) or complex extension system (Firefox)
- HTML/CSS parsing overhead for content you control
- JavaScript VM for logic that could be native
- Security surface area of a full browser engine
- Build complexity across platforms

### Option B: Lightweight Webview — **Viable but Limited**

```
[HTML/CSS/JS] → [WebKitGTK / WebView2 / WKWebView]
                    ↓
              [cppux bridge via JS API]
```

**Better than CEF:**
- 10-50x smaller
- Platform-native
- Still requires HTML/CSS for content you control

**Still problematic:**
- You're writing HTML to describe cppux widgets
- JavaScript bridge adds latency
- Can't do true binary streaming efficiently

### Option C: cppux Native Binary Renderer — **Recommended**

```
[Binary Frame] → [Frame Decoder] → [Widget Tree] → [cppux Render]
                                         ↓
                                   [Event Encoder] → [Binary Frame]
```

**This is the answer.** The "browser" is just:
- A TCP/TLS connection to the server
- A frame decoder (24-byte header + payload)
- A widget tree deserializer
- A cppux render loop
- An event encoder

No HTML. No CSS. No JavaScript. No DOM. No layout engine. Just binary in, widgets out.

### Option D: Hybrid — Webview + cppux Panels

For cases where you genuinely need web content alongside cppux:

```
┌─────────────────────────────────────┐
│ cppux Window                        │
│  ┌─────────────┐ ┌───────────────┐ │
│  │ Webview     │ │ cppux Binary  │ │
│  │ (HTML)      │ │ Stream Panel  │ │
│  └─────────────┘ └───────────────┘ │
│  ┌───────────────────────────────┐ │
│  │ cppux Binary Stream Panel     │ │
│  └───────────────────────────────┘ │
└─────────────────────────────────────┘
```

Use a lightweight webview for the 10% that needs HTML, and cppux binary streams for the 90% that doesn't.

---

## 2. The cppux Binary Browser Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    cppux_binary_browser                          │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────────┐  │
│  │ Connection   │───▶│ Frame        │───▶│ Widget Tree      │  │
│  │ Manager      │    │ Decoder      │    │ Deserializer     │  │
│  └──────────────┘    └──────────────┘    └────────┬─────────┘  │
│         │                                         │             │
│         │                                         ▼             │
│         │                                  ┌──────────────┐     │
│         │                                  │ cppux        │     │
│         │                                  │ Render Loop  │     │
│         │                                  └──────────────┘     │
│         │                                         │             │
│         │                                         ▼             │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────────┐  │
│  │ Event        │◀───│ Widget       │◀───│ User Input       │  │
│  │ Encoder      │    │ Event Router │    │ (mouse, keys)    │  │
│  └──────────────┘    └──────────────┘    └──────────────────┘  │
│         │                                                       │
│         ▼                                                       │
│  ┌──────────────┐                                               │
│  │ Stream       │                                               │
│  │ Writer       │───▶ Server (port 9090)                        │
│  └──────────────┘                                               │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

### The Binary Protocol

Frames are 24-byte headers followed by payload:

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
| WIDGET_UPDATE | 0x11 | Server → Client | Partial widget update |
| WIDGET_REMOVE | 0x12 | Server → Client | Remove widget |
| EVENT | 0x20 | Client → Server | User input event |
| EVENT_ACK | 0x21 | Server → Client | Event received |
| STYLE_UPDATE | 0x30 | Server → Client | Theme/style change |
| NAVIGATE | 0x40 | Server → Client | Change "page" |
| PING | 0xF0 | Bidirectional | Keepalive |
| PONG | 0xF1 | Bidirectional | Keepalive response |

### Widget Tree Serialization

Widgets are serialized as a flat array with parent references:

```
[WidgetRecord]
  uint32 id
  uint32 parent_id
  uint8  widget_type    // button, label, text_input, list, etc.
  uint8  flags
  uint16 x, y           // position
  uint16 width, height  // size
  uint32 style_id       // reference to style table
  uint32 text_offset    // offset into string table
  uint32 text_length
  uint32 data_offset    // offset into data table
  uint32 data_length
```

Followed by:
```
[StringTable]
  uint32 count
  [char[]] strings
  
[StyleTable]
  uint32 count
  [StyleRecord] styles
  
[DataTable]
  uint32 count
  [bytes[]] data
```

---

## 3. Desktop Widget Design

A desktop widget is a small, always-on-top cppux application that connects to a binary stream and renders a specific view.

### Widget Types

| Widget | Purpose | Stream Path |
|--------|---------|-------------|
| Dashboard | Multiple metrics, charts | `/ux/dashboard` |
| Monitor | System metrics, graphs | `/ux/monitor` |
| Notifications | Event feed | `/ux/events` |
| Terminal | Interactive console | `/ux/terminal` |
| File Preview | File content viewer | `/ux/file_preview` |
| Query Results | Database query output | `/ux/query_results` |

### Widget Architecture

```
┌─────────────────────────────────────┐
│ Desktop Widget                       │
├─────────────────────────────────────┤
│                                      │
│  ┌────────────────────────────────┐ │
│  │ Title Bar                      │ │
│  │ [Widget Name]      [_] [□] [×]│ │
│  └────────────────────────────────┘ │
│                                      │
│  ┌────────────────────────────────┐ │
│  │ cppux Stream Panel             │ │
│  │                                │ │
│  │  ┌──────────────────────────┐ │ │
│  │  │ Rendered Widget Tree     │ │ │
│  │  │ (from binary stream)     │ │ │
│  │  └──────────────────────────┘ │ │
│  │                                │ │
│  └────────────────────────────────┘ │
│                                      │
│  ┌────────────────────────────────┐ │
│  │ Status Bar                     │ │
│  │ Connected: 9090 │ 60fps │ 2ms │ │
│  └────────────────────────────────┘ │
│                                      │
└─────────────────────────────────────┘
```

---

## 4. Implementation: cppux_binary_browser

```cpp
// =============================================================================
// cppux_binary_browser.hpp — Native binary stream browser
// =============================================================================

#pragma once

#include <string>
#include <vector>
#include <map>
#include <memory>
#include <functional>
#include <thread>
#include <atomic>
#include <mutex>

#include <cppux/widget.hpp>
#include <cppux/layout.hpp>
#include <cppux/style.hpp>
#include <cppux/event.hpp>

namespace cppux_browser {

// ---------------------------------------------------------------------------
// Widget types (matching cppux widget catalog)
// ---------------------------------------------------------------------------

enum class WidgetType : uint8_t {
    CONTAINER = 0x01,
    LABEL = 0x02,
    BUTTON = 0x03,
    TEXT_INPUT = 0x04,
    TEXT_AREA = 0x05,
    CHECKBOX = 0x06,
    RADIO = 0x07,
    DROPDOWN = 0x08,
    LIST = 0x09,
    TABLE = 0x0A,
    TREE = 0x0B,
    IMAGE = 0x0C,
    CANVAS = 0x0D,
    CHART = 0x0E,
    PROGRESS = 0x0F,
    SLIDER = 0x10,
    SPINNER = 0x11,
    TAB = 0x12,
    MENU = 0x13,
    TOOLBAR = 0x14,
    STATUSBAR = 0x15,
    SCROLL = 0x16,
    SPLIT = 0x17,
};

// ---------------------------------------------------------------------------
// Widget record (wire format)
// ---------------------------------------------------------------------------

struct WidgetRecord {
    uint32_t id;
    uint32_t parent_id;
    WidgetType type;
    uint8_t flags;
    uint16_t x, y;
    uint16_t width, height;
    uint32_t style_id;
    uint32_t text_offset;
    uint32_t text_length;
    uint32_t data_offset;
    uint32_t data_length;
};

// ---------------------------------------------------------------------------
// Style record (wire format)
// ---------------------------------------------------------------------------

struct StyleRecord {
    uint32_t id;
    uint32_t background_color;
    uint32_t foreground_color;
    uint32_t border_color;
    uint8_t border_width;
    uint8_t border_radius;
    uint8_t font_size;
    uint8_t font_weight;
    uint8_t padding[4];  // top, right, bottom, left
    uint8_t margin[4];
};

// ---------------------------------------------------------------------------
// Widget tree (deserialized)
// ---------------------------------------------------------------------------

struct WidgetNode {
    uint32_t id;
    WidgetType type;
    std::string text;
    std::vector<uint8_t> data;
    StyleRecord style;
    int x, y, width, height;
    std::vector<std::shared_ptr<WidgetNode>> children;
    WidgetNode* parent = nullptr;
    
    // cppux widget handle (created during render)
    void* cppux_handle = nullptr;
};

// ---------------------------------------------------------------------------
// Event types (client → server)
// ---------------------------------------------------------------------------

enum class EventType : uint8_t {
    MOUSE_DOWN = 0x01,
    MOUSE_UP = 0x02,
    MOUSE_MOVE = 0x03,
    MOUSE_WHEEL = 0x04,
    KEY_DOWN = 0x10,
    KEY_UP = 0x11,
    KEY_CHAR = 0x12,
    WIDGET_CLICK = 0x20,
    WIDGET_CHANGE = 0x21,
    WIDGET_SUBMIT = 0x22,
    WIDGET_FOCUS = 0x23,
    NAVIGATE = 0x30,
    RESIZE = 0x40,
    CLOSE = 0xFF,
};

struct EventRecord {
    EventType type;
    uint32_t widget_id;
    uint32_t timestamp;
    union {
        struct { int x, y; int button; } mouse;
        struct { uint32_t keycode; uint32_t charcode; } key;
        struct { int width, height; } resize;
        struct { uint8_t data[16]; } generic;
    };
};

// ---------------------------------------------------------------------------
// Connection
// ---------------------------------------------------------------------------

class StreamConnection {
public:
    StreamConnection(const std::string& host, uint16_t port);
    ~StreamConnection();
    
    bool connect();
    void disconnect();
    bool is_connected() const;
    
    bool send_frame(uint8_t type, const std::vector<uint8_t>& payload);
    bool receive_frame(uint8_t& type, std::vector<uint8_t>& payload);
    
    void set_receive_callback(
        std::function<void(uint8_t, const std::vector<uint8_t>&)> cb);
    
private:
    std::string host_;
    uint16_t port_;
    int socket_ = -1;
    std::atomic<bool> connected_{false};
    std::thread receive_thread_;
    std::function<void(uint8_t, const std::vector<uint8_t>&)> callback_;
    
    void receive_loop();
};

// ---------------------------------------------------------------------------
// Widget tree deserializer
// ---------------------------------------------------------------------------

class WidgetTreeDeserializer {
public:
    std::shared_ptr<WidgetNode> deserialize(const std::vector<uint8_t>& data);
    
private:
    std::shared_ptr<WidgetNode> parse_widget(const uint8_t*& ptr,
                                             const uint8_t* end,
                                             const std::vector<std::string>& strings,
                                             const std::vector<StyleRecord>& styles,
                                             const std::vector<uint8_t>& data_table);
};

// ---------------------------------------------------------------------------
// Widget tree renderer (cppux)
// ---------------------------------------------------------------------------

class WidgetTreeRenderer {
public:
    WidgetTreeRenderer(cppux::Window* window);
    
    void render(std::shared_ptr<WidgetNode> root);
    void update(std::shared_ptr<WidgetNode> node);
    void remove(uint32_t widget_id);
    void clear();
    
    void set_event_handler(
        std::function<void(const EventRecord&)> handler);
    
private:
    cppux::Window* window_;
    std::map<uint32_t, void*> widget_handles_;
    std::function<void(const EventRecord&)> event_handler_;
    
    void* create_widget(std::shared_ptr<WidgetNode> node);
    void apply_style(void* handle, const StyleRecord& style);
    void setup_events(void* handle, uint32_t widget_id);
};

// ---------------------------------------------------------------------------
// Browser window
// ---------------------------------------------------------------------------

class BrowserWindow {
public:
    BrowserWindow(const std::string& host, uint16_t port);
    ~BrowserWindow();
    
    bool initialize();
    void run();
    void shutdown();
    
    void navigate(const std::string& path);
    void send_event(const EventRecord& event);
    
private:
    std::string host_;
    uint16_t port_;
    
    cppux::Application* app_;
    cppux::Window* window_;
    
    std::unique_ptr<StreamConnection> connection_;
    std::unique_ptr<WidgetTreeDeserializer> deserializer_;
    std::unique_ptr<WidgetTreeRenderer> renderer_;
    
    std::shared_ptr<WidgetNode> current_tree_;
    std::atomic<bool> running_{false};
    
    void on_frame_received(uint8_t type, const std::vector<uint8_t>& payload);
    void on_widget_event(uint32_t widget_id, EventType type, 
                        int x, int y, uint32_t keycode);
    void render_loop();
};

// ---------------------------------------------------------------------------
// Desktop widget (small always-on-top window)
// ---------------------------------------------------------------------------

class DesktopWidget {
public:
    DesktopWidget(const std::string& title,
                 const std::string& host, uint16_t port,
                 const std::string& stream_path,
                 int width, int height);
    ~DesktopWidget();
    
    bool initialize();
    void run();
    void shutdown();
    
private:
    std::string title_;
    std::string host_;
    uint16_t port_;
    std::string stream_path_;
    int width_, height_;
    
    cppux::Application* app_;
    cppux::Window* window_;
    
    std::unique_ptr<StreamConnection> connection_;
    std::unique_ptr<WidgetTreeDeserializer> deserializer_;
    std::unique_ptr<WidgetTreeRenderer> renderer_;
    
    std::atomic<bool> running_{false};
    
    void on_frame_received(uint8_t type, const std::vector<uint8_t>& payload);
};

} // namespace cppux_browser
```

---

## 5. Implementation: Widget Tree Serialization

```cpp
// =============================================================================
// widget_tree_serializer.cpp — Serialize widget trees to binary
// =============================================================================

#include "cppux_binary_browser.hpp"
#include <cstring>
#include <sstream>

namespace cppux_browser {

// ---------------------------------------------------------------------------
// Serializer (server-side: widget tree → binary)
// ---------------------------------------------------------------------------

class WidgetTreeSerializer {
public:
    std::vector<uint8_t> serialize(std::shared_ptr<WidgetNode> root) {
        std::vector<uint8_t> output;
        
        // Collect all widgets (BFS)
        std::vector<WidgetRecord> records;
        std::vector<std::string> strings;
        std::vector<StyleRecord> styles;
        std::vector<uint8_t> data_table;
        
        collect_widgets(root, 0, records, strings, styles, data_table);
        
        // Write header
        uint32_t widget_count = records.size();
        uint32_t string_count = strings.size();
        uint32_t style_count = styles.size();
        
        write_u32(output, widget_count);
        write_u32(output, string_count);
        write_u32(output, style_count);
        
        // Write widget records
        for (const auto& rec : records) {
            write_u32(output, rec.id);
            write_u32(output, rec.parent_id);
            output.push_back(static_cast<uint8_t>(rec.type));
            output.push_back(rec.flags);
            write_u16(output, rec.x);
            write_u16(output, rec.y);
            write_u16(output, rec.width);
            write_u16(output, rec.height);
            write_u32(output, rec.style_id);
            write_u32(output, rec.text_offset);
            write_u32(output, rec.text_length);
            write_u32(output, rec.data_offset);
            write_u32(output, rec.data_length);
        }
        
        // Write string table
        for (const auto& str : strings) {
            write_u32(output, str.size());
            output.insert(output.end(), str.begin(), str.end());
        }
        
        // Write style table
        for (const auto& style : styles) {
            write_style(output, style);
        }
        
        // Write data table
        write_u32(output, data_table.size());
        output.insert(output.end(), data_table.begin(), data_table.end());
        
        return output;
    }
    
private:
    void collect_widgets(std::shared_ptr<WidgetNode> node, uint32_t parent_id,
                        std::vector<WidgetRecord>& records,
                        std::vector<std::string>& strings,
                        std::vector<StyleRecord>& styles,
                        std::vector<uint8_t>& data_table) {
        WidgetRecord rec;
        rec.id = node->id;
        rec.parent_id = parent_id;
        rec.type = node->type;
        rec.flags = 0;
        rec.x = node->x;
        rec.y = node->y;
        rec.width = node->width;
        rec.height = node->height;
        rec.style_id = node->style.id;
        
        // Add text to string table
        rec.text_offset = strings.size();
        strings.push_back(node->text);
        rec.text_length = node->text.size();
        
        // Add data to data table
        rec.data_offset = data_table.size();
        data_table.insert(data_table.end(), node->data.begin(), node->data.end());
        rec.data_length = node->data.size();
        
        records.push_back(rec);
        
        // Add style if not already present
        bool style_exists = false;
        for (const auto& s : styles) {
            if (s.id == node->style.id) {
                style_exists = true;
                break;
            }
        }
        if (!style_exists) {
            styles.push_back(node->style);
        }
        
        // Recurse into children
        for (const auto& child : node->children) {
            collect_widgets(child, node->id, records, strings, styles, data_table);
        }
    }
    
    void write_u32(std::vector<uint8_t>& out, uint32_t val) {
        out.push_back(val & 0xFF);
        out.push_back((val >> 8) & 0xFF);
        out.push_back((val >> 16) & 0xFF);
        out.push_back((val >> 24) & 0xFF);
    }
    
    void write_u16(std::vector<uint8_t>& out, uint16_t val) {
        out.push_back(val & 0xFF);
        out.push_back((val >> 8) & 0xFF);
    }
    
    void write_style(std::vector<uint8_t>& out, const StyleRecord& style) {
        write_u32(out, style.id);
        write_u32(out, style.background_color);
        write_u32(out, style.foreground_color);
        write_u32(out, style.border_color);
        out.push_back(style.border_width);
        out.push_back(style.border_radius);
        out.push_back(style.font_size);
        out.push_back(style.font_weight);
        out.insert(out.end(), style.padding, style.padding + 4);
        out.insert(out.end(), style.margin, style.margin + 4);
    }
};

} // namespace cppux_browser
```

---

## 6. Implementation: Desktop Widget

```cpp
// =============================================================================
// desktop_widget.cpp — Desktop widget implementation
// =============================================================================

#include "cppux_binary_browser.hpp"
#include <iostream>

namespace cppux_browser {

DesktopWidget::DesktopWidget(const std::string& title,
                           const std::string& host, uint16_t port,
                           const std::string& stream_path,
                           int width, int height)
    : title_(title), host_(host), port_(port), stream_path_(stream_path),
      width_(width), height_(height) {
}

DesktopWidget::~DesktopWidget() {
    shutdown();
}

bool DesktopWidget::initialize() {
    // Create cppux application
    app_ = new cppux::Application("desktop_widget");
    
    // Create window (always-on-top, no decorations)
    window_ = new cppux::Window(app_);
    window_->set_title(title_);
    window_->set_size(width_, height_);
    window_->set_position(100, 100);  // Default position
    window_->set_flags(cppux::WindowFlags::ALWAYS_ON_TOP |
                       cppux::WindowFlags::NO_DECORATIONS);
    
    // Create connection
    connection_ = std::make_unique<StreamConnection>(host_, port_);
    
    // Create deserializer and renderer
    deserializer_ = std::make_unique<WidgetTreeDeserializer>();
    renderer_ = std::make_unique<WidgetTreeRenderer>(window_);
    
    // Set up connection callback
    connection_->set_receive_callback(
        [this](uint8_t type, const std::vector<uint8_t>& payload) {
            on_frame_received(type, payload);
        });
    
    return true;
}

void DesktopWidget::run() {
    if (!connection_->connect()) {
        std::cerr << "Failed to connect to " << host_ << ":" << port_ << std::endl;
        return;
    }
    
    // Send handshake with stream path
    std::vector<uint8_t> handshake_payload;
    handshake_payload.insert(handshake_payload.end(),
                            stream_path_.begin(), stream_path_.end());
    connection_->send_frame(0x01, handshake_payload);  // HANDSHAKE
    
    running_ = true;
    
    // Main event loop
    while (running_) {
        app_->poll_events();
        
        // Render at 60fps
        std::this_thread::sleep_for(std::chrono::milliseconds(16));
    }
    
    connection_->disconnect();
}

void DesktopWidget::shutdown() {
    running_ = false;
    
    if (connection_) {
        connection_->disconnect();
    }
    
    if (window_) {
        delete window_;
        window_ = nullptr;
    }
    
    if (app_) {
        delete app_;
        app_ = nullptr;
    }
}

void DesktopWidget::on_frame_received(uint8_t type,
                                      const std::vector<uint8_t>& payload) {
    switch (type) {
        case 0x02:  // HANDSHAKE_ACK
            std::cout << "Connected to stream: " << stream_path_ << std::endl;
            break;
            
        case 0x10:  // WIDGET_TREE
        {
            auto tree = deserializer_->deserialize(payload);
            renderer_->clear();
            renderer_->render(tree);
            break;
        }
        
        case 0x11:  // WIDGET_UPDATE
        {
            // Parse widget ID and update
            if (payload.size() >= 4) {
                uint32_t widget_id;
                memcpy(&widget_id, payload.data(), 4);
                // Update specific widget
            }
            break;
        }
        
        case 0x12:  // WIDGET_REMOVE
        {
            if (payload.size() >= 4) {
                uint32_t widget_id;
                memcpy(&widget_id, payload.data(), 4);
                renderer_->remove(widget_id);
            }
            break;
        }
        
        case 0xF0:  // PING
            connection_->send_frame(0xF1, {});  // PONG
            break;
    }
}

} // namespace cppux_browser

// ---------------------------------------------------------------------------
// Main entry point for standalone widget
// ---------------------------------------------------------------------------

int main(int argc, char* argv[]) {
    // Parse command line
    std::string host = "localhost";
    uint16_t port = 9090;
    std::string path = "/ux/dashboard";
    int width = 400;
    int height = 300;
    
    for (int i = 1; i < argc; i++) {
        std::string arg = argv[i];
        if (arg == "--host" && i + 1 < argc) {
            host = argv[++i];
        } else if (arg == "--port" && i + 1 < argc) {
            port = static_cast<uint16_t>(std::stoi(argv[++i]));
        } else if (arg == "--path" && i + 1 < argc) {
            path = argv[++i];
        } else if (arg == "--width" && i + 1 < argc) {
            width = std::stoi(argv[++i]);
        } else if (arg == "--height" && i + 1 < argc) {
            height = std::stoi(argv[++i]);
        }
    }
    
    cppux_browser::DesktopWidget widget(
        "Dashboard Widget", host, port, path, width, height);
    
    if (!widget.initialize()) {
        std::cerr << "Failed to initialize widget" << std::endl;
        return 1;
    }
    
    widget.run();
    widget.shutdown();
    
    return 0;
}
```

---

## 7. Server-Side: Sending Widget Trees

```cpp
// =============================================================================
// server_widget_sender.cpp — Server-side widget tree generation
// =============================================================================

#include "cppux_binary_browser.hpp"
#include <chrono>

namespace cppux_browser {

// Example: Generate a dashboard widget tree
std::shared_ptr<WidgetNode> create_dashboard_tree() {
    // Root container
    auto root = std::make_shared<WidgetNode>();
    root->id = 1;
    root->type = WidgetType::CONTAINER;
    root->x = 0;
    root->y = 0;
    root->width = 800;
    root->height = 600;
    
    // Title label
    auto title = std::make_shared<WidgetNode>();
    title->id = 2;
    title->parent_id = 1;
    title->type = WidgetType::LABEL;
    title->text = "System Dashboard";
    title->x = 10;
    title->y = 10;
    title->width = 780;
    title->height = 40;
    title->style.font_size = 24;
    title->style.font_weight = 700;
    root->children.push_back(title);
    
    // CPU usage chart
    auto cpu_chart = std::make_shared<WidgetNode>();
    cpu_chart->id = 3;
    cpu_chart->parent_id = 1;
    cpu_chart->type = WidgetType::CHART;
    cpu_chart->text = "CPU Usage";
    cpu_chart->x = 10;
    cpu_chart->y = 60;
    cpu_chart->width = 380;
    cpu_chart->height = 200;
    root->children.push_back(cpu_chart);
    
    // Memory usage chart
    auto mem_chart = std::make_shared<WidgetNode>();
    mem_chart->id = 4;
    mem_chart->parent_id = 1;
    mem_chart->type = WidgetType::CHART;
    mem_chart->text = "Memory Usage";
    mem_chart->x = 410;
    mem_chart->y = 60;
    mem_chart->width = 380;
    mem_chart->height = 200;
    root->children.push_back(mem_chart);
    
    // Status table
    auto status_table = std::make_shared<WidgetNode>();
    status_table->id = 5;
    status_table->parent_id = 1;
    status_table->type = WidgetType::TABLE;
    status_table->text = "Service Status";
    status_table->x = 10;
    status_table->y = 280;
    status_table->width = 780;
    status_table->height = 300;
    root->children.push_back(status_table);
    
    return root;
}

// Example: Server main loop
void server_main(uint16_t port) {
    // Create binary stream server
    BinaryStreamServer server;
    server.add_listener("0.0.0.0", port, CompressionType::ZSTD, 16 * 1024 * 1024);
    server.start();
    
    // Create serializer
    WidgetTreeSerializer serializer;
    
    // Main loop: send updated widget trees
    while (true) {
        auto tree = create_dashboard_tree();
        auto serialized = serializer.serialize(tree);
        
        // Broadcast to all connected clients
        server.broadcast(0, serialized);
        
        std::this_thread::sleep_for(std::chrono::seconds(1));
    }
}

} // namespace cppux_browser
```

---

## 8. YAML Definition for Binary Browser

```yaml
# binary_browser.yaml — Definition for the cppux binary browser
server:
  name: cppux_binary_browser
  version: 1.0.0
  language: c++

listeners:
  - protocol: cppux_binary
    port: 9090
    bind: 0.0.0.0
    binary_format: cppux/v2
    compression: zstd
    max_frame_size: 16MiB

binary_routes:
  - path: /ux/dashboard
    handler: dashboard_stream
    stream_type: render
    direction: server_to_client
  - path: /ux/monitor
    handler: monitor_stream
    stream_type: render
    direction: server_to_client
  - path: /ux/events
    handler: event_stream
    stream_type: events
    direction: bidirectional

browser:
  engine: embedded
  output: application
  target:
    server_host: localhost
    binary_port: 9090
  embedded:
    cppux_source: ../cppux-native
    window:
      title: "LOWL Browser"
      width: 1280
      height: 720
      resizable: true
      decorations: true
    panels:
      - { id: main, type: cppux_stream, port: 9090, path: /ux/dashboard }

build:
  language: c++
  target: linux
  compiler: gcc
  configuration: Release
  output_type: binary
```

---

## 9. Summary: Why This Approach Works

| Aspect | Full Browser (CEF) | cppux Binary Browser |
|--------|-------------------|---------------------|
| Dependency size | 200MB+ | ~5MB |
| Build complexity | Very high | Low |
| Content format | HTML/CSS/JS | Binary widget tree |
| Parsing overhead | High | None |
| JavaScript VM | Required | Not needed |
| Layout engine | Required | cppux built-in |
| Security surface | Large (browser) | Small (TCP + decoder) |
| Binary streaming | Difficult | Native |
| Event handling | JS bridge | Direct |
| Cross-platform | Complex | cppux handles it |

The cppux binary browser is not a "browser" in the traditional sense. It's a **widget stream renderer** that happens to be embedded in a window. The server sends widget trees; the client renders them. No HTML, no CSS, no JavaScript, no DOM. Just binary in, widgets out.

This is the correct architecture for your use case: a native, fast, secure way to display dynamic content from your server without the overhead of a full browser engine.
