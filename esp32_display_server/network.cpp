// Network and WiFi management implementation
// ============================================================================

#include "network.h"
#include <WiFi.h>

// An undefined macro would silently evaluate to 0 in #if; make the default explicit
#ifndef STATIC_IP_ENABLED
#define STATIC_IP_ENABLED 0
#endif

NetworkManager::NetworkManager() {
  server = nullptr;
  client = nullptr;
  handshakeSent = false;
  frameBuffer = nullptr;
  onDisplayData = nullptr;
  onFrameAborted = nullptr;
  onConnectionChange = nullptr;
  lastScreenId = "";
  lastClientCheck = 0;
  consecutiveErrors = 0;
  wifiWasUp = false;
  linkDownSince = 0;
  localIPv4 = 0;
  addressChanged = false;
  serverBindFailed = false;
  lastServerAttempt = 0;
}

NetworkManager::~NetworkManager() {
  disconnect();
  stopServer();
}

void NetworkManager::startServer() {
  unsigned long now = millis();

  if (server) {
    // WiFiServer converts to bool: true only while it is listening
    if (*server) return;
    stopServer();
  }

  // After a failed bind, wait before trying again instead of retrying on every loop pass
  if (serverBindFailed && now - lastServerAttempt < SERVER_RETRY_INTERVAL) return;
  lastServerAttempt = now;

  server = new WiFiServer(SERVER_PORT);
  server->begin();
  if (!*server) {
    Serial.println("Server bind failed on port " + String(SERVER_PORT) + ", will retry");
    serverBindFailed = true;
    stopServer();
    return;
  }

  serverBindFailed = false;
  server->setNoDelay(true);  // Disable Nagle's algorithm for lower latency
  Serial.println("Server started on port " + String(SERVER_PORT));
}

void NetworkManager::stopServer() {
  if (!server) return;
  server->end();
  delete server;
  server = nullptr;
}

// Applies the static IP configuration. It must run before every WiFi.begin():
// a disconnect can drop the configuration on newer cores.
void NetworkManager::applyStaticIPConfig() {
#if STATIC_IP_ENABLED
  IPAddress staticIP(STATIC_IP_0, STATIC_IP_1, STATIC_IP_2, STATIC_IP_3);
  IPAddress gateway(GATEWAY_IP_0, GATEWAY_IP_1, GATEWAY_IP_2, GATEWAY_IP_3);
  IPAddress subnet(SUBNET_0, SUBNET_1, SUBNET_2, SUBNET_3);
  IPAddress primaryDNS(PRIMARY_DNS_0, PRIMARY_DNS_1, PRIMARY_DNS_2, PRIMARY_DNS_3);
  IPAddress secondaryDNS(SECONDARY_DNS_0, SECONDARY_DNS_1, SECONDARY_DNS_2, SECONDARY_DNS_3);
  
  if (!WiFi.config(staticIP, gateway, subnet, primaryDNS, secondaryDNS)) {
    Serial.println("Failed to configure static IP");
  }
#endif
}

void NetworkManager::setupWiFi() {
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);  // Enable auto-reconnect

  applyStaticIPConfig();

  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("Connecting to WiFi");
  
  int attempts = 0;
  while (WiFi.status() != WL_CONNECTED && attempts < 20) {
    delay(500);
    Serial.print(".");
    attempts++;
  }
  
  if (WiFi.status() == WL_CONNECTED) {
    localIP = WiFi.localIP().toString();
    localIPv4 = (uint32_t)WiFi.localIP();
    Serial.println("\nWiFi Connected!");
    Serial.print("IP Address: ");
    Serial.println(localIP);
    Serial.print("Signal Strength: ");
    Serial.print(WiFi.RSSI());
    Serial.println(" dBm");
  } else {
    Serial.println("\nWiFi connection failed!");
  }
}

void NetworkManager::begin() {
  setupWiFi();
  
  wifiWasUp = (WiFi.status() == WL_CONNECTED);
  linkDownSince = millis();
  if (wifiWasUp) {
    startServer();
  }
}

bool NetworkManager::consumeAddressChanged() {
  bool changed = addressChanged;
  addressChanged = false;
  return changed;
}

bool NetworkManager::maintainLink() {
  unsigned long now = millis();
  wl_status_t status = WiFi.status();

  // Wi-Fi link down: drop the client and the server, then let the stack recover
  if (status != WL_CONNECTED) {
    if (wifiWasUp) {
      Serial.println("WiFi disconnected, waiting for reconnect...");
      wifiWasUp = false;
      linkDownSince = now;
      handleClientDisconnect();
      stopServer();

      // Do not show a stale address: redraw now, and let the next connection raise
      // the change flag again even if DHCP hands back the same address
      localIP = "";
      localIPv4 = 0;
      addressChanged = true;
    }

    // setAutoReconnect(true) already retries in the background. Calling
    // WiFi.reconnect() on a short timer can cancel an attempt in progress
    // (core 2.x disconnects first), so a manual restart is only a last resort:
    // the link has been down for WIFI_FORCE_RECONNECT_AFTER and no association
    // is in progress (WL_IDLE_STATUS means the stack is still connecting). If
    // the link stays down for WIFI_FORCE_RECONNECT_HARD_CAP the restart is
    // forced whatever the status.
    unsigned long downFor = now - linkDownSince;
    bool waitedLongEnough = downFor >= WIFI_FORCE_RECONNECT_AFTER && status != WL_IDLE_STATUS;
    if (waitedLongEnough || downFor >= WIFI_FORCE_RECONNECT_HARD_CAP) {
      linkDownSince = now;
      Serial.println("WiFi still down, restarting the connection...");
      WiFi.disconnect();
      applyStaticIPConfig();
      WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
      WiFi.setAutoReconnect(true);
    }
    return false;
  }

  // Wi-Fi link (re)established: create the server
  if (!wifiWasUp) {
    wifiWasUp = true;
    Serial.println("WiFi reconnected");
  }

  // Track the address on every pass: DHCP can hand out a new one while the link stays up
  uint32_t currentIPv4 = (uint32_t)WiFi.localIP();
  if (currentIPv4 != localIPv4) {
    localIPv4 = currentIPv4;
    localIP = WiFi.localIP().toString();
    addressChanged = true;
    Serial.println("IP Address: " + localIP);
  }

  startServer();
  return true;
}

void NetworkManager::update() {
  unsigned long now = millis();

  if (!maintainLink()) return;
  if (!server) return;

  // Periodic client health check (every 5 seconds)
  if (client && (now - lastClientCheck > 5000)) {
    lastClientCheck = now;
    
    if (!client->connected()) {
      Serial.println("Client health check failed");
      handleClientDisconnect();
      return;
    }
  }
  
  // Check for new client
  if (!client || !client->connected()) {
    if (client) {
      handleClientDisconnect();
    }
    
    WiFiClient newClient = server->available();
    if (newClient) {
      client = new WiFiClient(newClient);
      client->setNoDelay(true);  // Disable Nagle's algorithm
      
      Serial.println("New client connected");
      Serial.print("Client IP: ");
      Serial.println(client->remoteIP());
      
      sendHandshake();
      handshakeSent = true;
      consecutiveErrors = 0;
      lastClientCheck = millis();
      
      if (onConnectionChange) {
        onConnectionChange(true);
      }
    }
  }
  
  // Handle client data
  if (client && client->available()) {
    if (!handleClient()) {
      consecutiveErrors++;
      if (consecutiveErrors >= 3) {
        Serial.println("Too many consecutive errors, disconnecting client");
        handleClientDisconnect();
      }
    } else {
      consecutiveErrors = 0;
    }
  }
}

void NetworkManager::handleClientDisconnect() {
  bool wasConnected = handshakeSent;
  
  if (client) {
    client->stop();
    delete client;
    client = nullptr;
  }
  
  handshakeSent = false;
  consecutiveErrors = 0;
  
  if (wasConnected && onConnectionChange) {
    onConnectionChange(false);
  }
}

void NetworkManager::disconnect() {
  handleClientDisconnect();
}

bool NetworkManager::hasClient() const {
  return client && client->connected() && handshakeSent;
}

void NetworkManager::sendHandshake() {
  if (!client) return;
  
  DynamicJsonDocument doc(256);
  doc["status"] = "ready";
  doc["code"] = CODE_OK;
  doc["width"] = SCREEN_WIDTH;
  doc["height"] = SCREEN_HEIGHT;
  doc["format"] = "RGB565";
  doc["endianness"] = "little";
  doc["protocol"] = FW_PROTOCOL_VERSION;

  String output;
  serializeJson(doc, output);
  client->println(output);
  client->flush();  // Ensure data is sent immediately
  Serial.println("Handshake sent: " + output);
}

void NetworkManager::sendResponse(const char* status, int code, const char* message, const char* lastScreen) {
  if (!client) return;
  
  DynamicJsonDocument doc(512);
  doc["status"] = status;
  doc["code"] = code;
  if (message) doc["message"] = message;
  if (lastScreen) doc["lastScreen"] = lastScreen;
  
  String output;
  serializeJson(doc, output);
  client->println(output);
  client->flush();
  // A successful response goes out for every frame; only errors are logged unless DEBUG_FRAMES is set
  if (DEBUG_FRAMES || code != CODE_OK) {
    Serial.println("Response: " + output);
  }
}

void NetworkManager::sendCommand(const char* command, const char* extra) {
  if (!client) return;
  
  DynamicJsonDocument doc(256);
  doc["command"] = command;
  if (extra) doc["last"] = extra;
  
  String output;
  serializeJson(doc, output);
  client->println(output);
  client->flush();
  Serial.println("Command sent: " + output);
}

bool NetworkManager::readJsonHeader(DynamicJsonDocument& doc) {
  if (!client || !client->available()) return false;
  
  String line = client->readStringUntil('\n');
  line.trim();
  
  if (line.length() == 0) return false;
  
#if DEBUG_FRAMES
  Serial.println("Received JSON: " + line);
#endif

  DeserializationError error = deserializeJson(doc, line);
  if (error) {
    Serial.print("JSON parse error: ");
    Serial.println(error.c_str());
    sendResponse("error", CODE_BAD_FORMAT, "Invalid JSON");
    return false;
  }
  
  return true;
}

// ``bytesRead`` reports how many bytes were written into ``buffer``, also when the read fails
bool NetworkManager::readBinaryPayload(uint8_t* buffer, uint32_t length, uint32_t& bytesRead) {
  bytesRead = 0;
  if (!client) return false;

  unsigned long startTime = millis();
  const unsigned long PAYLOAD_TIMEOUT = 5000;  // 5 second timeout
  
  while (bytesRead < length) {
    if (millis() - startTime > PAYLOAD_TIMEOUT) {
      Serial.print("Timeout reading payload: ");
      Serial.print(bytesRead);
      Serial.print("/");
      Serial.println(length);
      return false;
    }
    
    if (client->available()) {
      int available = client->available();
      int toRead = min(available, (int)(length - bytesRead));
      int read = client->readBytes(buffer + bytesRead, toRead);
      bytesRead += read;
    }
    
    if (!client->connected()) {
      Serial.println("Client disconnected during payload read");
      return false;
    }
    
    delay(1);
  }
  
  return bytesRead == length;
}

bool NetworkManager::handleClient() {
  if (!client) return false;
  
  DynamicJsonDocument doc(1024);
  if (!readJsonHeader(doc)) return false;
  
  const char* command = doc["command"];
  if (!command) {
    sendResponse("error", CODE_BAD_FORMAT, "Missing command field");
    return false;
  }
  
  if (strcmp(command, "DISPLAY") == 0) {
    uint32_t length = doc["length"];
    const char* screenId = doc["screen_id"];

    // A client that announces protocol 2 sends the payload right behind the header and does not
    // wait for "ready". An older client omits the field and still gets the reply.
    int clientProtocol = doc["protocol"] | 1;
    bool payloadFollows = clientProtocol >= 2;

    // On a header error the payload of a protocol 2 client is already on the wire. It cannot be
    // told apart from the JSON lines that follow, so the connection is closed after the error.
    const char* headerError = nullptr;
    int headerCode = CODE_BAD_FORMAT;
    if (length != EXPECTED_PAYLOAD_SIZE) {
      headerError = "Invalid payload length";
    } else if (!screenId) {
      headerError = "Missing screen_id";
    } else if (!frameBuffer) {
      headerError = "No frame buffer";
      headerCode = CODE_INTERNAL_ERROR;
    }
    if (headerError) {
      sendResponse("error", headerCode, headerError);
      if (payloadFollows) {
        handleClientDisconnect();
      }
      return false;
    }

    if (!payloadFollows) {
      sendResponse("ready", CODE_OK, "Waiting for payload");
    }

    // Read the payload straight into the display buffer: the wire format is RGB565, little
    // endian, which is the native order of the ESP32, so no copy or conversion is needed.
    // screenId points into doc, which stays alive until this function returns.
    uint32_t bytesReceived = 0;
    bool success = readBinaryPayload((uint8_t*)frameBuffer, length, bytesReceived);

    if (!success) {
      // Once a byte has been written the buffer holds part of a frame: keep it off the panel
      // until a whole one arrives. An abort before the first byte leaves the last frame intact.
      if (bytesReceived > 0 && onFrameAborted) {
        onFrameAborted();
      }
      sendResponse("error", CODE_FRAGMENT_MISSING, "Incomplete payload");
      // The rest of the payload may still arrive late and would be parsed as JSON lines,
      // so the stream is out of step whatever the protocol: close it.
      handleClientDisconnect();
      return false;
    }

    if (onDisplayData) {
      onDisplayData(frameBuffer, screenId);
      lastScreenId = String(screenId);
    }

    sendResponse("ok", CODE_OK, "displayed", screenId);
    return true;
    
  } else {
    sendResponse("error", CODE_BAD_FORMAT, "Unknown command");
    return false;
  }
}