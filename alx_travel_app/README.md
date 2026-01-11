## Background Tasks (Celery + RabbitMQ)

### Start RabbitMQ
- Ubuntu:
  - `sudo apt install rabbitmq-server -y`
  - `sudo systemctl start rabbitmq-server`

### Start Celery Worker
```bash
celery -A alx_travel_app worker -l info
