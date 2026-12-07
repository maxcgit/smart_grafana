import os
import time
import base64
import requests
import tinytuya

TUYA_REGION = os.environ["TUYA_REGION"]
TUYA_CLIENT_ID = os.environ["TUYA_CLIENT_ID"]
TUYA_SECRET = os.environ["TUYA_SECRET"]
TUYA_DEVICE_ID = os.environ["TUYA_DEVICE_ID"]

GRAFANA_URL = "https://otlp-gateway-prod-eu-west-4.grafana.net/otlp/v1/metrics"
GRAFANA_USER = os.environ["GRAFANA_USER"] 
GRAFANA_TOKEN = os.environ["GRAFANA_TOKEN"] 

def get_tuya_metrics():
    c = tinytuya.Cloud(
        apiRegion=TUYA_REGION,
        apiKey=TUYA_CLIENT_ID,
        apiSecret=TUYA_SECRET
    )
    response = c.getstatus(TUYA_DEVICE_ID)
    if not response.get("success"):
        raise RuntimeError(f"Tuya API Error: {response}")
    
    status = {item["code"]: item["value"] for item in response["result"]}
    return status

def push_to_grafana(metrics_dict):
    timestamp_ns = int(time.time() * 1e9)
    otlp_metrics = []

    mapping = {
        "cur_power": ("tuya_power_watts", "W", 0.1),
        "cur_voltage": ("tuya_voltage_volts", "V", 0.1),
        "cur_current": ("tuya_current_ma", "mA", 1.0),
        "switch_1": ("tuya_switch_state", "1", 1.0)
    }

    for tuya_code, (metric_name, unit, multiplier) in mapping.items():
        if tuya_code in metrics_dict:
            raw_val = metrics_dict[tuya_code]
            val = float(int(raw_val) if isinstance(raw_val, bool) else raw_val) * multiplier
            
            otlp_metrics.append({
                "name": metric_name,
                "unit": unit,
                "gauge": {
                    "dataPoints": [{
                        "asDouble": val,
                        "timeUnixNano": timestamp_ns,
                        "attributes": [
                            {"key": "device_id", "value": {"stringValue": TUYA_DEVICE_ID}}
                        ]
                    }]
                }
            })

    payload = {
        "resourceMetrics": [{
            "resource": {
                "attributes": [{"key": "service.name", "value": {"stringValue": "tuya-smart-plug"}}]
            },
            "scopeMetrics": [{
                "metrics": otlp_metrics
            }]
        }]
    }

    auth_str = base64.b64encode(f"{GRAFANA_USER}:{GRAFANA_TOKEN}".encode()).decode()
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Basic {auth_str}"
    }

    res = requests.post(GRAFANA_URL, json=payload, headers=headers, timeout=15)
    res.raise_for_status()
    print(f"OK {len(otlp_metrics)} State: {res.status_code}")

if __name__ == "__main__":
    data = get_tuya_metrics()
    print("Tuya:", data)
    push_to_grafana(data)
