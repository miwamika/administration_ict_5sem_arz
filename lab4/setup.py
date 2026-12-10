import requests
import json
import time
import random

ES_URL = "http://localhost:9200"

def wait_for_es():
    print("Ждем запуска Elasticsearch...")
    for _ in range(30):
        try:
            if requests.get(f"{ES_URL}/_cluster/health").status_code == 200:
                print("Elasticsearch готов!")
                return
        except:
            time.sleep(2)
    print("Elasticsearch не запустился!")
    exit(1)

def main():
    wait_for_es()

    # 1. Создаем ILM политику (rollover на 1мб)
    ilm_policy = {
        "policy": {
            "phases": {
                "hot": {"min_age": "0ms", "actions": {"rollover": {"max_size": "1mb"}}},
                "delete": {"min_age": "1d", "actions": {"delete": {}}}
            }
        }
    }
    requests.put(f"{ES_URL}/_ilm/policy/logs_policy", json=ilm_policy)

    # 2. Создаем шаблон индекса с маппингом и привязываем ILM
    template = {
        "index_patterns": ["logs-*"],
        "template": {
            "settings": {
                "number_of_shards": 1,
                "number_of_replicas": 0, # 0 реплик для сингл-ноды чтобы статус был green
                "index.lifecycle.name": "logs_policy",
                "index.lifecycle.rollover_alias": "logs-alias"
            },
            "mappings": {
                "properties": {
                    "timestamp": {"type": "date"},
                    "level": {"type": "keyword"},
                    "service": {"type": "keyword"},
                    "message": {"type": "text"},
                    "trace_id": {"type": "keyword"}
                }
            }
        }
    }
    requests.put(f"{ES_URL}/_index_template/logs_template", json=template)

    # 3. Создаем начальный индекс и алиас
    requests.put(f"{ES_URL}/logs-000001")
    alias_body = {"actions": [{"add": {"index": "logs-000001", "alias": "logs-alias", "is_write_index": True}}]}
    requests.post(f"{ES_URL}/_aliases", json=alias_body)

    # 4. Генерируем и грузим логи (Bulk API)
    levels = ["INFO", "WARN", "ERROR"]
    services = ["auth-service", "payment-gateway", "user-profile"]
    bulk_data = ""
    
    for i in range(50):
        doc = {
            "timestamp": "2023-10-25T10:00:00Z",
            "level": random.choice(levels),
            "service": random.choice(services),
            "message": f"Test log message number {i} with some random text and trace info",
            "trace_id": f"trace-{random.randint(1000, 9999)}"
        }
        bulk_data += json.dumps({"index": {"_index": "logs-alias"}}) + "\n"
        bulk_data += json.dumps(doc) + "\n"

    requests.post(f"{ES_URL}/_bulk", data=bulk_data, headers={"Content-Type": "application/x-ndjson"})
    requests.post(f"{ES_URL}/logs-alias/_refresh")

    # 5. Пишем еще немного чтобы точно триггернуть rollover
    for i in range(100):
        doc = {
            "timestamp": "2023-10-25T11:00:00Z",
            "level": "ERROR",
            "service": "payment-gateway",
            "message": f"Critical error in payment processing trace {i} with lots of data to fill up the index size quickly",
            "trace_id": f"trace-err-{i}"
        }
        bulk_data = json.dumps({"index": {"_index": "logs-alias"}}) + "\n" + json.dumps(doc) + "\n"
        requests.post(f"{ES_URL}/_bulk", data=bulk_data, headers={"Content-Type": "application/x-ndjson"})
    
    # Форсим проверку ILM
    requests.post(f"{ES_URL}/logs-alias/_rollover")
    print("Готово! Данные загружены, ILM настроен, rollover триггернут.")

if __name__ == "__main__":
    main()