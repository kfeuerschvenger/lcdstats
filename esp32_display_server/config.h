// Configuration constants
// ============================================================================

#ifndef CONFIG_H
#define CONFIG_H

// Display settings
#define SCREEN_WIDTH 128
#define SCREEN_HEIGHT 128

// Pin configuration for ESP32-C3
#define TFT_CS   7
#define TFT_DC   10
#define TFT_RST  8
#define TFT_MOSI 6
#define TFT_SCLK 4

// Button pin
#define BUTTON_PIN 2

// Display offsets (calibrated for your screen)
#define COLSTART 2
#define ROWSTART 3

// SPI configuration
#define SPI_FREQUENCY 30000000
#define SPI_MODE SPI_MODE3

// ============================================================================
// NETWORK SETTINGS - CHANGE THESE!
// ============================================================================

// Network settings
#define WIFI_SSID "YourNetworkName"      // CHANGE THIS
#define WIFI_PASSWORD "YourPassword"     // CHANGE THIS (plain text, not PSK hash)
#define SERVER_PORT 8080

// Static IP configuration. Set to 1 to use the static address below; 0 uses DHCP.
#define STATIC_IP_ENABLED 0

// Placeholder addresses from the documentation range 192.0.2.0/24 (RFC 5737).
// They are not real: replace all of them with values valid for your network
// before setting STATIC_IP_ENABLED to 1.
#define STATIC_IP_0 192                  // Device address, first octet
#define STATIC_IP_1 0
#define STATIC_IP_2 2
#define STATIC_IP_3 10

#define GATEWAY_IP_0 192                 // Your router address
#define GATEWAY_IP_1 0
#define GATEWAY_IP_2 2
#define GATEWAY_IP_3 1

#define SUBNET_0 255
#define SUBNET_1 255
#define SUBNET_2 255
#define SUBNET_3 0

#define PRIMARY_DNS_0 192                // Primary DNS (usually the router)
#define PRIMARY_DNS_1 0
#define PRIMARY_DNS_2 2
#define PRIMARY_DNS_3 1

#define SECONDARY_DNS_0 192              // Secondary DNS
#define SECONDARY_DNS_1 0
#define SECONDARY_DNS_2 2
#define SECONDARY_DNS_3 2

// Time the link must stay down before the connection is restarted by hand, in
// milliseconds. Until then the built-in auto-reconnect is left alone, because
// forcing a reconnect can cancel an attempt that is already in progress.
#define WIFI_FORCE_RECONNECT_AFTER 30000

// Hard cap on the wait, in milliseconds. Normally the manual restart waits for
// the stack to leave WL_IDLE_STATUS; once the link has been down this long it
// is forced whatever the status, so a stuck status cannot block recovery.
#define WIFI_FORCE_RECONNECT_HARD_CAP (5UL * WIFI_FORCE_RECONNECT_AFTER)

// Delay before retrying a failed server bind, in milliseconds
#define SERVER_RETRY_INTERVAL 5000

// ============================================================================
// TIMING & PROTOCOL SETTINGS (usually don't need to change)
// ============================================================================

// Timing constants
#define LONG_PRESS_THRESHOLD 3000       // 3 seconds for long press
#define CONNECTION_TIMEOUT 30000        // 30 seconds without data = disconnected
#define DISCONNECTED_TIMEOUT 180000     // 3 minutes in disconnected = idle
#define EXPECTED_PAYLOAD_SIZE (SCREEN_WIDTH * SCREEN_HEIGHT * 2)

// Per-frame serial logging: the received header, the "Received display data" line and every
// successful response. Leave it at 0 for normal use: at 115200 baud each frame would otherwise
// block the loop for the time it takes to print about 290 bytes, which is up to 25 ms.
// Connection-level messages and every error response are logged whatever this is set to.
#ifndef DEBUG_FRAMES
#define DEBUG_FRAMES 0
#endif

// Protocol version advertised in the handshake. Version 2 lets the client send the payload right
// behind the DISPLAY header, with no "ready" reply in between. A client that does not announce
// version 2 in its header still gets the "ready" reply, so older clients keep working.
#ifndef FW_PROTOCOL_VERSION
#define FW_PROTOCOL_VERSION 2
#endif

// Response codes
#define CODE_OK 0
#define CODE_BAD_FORMAT 1
#define CODE_AUTH_FAILED 2
#define CODE_FRAGMENT_MISSING 3
#define CODE_INTERNAL_ERROR 4

// Color definitions (RGB565)
#define COLOR_BLACK   0x0000
#define COLOR_WHITE   0xFFFF
#define COLOR_RED     0xF800
#define COLOR_GREEN   0x07E0
#define COLOR_BLUE    0x001F
#define COLOR_YELLOW  0xFFE0
#define COLOR_CYAN    0x07FF
#define COLOR_MAGENTA 0xF81F

#endif