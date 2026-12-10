// Network and WiFi management
// ============================================================================

#ifndef NETWORK_H
#define NETWORK_H

#include <Arduino.h>
#include <ArduinoJson.h>
#include "config.h"

class WiFiServer;
class WiFiClient;
class ILI9163Display;

class NetworkManager {
private:
  WiFiServer* server;
  WiFiClient* client;
  String localIP;
  bool handshakeSent;
  String lastScreenId;
  uint16_t* frameBuffer;

  // Connection health tracking
  unsigned long lastClientCheck;
  int consecutiveErrors;

  // Wi-Fi link tracking, used to recreate the server after a reconnect
  bool wifiWasUp;
  unsigned long linkDownSince;
  uint32_t localIPv4;
  bool addressChanged;

  // Listening socket tracking, used to retry a failed bind
  bool serverBindFailed;
  unsigned long lastServerAttempt;

  void handleClientDisconnect();
  void startServer();
  void stopServer();

public:
  NetworkManager();
  ~NetworkManager();
  
  void begin();
  void update();

  // Link upkeep only: handles drops, reconnects, the server and the address.
  // Safe to call in every state, including idle. Returns true while Wi-Fi is up.
  bool maintainLink();

  // True once after the local address changed, then false until it changes again
  bool consumeAddressChanged();
  void disconnect();
  
  bool hasClient() const;
  String getLocalIP() const { return localIP; }
  
  void sendResponse(const char* status, int code, const char* message, const char* lastScreen = nullptr);
  void sendHandshake();
  void sendCommand(const char* command, const char* extra = nullptr);
  
  // Where a DISPLAY payload is received: EXPECTED_PAYLOAD_SIZE bytes, RGB565 in native
  // (little endian) order. Pass the display buffer to receive frames with no copy.
  void setFrameBuffer(uint16_t* buffer) { frameBuffer = buffer; }

  // Callback for a fully received frame. ``buffer`` is the buffer given to setFrameBuffer.
  void (*onDisplayData)(uint16_t* buffer, const char* screenId);
  // Callback for a frame that did not arrive in full after at least one byte was written:
  // the frame buffer holds part of it
  void (*onFrameAborted)();
  void (*onConnectionChange)(bool connected);

private:
  void setupWiFi();
  void applyStaticIPConfig();
  bool handleClient();
  bool readJsonHeader(DynamicJsonDocument& doc);
  bool readBinaryPayload(uint8_t* buffer, uint32_t length, uint32_t& bytesRead);
};

#endif