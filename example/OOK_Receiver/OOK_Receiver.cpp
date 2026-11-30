/*
 Basic rtl_433_ESP example for OOK/ASK Devices

*/

#include <ArduinoJson.h>
#include <ArduinoLog.h>
#ifndef STATUS_LED_GPIO
#  include <FastLED.h>
#endif
// ArduinoLog and NimBLE both define LOG_LEVEL_ERROR (2 vs 3); ArduinoLog's is already expanded, so drop it before NimBLE redefines it.
#undef LOG_LEVEL_ERROR
#include <NimBLEDevice.h>
#include <Preferences.h>
#include <esp_sleep.h>
#include <nvs_flash.h>
#include <esp_system.h>
#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>
#include <rtl_433_ESP.h>

#include <algorithm>

#include "lis3dh.h"

#ifndef RF_MODULE_FREQUENCY
#  define RF_MODULE_FREQUENCY 433.92
#endif

#define JSON_MSG_BUFFER        512
#ifdef LIS_INT1
#  define LIS3DH_INT_PIN (gpio_num_t) LIS_INT1
#else
#  define LIS3DH_INT_PIN GPIO_NUM_26 // ESP32 GPIO pin connected to LIS3DH INT1
#endif
#define SLEEP_DURATION_MINUTES 5
#define SLEEP_DURATION_US      (SLEEP_DURATION_MINUTES * 60 * 1000000ULL)
#define GO_TO_SLEEP_MS         30000

#ifndef BATTERY_ADC_PIN
#  define BATTERY_ADC_PIN A2 // 220k/220k divider; custom board: GPIO1 (ADC1_CH0)
#endif

#ifdef STATUS_LED_GPIO // custom board: plain LED on a GPIO instead of the WS2812
#  define STATUS_LED_ON()  digitalWrite(STATUS_LED_GPIO, HIGH)
#  define STATUS_LED_OFF() digitalWrite(STATUS_LED_GPIO, LOW)
#else
#  define LED_PIN     D8
#  define NUM_LEDS    1
#  define BRIGHTNESS  64 // Max 255
#  define LED_TYPE    WS2812B
#  define COLOR_ORDER GRB
#endif

const char* bleServiceUUID = "e5e84350-ffd5-4b15-ba12-024b7e65ed06";
const char* bleCharacteristicUUID = "e5e84351-ffd5-4b15-ba12-024b7e65ed06";
const char* bleBatteryCharacteristicUUID = "e5e84352-ffd5-4b15-ba12-024b7e65ed06";
const char* bleAccelerometerCharacteristicUUID = "e5e84353-ffd5-4b15-ba12-024b7e65ed06";
// One signed byte, BLE TX power in dBm; writes are clamped to the chip's range.
const char* bleTxPowerCharacteristicUUID = "e5e84354-ffd5-4b15-ba12-024b7e65ed06";

// Supported BLE TX power range (esp_power_level_t in esp_bt.h).
#ifdef CONFIG_IDF_TARGET_ESP32S3
#  define BLE_TX_POWER_MIN_DBM (-24)
#  define BLE_TX_POWER_MAX_DBM 20
#else // classic ESP32
#  define BLE_TX_POWER_MIN_DBM (-12)
#  define BLE_TX_POWER_MAX_DBM 9
#endif

// Standard Device Information service and its Firmware Revision String characteristic.
const char* bleDeviceInfoServiceUUID = "180A";
const char* bleFirmwareRevisionCharacteristicUUID = "2A26";

#ifndef FIRMWARE_VERSION
#  define FIRMWARE_VERSION "1.0.0"
#endif

#ifndef STATUS_LED_GPIO
CRGB leds[NUM_LEDS];
#endif

#define MAX_SENSORS          8
#define MAX_SENSOR_ID_LENGTH 16

String sensorLocations[MAX_SENSORS];

uint32_t _milliVolts = 0;

char messageBuffer[JSON_MSG_BUFFER];

static NimBLEServer* pBLEServer;
static LIS3DH lis3dh;
static Preferences preferences;

static bool subscribedToAccelerometer = false;
static volatile bool batteryUpdatePending = false; // set by onSubscribe (BLE task), sent from loop()

// Set by the TX power write (BLE task); loop() then disconnects the app and reboots so the new power applies from a clean start.
// The short delay lets the write response reach the app before the link is dropped.
#define TX_POWER_REBOOT_DELAY_MS 500
static volatile bool txPowerRebootPending = false;
static volatile unsigned long txPowerRebootAtMs = 0;

// The BLE task writes the sensor list and the loop task reads it, so every access takes this.
static SemaphoreHandle_t configMutex;

class ConfigLock {
 public:
  ConfigLock() { xSemaphoreTake(configMutex, portMAX_DELAY); }
  ~ConfigLock() { xSemaphoreGive(configMutex); }
};

// Configuration storage functions
static void sensorKey(int slot, char* key, size_t size) {
  snprintf(key, size, "sensor-%d", slot + 1);
}

// Sets one slot, in memory and in flash; an empty id clears it.
void setSensorLocation(int slot, const String& id) {
  ConfigLock lock;
  sensorLocations[slot] = id;

  char key[16];
  sensorKey(slot, key, sizeof(key));

  if (!preferences.begin("tpms-config", false)) {
    Serial.println("Failed to open preferences for writing");
    return;
  }
  if (id.length() > 0) {
    preferences.putString(key, id);
  } else if (preferences.isKey(key)) {
    preferences.remove(key);
  }
  preferences.end();
  Serial.printf("Sensor slot %d set to \"%s\"\n", slot, id.c_str());
}

// Index of the slot holding this id, or -1.
int findSensorPosition(const String& id) {
  ConfigLock lock;
  for (int i = 0; i < MAX_SENSORS; i++) {
    if (sensorLocations[i].length() > 0 && sensorLocations[i] == id) {
      return i;
    }
  }
  return -1;
}

// Forgets every stored sensor position, in memory and in flash.
void clearConfiguration() {
  ConfigLock lock;
  for (int i = 0; i < MAX_SENSORS; i++) {
    sensorLocations[i] = "";
  }

  if (!preferences.begin("tpms-config", false)) {
    Serial.println("Failed to open preferences for clearing");
    return;
  }
  preferences.clear();
  preferences.end();
  Serial.println("Configuration cleared");
}

void loadConfiguration() {
  ConfigLock lock;
  if (!preferences.begin("tpms-config", true)) {
    Serial.println("Failed to open preferences for reading - using defaults");
    for (int i = 0; i < MAX_SENSORS; i++) {
      sensorLocations[i] = "";
    }
    return;
  }
  for (int i = 0; i < MAX_SENSORS; i++) {
    char key[16];
    sensorKey(i, key, sizeof(key));
    sensorLocations[i] = preferences.getString(key, "");
  }
  preferences.end();
  Serial.println("Configuration loaded");
  for (int i = 0; i < MAX_SENSORS; i++) {
    if (sensorLocations[i].length() > 0) {
      Serial.print(i);
      Serial.println(" - " + sensorLocations[i]);
    }
  }
}

// The BLE TX power lives in its own namespace so the RESET command (which clears "tpms-config") leaves it alone.
static void saveTxPower(int8_t dbm) {
  ConfigLock lock;
  if (!preferences.begin("tpms-ble", false)) {
    Serial.println("Failed to open preferences for saving BLE TX power");
    return;
  }
  preferences.putChar("txpower", dbm);
  preferences.end();
}

// Logs the TX power the controller holds for advertising, scanning and connections (255 = read error); needs no connection.
static void logTxPower() {
  Serial.printf("BLE TX power (dBm): advertise=%d scan=%d connection=%d all=%d\n",
                NimBLEDevice::getPower(NimBLETxPowerType::Advertise),
                NimBLEDevice::getPower(NimBLETxPowerType::Scan),
                NimBLEDevice::getPower(NimBLETxPowerType::Connection),
                NimBLEDevice::getPower());
}

// Applies the saved BLE TX power, if any, clamped to this chip's range.
static void restoreTxPower() {
  int8_t saved = 0;
  {
    ConfigLock lock;
    if (!preferences.begin("tpms-ble", true)) {
      return;
    }
    bool found = preferences.isKey("txpower");
    if (found) {
      saved = preferences.getChar("txpower", 0);
    }
    preferences.end();
    if (!found) {
      return;
    }
  }

  int dbm = std::min(std::max((int)saved, BLE_TX_POWER_MIN_DBM), BLE_TX_POWER_MAX_DBM);
  if (NimBLEDevice::setPower((int8_t)dbm)) {
    Serial.printf("Restored BLE TX power: %d dBm\n", dbm);
  } else {
    Serial.printf("Failed to restore BLE TX power %d dBm\n", dbm);
  }
}

/**  None of these are required as they will be handled by the library with defaults. **
 **                       Remove as you see fit for your needs                        */
class ServerCallbacks : public NimBLEServerCallbacks {
  void onConnect(NimBLEServer* pServer, NimBLEConnInfo& connInfo) override {
    Serial.printf("Client address: %s\n", connInfo.getAddress().toString().c_str());

    /**
         *  We can use the connection handle here to ask for different connection parameters.
         *  Args: connection handle, min connection interval, max connection interval
         *  latency, supervision timeout.
         *  Units; Min/Max Intervals: 1.25 millisecond increments.
         *  Latency: number of intervals allowed to skip.
         *  Timeout: 10 millisecond increments.
         */
    pServer->updateConnParams(connInfo.getConnHandle(), 24, 48, 0, 180);
  }

  void onDisconnect(NimBLEServer* pServer, NimBLEConnInfo& connInfo, int reason) override {
    Serial.printf("Client disconnected - start advertising\n");
    subscribedToAccelerometer = false;
    NimBLEDevice::startAdvertising();
  }

  void onMTUChange(uint16_t MTU, NimBLEConnInfo& connInfo) override {
    Serial.printf("MTU updated: %u for connection ID: %u\n", MTU, connInfo.getConnHandle());
  }

  /********************* Security handled here *********************/
  uint32_t onPassKeyDisplay() override {
    Serial.printf("Server Passkey Display\n");
    /**
         * This should return a random 6 digit number for security
         *  or make your own static passkey as done here.
         */
    return 123456;
  }

  void onConfirmPassKey(NimBLEConnInfo& connInfo, uint32_t pass_key) override {
    Serial.printf("The passkey YES/NO number: %" PRIu32 "\n", pass_key);
    /** Inject false if passkeys don't match. */
    NimBLEDevice::injectConfirmPasskey(connInfo, true);
  }

  void onAuthenticationComplete(NimBLEConnInfo& connInfo) override {
    /** Check that encryption was successful, if not we disconnect the client */
    if (!connInfo.isEncrypted()) {
      NimBLEDevice::getServer()->disconnect(connInfo.getConnHandle());
      Serial.printf("Encrypt connection failed - disconnecting client\n");
      return;
    }

    Serial.printf("Secured connection to: %s\n", connInfo.getAddress().toString().c_str());
  }
} serverCallbacks;

/** Handler class for characteristic actions */
class CharacteristicCallbacks : public NimBLECharacteristicCallbacks {
  void onRead(NimBLECharacteristic* pCharacteristic, NimBLEConnInfo& connInfo) override {
    Serial.printf("%s : onRead(), value: %s\n",
                  pCharacteristic->getUUID().toString().c_str(),
                  pCharacteristic->getValue().c_str());
  }

  void onWrite(NimBLECharacteristic* pCharacteristic, NimBLEConnInfo& connInfo) override {
    Serial.printf("%s : onWrite(), value: %s\n",
                  pCharacteristic->getUUID().toString().c_str(),
                  pCharacteristic->getValue().c_str());

    std::string uuid = std::string(pCharacteristic->getUUID());

    if (uuid == bleCharacteristicUUID) {
      String value = pCharacteristic->getValue().c_str();

      // The app sends this to reset the device's stored configuration.
      if (value == "RESET") {
        clearConfiguration();
        return;
      }

      int delimterPos = value.indexOf('|');
      if (delimterPos == -1) {
        Serial.println("Ignored write: no slot");
        return;
      }

      // "id|slot" stores a sensor id in a slot; an empty id clears the slot.
      String stringPart = value.substring(0, delimterPos);
      String intPart = value.substring(delimterPos + 1);

      bool slotIsNumber = intPart.length() > 0;
      for (unsigned int i = 0; i < intPart.length(); i++) {
        if (!isDigit(intPart[i])) {
          slotIsNumber = false;
        }
      }

      int integerValue = slotIsNumber ? intPart.toInt() : -1;

      if (integerValue < 0 || integerValue >= MAX_SENSORS) {
        Serial.println("Ignored write: bad slot " + intPart);
        return;
      }

      if (stringPart.length() > MAX_SENSOR_ID_LENGTH) {
        Serial.println("Ignored write: id too long");
        return;
      }

      setSensorLocation(integerValue, stringPart);
    } else if (uuid == bleTxPowerCharacteristicUUID) {
      // One signed byte: the requested BLE TX power in dBm.
      NimBLEAttValue raw = pCharacteristic->getValue();
      if (raw.size() != 1) {
        Serial.println("Ignored TX power write: expected 1 byte");
        return;
      }

      int dbm = (int8_t)raw.data()[0];
      dbm = std::min(std::max(dbm, BLE_TX_POWER_MIN_DBM), BLE_TX_POWER_MAX_DBM);

      if (NimBLEDevice::setPower((int8_t)dbm)) {
        Serial.printf("BLE TX power set to %d dBm\n", dbm);
        saveTxPower((int8_t)dbm);
        txPowerRebootAtMs = millis() + TX_POWER_REBOOT_DELAY_MS;
        txPowerRebootPending = true;
      } else {
        Serial.printf("Failed to set BLE TX power to %d dBm\n", dbm);
      }

      // Read back what the radio is using, so the app sees the level actually applied.
      int8_t applied = (int8_t)NimBLEDevice::getPower();
      pCharacteristic->setValue((uint8_t*)&applied, 1);
    }
  }

  /**
     *  The value returned in code is the NimBLE host return code.
     */
  void onStatus(NimBLECharacteristic* pCharacteristic, int code) override {
    //Serial.printf("Notification/Indication return code: %d, %s\n", code, NimBLEUtils::returnCodeToString(code));
  }

  /** Peer subscribed to notifications/indications */
  void onSubscribe(NimBLECharacteristic* pCharacteristic, NimBLEConnInfo& connInfo, uint16_t subValue) override {
    std::string uuid = std::string(pCharacteristic->getUUID());

    std::string str = "Address: ";
    str += connInfo.getAddress().toString();
    if (subValue == 0) {
      if (uuid == bleAccelerometerCharacteristicUUID)
        subscribedToAccelerometer = false;

      str += " Unsubscribed to ";
    } else if (subValue == 1) {
      if (uuid == bleAccelerometerCharacteristicUUID)
        subscribedToAccelerometer = true;

      str += " Subscribed to notifications for ";
    } else if (subValue == 2) {
      if (uuid == bleAccelerometerCharacteristicUUID)
        subscribedToAccelerometer = true;

      str += " Subscribed to indications for ";
    } else if (subValue == 3) {
      if (uuid == bleAccelerometerCharacteristicUUID)
        subscribedToAccelerometer = true;

      str += " Subscribed to notifications and indications for ";
    }
    str += uuid;

    if (subValue != 0 && uuid == bleBatteryCharacteristicUUID)
      batteryUpdatePending = true;

    Serial.printf("%s\n", str.c_str());
  }
} chrCallbacks;

/** Handler class for descriptor actions */
class DescriptorCallbacks : public NimBLEDescriptorCallbacks {
  void onWrite(NimBLEDescriptor* pDescriptor, NimBLEConnInfo& connInfo) override {
    std::string dscVal = pDescriptor->getValue();
    Serial.printf("Descriptor written value: %s\n", dscVal.c_str());
  }

  void onRead(NimBLEDescriptor* pDescriptor, NimBLEConnInfo& connInfo) override {
    Serial.printf("%s Descriptor read\n", pDescriptor->getUUID().toString().c_str());
  }
} dscCallbacks;

rtl_433_ESP rf; // use -1 to disable transmitter

int count = 0;

void logJson(JsonDocument jsondata) {
#if defined(ESP8266) || defined(ESP32) || defined(__AVR_ATmega2560__) || defined(__AVR_ATmega1280__)
  char JSONmessageBuffer[measureJson(jsondata) + 1];
  serializeJson(jsondata, JSONmessageBuffer, measureJson(jsondata) + 1);
#else
  char JSONmessageBuffer[JSON_MSG_BUFFER];
  serializeJson(jsondata, JSONmessageBuffer, JSON_MSG_BUFFER);
#endif
#if defined(setBitrate) || defined(setFreqDev) || defined(setRxBW)
  Log.setShowLevel(false);
  Log.notice(F("."));
  Log.setShowLevel(true);
#else
  uint32_t seconds = ((float)millis()) / 1000.0f;
  uint32_t hours = ((float)seconds) / 3600.0f;
  seconds = seconds % 3600;
  uint32_t minutes = ((float)seconds) / 60.0f;
  seconds = seconds % 60;

  printf("Received message : %02d:%02d:%02d - %s\n", hours, minutes, seconds, JSONmessageBuffer);
#endif
}

// Function to enter deep sleep
void goToDeepSleep() {
  Serial.println("Preparing to enter deep sleep.");

  Serial.println("Turning off the led");
#ifdef STATUS_LED_GPIO
  STATUS_LED_OFF();
#else
  FastLED.setBrightness(0);
  FastLED.show();
#endif

  // Configure LIS3DH interrupt pin as EXT0 wakeup source.
  // LIS3DH click interrupt is active HIGH by default. Wake up when the pin goes HIGH.
  Serial.println("Enabling EXT0 wakeup on GPIO " + String(LIS3DH_INT_PIN) + " (Active HIGH)");
  esp_sleep_enable_ext0_wakeup(LIS3DH_INT_PIN, 1);

  // Configure timer wakeup
  Serial.println("Enabling timer wakeup in " + String(SLEEP_DURATION_MINUTES) + " minutes.");
  esp_sleep_enable_timer_wakeup(SLEEP_DURATION_US);

  delay(1000); // Serial.flush() waits forever on built-in USB when no computer is attached, so the chip never slept on battery
  esp_deep_sleep_start(); // Enter deep sleep
}

// Function to print the cause of wakeup
void print_wakeup_reason() {
  esp_sleep_wakeup_cause_t wakeup_reason;
  wakeup_reason = esp_sleep_get_wakeup_cause();

  switch (wakeup_reason) {
    case ESP_SLEEP_WAKEUP_EXT0:
      Serial.println("Wakeup caused by external signal on RTC_IO (LIS3DH Interrupt).");
      lis3dh.ClearInterruptSource(); // IMPORTANT: Clear the interrupt source on LIS3DH
      break;
    case ESP_SLEEP_WAKEUP_TIMER:
      Serial.println("Wakeup caused by timer.");
      break;
    // Add other cases as needed (EXT1, TOUCHPAD, ULP, etc.)
    default:
      Serial.printf("Wakeup was not by EXT0 or Timer (reason: %d)\n", wakeup_reason);
      break;
  }
}

// {"model":"Schrader-EG53MA4","type":"TPMS","flags":"4c900080","id":"06C463","pressure_PSI":0,"temperature_F":81.0,"mic":"CHECKSUM","protocol":"Schrader TPMS EG53MA4, PA66GF35","rssi":-63,"duration":2511996}

void rtl_433_Callback(char* message) {
  JsonDocument jsonDocument;
  deserializeJson(jsonDocument, message);
  logJson(jsonDocument);
  count++;

  if (pBLEServer->getConnectedCount()) {
    NimBLEService* pService = pBLEServer->getServiceByUUID(bleServiceUUID);
    if (pService) {
      NimBLECharacteristic* pCharacteristic = pService->getCharacteristic(bleCharacteristicUUID);
      if (pCharacteristic) {
        // Some decoders report the id as a number; a reading without a usable id can't be attributed to a sensor.
        if (jsonDocument["id"].isNull()) {
          return;
        }
        String id = jsonDocument["id"].as<String>();
        if (id.length() == 0 || id.length() > MAX_SENSOR_ID_LENGTH) {
          return;
        }

        float pressure = jsonDocument["pressure_PSI"];
        int temperature = jsonDocument["temperature_F"];
        int rssi = jsonDocument["rssi"];
        
        // Round pressure to nearest integer
        int pressureRounded = round(pressure);

        int position = findSensorPosition(id);

        char buffer[64];
        snprintf(buffer, sizeof(buffer), "%s|%d|%d|%d|%d", id.c_str(), pressureRounded, temperature, rssi, position);
        Serial.println(buffer);
        pCharacteristic->setValue(buffer);
        pCharacteristic->notify();
      }
    }
  }
}

void setup() {
  Serial.begin(921600);

  configMutex = xSemaphoreCreateMutex();

  // Initialize NVS
  esp_err_t ret = nvs_flash_init();
  if (ret == ESP_ERR_NVS_NO_FREE_PAGES || ret == ESP_ERR_NVS_NEW_VERSION_FOUND) {
    Serial.println("NVS partition was truncated and needs to be erased");
    ESP_ERROR_CHECK(nvs_flash_erase());
    ret = nvs_flash_init();
  }
  if (ret != ESP_OK) {
    Serial.printf("Failed to initialize NVS: %s\n", esp_err_to_name(ret));
  } else {
    Serial.println("NVS initialized successfully");
  }

#ifdef STATUS_LED_GPIO
  pinMode(STATUS_LED_GPIO, OUTPUT);
  STATUS_LED_ON();
#else
  FastLED.addLeds<LED_TYPE, LED_PIN, COLOR_ORDER>(leds, NUM_LEDS).setCorrection(TypicalLEDStrip);
  FastLED.setBrightness(BRIGHTNESS);
  leds[0] = CRGB::Green;
  FastLED.show();
#endif

  delay(1000);

  print_wakeup_reason();

  if (!lis3dh.Init(LIS3DH_INT_PIN)) {
  }

  lis3dh.ClearInterruptSource();

  // Get MAC address for unique device naming
  uint8_t mac[6];
  esp_read_mac(mac, ESP_MAC_BT);
  
  char bleNameWithMac[50];
  sprintf(bleNameWithMac, "HLLYTPMS%02X%02X%02X", mac[3], mac[4], mac[5]);
  
  Serial.printf("BLE Device Name: %s\n", bleNameWithMac);
  Serial.printf("BT MAC Address: %02X:%02X:%02X:%02X:%02X:%02X\n",
                mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);

  NimBLEDevice::init(bleNameWithMac);
  logTxPower(); // controller default, before restoring the saved level
  restoreTxPower();
  logTxPower();

  pBLEServer = NimBLEDevice::createServer();
  pBLEServer->setCallbacks(&serverCallbacks);

  NimBLEService* pService = pBLEServer->createService(bleServiceUUID);
  NimBLECharacteristic* pCharacteristic = pService->createCharacteristic(bleCharacteristicUUID, NIMBLE_PROPERTY::READ | NIMBLE_PROPERTY::WRITE | NIMBLE_PROPERTY::NOTIFY);
  pCharacteristic->setCallbacks(&chrCallbacks);
  NimBLECharacteristic* pBatteryCharacteristic = pService->createCharacteristic(bleBatteryCharacteristicUUID, NIMBLE_PROPERTY::READ | NIMBLE_PROPERTY::NOTIFY);
  pBatteryCharacteristic->setCallbacks(&chrCallbacks);
  NimBLECharacteristic* pAccelerometerCharacteristic = pService->createCharacteristic(bleAccelerometerCharacteristicUUID, NIMBLE_PROPERTY::READ | NIMBLE_PROPERTY::NOTIFY);
  pAccelerometerCharacteristic->setCallbacks(&chrCallbacks);
  NimBLECharacteristic* pTxPowerCharacteristic = pService->createCharacteristic(bleTxPowerCharacteristicUUID, NIMBLE_PROPERTY::READ | NIMBLE_PROPERTY::WRITE);
  pTxPowerCharacteristic->setCallbacks(&chrCallbacks);
  {
    int8_t currentPower = (int8_t)NimBLEDevice::getPower();
    pTxPowerCharacteristic->setValue((uint8_t*)&currentPower, 1);
  }

  NimBLEService* pDeviceInfoService = pBLEServer->createService(bleDeviceInfoServiceUUID);
  NimBLECharacteristic* pFirmwareRevisionCharacteristic = pDeviceInfoService->createCharacteristic(bleFirmwareRevisionCharacteristicUUID, NIMBLE_PROPERTY::READ);
  pFirmwareRevisionCharacteristic->setValue(FIRMWARE_VERSION);

  /** Create an advertising instance and add the services to the advertised data */
  NimBLEAdvertising* pAdvertising = NimBLEDevice::getAdvertising();
  pAdvertising->setName(bleNameWithMac);
  pAdvertising->addServiceUUID(pService->getUUID());
  pAdvertising->enableScanResponse(true);
  pAdvertising->start();

#ifndef LOG_LEVEL
#  define LOG_LEVEL LOG_LEVEL_SILENT
#endif
  Log.begin(LOG_LEVEL, &Serial);
  Log.notice(F(" " CR));
  Log.notice(F("****** setup ******" CR));
  rf.initReceiver(RF_MODULE_RECEIVER_GPIO, RF_MODULE_FREQUENCY);
  rf.setCallback(rtl_433_Callback, messageBuffer, JSON_MSG_BUFFER);
  rf.enableReceiver();
  Log.notice(F("****** setup complete ******" CR));
  rf.getModuleStatus();

  pinMode(BATTERY_ADC_PIN, INPUT);

  loadConfiguration();
}

unsigned long uptime() {
  static unsigned long lastUptime = 0;
  static unsigned long uptimeAdd = 0;
  unsigned long uptime = millis() / 1000 + uptimeAdd;
  if (uptime < lastUptime) {
    uptime += 4294967;
    uptimeAdd += 4294967;
  }
  lastUptime = uptime;
  return uptime;
}

int next = uptime() + 30;

#if defined(setBitrate) || defined(setFreqDev) || defined(setRxBW)

#  ifdef setBitrate
#    define TEST    "setBitrate" // 17.24 was suggested
#    define STEP    2
#    define stepMin 1
#    define stepMax 300
// #    define STEP    1
// #    define stepMin 133
// #    define stepMax 138
#  elif defined(setFreqDev) // 40 kHz was suggested
#    define TEST    "setFrequencyDeviation"
#    define STEP    1
#    define stepMin 5
#    define stepMax 200
#  elif defined(setRxBW)
#    define TEST "setRxBandwidth"

#    ifdef defined(RF_SX1276) || defined(RF_SX1278)
#      define STEP    5
#      define stepMin 5
#      define stepMax 250
#    else
#      define STEP    5
#      define stepMin 58
#      define stepMax 812
// #      define STEP    0.01
// #      define stepMin 202.00
// #      define stepMax 205.00
#    endif
#  endif
float step = stepMin;
#endif

uint32_t battery_timeout = 0;
uint32_t accelerometer_timeout = 0;

uint16_t readMilliVolts(uint8_t pin) {
  return analogReadMilliVolts(pin) * 2;
}

void loop() {
  static unsigned long lastActivityTimestamp = millis();
  unsigned long idleDurationBeforeSleep = GO_TO_SLEEP_MS; // idle + no BLE

  rf.loop();

  if (txPowerRebootPending && (long)(millis() - txPowerRebootAtMs) >= 0) {
    Serial.println("BLE TX power changed - disconnecting and rebooting");
    if (pBLEServer) {
      for (uint16_t connHandle : pBLEServer->getPeerDevices()) {
        pBLEServer->disconnect(connHandle);
      }
    }
    delay(200); // let the disconnect go out
    ESP.restart();
  }

  if (battery_timeout++ % 10000 == 0 || batteryUpdatePending) {
    batteryUpdatePending = false;
    _milliVolts = readMilliVolts(BATTERY_ADC_PIN);

    if (_milliVolts > 4100)
      lastActivityTimestamp = millis();

    Serial.print(_milliVolts);
    Serial.println(" mV");

    if (pBLEServer->getConnectedCount()) {
      NimBLEService* pService = pBLEServer->getServiceByUUID(bleServiceUUID);
      if (pService) {
        NimBLECharacteristic* pCharacteristic = pService->getCharacteristic(bleBatteryCharacteristicUUID);
        if (pCharacteristic) {
          pCharacteristic->setValue(_milliVolts);
          pCharacteristic->notify();
        }
      }
    }
  }

  if (pBLEServer && pBLEServer->getConnectedCount() > 0) {
    lastActivityTimestamp = millis(); // Reset idle timer if BLE is connected

    if (subscribedToAccelerometer && accelerometer_timeout++ % 100 == 0) { // 10 times per second is fast enough
      AccelData accelData;
      if (lis3dh.ReadAcceleration(accelData)) {
        // Create simple string format: x|y|z
        char accelBuffer[64];
        memset(accelBuffer, 0, sizeof(accelBuffer));
        sprintf(accelBuffer, "%.3f|%.3f|%.3f", accelData.x, accelData.y, accelData.z);
        //Log.notice(F(accelBuffer));

        NimBLEService* pService = pBLEServer->getServiceByUUID(bleServiceUUID);
        if (pService) {
          NimBLECharacteristic* pCharacteristic = pService->getCharacteristic(bleAccelerometerCharacteristicUUID);
          if (pCharacteristic) {
            pCharacteristic->setValue(accelBuffer);
            pCharacteristic->notify();
          }
        }
      }
    }
  } else {
    if (millis() - lastActivityTimestamp > idleDurationBeforeSleep) {
      Log.notice(F("Idle time reached with no BLE connection. Entering deep sleep." CR));
      goToDeepSleep();
    }
  }

#if defined(setBitrate) || defined(setFreqDev) || defined(setRxBW)
  char stepPrint[8];
  if (uptime() > next) {
    next = uptime() + 30; // 15 seconds
    dtostrf(step, 7, 2, stepPrint);
    Log.notice(F(CR "Finished %s: %s, count: %d" CR), TEST, stepPrint, count);
    step += STEP;
    if (step > stepMax) {
      step = stepMin;
    }
    dtostrf(step, 7, 2, stepPrint);
    Log.notice(F("Starting %s with %s" CR), TEST, stepPrint);
    count = 0;

    int16_t state = 0;
#  ifdef setBitrate
    state = rf.setBitRate(step);
    RADIOLIB_STATE(state, TEST);
#  elif defined(setFreqDev)
    state = rf.setFrequencyDeviation(step);
    RADIOLIB_STATE(state, TEST);
#  elif defined(setRxBW)
    state = rf.setRxBandwidth(step);
    if ((state) != RADIOLIB_ERR_NONE) {
      Log.notice(F(CR "Setting  %s: to %s, failed" CR), TEST, stepPrint);
      next = uptime() - 1;
    }
#  endif

    rf.receiveDirect();
    // rf.getModuleStatus();
  }
#endif
}